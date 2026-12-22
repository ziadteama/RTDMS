package expo.modules.sahinative

import android.Manifest
import android.app.Activity
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.hardware.camera2.CameraCharacteristics
import android.hardware.camera2.CameraManager
import android.media.AudioAttributes
import android.media.AudioFormat
import android.media.AudioManager
import android.media.AudioTrack
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.speech.RecognitionListener
import android.speech.RecognizerIntent
import android.speech.SpeechRecognizer
import android.speech.tts.TextToSpeech
import android.speech.tts.UtteranceProgressListener
import android.view.WindowManager
import androidx.core.content.ContextCompat
import expo.modules.kotlin.Promise
import java.util.Locale
import kotlin.math.PI
import kotlin.math.sin
import kotlin.math.tanh

/**
 * After a crash: a siren on the alarm stream at full volume (it sounds in silent mode), a torch
 * strobe, the app shown over the lock screen, the voice prompt spoken at alarm volume, and an
 * on-device "I'm OK" listener. Everything runs on the main thread; every step is best effort.
 */
class CrashAlarm(private val context: Context) {
  private val main = Handler(Looper.getMainLooper())
  private val audio = context.getSystemService(AudioManager::class.java)
  private var track: AudioTrack? = null
  private var savedVolume: Int? = null
  private var strobe: Runnable? = null
  private var torchId: String? = null
  private var tts: TextToSpeech? = null
  private var ttsReady = false
  private var cancelListen: (() -> Unit)? = null
  private var level = QUIETEST
  private val grow = object : Runnable {
    override fun run() {
      level = (level + 0.065f).coerceAtMost(1f)
      track?.let { runCatching { it.setVolume(level) } }
      if (level < 1f) main.postDelayed(this, 1000)
    }
  }

  fun start(activity: Activity?) {
    main.post { startNow(activity) }
  }

  private fun startNow(activity: Activity?) {
    if (savedVolume == null) {
      savedVolume = audio.getStreamVolume(AudioManager.STREAM_ALARM)
      runCatching { audio.setStreamVolume(AudioManager.STREAM_ALARM, audio.getStreamMaxVolume(AudioManager.STREAM_ALARM), 0) }
    }
    showOverLockScreen(activity, true)
    startStrobe()
    // Starts loud enough to hear and reaches full volume in about ten seconds.
    main.removeCallbacks(grow)
    level = QUIETEST
    sirenNow(true)
    main.postDelayed(grow, 1000)
  }

  fun overLock(activity: Activity?, on: Boolean) {
    showOverLockScreen(activity, on)
  }

  fun siren(on: Boolean) {
    main.post { sirenNow(on) }
  }

  fun stop(activity: Activity?) {
    main.post { stopNow(activity) }
  }

  private fun stopNow(activity: Activity?) {
    main.removeCallbacks(grow)
    sirenNow(false)
    track?.release()
    track = null
    stopStrobe()
    runCatching { tts?.stop() }
    cancelListen?.invoke()
    savedVolume?.let { v -> runCatching { audio.setStreamVolume(AudioManager.STREAM_ALARM, v, 0) } }
    savedVolume = null
    showOverLockScreen(activity, false)
  }

