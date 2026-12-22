package expo.modules.sahinative

import android.Manifest
import android.app.*
import android.content.*
import android.content.pm.PackageManager
import android.location.Location
import android.location.LocationListener
import android.location.LocationManager
import android.net.Uri
import android.os.*
import android.provider.Settings
import android.system.Os
import android.telephony.SmsManager
import android.telephony.SmsMessage
import org.json.JSONArray
import org.json.JSONObject
import java.io.*
import java.util.concurrent.Executors

// SAH-7. Keep the entire journal outside Auto Backup and device transfer.
private class Journal(dir: File, val lost: () -> Unit) : SosStore {
  private val file = File(dir, "sos-v1")
  private val tmp = File(dir, "sos-v1.tmp")
  override fun read(): MutableList<Emergency> {
    tmp.delete()
    if (!file.exists()) return mutableListOf()
    return try {
      @Suppress("UNCHECKED_CAST")
      ObjectInputStream(file.inputStream()).use { it.readObject() as MutableList<Emergency> }
    } catch (e: Exception) {
      // A damaged journal must not block every later SOS. Other I/O errors may
      // be temporary, so they keep the file and still surface to the caller.
      if (e !is ObjectStreamException && e !is EOFException && e !is ClassNotFoundException && e !is ClassCastException) throw e
      file.delete()
      lost()
      mutableListOf()
    }
  }
  override fun write(rows: List<Emergency>) {
    FileOutputStream(tmp).use { stream ->
      val out = ObjectOutputStream(stream)
      out.writeObject(ArrayList(rows))
      out.flush()
      stream.fd.sync()
    }
    Os.rename(tmp.path, file.path)
  }
}

// TC-SOS-RESUME. Debug builds expose only random correlation and scheduling metadata.
private fun Context.traceSos(row: Emergency, event: String) {
  if (applicationInfo.flags and android.content.pm.ApplicationInfo.FLAG_DEBUGGABLE != 0) {
    android.util.Log.d("SahiSosTest", "$event uuid=${row.uuid} deadline=${row.deadline.wall}")
  }
}

private class PhoneSms(val context: Context) : SmsSender {
  @Suppress("DEPRECATION")
  private fun manager() = if (Build.VERSION.SDK_INT >= 31)
    checkNotNull(context.getSystemService(SmsManager::class.java)) else SmsManager.getDefault()

  override fun parts(body: String): Int {
    if (context.checkSelfPermission(Manifest.permission.SEND_SMS) != PackageManager.PERMISSION_GRANTED ||
      !context.packageManager.hasSystemFeature(PackageManager.FEATURE_TELEPHONY)) return 0
    return manager().divideMessage(body).size
  }

  override fun submit(row: Emergency, index: Int) {
    val sms = manager()
    val r = row.contacts[index]
    val parts = sms.divideMessage(checkNotNull(row.body))
    check(parts.size == r.parts)
    fun callbacks(type: String) = parts.indices.mapTo(ArrayList<PendingIntent>()) { part ->
      val key = "sahi.${row.uuid}.$index.${r.attempt}.$part.$type"
      val intent = Intent(context, SosResult::class.java).setAction(key)
      // Telephony fills the PDU into the explicit delivery intent.
      val flags = if (type == "sent") PendingIntent.FLAG_IMMUTABLE
        else if (Build.VERSION.SDK_INT >= 31) PendingIntent.FLAG_MUTABLE else 0
      PendingIntent.getBroadcast(context, r.requestBase + 2 * part + (if (type == "sent") 0 else 1), intent, flags)
    }
    context.traceSos(row, "submit index=$index attempt=${r.attempt}")
    sms.sendMultipartTextMessage(r.phone, null, parts, callbacks("sent"), callbacks("delivery"))
  }

