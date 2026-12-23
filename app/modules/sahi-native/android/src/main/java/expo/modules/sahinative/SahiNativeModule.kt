package expo.modules.sahinative

import android.Manifest
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.hardware.Sensor
import android.hardware.SensorEvent
import android.hardware.SensorEventListener
import android.hardware.SensorManager
import android.media.AudioAttributes
import android.media.RingtoneManager
import android.net.ConnectivityManager
import android.net.Network
import android.net.NetworkCapabilities
import android.net.NetworkRequest
import android.net.Uri
import android.net.wifi.WifiNetworkSpecifier
import android.os.Build
import android.os.Handler
import android.os.HandlerThread
import android.os.SystemClock
import android.provider.Settings
import android.telecom.TelecomManager
import androidx.core.app.NotificationCompat
import androidx.core.content.ContextCompat
import expo.modules.kotlin.Promise
import expo.modules.kotlin.exception.CodedException
import expo.modules.kotlin.modules.Module
import expo.modules.kotlin.modules.ModuleDefinition

/**
 * Android-only pieces Sahi cannot get from Expo modules:
 *  - SMS + phone call without a user tap (emergency flow; needs SEND_SMS / CALL_PHONE)
 *  - the crash alarm (CrashAlarm.kt): siren, torch strobe, lock-screen, voice "I'm OK" check
 *  - alert notifications without expo-notifications (which bundles Firebase Messaging)
 *  - accelerometer + gyroscope that keep running in the background (expo-sensors stops its
 *    listeners on onHostPause); samples go to JS in batches, the crash detector stays in TS
 *  - joining the Pi hotspot and binding the process to it (it has no internet, so Android would
 *    otherwise route requests for 10.42.0.1 over mobile data)
 */
class SahiNativeModule : Module() {
  private val context: Context
    get() = appContext.reactContext ?: throw CodedException("ERR_NO_CONTEXT", "React context is not available", null)

  private var sensorThread: HandlerThread? = null
  private var motionListener: SensorEventListener? = null
  private var wifiCallback: ConnectivityManager.NetworkCallback? = null
  private var alarm: CrashAlarm? = null
  private fun alarm() = alarm ?: CrashAlarm(context).also { alarm = it }
  private var monitoring: Monitoring? = null
  private fun monitoring() = monitoring ?: Monitoring(context).also { monitoring = it }

