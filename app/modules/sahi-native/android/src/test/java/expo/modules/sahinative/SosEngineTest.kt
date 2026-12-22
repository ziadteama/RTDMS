package expo.modules.sahinative

import org.junit.Assert.*
import org.junit.Test
import java.io.*
import java.util.concurrent.CountDownLatch
import kotlin.concurrent.thread

// AC-SOS-4/5. Only durable bytes and the external modem survive a restart.
class SosEngineTest {
  private var bytes: ByteArray? = null
  private var time = Moment(10000000, 1000, 1)
  private val modem = mutableListOf<Pair<Int, Int>>()
  private var kill = false
  private var parts = 1
  private var broken = false
  private fun store() = object : SosStore {
    @Suppress("UNCHECKED_CAST")
    override fun read(): MutableList<Emergency> = bytes?.let {
      ObjectInputStream(it.inputStream()).use { input -> input.readObject() as MutableList<Emergency> }
    } ?: mutableListOf()
    override fun write(rows: List<Emergency>) {
      check(!broken)
      val out = ByteArrayOutputStream()
      ObjectOutputStream(out).use { it.writeObject(ArrayList(rows)) }
      bytes = out.toByteArray()
    }
  }
  private class Death : Error()
  private fun process() = SosEngine({ time }, store(), object : SmsSender {
    override fun parts(body: String) = parts
    override fun submit(row: Emergency, index: Int) {
      assertEquals(SmsState.SUBMITTING, current().contacts[index].state)
      modem.add(index to row.contacts[index].attempt)
      if (kill) throw Death()
    }
  })
  private fun current() = store().read().last()
  private fun start(engine: SosEngine = process(), kind: String = "crash") =
    engine.start("uuid", 1, kind, 30, List(2) { Recipient("$it", "", "$it") }, Fix(-90.0, 180.0, 0, 5.0))
  private fun reset() { bytes = null; modem.clear() }

  @Test fun fiveKills() {
    for (offset in listOf(0L,7500L,15000L,22500L,29999L)) {
      reset()
      val original = start()
      time = original.trigger.after(offset)
      process().recover()
      assertEquals(original.deadline, current().deadline)
      assertEquals(original.uuid, current().uuid)
      assertTrue(modem.isEmpty())
      time = original.deadline
      repeat(3) { process().recover() }
      assertEquals(listOf(0 to 1, 1 to 1), modem)
      assertEquals(original.uuid, current().uuid)
      assertEquals(original.deadline, current().deadline)
    }
  }

  @Test fun interruptedSubmission() {
    time = start().deadline
    kill = true
    assertThrows(Death::class.java) { process().recover() }
    kill = false
    process().recover()
    assertEquals(SmsState.UNKNOWN, current().contacts.first().state)
    assertEquals(listOf(0 to 1, 1 to 1), modem)
    process().report("uuid", 0, 1, 0, false, true)
    assertEquals(SmsState.SENT, current().contacts.first().state)
  }

  @Test fun cancelSurvivesKillAndLateAlarm() {
    val original = start()
    process().command("uuid", true)
    time = original.deadline.after(100)
    process().recover()
    process().command("uuid", false)
    assertEquals(Stage.CANCELLED, current().stage)
    assertTrue(modem.isEmpty())
  }

  @Test fun race() {
    repeat(30) {
      reset()
      val e = process()
      val original = start(e)
      time = original.deadline
      val gate = CountDownLatch(1)
      val a = thread { gate.await(); e.command("uuid", true) }
      val b = thread { gate.await(); e.recover() }
      gate.countDown()
      a.join()
      b.join()
      process().recover()
      assertEquals(original.uuid, current().uuid)
      assertEquals(original.deadline, current().deadline)
      if (current().stage == Stage.CANCELLED) assertTrue(modem.isEmpty())
      else assertEquals(listOf(0 to 1, 1 to 1), modem)
    }
  }

  @Test fun elapsedClockAndBoot() {
    val row = start(kind = "manual")
    assertEquals(10000L, row.trigger.until(row.deadline))
    time = time.copy(wall = time.wall + 5000000)
    process().recover()
    assertTrue(modem.isEmpty())
    time = row.deadline.copy(boot = 2, elapsed = 0)
    process().recover()
    assertEquals(2, modem.size)
  }

