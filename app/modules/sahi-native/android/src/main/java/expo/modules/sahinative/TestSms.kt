package expo.modules.sahinative

import android.Manifest
import android.app.Activity
import android.app.PendingIntent
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.content.pm.PackageManager
import android.os.Build
import android.os.Handler
import android.os.Looper
import android.telephony.SmsManager
import android.telephony.SmsMessage
import java.util.UUID

/**
 * FR-SOS-8. One test text to one contact, separate from the SOS journal. The answer comes only from
 * Android's sent and delivery callbacks: "delivered", "sent" (no delivery report in time), "failed"
 * (Android refused it) or "unknown" (no callback). Call on any thread; [done] runs once.
 */
internal fun sendTestSms(context: Context, phone: String, body: String, waitMs: Long, done: (String) -> Unit) {
  val app = context.applicationContext
  if (app.checkSelfPermission(Manifest.permission.SEND_SMS) != PackageManager.PERMISSION_GRANTED ||
    !app.packageManager.hasSystemFeature(PackageManager.FEATURE_TELEPHONY)) return done("failed")

  val id = "sahi.test.${UUID.randomUUID()}"
  val sentAction = "$id.sent"
  val deliveryAction = "$id.delivery"
  val handler = Handler(Looper.getMainLooper())
  var sent = false
  var finished = false
  lateinit var receiver: BroadcastReceiver
  lateinit var timeout: Runnable
  fun finish(result: String) {
    if (finished) return
    finished = true
    handler.removeCallbacks(timeout)
    runCatching { app.unregisterReceiver(receiver) }
    done(result)
  }
  timeout = Runnable { finish(if (sent) "sent" else "unknown") }
  receiver = object : BroadcastReceiver() {
    override fun onReceive(c: Context, intent: Intent) {
      if (intent.action == sentAction) {
        if (resultCode == Activity.RESULT_OK) sent = true else finish("failed")
        return
      }
      val delivered = runCatching {
        val pdu = checkNotNull(intent.getByteArrayExtra("pdu"))
        val format = intent.getStringExtra("format") ?: "3gpp"
        val sms = checkNotNull(SmsMessage.createFromPdu(pdu, format))
        deliveryEvidence(format, sms.isStatusReportMessage, sms.status)
      }.getOrNull()
      if (delivered == true) finish("delivered")
    }
  }

  handler.post {
    try {
      val filter = IntentFilter().apply { addAction(sentAction); addAction(deliveryAction) }
      if (Build.VERSION.SDK_INT >= 33) app.registerReceiver(receiver, filter, null, handler, Context.RECEIVER_NOT_EXPORTED)
      else app.registerReceiver(receiver, filter, null, handler)
      fun callback(action: String, mutable: Boolean) = PendingIntent.getBroadcast(app, action.hashCode(),
        Intent(action).setPackage(app.packageName),
        if (!mutable) PendingIntent.FLAG_IMMUTABLE else if (Build.VERSION.SDK_INT >= 31) PendingIntent.FLAG_MUTABLE else 0)
      @Suppress("DEPRECATION")
      val sms = if (Build.VERSION.SDK_INT >= 31)
        checkNotNull(app.getSystemService(SmsManager::class.java)) else SmsManager.getDefault()
      handler.postDelayed(timeout, waitMs)
      // Telephony fills the delivery report into the mutable intent.
      sms.sendTextMessage(phone, null, body, callback(sentAction, false), callback(deliveryAction, true))
    } catch (_: Exception) {
      finish("failed")
    }
  }
}
