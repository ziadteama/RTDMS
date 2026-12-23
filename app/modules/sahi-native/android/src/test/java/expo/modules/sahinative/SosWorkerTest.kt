package expo.modules.sahinative

import org.junit.Assert.*
import org.junit.Test
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import kotlin.concurrent.thread

class SosWorkerTest {
  @Test fun mainCanQueueRecoveryWithoutWaitingForJournalAndJsReadsRunBehindIt() {
    val main = Thread.currentThread()
    val worker = SosWorker { Thread.currentThread() == main }
    val began = CountDownLatch(1)
    val release = CountDownLatch(1)
    val jsRead = CountDownLatch(1)
    val workerThreads = mutableListOf<Thread>()
    worker.post {
      began.countDown()
      release.await(2, TimeUnit.SECONDS)
      workerThreads.add(Thread.currentThread())
    }
    val js = thread {
      worker.call {
        workerThreads.add(Thread.currentThread())
        jsRead.countDown()
      }
    }
    try {
      assertTrue(began.await(2, TimeUnit.SECONDS))
      assertThrows(IllegalStateException::class.java) { worker.call { } }
      assertFalse(jsRead.await(100, TimeUnit.MILLISECONDS))
    } finally {
      release.countDown()
      js.join(2000)
    }
    assertEquals(0L, jsRead.count)
    assertEquals(2, workerThreads.size)
    assertSame(workerThreads[0], workerThreads[1])
    assertNotSame(main, workerThreads[0])
  }
}