  override fun definition() = ModuleDefinition {
    Name("SahiNative")

    Events("onMotion", "onSosChange")

    Function("hasTelephony") {
      context.packageManager.hasSystemFeature(PackageManager.FEATURE_TELEPHONY)
    }

    OnCreate {
      SosRuntime.get(context).changed = { sendEvent("onSosChange", emptyMap<String, Any>()) }
    }
    AsyncFunction("sendTestSms") { phone: String, body: String, promise: Promise ->
      sendTestSms(context, phone, body, 60_000) { promise.resolve(it) }
    }
    Function("startSos") { input: String -> SosRuntime.get(context).let { it.onWorker { it.start(input) } } }
    Function("cancelSos") { uuid: String -> SosRuntime.get(context).let { it.onWorker { it.command(uuid, true) } } }
    Function("sendNow") { uuid: String -> SosRuntime.get(context).let { it.onWorker { it.command(uuid, false) } } }
    Function("currentSos") { SosRuntime.get(context).let { it.onWorker { it.snapshot() } } }
    Function("resumeSos") { SosRuntime.get(context).let { it.onWorker { it.runCycle() } } }
    Function("mirroredSos") { uuid: String -> SosRuntime.get(context).let { it.onWorker { it.mirrored(uuid) } } }
    Function("allClearSos") { uuid: String -> SosRuntime.get(context).let { it.onWorker { it.allClear(uuid) } } }
    Function("retrySos") { uuid: String, contact: String -> SosRuntime.get(context).let { it.onWorker { it.retry(uuid, contact) } } }
    Function("warmLocation") { SosRuntime.get(context).warmLocation() }
    Function("exactAlarmsAllowed") { SosRuntime.get(context).exactAlarmsAllowed() }
    Function("locationOff") { SosRuntime.get(context).locationOff() }
    Function("openLocationSettings") {
      context.startActivity(Intent(Settings.ACTION_LOCATION_SOURCE_SETTINGS).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
    }
    Function("setShowOverLock") { on: Boolean -> alarm().overLock(appContext.currentActivity, on) }
    Function("clearSos") { SosRuntime.get(context).let { it.onWorker { it.clear() } } }

    // Monitoring foreground service (Monitoring.kt).
    Function("keepAlive") { on: Boolean -> monitoring().keepAlive(on) }
    Function("updateMonitoring") { task: String, title: String, body: String, stoppedTitle: String, stoppedBody: String ->
      monitoring().update(task, title, body, stoppedTitle, stoppedBody)
    }
    Function("armStopNotice") { afterMs: Double, title: String, body: String -> monitoring().armStopNotice(afterMs, title, body) }
    Function("cancelStopNotice") { monitoring().cancelStopNotice() }
    Function("batteryUnrestricted") { monitoring().batteryUnrestricted() }

    // Through Telecom so the call can start on speaker (the driver may not reach the phone).
    AsyncFunction("call") { number: String, speaker: Boolean ->
      require(Manifest.permission.CALL_PHONE)
      // FR-SOS-7. Fail closed on short codes, dial strings and emergency aliases.
      if (!Regex("""\+?[0-9]{9,15}""").matches(number) ||
          android.telephony.PhoneNumberUtils.isLocalEmergencyNumber(context, number)) {
        throw CodedException("ERR_UNSAFE_CALL", "Automatic call refused", null)
      }
      val uri = Uri.fromParts("tel", number, null)
      try {
        val extras = android.os.Bundle().apply { putBoolean(TelecomManager.EXTRA_START_CALL_WITH_SPEAKERPHONE, speaker) }
        context.getSystemService(TelecomManager::class.java).placeCall(uri, extras)
      } catch (_: SecurityException) {
        val intent = Intent(Intent.ACTION_CALL, uri)
        intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        context.startActivity(intent)
      }
    }

    // Crash alarm: siren + strobe + over the lock screen; the voice check pauses the siren.
    Function("startCrashAlarm") { alarm().start(appContext.currentActivity) }
    Function("setSiren") { on: Boolean -> alarm().siren(on) }
    Function("stopCrashAlarm") { alarm?.stop(appContext.currentActivity) }
    AsyncFunction("sayAlarm") { text: String, promise: Promise -> alarm().say(text, promise) }
    AsyncFunction("listenForOk") { timeoutMs: Int, promise: Promise -> alarm().listen(timeoutMs, promise) }

    // Android 14+ lets only calling / alarm apps open over the lock screen unless the user allows it.
    Function("canUseFullScreen") {
      Build.VERSION.SDK_INT < 34 || notificationManager().canUseFullScreenIntent()
    }
    Function("openFullScreenSettings") {
      val intent = if (Build.VERSION.SDK_INT >= 34)
        Intent(Settings.ACTION_MANAGE_APP_USE_FULL_SCREEN_INTENT, Uri.parse("package:" + context.packageName))
      else Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, Uri.parse("package:" + context.packageName))
      intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
      context.startActivity(intent)
    }

    Function("notify") { id: Int, channel: String, title: String, body: String, url: String? ->
      ensureChannels()
      val launch = context.packageManager.getLaunchIntentForPackage(context.packageName)
        ?: Intent(Intent.ACTION_MAIN)
      if (url != null) {
        launch.action = Intent.ACTION_VIEW
        launch.data = Uri.parse(url)
      }
      launch.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_SINGLE_TOP)
      val pending = PendingIntent.getActivity(
        context, id, launch, PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE
      )
      val sos = channel == CHANNEL_SOS
      // Map legacy "alerts" JS id onto alerts_v2 (sound-enabled channel).
      val channelId = when {
        sos -> CHANNEL_SOS
        channel == "alerts" || channel == CHANNEL_ALERTS -> CHANNEL_ALERTS
        else -> channel
      }
      val n = NotificationCompat.Builder(context, channelId)
        .setSmallIcon(android.R.drawable.ic_dialog_alert)
        .setContentTitle(title)
        .setContentText(body)
        .setPriority(NotificationCompat.PRIORITY_MAX)
        .setCategory(if (sos) NotificationCompat.CATEGORY_ALARM else NotificationCompat.CATEGORY_NAVIGATION)
        .setContentIntent(pending)
        .setAutoCancel(true)
        .setOnlyAlertOnce(!sos)
        .setVisibility(NotificationCompat.VISIBILITY_PUBLIC)
      if (sos) n.setFullScreenIntent(pending, true)
      if (ContextCompat.checkSelfPermission(context, Manifest.permission.POST_NOTIFICATIONS) == PackageManager.PERMISSION_GRANTED ||
        Build.VERSION.SDK_INT < 33
      ) {
        notificationManager().notify(id, n.build())
      }
    }