  override fun submitClear(row: Emergency, index: Int) {
    val sms = manager()
    val r = row.contacts[index]
    val parts = sms.divideMessage(checkNotNull(row.clearBody))
    check(parts.size == r.clearParts)
    val sent = parts.indices.mapTo(ArrayList<PendingIntent>()) { part ->
      val intent = Intent(context, SosResult::class.java).setAction("sahi.${row.uuid}.$index.${r.clearAttempt}.$part.clear")
      PendingIntent.getBroadcast(context, r.clearBase + part, intent, PendingIntent.FLAG_IMMUTABLE)
    }
    context.traceSos(row, "all clear index=$index attempt=${r.clearAttempt}")
    sms.sendMultipartTextMessage(r.phone, null, parts, sent, null)
  }
}

private fun JSONArray.objects() = List(length()) { getJSONObject(it) }
private fun fix(o: JSONObject) = Fix(o.getDouble("lat"), o.getDouble("lon"), o.getLong("at"),
  o.optDouble("accuracy").takeIf { it.isFinite() })

internal class SosRuntime private constructor(val app: Context) {
  companion object {
    private var instance: SosRuntime? = null
    @Synchronized fun get(context: Context) = instance ?: SosRuntime(context.applicationContext).also { instance = it }
  }
  private val boot = Settings.Global.getInt(app.contentResolver, Settings.Global.BOOT_COUNT, -1)
  private fun now() = Moment(System.currentTimeMillis(), SystemClock.elapsedRealtime(), boot)
  private val store = Journal(app.noBackupFilesDir) {
    // Its own id: the running cycle clears 702 when nothing is active.
    notifyProblem("An earlier SOS record was damaged. Check with your contacts.", 705)
  }
  private val engine = SosEngine(::now, store, PhoneSms(app))
  private val alarm = app.getSystemService(Context.ALARM_SERVICE) as AlarmManager
  private val wake = PendingIntent.getBroadcast(app, 701, Intent(app, SosWake::class.java), PendingIntent.FLAG_IMMUTABLE)
  // Exact access can be revoked mid-countdown, killing the process and
  // deleting exact alarms. Keep an independent inexact wake in either case.
  private val fallback = PendingIntent.getBroadcast(app, 704, Intent(app, SosWake::class.java), PendingIntent.FLAG_IMMUTABLE)
  private val handler = Handler(Looper.getMainLooper())
  private val tick = Runnable { safeRun() }
  private var limited = false
  private var inexact = false
  private var requested: String? = null
  private var listener: LocationListener? = null
  private val stopListening = Runnable { stopFix() }
  private val locations get() = app.getSystemService(Context.LOCATION_SERVICE) as LocationManager
  @Volatile var changed: (() -> Unit)? = null
  @Volatile var service: SosService? = null

  @Synchronized fun start(input: String): String {
    val o = JSONObject(input)
    val given = o.optJSONObject("fix")?.let(::fix)
    // A location lookup can only add a fix, never stop the countdown from being stored.
    val best = runCatching { betterFix(given, lastKnown(), System.currentTimeMillis()) }.getOrDefault(given)
    val row = engine.start(o.getString("uuid"), o.getLong("id"), o.getString("kind"), o.optInt("seconds"),
      o.getJSONArray("contacts").objects().map { Recipient(it.getString("id"), it.getString("name"), it.getString("phone")) },
      best, ::schedule, o.optString("driver").takeIf { it.isNotEmpty() })
    app.traceSos(row, "stored")
    return runCycle()
  }

  @Synchronized fun command(uuid: String, cancel: Boolean): String {
    engine.command(uuid, cancel)
    return runCycle()
  }

  @Synchronized fun allClear(uuid: String): String {
    engine.allClear(uuid, ::schedule)
    return runCycle()
  }

  @Synchronized fun retry(uuid: String, contact: String): String {
    engine.retry(uuid, contact, ::schedule)
    return runCycle()
  }

  @Synchronized fun mirrored(uuid: String) = engine.mirrored(uuid)

  @Synchronized fun clear() {
    store.write(emptyList())
    runCycle()
  }