  @Test fun overdueRequiresDecision() {
    time = start().deadline.after(1800001)
    process().recover()
    assertTrue(current().decision)
    assertTrue(modem.isEmpty())
    process().command("uuid", false)
    process().recover()
    assertEquals(2, modem.size)
  }

  @Test fun multipartEvidenceAndRetry() {
    parts = 2
    time = start().deadline
    val e = process()
    e.recover()
    e.report("uuid", 0, 1, 0, false, true)
    e.report("uuid", 0, 1, 0, false, true)
    assertEquals(SmsState.SUBMITTING, current().contacts.first().state)
    e.report("uuid", 0, 1, 1, false, true)
    e.report("uuid", 0, 1, 0, true, true)
    e.report("uuid", 0, 1, 1, true, null)
    assertEquals(SmsState.SENT, current().contacts.first().state)
    e.report("uuid", 1, 1, 0, false, false)
    time = time.after(30000)
    process().recover()
    assertEquals(1 to 2, modem.last())
    time = time.after(29999)
    process().recover()
    assertEquals(3, modem.size)
    time = time.after(1)
    process().recover()
    assertEquals(0 to 2, modem.last())
    for (i in 0..1) {
      process().report("uuid", 0, 2, i, true, true)
      process().report("uuid", 0, 2, i, false, true)
    }
    assertEquals(SmsState.DELIVERED, current().contacts.first().state)
    time = time.after(120000)
    process().recover()
    assertEquals(4, modem.size)
  }

  @Test fun singleActiveAndPurge() {
    val row = start()
    assertEquals(row, process().start("other", 2, "manual", 10, emptyList(), null))
    time = row.deadline
    process().recover()
    val text = current().body!!
    assertTrue(text.contains("old, paste in Maps"))
    assertTrue(text.length <= 160 && text.all { it.code in 32..126 } && !text.contains("http"))
    time = time.after(86400000)
    process().recover()
    assertTrue(current().contacts.isEmpty())
    assertNull(current().fix)
    assertNull(current().body)
  }

  @Test fun storageFailureAndPermissionDenied() {
    broken = true
    assertThrows(IllegalStateException::class.java) { start() }
    assertNull(bytes)
    broken = false
    parts = 0
    time = start().deadline
    process().recover()
    assertTrue(current().contacts.all { it.state == SmsState.FAILED })
    assertTrue(modem.isEmpty())
  }

  @Test fun pduEvidence() {
    assertEquals(true, deliveryEvidence("3gpp", true, 0))
    assertEquals(false, deliveryEvidence("3gpp", true, 64))
    for (status in listOf(-1, 1, 2, 32, 128)) assertNull(deliveryEvidence("3gpp", true, status))
    assertNull(deliveryEvidence("3gpp", false, 0))
    assertNull(deliveryEvidence("3gpp2", true, 0))
  }

  @Test fun sendNowEmptyAndMessageParity() {
    val e = process()
    val row = e.start("empty", 1, "unresponsive", 45, emptyList(), null)
    assertEquals(45000L, time.until(row.deadline))
    e.command(row.uuid, false)
    e.recover()
    assertEquals(Stage.DISPATCHED, current().stage)
    assertTrue(modem.isEmpty())
    assertTrue(current().body!!.endsWith(". The driver is not responding. Location unknown."))
    val fresh = smsBody("manual", 0, 120000, Fix(-0.000001, 31.5, 0, null))
    assertTrue(fresh.endsWith("The driver may need help. Location (paste in Maps): -0.00000,31.50000"))
  }

  @Test fun latePartialDispatchRequiresApprovalWithoutReplayingUnknown() {
    time = start().deadline
    kill = true
    assertThrows(Death::class.java) { process().recover() }
    time = time.after(1800001)
    kill = false
    process().recover()
    assertTrue(current().decision)
    assertEquals(listOf(0 to 1), modem)
    process().command("uuid", false)
    process().recover()
    assertEquals(listOf(0 to 1, 1 to 1), modem)
  }
}
