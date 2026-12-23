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
  private var unreadable = false
  private val clears = mutableListOf<Pair<Int, Int>>()
  private fun store() = object : SosStore {
    @Suppress("UNCHECKED_CAST")
    override fun read(): MutableList<Emergency> {
      if (unreadable) throw IOException("temporary journal read failure")
      return bytes?.let {
        ObjectInputStream(it.inputStream()).use { input -> input.readObject() as MutableList<Emergency> }
      } ?: mutableListOf()
    }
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
    override fun submitClear(row: Emergency, index: Int) {
      assertEquals(SmsState.SUBMITTING, current().contacts[index].clear)
      assertTrue(row.clearBody!!.contains(" is OK, sent at "))
      clears.add(index to row.contacts[index].clearAttempt)
      if (kill) throw Death()
    }
  })
  private fun current() = store().read().last()
  private fun start(engine: SosEngine = process(), kind: String = "crash") =
    engine.start("uuid", 1, kind, 30, List(2) { Recipient("$it", "", "$it") }, Fix(-90.0, 180.0, 0, 5.0))
  private fun reset() { bytes = null; modem.clear(); clears.clear() }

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

  @Test fun aMissingBootCountUsesThePersistedWallDeadline() {
    time = time.copy(boot = -1, elapsed = 12_000)
    val row = start()
    time = row.deadline.copy(elapsed = 1000)
    process().recover()
    assertEquals(listOf(0 to 1, 1 to 1), modem)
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
    assertTrue(text.contains("Last location -90.00000,180.00000 at "))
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

  @Test fun failedFirstReadLeavesARecoveryWake() {
    val row = start()
    time = row.deadline.copy(boot = 2, elapsed = 0)
    val rebooted = process()
    var rearmed = false
    unreadable = true
    assertThrows(IOException::class.java) {
      recoverWithWake({ rearmed = true }) { rebooted.recover() }
    }
    assertTrue(rearmed)
    assertTrue(modem.isEmpty())
    unreadable = false
    rebooted.recover()
    assertEquals(listOf(0 to 1, 1 to 1), modem)
  }

  @Test fun anInitialWriteFailureRetainsTheOriginalTriggerAndNeverSubmitsBeforeCommit() {
    val running = process()
    val original = time
    broken = true
    assertThrows(IllegalStateException::class.java) { start(running) }
    assertTrue(modem.isEmpty())
    assertFalse(running.clear())
    time = time.after(30000)
    broken = false
    running.recover()
    assertEquals(original, current().trigger)
    assertEquals("uuid", current().uuid)
    assertEquals(listOf(0 to 1, 1 to 1), modem)
  }

  @Test fun sendNowArmsTheEarlierWakeBeforeApprovalAndLeavesTheOldDeadlineOnWriteFailure() {
    val engine = unlocated()
    val original = current().deadline
    time = time.after(1000)
    broken = true
    var armed = false
    assertThrows(IllegalStateException::class.java) {
      engine.command("uuid", false) { wait ->
        assertEquals(FIX_WAIT, wait)
        assertNull(current().approved)
        armed = true
      }
    }
    assertTrue(armed)
    assertEquals(original, current().deadline)
    assertNull(current().approved)
    broken = false
    engine.command("uuid", false) { wait -> assertEquals(FIX_WAIT, wait) }
    time = time.after(FIX_WAIT)
    process().recover()
    assertEquals(listOf(0 to 1), modem)
  }

  @Test fun deleteRefusesSignalRetriesCallbacksAndPendingAllClears() {
    val engine = dispatch(1)
    assertFalse(engine.clear())
    engine.report("uuid", 0, 1, 0, false, false, noSignal = true)
    assertEquals(Stage.DISPATCHED, current().stage)
    assertFalse(engine.clear())
    time = time.after(30000)
    engine.recover()
    sentTo(0)
    engine.report("uuid", 0, 2, 0, true, true)
    engine.allClear("uuid")
    assertFalse(engine.clear())
    engine.recover()
    assertFalse(engine.clear())
    clearResult(0, true)
    assertTrue(engine.clear())
    assertTrue(store().read().isEmpty())
  }

  @Test fun clearsPrivateDataAfterADayEvenIfTheOverdueDecisionWasNeverAnswered() {
    val row = start()
    time = row.deadline.after(1800001)
    process().recover()
    assertTrue(current().decision)
    time = row.trigger.after(86400000)
    process().recover()
    assertFalse(current().active)
    assertTrue(current().contacts.isEmpty())
    assertNull(current().fix)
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
    time = time.after(FIX_WAIT)
    e.recover()
    assertEquals(Stage.DISPATCHED, current().stage)
    assertTrue(modem.isEmpty())
    assertTrue(current().body!!.startsWith("Sahi SOS: The driver is not responding at "))
    assertTrue(current().body!!.endsWith(". Location unknown. Please call now."))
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

  // C6. Same strings as services/sos-message.test.ts.
  @Test fun messagesMatchTheDesign() = cairo {
    val at = 1797953640000 // 2026-12-22 17:34 Cairo
    val fix = Fix(30.4659, 31.1848, at, null)
    assertEquals("Sahi SOS: Ahmed may have crashed. Location 30.46590,31.18480 at 17:34 EET, 22 Dec 2026. Please call now.",
      smsBody("crash", "Ahmed", at, at + 30000, fix))
    assertEquals("Sahi SOS: Ahmed may have crashed at 17:34 EET, 22 Dec 2026. Last location 30.46590,31.18480 at 17:29 EET (5 min old). Please call now.",
      smsBody("crash", "Ahmed", at, at + 30000, fix.copy(at = at - 300000)))
    assertEquals("Sahi SOS: Ahmed asked for help at 17:34 EET, 22 Dec 2026. Location unknown. Please call now.",
      smsBody("manual", "Ahmed", at, at, null))
    assertEquals("Sahi: Ahmed is OK, sent at 17:38 EET, 22 Dec 2026. SOS location was 30.46590,31.18480 at 17:34 EET.",
      allClearBody("Ahmed", at + 240000, at, fix))
    assertEquals("Sahi: Ahmed is OK, sent at 17:38 EET, 22 Dec 2026. SOS at 17:34 EET, location unknown.",
      allClearBody("Ahmed", at + 240000, at, null))
  }

  @Test fun longestNamesStayOneGsmMessage() = cairo {
    val at = 1797953640000
    val worst = Fix(-89.999999, -179.999999, at - 100000000000, null)
    for (name in listOf("A".repeat(60), "[{|}]~^".repeat(9), "\u0623\u062d\u0645\u062f".repeat(15), "Jos\u00e9 ".repeat(12))) {
      for (zone in listOf("Africa/Cairo", "Asia/Kathmandu")) {
        java.util.TimeZone.setDefault(java.util.TimeZone.getTimeZone(zone))
        for (text in listOf(smsBody("unresponsive", name, at, at, worst), smsBody("crash", name, at, at, null),
          allClearBody(name, at, at, worst), allClearBody(name, at, at, null))) {
          assertTrue(text, text.length <= 160)
          assertTrue(text, text.all { it.code in 32..126 && it !in "[]{}\\^~|`" })
        }
      }
    }
    assertTrue(smsBody("crash", "\u0623\u062d\u0645\u062f", at, at, null).startsWith("Sahi SOS: The driver may"))
  }

  private fun cairo(block: () -> Unit) {
    val before = java.util.TimeZone.getDefault()
    java.util.TimeZone.setDefault(java.util.TimeZone.getTimeZone("Africa/Cairo"))
    try { block() } finally { java.util.TimeZone.setDefault(before) }
  }

  @Test fun locationChoice() {
    val now = 1000000L
    val gps = Fix(1.0, 1.0, now - 10000, 8.0)
    val network = Fix(2.0, 2.0, now - 1000, 900.0)
    assertEquals(gps, betterFix(gps, network, now))
    assertEquals(gps, betterFix(network, gps, now))
    val staleGps = gps.copy(at = now - 40000)
    assertEquals(network, betterFix(staleGps, network, now))
    assertEquals(network, betterFix(network, staleGps, now))
    val stale = gps.copy(at = 1)
    assertEquals(stale, betterFix(null, stale, now))
    assertNull(betterFix(null, gps.copy(at = now + 1), now))
    assertEquals(gps, betterFix(gps, network.copy(at = now + 1), now))
    assertEquals(gps, betterFix(gps.copy(at = now + 1), gps, now))
    val vague = Fix(3.0, 3.0, now, null)
    assertEquals(gps, betterFix(gps, vague, now))
    assertEquals(gps, betterFix(vague, gps, now))
    assertNull(betterFix(null, Fix(91.0, 0.0, now, 1.0), now))
  }

  @Test fun recoveryWithoutAFixTakesOneBeforeTheTextIsFrozen() {
    process().start("uuid", 1, "crash", 30, listOf(Recipient("0", "", "0")), null)
    time = time.after(10000)
    process().improve("uuid", Fix(1.0, 2.0, time.wall - 600000, 20.0))
    time = time.after(20000)
    process().recover()
    assertTrue(current().body!!.contains("Last location 1.00000,2.00000"))
    process().improve("uuid", Fix(3.0, 4.0, time.wall, 1.0))
    assertEquals(1.0, current().fix!!.lat, 0.0)
  }

  private fun sentTo(index: Int) = process().report("uuid", index, current().contacts[index].attempt, 0, false, true)
  private fun clearResult(index: Int, ok: Boolean, noSignal: Boolean = false) =
    process().clearReport("uuid", index, current().contacts[index].clearAttempt, 0, ok, noSignal)
  private fun dispatch(count: Int): SosEngine {
    val engine = process()
    time = engine.start("uuid", 1, "crash", 30, List(count) { Recipient("$it", "", "$it") }, Fix(-90.0, 180.0, 0, 5.0), driver = "Ahmed").deadline
    engine.recover()
    return engine
  }

  @Test fun aCancelledSosSleepsUntilItsCleanUp() {
    val engine = start().let { process() }
    engine.command("uuid", true)
    engine.recover()
    assertEquals(Stage.CANCELLED, current().stage)
    assertEquals(86400000L, engine.delay(store().read()))
    time = time.after(86400000)
    engine.recover()
    assertNull(engine.delay(store().read()))
    assertTrue(modem.isEmpty())
  }

  private fun unlocated(): SosEngine = process().also {
    it.start("uuid", 1, "manual", 10, listOf(Recipient("0", "", "0")), null)
  }

  @Test fun waitsBrieflyForAFirstLocation() {
    val engine = unlocated()
    time = current().deadline.after(2400)
    engine.recover()
    assertTrue(modem.isEmpty())
    assertTrue(engine.improve("uuid", Fix(30.0, 31.0, time.wall, 13.0)))
    engine.recover()
    assertTrue(current().body!!.contains("30.00000,31.00000"))
    repeat(3) { process().recover() }
    assertEquals(1, modem.size)
  }

  @Test fun sendsWithoutALocationAfterTheWait() {
    val engine = unlocated()
    assertEquals(10000 + FIX_WAIT, engine.delay(store().read()))
    time = current().deadline.after(FIX_WAIT)
    process().recover()
    assertTrue(current().body!!.contains("Location unknown"))
    assertEquals(1, modem.size)
  }

  @Test fun sendNowWaitsTheSameAndCanStillBeCancelled() {
    var engine = unlocated()
    engine.command("uuid", false)
    engine.recover()
    assertTrue(modem.isEmpty())
    assertEquals(FIX_WAIT, engine.delay(store().read()))
    engine.command("uuid", true)
    time = time.after(60000)
    engine.recover()
    assertTrue(modem.isEmpty())
    reset()
    engine = unlocated()
    engine.command("uuid", false)
    time = time.after(FIX_WAIT)
    engine.recover()
    assertEquals(1, modem.size)
  }

  @Test fun allClearOnlyToThoseReachedOrUnknown() {
    val running = dispatch(4)
    sentTo(0)
    sentTo(1); process().report("uuid", 1, 1, 0, true, true)
    process().report("uuid", 2, 1, 0, false, false)
    // Contact 3 has no result yet: it decides later.
    running.allClear("uuid")
    running.recover()
    assertEquals(listOf(0 to 1, 1 to 1), clears)
    assertNull(current().contacts[3].clear)
    sentTo(3)
    running.recover()
    assertEquals(listOf(0 to 1, 1 to 1, 3 to 1), clears)
    assertNull(current().contacts[2].clear)
    // The SOS itself is never sent again, and repeating the all clear changes nothing.
    time = time.after(600000)
    process().allClear("uuid")
    repeat(3) { process().recover() }
    assertEquals(4, modem.size)
    assertEquals(3, clears.size)
  }

  @Test fun allClearSurvivesProcessDeathWithoutRepeating() {
    dispatch(2)
    sentTo(0); sentTo(1)
    var armed = 0L
    process().allClear("uuid") { armed = it }
    assertTrue(armed > 0)
    assertEquals(0L, process().delay(store().read()))
    kill = true
    assertThrows(Death::class.java) { process().recover() }
    kill = false
    repeat(3) { process().recover() }
    assertEquals(SmsState.UNKNOWN, current().contacts[0].clear)
    assertEquals(listOf(0 to 1, 1 to 1), clears)
  }

  @Test fun failedAllClearRetriesOnceThenOnRequest() {
    dispatch(1)
    sentTo(0)
    process().allClear("uuid"); process().recover()
    clearResult(0, false)
    time = time.after(30000)
    process().recover()
    clearResult(0, false)
    time = time.after(120000)
    process().recover()
    assertEquals(listOf(0 to 1, 0 to 2), clears)
    process().allClear("uuid"); process().recover()
    assertEquals(0 to 3, clears.last())
    clearResult(0, true)
    assertEquals(SmsState.SENT, current().contacts[0].clear)
  }

  @Test fun aNewSosDropsAPendingAllClear() {
    dispatch(1)
    sentTo(0)
    process().allClear("uuid")
    process().start("next", 2, "manual", 10, listOf(Recipient("0", "", "0")), null)
    process().recover()
    assertTrue(clears.isEmpty())
  }

  @Test fun allClearBeforeAnySendingIsNotACancelShortcut() {
    start()
    process().allClear("uuid")
    assertEquals(Stage.COUNTDOWN, current().stage)
  }

  @Test fun noSignalQueuesAndRetriesWithoutDuplicates() {
    dispatch(1)
    process().report("uuid", 0, 1, 0, false, false, noSignal = true)
    assertEquals(SmsState.QUEUED, current().contacts[0].state)
    time = time.after(29999)
    process().recover()
    assertEquals(1, modem.size)
    time = time.after(1)
    process().recover()
    assertEquals(0 to 2, modem.last())
    // Signal is back, then a real failure: still the one retry.
    process().report("uuid", 0, 2, 0, false, false)
    time = time.after(30000)
    process().recover()
    assertEquals(0 to 3, modem.last())
    process().report("uuid", 0, 3, 0, false, false, noSignal = true)
    time = time.after(1800001)
    process().recover()
    assertEquals(SmsState.FAILED, current().contacts[0].state)
    assertEquals(3, modem.size)
  }

  @Test fun retryIsForDefiniteFailuresOnly() {
    dispatch(2)
    process().report("uuid", 0, 1, 0, false, false)
    time = time.after(30000)
    process().recover()
    process().report("uuid", 0, 2, 0, false, false)
    time = time.after(3600000)
    assertEquals(SmsState.UNKNOWN, current().contacts[1].state)
    val before = modem.size
    process().retry("uuid", "1"); process().recover()
    assertEquals(before, modem.size)
    process().retry("uuid", "0"); process().recover()
    assertEquals(0 to 3, modem.last())
    assertEquals(before + 1, modem.size)
    process().retry("uuid", "0"); process().recover()
    assertEquals(before + 1, modem.size)
  }
}