  @Synchronized fun result(intent: Intent, code: Int) {
    val key = intent.action?.split('.') ?: return
    if (key.size != 6) return
    val noSignal = code == SmsManager.RESULT_ERROR_NO_SERVICE || code == SmsManager.RESULT_ERROR_RADIO_OFF
    if (key[5] == "clear") {
      engine.clearReport(key[1], key[2].toInt(), key[3].toInt(), key[4].toInt(), code == Activity.RESULT_OK, noSignal)
      return
    }
    val delivery = key[5] == "delivery"
    val success = if (!delivery) code == Activity.RESULT_OK else runCatching {
      if (code != Activity.RESULT_OK) return@runCatching null
      val pdu = intent.getByteArrayExtra("pdu") ?: return@runCatching null
      val format = intent.getStringExtra("format") ?: "3gpp"
      val sms = SmsMessage.createFromPdu(pdu, format) ?: return@runCatching null
      deliveryEvidence(format, sms.isStatusReportMessage, sms.status)
    }.getOrNull()
    engine.report(key[1], key[2].toInt(), key[3].toInt(), key[4].toInt(), delivery, success, !delivery && noSignal)
  }

  private fun schedule(delay: Long?) {
    handler.removeCallbacks(tick)
    if (delay == null) {
      alarm.cancel(wake)
      alarm.cancel(fallback)
      return
    }
    if (delay <= 180000) handler.postDelayed(tick, delay.coerceAtLeast(1))
    val at = SystemClock.elapsedRealtime() + delay.coerceAtLeast(1)
    alarm.setAndAllowWhileIdle(AlarmManager.ELAPSED_REALTIME_WAKEUP, at, fallback)
    inexact = runCatching {
      if (Build.VERSION.SDK_INT >= 31 && !alarm.canScheduleExactAlarms()) false
      else {
        // Deep Doze can hold back even "allow while idle" alarms; an alarm clock is never held back.
        if (delay <= 180000) alarm.setAlarmClock(AlarmManager.AlarmClockInfo(System.currentTimeMillis() + delay.coerceAtLeast(1), null), wake)
        else alarm.setExactAndAllowWhileIdle(AlarmManager.ELAPSED_REALTIME_WAKEUP, at, wake)
        true
      }
    }.getOrDefault(false).not()
  }

  @Synchronized fun runCycle(fromBoot: Boolean = false): String {
    // Replace a consumed alarm before crossing the non-transactional SMS boundary.
    val before = store.read()
    before.lastOrNull()?.let { app.traceSos(it, it.stage.name) }
    if (engine.delay(before)?.let { it <= 0 } == true) schedule(10000)
    // Recovery of a countdown without a location: take the last known one before it may expire.
    runCatching {
      before.lastOrNull()?.takeIf { it.active && it.stage == Stage.COUNTDOWN && it.fix == null }
        ?.let { row -> lastKnown()?.let { engine.improve(row.uuid, it) } }
    }
    engine.recover()
    val rows = store.read()
    schedule(engine.delay(rows))
    val active = rows.lastOrNull()?.takeIf { it.active }
    if (active == null || active.decision) {
      (app.getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager).cancel(2001)
      service?.stopSelf()
      if (active?.decision == true) notifyProblem("SOS delayed. Open Sahi to send or cancel.")
      else (app.getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager).cancel(702)
    } else {
      if (!fromBoot && service == null) {
        limited = runCatching {
          val intent = Intent(app, SosService::class.java)
          checkNotNull(if (Build.VERSION.SDK_INT >= 26) app.startForegroundService(intent) else app.startService(intent))
        }.isFailure
      } else limited = fromBoot
      if (limited) notifyProblem("SOS alarm only. Open Sahi now.")
      if (requested != active.uuid && active.stage == Stage.COUNTDOWN) {
        requested = active.uuid
        runCatching { requestFix(active.uuid, now().until(active.deadline) + FIX_WAIT) }
      }
    }
    if (active == null || active.decision || active.stage != Stage.COUNTDOWN) stopFix()
    handler.post { runCatching { changed?.invoke() } }
    return snapshot()
  }

  fun safeRun(boot: Boolean = false) {
    try { runCycle(boot) } catch (_: Exception) {
      notifyProblem("SOS recovery failed. Open Sahi and check your contacts.")
    }
  }