    Function("cancel") { id: Int ->
      notificationManager().cancel(id)
    }

    Function("startMotion") { hz: Int ->
      startMotion(hz)
    }

    Function("stopMotion") {
      stopMotion()
    }

    AsyncFunction("joinWifi") { ssid: String, password: String, promise: Promise ->
      joinWifi(ssid, password, promise)
    }

    Function("unbindNetwork") {
      val cm = context.getSystemService(ConnectivityManager::class.java)
      cm.bindProcessToNetwork(null)
      wifiCallback?.let { runCatching { cm.unregisterNetworkCallback(it) } }
      wifiCallback = null
    }

    View(SahiFaceView::class) {
      Events("onFace")

      Prop("active") { view: SahiFaceView, active: Boolean ->
        view.setActive(active)
      }

      OnViewDestroys { view: SahiFaceView ->
        view.onDestroy()
      }
    }

    OnDestroy {
      stopMotion()
      monitoring?.keepAlive(false)
      alarm?.stop(null)
      appContext.reactContext?.let { SosRuntime.get(it).changed = null }
    }
  }

  private fun require(permission: String) {
    if (ContextCompat.checkSelfPermission(context, permission) != PackageManager.PERMISSION_GRANTED) {
      throw CodedException("ERR_PERMISSION", "$permission not granted", null)
    }
  }

  private fun notificationManager() =
    context.getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager

  private fun ensureChannels() {
    if (Build.VERSION.SDK_INT < 26) return
    val nm = notificationManager()
    if (nm.getNotificationChannel(CHANNEL_ALERTS) == null) {
      nm.createNotificationChannel(
        NotificationChannel(CHANNEL_ALERTS, "Driver alerts", NotificationManager.IMPORTANCE_HIGH).apply {
          enableVibration(true)
          vibrationPattern = longArrayOf(0, 250, 120, 250)
          setSound(
            RingtoneManager.getDefaultUri(RingtoneManager.TYPE_NOTIFICATION),
            AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_NOTIFICATION).build()
          )
        }
      )
    }
    // FR-ALT-4. Android fixes a channel's sound and vibration, so each combination is its own.
    // The strongest alarm plays on the alarm stream, so a silenced phone still hears it.
    listOf(
      Triple("alerts_sound", "Driver alerts, no vibration", true to false),
      Triple("alerts_vib", "Driver alerts, vibration only", false to true),
      Triple("alerts_quiet", "Driver alerts, silent", false to false),
      Triple("alerts_max", "Strongest alarm", true to true),
    ).forEach { (id, name, output) ->
      if (nm.getNotificationChannel(id) != null) return@forEach
      val max = id == "alerts_max"
      nm.createNotificationChannel(
        NotificationChannel(id, name, NotificationManager.IMPORTANCE_HIGH).apply {
          enableVibration(output.second)
          if (output.second) vibrationPattern = if (max) longArrayOf(0, 600, 150, 600, 150, 600) else longArrayOf(0, 250, 120, 250)
          if (output.first) setSound(
            RingtoneManager.getDefaultUri(if (max) RingtoneManager.TYPE_ALARM else RingtoneManager.TYPE_NOTIFICATION),
            AudioAttributes.Builder().setUsage(if (max) AudioAttributes.USAGE_ALARM else AudioAttributes.USAGE_NOTIFICATION).build()
          ) else setSound(null, null)
        }
      )
    }
    if (nm.getNotificationChannel(CHANNEL_SOS) == null) {
      nm.createNotificationChannel(
        NotificationChannel(CHANNEL_SOS, "Crash and SOS", NotificationManager.IMPORTANCE_HIGH).apply {
          enableVibration(true)
          vibrationPattern = longArrayOf(0, 800, 400, 800, 400, 800)
          setBypassDnd(true)
          setSound(
            RingtoneManager.getDefaultUri(RingtoneManager.TYPE_ALARM),
            AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_ALARM).build()
          )
        }
      )
    }
  }

  /** Accelerometer (m/s², gravity included) at `hz`, latest gyro (rad/s) attached to each sample. */
  private fun startMotion(hz: Int) {
    stopMotion()
    val sm = context.getSystemService(Context.SENSOR_SERVICE) as SensorManager
    val accel = sm.getDefaultSensor(Sensor.TYPE_ACCELEROMETER)
      ?: throw CodedException("ERR_NO_SENSOR", "No accelerometer", null)
    val gyro = sm.getDefaultSensor(Sensor.TYPE_GYROSCOPE)
    val thread = HandlerThread("sahi-motion").also { it.start() }
    val handler = Handler(thread.looper)
    val batch = ArrayList<Double>(7 * 32)
    val g = DoubleArray(3)
    // Event timestamps are elapsedRealtimeNanos; convert to wall-clock ms for JS.
    val offsetMs = System.currentTimeMillis() - SystemClock.elapsedRealtime()
    val listener = object : SensorEventListener {
      override fun onSensorChanged(e: SensorEvent) {
        if (e.sensor.type == Sensor.TYPE_GYROSCOPE) {
          g[0] = e.values[0].toDouble(); g[1] = e.values[1].toDouble(); g[2] = e.values[2].toDouble()
          return
        }
        batch.add(e.timestamp / 1e6 + offsetMs)
        batch.add(e.values[0].toDouble()); batch.add(e.values[1].toDouble()); batch.add(e.values[2].toDouble())
        batch.add(g[0]); batch.add(g[1]); batch.add(g[2])
      }

      override fun onAccuracyChanged(s: Sensor?, a: Int) {}
    }
    val periodUs = 1_000_000 / hz.coerceIn(10, 200)
    sm.registerListener(listener, accel, periodUs, handler)
    gyro?.let { sm.registerListener(listener, it, periodUs, handler) }
    // Flush to JS 5 times a second: one bridge call per 200 ms instead of one per sample.
    val flush = object : Runnable {
      override fun run() {
        if (batch.isNotEmpty()) {
          sendEvent("onMotion", mapOf("samples" to ArrayList(batch)))
          batch.clear()
        }
        handler.postDelayed(this, 200)
      }
    }
    handler.postDelayed(flush, 200)
    sensorThread = thread
    motionListener = listener
  }

  private fun stopMotion() {
    motionListener?.let {
      (context.getSystemService(Context.SENSOR_SERVICE) as SensorManager).unregisterListener(it)
    }
    motionListener = null
    sensorThread?.quitSafely()
    sensorThread = null
  }

  private fun joinWifi(ssid: String, password: String, promise: Promise) {
    val cm = context.getSystemService(ConnectivityManager::class.java)
    wifiCallback?.let { runCatching { cm.unregisterNetworkCallback(it) } }
    val builder = NetworkRequest.Builder()
      .addTransportType(NetworkCapabilities.TRANSPORT_WIFI)
      .removeCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET)
    if (ssid.isNotEmpty() && Build.VERSION.SDK_INT >= 29) {
      val spec = WifiNetworkSpecifier.Builder().setSsid(ssid)
      if (password.isNotEmpty()) spec.setWpa2Passphrase(password)
      builder.setNetworkSpecifier(spec.build())
    }
    var settled = false
    val cb = object : ConnectivityManager.NetworkCallback() {
      override fun onAvailable(network: Network) {
        cm.bindProcessToNetwork(network)
        if (!settled) { settled = true; promise.resolve(true) }
      }

      override fun onUnavailable() {
        if (!settled) { settled = true; promise.resolve(false) }
      }

      override fun onLost(network: Network) {
        cm.bindProcessToNetwork(null)
      }
    }
    wifiCallback = cb
    cm.requestNetwork(builder.build(), cb, 30_000)
  }

  companion object {
    // v2: notification sound attached (Android never mutates an existing channel id).
    const val CHANNEL_ALERTS = "alerts_v2"
    const val CHANNEL_SOS = "sos"
  }
}
