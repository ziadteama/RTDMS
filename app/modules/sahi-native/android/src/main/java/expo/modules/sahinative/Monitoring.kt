package expo.modules.sahinative

import android.app.AlarmManager
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.os.Build
import android.os.Handler
import android.os.Looper
import android.os.PowerManager
import android.os.SystemClock
import androidx.core.app.NotificationCompat
import com.facebook.react.bridge.Arguments
import com.facebook.react.bridge.ReactContext
import com.facebook.react.jstasks.HeadlessJsTaskConfig
import com.facebook.react.jstasks.HeadlessJsTaskContext

// FR-DRV-6, FR-SET-7. What the monitoring foreground service needs and expo-location does not give:
// live notification text, JS timers with the screen off, and a notice if monitoring dies.

private const val CHANNEL = "monitoring"
private const val STOPPED_ID = 1002

private fun Context.notifications() = getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager

private fun Context.openApp(): PendingIntent = PendingIntent.getActivity(
  this, STOPPED_ID,
  (packageManager.getLaunchIntentForPackage(packageName) ?: Intent(Intent.ACTION_MAIN))
    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_SINGLE_TOP),
  PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE
)

private fun Context.postStopped(title: String, body: String) {
  if (Build.VERSION.SDK_INT >= 26 && notifications().getNotificationChannel(CHANNEL) == null) {
    notifications().createNotificationChannel(NotificationChannel(CHANNEL, "Monitoring", NotificationManager.IMPORTANCE_DEFAULT))
  }
  notifications().notify(
    STOPPED_ID,
    NotificationCompat.Builder(this, CHANNEL)
      .setSmallIcon(android.R.drawable.ic_dialog_alert)
      .setContentTitle(title)
      .setContentText(body)
      .setContentIntent(openApp())
      .setVisibility(NotificationCompat.VISIBILITY_PUBLIC)
      .setOnlyAlertOnce(true)
      .setAutoCancel(true)
      .build()
  )
}

/** Fires only if JS stopped pushing it back: the process died or was frozen. */
class MonitorStopped : BroadcastReceiver() {
  override fun onReceive(context: Context, intent: Intent) {
    context.postStopped(intent.getStringExtra("title") ?: return, intent.getStringExtra("body") ?: return)
  }
}

private fun Context.stopNotice(title: String?, body: String?): PendingIntent = PendingIntent.getBroadcast(
  this, STOPPED_ID,
  Intent(this, MonitorStopped::class.java).putExtra("title", title).putExtra("body", body),
  PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE
)

class Monitoring(private val context: Context) {
  private val main = Handler(Looper.getMainLooper())
  private var wake: PowerManager.WakeLock? = null
  private var task: Int? = null

  /** React Native pauses JS timers in the background unless a headless task is running. */
  fun keepAlive(on: Boolean) {
    main.post {
      val react = context as? ReactContext ?: return@post
      val tasks = HeadlessJsTaskContext.getInstance(react)
      if (on && task == null) {
        wake = context.getSystemService(PowerManager::class.java)
          .newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "sahi:monitor").apply { acquire() }
        task = tasks.startTask(HeadlessJsTaskConfig("SahiMonitor", Arguments.createMap(), 0, true))
      } else if (!on) {
        task?.let { if (tasks.isTaskRunning(it)) tasks.finishTask(it) }
        task = null
        wake?.let { if (it.isHeld) it.release() }
        wake = null
      }
    }
  }

  /**
   * Rewrites the location service's own notification in place. Returns false, and says so with
   * a separate notification, when Android is not running that service.
   */
  fun update(taskName: String, title: String, body: String, stoppedTitle: String, stoppedBody: String): Boolean {
    val nm = context.notifications()
    val service = nm.activeNotifications.firstOrNull {
      Build.VERSION.SDK_INT >= 26 && it.notification.flags and Notification.FLAG_FOREGROUND_SERVICE != 0 &&
        it.notification.channelId.endsWith(":$taskName")
    }
    if (service == null || Build.VERSION.SDK_INT < 26) {
      if (stoppedTitle.isNotEmpty()) context.postStopped(stoppedTitle, stoppedBody)
      return false
    }
    nm.cancel(STOPPED_ID)
    nm.notify(
      service.tag, service.id,
      NotificationCompat.Builder(context, service.notification.channelId)
        .setSmallIcon(context.applicationInfo.icon)
        .setContentTitle(title)
        .setContentText(body)
        .setContentIntent(service.notification.contentIntent)
        .setCategory(NotificationCompat.CATEGORY_SERVICE)
        .setVisibility(NotificationCompat.VISIBILITY_PUBLIC)
        .setOnlyAlertOnce(true)
        .setOngoing(true)
        .build()
    )
    return true
  }

  fun armStopNotice(afterMs: Double, title: String, body: String) {
    context.getSystemService(AlarmManager::class.java).setAndAllowWhileIdle(
      AlarmManager.ELAPSED_REALTIME_WAKEUP, SystemClock.elapsedRealtime() + afterMs.toLong(),
      context.stopNotice(title, body)
    )
  }

  fun cancelStopNotice() {
    context.getSystemService(AlarmManager::class.java).cancel(context.stopNotice(null, null))
    context.notifications().cancel(STOPPED_ID)
  }

  fun batteryUnrestricted(): Boolean =
    context.getSystemService(PowerManager::class.java).isIgnoringBatteryOptimizations(context.packageName)
}