  fun unavailable() {
    limited = true
    notifyProblem("SOS service unavailable. Open Sahi now.")
  }

  private fun notifyProblem(text: String, id: Int = 702) {
    runCatching {
      (app.getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager).notify(id, notification(text))
    }
  }

  fun notification(text: String): Notification {
    val nm = app.getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
    @Suppress("DEPRECATION")
    val builder = if (Build.VERSION.SDK_INT >= 26) {
      nm.createNotificationChannel(NotificationChannel("sos_runtime", "SOS countdown", NotificationManager.IMPORTANCE_HIGH))
      Notification.Builder(app, "sos_runtime")
    } else Notification.Builder(app)
    val launch = Intent(Intent.ACTION_VIEW, Uri.parse("sahi://sos")).setPackage(app.packageName)
    return builder.setContentTitle("Sahi SOS").setContentText(text)
      .setSmallIcon(android.R.drawable.ic_dialog_alert)
      .setContentIntent(PendingIntent.getActivity(app, 702, launch, PendingIntent.FLAG_IMMUTABLE)).build()
  }

  fun locationOff(): Boolean = runCatching {
    if (Build.VERSION.SDK_INT >= 28) !locations.isLocationEnabled
    else !locations.isProviderEnabled(LocationManager.GPS_PROVIDER) &&
      !locations.isProviderEnabled(LocationManager.NETWORK_PROVIDER)
  }.getOrDefault(false)

  private fun granted(permission: String) = app.checkSelfPermission(permission) == PackageManager.PERMISSION_GRANTED

  // The age comes from the monotonic clock, so a skewed wall clock cannot make a fix
  // look newer, older or from the future.
  private fun fixOf(l: Location) = Fix(l.latitude, l.longitude,
    System.currentTimeMillis() - (SystemClock.elapsedRealtimeNanos() - l.elapsedRealtimeNanos) / 1_000_000,
    if (l.hasAccuracy()) l.accuracy.toDouble() else null)

  @Suppress("MissingPermission")
  private fun lastKnown(): Fix? {
    if (!granted(Manifest.permission.ACCESS_FINE_LOCATION) && !granted(Manifest.permission.ACCESS_COARSE_LOCATION)) return null
    return locations.getProviders(true).fold(null as Fix?) { best, provider ->
      val found = runCatching { locations.getLastKnownLocation(provider)?.let(::fixOf) }.getOrNull()
      betterFix(best, found, System.currentTimeMillis())
    }
  }

  // Listens until the deadline. Without background-location permission Android delivers
  // these only while Sahi is visible or its location service is running.
  @Suppress("DEPRECATION", "MissingPermission")
  private fun requestFix(uuid: String, remaining: Long) {
    stopFix()
    val providers = when {
      granted(Manifest.permission.ACCESS_FINE_LOCATION) -> listOf(LocationManager.GPS_PROVIDER, LocationManager.NETWORK_PROVIDER)
      granted(Manifest.permission.ACCESS_COARSE_LOCATION) -> listOf(LocationManager.NETWORK_PROVIDER)
      else -> return
    }
    val added = object : LocationListener {
      override fun onLocationChanged(l: Location) {
        val found = fixOf(l)
        receiverWorker.execute {
          synchronized(this@SosRuntime) {
            if (runCatching { engine.improve(uuid, found) }.getOrDefault(false)) safeRun()
          }
        }
      }
      override fun onProviderEnabled(provider: String) {}
      override fun onProviderDisabled(provider: String) {}
      override fun onStatusChanged(provider: String?, status: Int, extras: Bundle?) {}
    }
    listener = added
    for (provider in providers) runCatching {
      if (provider in locations.allProviders && locations.isProviderEnabled(provider))
        locations.requestLocationUpdates(provider, 1000L, 0f, added, Looper.getMainLooper())
    }
    handler.postDelayed(stopListening, remaining.coerceAtLeast(1))
  }

