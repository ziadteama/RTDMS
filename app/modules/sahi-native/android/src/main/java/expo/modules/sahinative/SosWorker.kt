package expo.modules.sahinative

import java.util.concurrent.ExecutionException
import java.util.concurrent.Executors

// One worker owns journal, alarms and SMS. Sync JS calls may wait for it. Main posts work,
// and the worker posts UI and service lifecycle work to main without waiting.
internal class SosWorker(private val onMain: () -> Boolean) {
  private val executor = Executors.newSingleThreadExecutor { work -> Thread(work, "Sahi SOS").apply { isDaemon = true } }

  fun post(block: () -> Unit) { executor.execute { block() } }

  fun <T> call(block: () -> T): T {
    check(!onMain())
    return try {
      executor.submit<T> { block() }.get()
    } catch (e: ExecutionException) {
      throw e.cause ?: e
    }
  }
}

internal fun <T> recoverWithWake(arm: () -> Unit, recover: () -> T): T {
  arm()
  return recover()
}
