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
import android.system.OsConstants
import android.telephony.SmsManager
import android.telephony.SmsMessage
import org.json.JSONArray
import org.json.JSONObject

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
  private val worker = SosWorker { Looper.myLooper() == Looper.getMainLooper() }
  fun <T> onWorker(block: () -> T): T = worker.call(block)

  private val boot by lazy {
    runCatching { Settings.Global.getInt(app.contentResolver, Settings.Global.BOOT_COUNT, -1) }.getOrDefault(-1)
  }
  private fun unlocked() = app.getSystemService(UserManager::class.java)?.isUserUnlocked == true
  private fun now() = Moment(System.currentTimeMillis(), SystemClock.elapsedRealtime(), boot)
  private val store by lazy {
    Journal({ app.createDeviceProtectedStorageContext().noBackupFilesDir }, { if (unlocked()) app.noBackupFilesDir else null },
      syncDirectory = { dir ->
        val fd = Os.open(dir.path, OsConstants.O_RDONLY, 0)
        try { Os.fsync(fd) } finally { Os.close(fd) }
      }) {
      notifyProblem("An earlier SOS record was damaged. Check with your contacts.", 705)
    }
  }
  private val engine by lazy { SosEngine(::now, store, PhoneSms(app)) }
  private val alarm = app.getSystemService(Context.ALARM_SERVICE) as AlarmManager
  private val wake = PendingIntent.getBroadcast(app, 701, Intent(app, SosWake::class.java), PendingIntent.FLAG_IMMUTABLE)
  // Exact access can be revoked mid-countdown, killing the process and
  // deleting exact alarms. Keep an independent inexact wake in either case.
  private val fallback = PendingIntent.getBroadcast(app, 704, Intent(app, SosWake::class.java), PendingIntent.FLAG_IMMUTABLE)
  private fun alarmIntent(id: Int) =
    PendingIntent.getBroadcast(app, id, Intent(app, SosWake::class.java), PendingIntent.FLAG_IMMUTABLE)

  private val retryWake = alarmIntent(706)
  private val approvalWake = alarmIntent(707)
  private val approvalFallback = alarmIntent(708)
  private val handler = Handler(Looper.getMainLooper())
  private val tick = Runnable { queueCycle() }
  private val retryTick = Runnable { queueCycle() }
  private var retryDelay = 10000L
  private var limited = false
  private var inexact = false
  private var requested: String? = null
  private var listener: LocationListener? = null
  private val stopListening = Runnable { worker.post { stopFix() } }
  private val locations get() = app.getSystemService(Context.LOCATION_SERVICE) as LocationManager
  @Volatile var changed: (() -> Unit)? = null
  @Volatile private var service: SosService? = null
  @Volatile private var serviceWanted = false
  private var serviceStarting = false // Main only.

  fun start(input: String): String {
    val o = JSONObject(input)
    val given = o.optJSONObject("fix")?.let(::fix)
    // A location lookup can only add a fix, never stop the countdown from being stored.
    val best = runCatching { betterFix(given, lastKnown(), System.currentTimeMillis()) }.getOrDefault(given)
    armRecovery()
    val row = try {
      engine.start(o.getString("uuid"), o.getLong("id"), o.getString("kind"), o.optInt("seconds"),
        o.getJSONArray("contacts").objects().map { Recipient(it.getString("id"), it.getString("name"), it.getString("phone")) },
        best, ::schedule, o.optString("driver").takeIf { it.isNotEmpty() }, o.optBoolean("contactsUnavailable"))
    } catch (e: Exception) {
      recoveryFailed()
      throw e
    }
    app.traceSos(row, "stored")
    return safeRun() ?: encode(listOf(row))
  }

  fun command(uuid: String, cancel: Boolean): String {
    val row = engine.command(uuid, cancel) { delay ->
      // The old exact and inexact alarms stay armed until the new state is durable.
      armWake(delay, approvalWake, approvalFallback)
    }
    return safeRun() ?: encode(listOfNotNull(row))
  }

  fun allClear(uuid: String): String {
    engine.allClear(uuid, ::schedule)
    return runCycle()
  }

  fun retry(uuid: String, contact: String): String {
    engine.retry(uuid, contact, ::schedule)
    return runCycle()
  }

  fun mirrored(uuid: String) = engine.mirrored(uuid)

  fun clear(): Boolean {
    if (!engine.clear()) return false
    safeRun()
    return true
  }

  fun result(intent: Intent, code: Int) {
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
    inexact = !armWake(delay, wake, fallback)
  }

  fun exactAlarmsAllowed() = Build.VERSION.SDK_INT < 31 || alarm.canScheduleExactAlarms()

  private fun armWake(delay: Long, exact: PendingIntent, backup: PendingIntent): Boolean {
    val at = SystemClock.elapsedRealtime() + delay.coerceAtLeast(1)
    alarm.setAndAllowWhileIdle(AlarmManager.ELAPSED_REALTIME_WAKEUP, at, backup)
    return runCatching {
      if (!exactAlarmsAllowed()) false
      else {
        // Deep Doze can hold back even "allow while idle" alarms; an alarm clock is never held back.
        if (delay <= 180000) alarm.setAlarmClock(AlarmManager.AlarmClockInfo(System.currentTimeMillis() + delay.coerceAtLeast(1), null), exact)
        else alarm.setExactAndAllowWhileIdle(AlarmManager.ELAPSED_REALTIME_WAKEUP, at, exact)
        true
      }
    }.getOrDefault(false)
  }

  private fun armRecovery() {
    handler.removeCallbacks(retryTick)
    handler.postDelayed(retryTick, retryDelay)
    alarm.setAndAllowWhileIdle(AlarmManager.ELAPSED_REALTIME_WAKEUP,
      SystemClock.elapsedRealtime() + retryDelay, retryWake)
  }

  fun runCycle(fromBoot: Boolean = false, report: (() -> Unit)? = null): String = try {
    cycle(fromBoot, report)
  } catch (e: Exception) {
    recoveryFailed()
    throw e
  }

  private fun cycle(fromBoot: Boolean, report: (() -> Unit)?): String {
    return recoverWithWake(::armRecovery) {
      val locked = !unlocked()
      report?.invoke()
      engine.recover(::schedule) { if (locked) null else runCatching { lastKnown() }.getOrNull() }
      val rows = store.read()
      schedule(engine.delay(rows))
      handler.removeCallbacks(retryTick)
      alarm.cancel(retryWake)
      alarm.cancel(approvalWake)
      alarm.cancel(approvalFallback)
      retryDelay = 10000L
      publish(rows, fromBoot, locked)
    }
  }

  private fun publish(rows: List<Emergency>, fromBoot: Boolean, locked: Boolean): String {
    val active = rows.lastOrNull()?.takeIf { it.active }
    serviceWanted = active != null && !active.decision && !fromBoot && !locked
    handler.post { updateService() }
    if (active == null || active.decision) {
      limited = false
      (app.getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager).cancel(2001)
      if (active?.decision == true) notifyProblem("SOS delayed. Open Sahi to send or cancel.")
      else (app.getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager).cancel(702)
    } else {
      if (fromBoot || locked) limited = true
      else if (service != null) limited = false
      if (limited) notifyProblem("SOS alarm only. Open Sahi now.")
      if (!locked && requested != active.uuid && active.stage == Stage.COUNTDOWN) {
        requested = active.uuid
        runCatching { requestFix(active.uuid, now().until(active.deadline) + FIX_WAIT) }
      }
    }
    if (active == null || active.decision || active.stage != Stage.COUNTDOWN) stopFix()
    if (!locked) handler.post { runCatching { changed?.invoke() } }
    return encode(rows, locked)
  }

  private fun safeRun(boot: Boolean = false, report: (() -> Unit)? = null): String? =
    runCatching { runCycle(boot, report) }.getOrNull()

  private fun recoveryFailed() {
    retryDelay = (retryDelay * 2).coerceAtMost(120000L)
    notifyProblem("SOS recovery failed. Open Sahi and check your contacts.")
  }

  fun queueCycle() = worker.post { safeRun() }

  fun receive(intent: Intent, code: Int, smsResult: Boolean, finish: () -> Unit) = worker.post {
    try {
      val boot = intent.action == Intent.ACTION_BOOT_COMPLETED || intent.action == Intent.ACTION_LOCKED_BOOT_COMPLETED
      safeRun(boot, if (smsResult) ({ result(intent, code) }) else null)
    } finally { finish() }
  }

  private fun updateService() {
    if (!serviceWanted) {
      service?.stopSelf()
    } else if (service == null && !serviceStarting) {
      serviceStarting = true
      try {
        val intent = Intent(app, SosService::class.java)
        checkNotNull(if (Build.VERSION.SDK_INT >= 26) app.startForegroundService(intent) else app.startService(intent))
      } catch (_: Exception) { unavailable() }
    }
  }

  fun serviceStarted(started: SosService) {
    serviceStarting = false
    service = started
    if (serviceWanted) queueCycle() else started.stopSelf()
  }

  fun serviceDestroyed(stopped: SosService) {
    if (service === stopped) service = null
  }

  fun unavailable() {
    serviceStarting = false
    worker.post {
      if (!serviceWanted) return@post
      limited = true
      notifyProblem("SOS service unavailable. Open Sahi now.")
      handler.post { runCatching { changed?.invoke() } }
    }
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
        worker.post {
          if (runCatching { engine.improve(uuid, found) }.getOrDefault(false)) safeRun()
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

  fun snapshot(): String = encode(store.read())

  private fun encode(rows: List<Emergency>, locked: Boolean = false): String {
    val now = now()
    return JSONArray(rows.map { row ->
      JSONObject().put("id", row.id).put("uuid", row.uuid).put("kind", row.kind)
        .put("trigger", row.trigger.wall).put("deadline", row.deadline.wall)
        .put("remaining", now.until(row.approved ?: row.deadline)).put("stage", row.stage.name)
        .put("mirrored", row.mirrored)
        .put("archivedSent", row.archivedSent).put("archivedUnknown", row.archivedUnknown)
        .put("decision", row.decision).put("limited", limited || inexact)
        .put("contactsUnavailable", row.contactsUnavailable)
        .put("locationOff", !locked && locationOff())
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

open class SosWake : BroadcastReceiver() {
  override fun onReceive(context: Context, intent: Intent) {
    val code = resultCode
    val pending = goAsync()
    SosRuntime.get(context).receive(intent, code, this is SosResult) { pending.finish() }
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
      if (lock == null) lock = (getSystemService(POWER_SERVICE) as PowerManager)
        .newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "Sahi:SOS").apply { acquire(90000) }
      runtime.serviceStarted(this)
    } catch (_: Exception) {
      runtime.unavailable()
      stopSelf()
    }
    return START_NOT_STICKY
  }
  override fun onTimeout(startId: Int) { stopSelf() }
  override fun onTimeout(startId: Int, fgsType: Int) { stopSelf() }
  override fun onDestroy() {
    SosRuntime.get(this).serviceDestroyed(this)
    lock?.let { if (it.isHeld) it.release() }
    super.onDestroy()
  }
}