  // Asked for when Sahi opens and when a drive starts, so an SOS begins with a known place:
  // the first network fix can take longer than the 10 s manual countdown.
  fun warmLocation() {
    if (!granted(Manifest.permission.ACCESS_FINE_LOCATION) && !granted(Manifest.permission.ACCESS_COARSE_LOCATION)) return
    val known = runCatching { lastKnown() }.getOrNull()
    if (known != null && System.currentTimeMillis() - known.at < 60000) return
    val once = object : LocationListener {
      override fun onLocationChanged(l: Location) { locations.removeUpdates(this) }
      override fun onProviderEnabled(provider: String) {}
      override fun onProviderDisabled(provider: String) {}
      override fun onStatusChanged(provider: String?, status: Int, extras: Bundle?) {}
    }
    runCatching {
      if (LocationManager.NETWORK_PROVIDER in locations.allProviders && locations.isProviderEnabled(LocationManager.NETWORK_PROVIDER)) {
        locations.requestLocationUpdates(LocationManager.NETWORK_PROVIDER, 1000L, 0f, once, Looper.getMainLooper())
        handler.postDelayed({ locations.removeUpdates(once) }, 60000)
      }
    }
  }

  private fun stopFix() {
    handler.removeCallbacks(stopListening)
    listener?.let { runCatching { locations.removeUpdates(it) } }
    listener = null
  }

  @Synchronized fun snapshot(): String {
    val now = now()
    return JSONArray(store.read().map { row ->
      JSONObject().put("id", row.id).put("uuid", row.uuid).put("kind", row.kind)
        .put("trigger", row.trigger.wall).put("deadline", row.deadline.wall)
        .put("remaining", now.until(row.approved ?: row.deadline)).put("stage", row.stage.name)
        .put("mirrored", row.mirrored)
        .put("archivedSent", row.archivedSent).put("archivedUnknown", row.archivedUnknown)
        .put("decision", row.decision).put("limited", limited || inexact)
        .put("locationOff", locationOff())
        .put("location", row.fix?.let { f ->
          JSONObject().put("lat", f.lat).put("lon", f.lon).put("at", f.at).put("accuracy", f.accuracy ?: JSONObject.NULL)
        } ?: JSONObject.NULL)
        .put("dispatchedAt", row.end?.wall ?: JSONObject.NULL)
        .put("cleared", row.cleared != null)
        .put("contacts", JSONArray(row.contacts.map { r ->
          JSONObject().put("id", r.id).put("name", r.name).put("phone", r.phone)
            .put("state", r.state.name).put("confirmed", r.confirmed)
            .put("tried", r.attempt > 0).put("noSignal", r.state == SmsState.QUEUED && r.attempt > 0)
            .put("clear", r.clear?.name ?: JSONObject.NULL)
        }))
    }).toString()
  }
}

private val receiverWorker = Executors.newSingleThreadExecutor()

open class SosWake : BroadcastReceiver() {
  override fun onReceive(context: Context, intent: Intent) {
    val code = resultCode
    val pending = goAsync()
    receiverWorker.execute {
      try {
        val runtime = SosRuntime.get(context)
        if (this is SosResult) runCatching { runtime.result(intent, code) }
        runtime.safeRun(intent.action == Intent.ACTION_BOOT_COMPLETED)
      } finally { pending.finish() }
    }
  }
}

class SosResult : SosWake()

class SosService : Service() {
  private var lock: PowerManager.WakeLock? = null
  override fun onBind(intent: Intent?) = null
  override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
    val runtime = SosRuntime.get(this)
    try {
      startForeground(703, runtime.notification("SOS countdown running. Tap to review."))
      runtime.service = this
      if (lock == null) lock = (getSystemService(POWER_SERVICE) as PowerManager)
        .newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "Sahi:SOS").apply { acquire(90000) }
      runtime.safeRun()
    } catch (_: Exception) {
      runtime.unavailable()
      stopSelf()
    }
    return START_NOT_STICKY
  }
  override fun onTimeout(startId: Int) { stopSelf() }
  override fun onTimeout(startId: Int, fgsType: Int) { stopSelf() }
  override fun onDestroy() {
    SosRuntime.get(this).service = null
    lock?.let { if (it.isHeld) it.release() }
    super.onDestroy()
  }
}