  /** Speaks `text` on the alarm stream; resolves when done (or at once when TTS is missing). */
  fun say(text: String, promise: Promise) {
    var settled = false
    val settle = { if (!settled) { settled = true; promise.resolve() } }
    main.post {
      val speak = speak@{
        val engine = tts
        if (engine == null || !ttsReady) { settle(); return@speak }
        val id = "sahi-${System.nanoTime()}"
        engine.setOnUtteranceProgressListener(object : UtteranceProgressListener() {
          override fun onStart(utteranceId: String?) {}
          override fun onDone(utteranceId: String?) { if (utteranceId == id) settle() }
          @Deprecated("Deprecated in Java")
          override fun onError(utteranceId: String?) { if (utteranceId == id) settle() }
          override fun onStop(utteranceId: String?, interrupted: Boolean) { if (utteranceId == id) settle() }
        })
        val params = Bundle().apply { putFloat(TextToSpeech.Engine.KEY_PARAM_VOLUME, 1f) }
        if (engine.speak(text, TextToSpeech.QUEUE_FLUSH, params, id) != TextToSpeech.SUCCESS) settle()
      }
      if (tts != null) speak()
      else tts = TextToSpeech(context) { status ->
        ttsReady = status == TextToSpeech.SUCCESS
        tts?.setLanguage(Locale.US)
        tts?.setAudioAttributes(
          AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_ALARM)
            .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH).build()
        )
        main.post { speak() }
      }
    }
  }

  /**
   * Listens up to `timeoutMs` and resolves with what was heard (alternatives, best first; empty
   * when nothing or no permission). On-device recognition where Android has it: no audio leaves
   * the phone.
   */
  fun listen(timeoutMs: Int, promise: Promise) {
    if (ContextCompat.checkSelfPermission(context, Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED ||
      !SpeechRecognizer.isRecognitionAvailable(context)
    ) {
      promise.resolve(emptyList<String>())
      return
    }
    main.post {
      cancelListen?.invoke()
      val onDevice = Build.VERSION.SDK_INT >= 31 && SpeechRecognizer.isOnDeviceRecognitionAvailable(context)
      val r = if (onDevice) SpeechRecognizer.createOnDeviceSpeechRecognizer(context)
      else SpeechRecognizer.createSpeechRecognizer(context)
      var done = false
      var heard: List<String> = emptyList()
      lateinit var soft: Runnable
      lateinit var hard: Runnable
      fun finish(texts: List<String>?) {
        if (done) return
        done = true
        main.removeCallbacks(soft)
        main.removeCallbacks(hard)
        runCatching { r.destroy() }
        cancelListen = null
        promise.resolve(ArrayList(texts ?: heard))
      }
      soft = Runnable { runCatching { r.stopListening() } } // final results follow shortly
      hard = Runnable { finish(null) }
      cancelListen = { finish(null) }
      r.setRecognitionListener(object : RecognitionListener {
        override fun onResults(results: Bundle?) = finish(results?.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION))
        override fun onPartialResults(partial: Bundle?) {
          partial?.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION)?.let { if (it.isNotEmpty()) heard = it }
        }
        override fun onError(error: Int) = finish(null)
        override fun onReadyForSpeech(params: Bundle?) {}
        override fun onBeginningOfSpeech() {}
        override fun onRmsChanged(rmsdB: Float) {}
        override fun onBufferReceived(buffer: ByteArray?) {}
        override fun onEndOfSpeech() {}
        override fun onEvent(eventType: Int, params: Bundle?) {}
      })
      val intent = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH).apply {
        putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
        putExtra(RecognizerIntent.EXTRA_MAX_RESULTS, 5)
        putExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS, true)
        putExtra(RecognizerIntent.EXTRA_PREFER_OFFLINE, true)
      }
      main.postDelayed(soft, timeoutMs.toLong())
      main.postDelayed(hard, timeoutMs + 1500L)
      runCatching { r.startListening(intent) }.onFailure { finish(null) }
    }
  }

  private fun sirenNow(on: Boolean) {
    if (!on) {
      track?.let { runCatching { it.pause() } }
      return
    }
    val t = track ?: buildSiren().also { track = it }
    runCatching { t.setVolume(level) }
    runCatching { t.play() }
  }

  /** A 1.6 s wail, 650 → 1500 → 650 Hz, soft-clipped so it carries; looped. */
  private fun buildSiren(): AudioTrack {
    val rate = 22050
    val n = (rate * 1.6).toInt()
    val pcm = ShortArray(n)
    var phase = 0.0
    for (i in 0 until n) {
      val x = i.toDouble() / n
      val f = 650 + 850 * (if (x < 0.5) x * 2 else (1 - x) * 2)
      phase += 2 * PI * f / rate
      pcm[i] = (tanh(3 * sin(phase)) * 0.95 * Short.MAX_VALUE).toInt().toShort()
    }
    val t = AudioTrack.Builder()
      .setAudioAttributes(
        AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_ALARM)
          .setContentType(AudioAttributes.CONTENT_TYPE_SONIFICATION).build()
      )
      .setAudioFormat(
        AudioFormat.Builder().setEncoding(AudioFormat.ENCODING_PCM_16BIT).setSampleRate(rate)
          .setChannelMask(AudioFormat.CHANNEL_OUT_MONO).build()
      )
      .setTransferMode(AudioTrack.MODE_STATIC)
      .setBufferSizeInBytes(n * 2)
      .build()
    t.write(pcm, 0, n)
    t.setLoopPoints(0, n, -1)
    return t
  }

  private fun startStrobe() {
    if (strobe != null) return
    val cm = context.getSystemService(CameraManager::class.java)
    val id = runCatching {
      cm.cameraIdList.firstOrNull { cm.getCameraCharacteristics(it).get(CameraCharacteristics.FLASH_INFO_AVAILABLE) == true }
    }.getOrNull() ?: return
    var lit = false
    val r = object : Runnable {
      override fun run() {
        lit = !lit
        runCatching { cm.setTorchMode(id, lit) }
        main.postDelayed(this, if (lit) 120L else 380L)
      }
    }
    torchId = id
    strobe = r
    main.post(r)
  }

  private fun stopStrobe() {
    strobe?.let { main.removeCallbacks(it) }
    strobe = null
    torchId?.let { id -> runCatching { context.getSystemService(CameraManager::class.java).setTorchMode(id, false) } }
    torchId = null
  }

  private fun showOverLockScreen(activity: Activity?, on: Boolean) {
    activity ?: return
    activity.runOnUiThread {
      if (Build.VERSION.SDK_INT >= 27) {
        activity.setShowWhenLocked(on)
        activity.setTurnScreenOn(on)
      } else {
        @Suppress("DEPRECATION")
        val flags = WindowManager.LayoutParams.FLAG_SHOW_WHEN_LOCKED or WindowManager.LayoutParams.FLAG_TURN_SCREEN_ON
        if (on) activity.window.addFlags(flags) else activity.window.clearFlags(flags)
      }
      if (on) activity.window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
      else activity.window.clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
    }
  }

  private companion object {
    const val QUIETEST = 0.35f
  }
}
