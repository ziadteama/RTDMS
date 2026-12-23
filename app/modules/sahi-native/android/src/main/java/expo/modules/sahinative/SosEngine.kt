package expo.modules.sahinative

import java.io.Serializable
import java.math.BigDecimal
import java.math.RoundingMode
import java.text.Normalizer
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import java.util.TimeZone

// SAH-7, FR-SOS-1/2/4/5. Store.read returns an independent snapshot.
data class Moment(val wall: Long, val elapsed: Long, val boot: Int) : Serializable {
  fun after(ms: Long) = Moment(wall + ms, elapsed + ms, boot)
  fun until(target: Moment) = if (boot >= 0 && boot == target.boot) target.elapsed - elapsed else target.wall - wall
  companion object { private const val serialVersionUID = 1L }
}

data class Fix(val lat: Double, val lon: Double, val at: Long, val accuracy: Double?) : Serializable {
  companion object { private const val serialVersionUID = 1L }
}

enum class Stage { COUNTDOWN, DISPATCHING, DISPATCHED, CANCELLED }
enum class SmsState { QUEUED, SUBMITTING, SENT, DELIVERED, FAILED, UNKNOWN }

data class Recipient(
  val id: String, val name: String, val phone: String,
  var state: SmsState = SmsState.QUEUED,
  var attempt: Int = 0, var parts: Int = 0, var requestBase: Int = 0,
  val sent: MutableSet<Int> = mutableSetOf(),
  val delivered: MutableSet<Int> = mutableSetOf(),
  var next: Moment? = null, var confirmed: Boolean = false,
  // Fields added after the first release read as null / 0 from an older journal.
  var requeues: Int = 0,
  // FR-SOS-6: the "I'm OK" text has its own evidence.
  var clear: SmsState? = null, var clearAttempt: Int = 0, var clearRequeues: Int = 0,
  var clearParts: Int = 0, var clearBase: Int = 0,
  var clearSent: MutableSet<Int>? = null, var clearNext: Moment? = null,
  var deliveryUntil: Moment? = null
) : Serializable {
  companion object { private const val serialVersionUID = 1L }
}

data class Emergency(
  val uuid: String, val id: Long, val kind: String, val trigger: Moment,
  val deadline: Moment, var contacts: List<Recipient>, var fix: Fix?,
  var stage: Stage = Stage.COUNTDOWN, var decision: Boolean = false,
  var body: String? = null, var end: Moment? = null, var approved: Moment? = null,
  var mirrored: Boolean = false, var requestCounter: Int = 0, var archivedSent: Int = 0, var archivedUnknown: Boolean = false,
  var driver: String? = null, var cleared: Moment? = null, var clearBody: String? = null,
  var superseded: Boolean = false, var contactsUnavailable: Boolean = false
) : Serializable {
  val active get() = end == null
  // When the text leaves: at zero, or a little later while there is no location at all.
  val sendAt get() = (approved ?: deadline).let { if (fix == null) it.after(FIX_WAIT) else it }
  companion object { private const val serialVersionUID = 1L }
}

interface SosStore {
  fun read(): MutableList<Emergency>
  fun write(rows: List<Emergency>)
}

interface SmsSender {
  fun parts(body: String): Int
  fun submit(row: Emergency, index: Int)
  fun submitClear(row: Emergency, index: Int)
}

// 3GPP TP-Status. Forwarded/unconfirmed and temporary statuses are not receipts.
fun deliveryEvidence(format: String, report: Boolean, status: Int): Boolean? {
  if (!report || format != "3gpp") return null
  return when (status) {
    0 -> true
    in 64..127 -> false
    else -> null
  }
}

// Location choice. A fix from the future is never used. Within 30 s the more accurate
// one wins, so a coarse network fix cannot displace a recent satellite fix.
fun betterFix(current: Fix?, candidate: Fix?, now: Long): Fix? {
  fun usable(f: Fix?) = f?.takeIf { it.at <= now && it.lat in -90.0..90.0 && it.lon in -180.0..180.0 }
  val old = usable(current)
  val new = usable(candidate) ?: return old
  if (old == null) return new
  val newer = new.at - old.at
  if (newer < -30000) return old
  if (newer > 30000) return new
  val a = new.accuracy ?: Double.MAX_VALUE
  val b = old.accuracy ?: Double.MAX_VALUE
  return if (a < b || a == b && newer >= 0) new else old
}

// An SOS without any location waits this long after zero for one, then goes out anyway.
const val FIX_WAIT = 5000L
private const val SMS_LIMIT = 160

// Printable GSM-7 only, so one message stays one message with any contact or driver name.
private fun smsName(name: String?): String {
  val plain = Normalizer.normalize(name.orEmpty(), Normalizer.Form.NFD)
    .replace(Regex("\\p{M}+"), "").replace(Regex("[^A-Za-z0-9 .'-]"), "")
    .replace(Regex(" +"), " ").trim()
  return if (plain.isEmpty() || plain == "Driver") "The driver" else plain
}

private fun fitted(name: String?, render: (String) -> String): String {
  val room = SMS_LIMIT - render("").length
  return render(smsName(name).take(room.coerceAtLeast(0)).trim())
}

// Same rule as services/sos-message.ts.
private fun zoneName(at: Long): String {
  val zone = TimeZone.getDefault()
  val minutes = zone.getOffset(at) / 60000
  if (zone.id == "Africa/Cairo") return if (minutes == 180) "EEST" else "EET"
  if (minutes == 0) return "GMT"
  val sign = if (minutes < 0) "-" else "+"
  val rest = Math.abs(minutes) % 60
  return "GMT$sign${Math.abs(minutes) / 60}" + if (rest == 0) "" else ":" + rest.toString().padStart(2, '0')
}

private fun timeOf(at: Long) = SimpleDateFormat("HH:mm", Locale.US).format(Date(at)) + " " + zoneName(at)
private fun dateOf(at: Long) = SimpleDateFormat("d MMM yyyy", Locale.US).format(Date(at))

private fun place(fix: Fix): String {
  fun coordinate(value: Double): String {
    val rounded = BigDecimal(value).setScale(5, RoundingMode.HALF_UP)
    return if (value < 0 && rounded.signum() == 0) "-0.00000" else rounded.toPlainString()
  }
  return "${coordinate(fix.lat)},${coordinate(fix.lon)}"
}

private fun valid(fix: Fix?) = fix?.takeIf { it.lat in -90.0..90.0 && it.lon in -180.0..180.0 }

// C6. A fix older than two minutes carries its own time and age.
fun smsBody(kind: String, name: String?, trigger: Long, now: Long, fix: Fix?): String {
  val what = when (kind) {
    "crash" -> "may have crashed"
    "unresponsive" -> "is not responding"
    else -> "asked for help"
  }
  val at = "${timeOf(trigger)}, ${dateOf(trigger)}"
  val here = valid(fix)
  return fitted(name) { who ->
    val start = "Sahi SOS: $who $what"
    when {
      here == null -> "$start at $at. Location unknown. Please call now."
      now - here.at in 0L..120000L -> "$start. Location ${place(here)} at $at. Please call now."
      else -> {
        val minutes = (now - here.at) / 60000
        val age = if (now < here.at) "age unknown" else if (minutes > 999) "999+ min old" else "$minutes min old"
        "$start at $at. Last location ${place(here)} at ${timeOf(here.at)} ($age). Please call now."
      }
    }
  }
}

fun allClearBody(name: String?, now: Long, trigger: Long, fix: Fix?): String {
  val here = valid(fix)
  return fitted(name) { who ->
    val start = "Sahi: $who is OK, sent at ${timeOf(now)}, ${dateOf(now)}."
    if (here == null) "$start SOS at ${timeOf(trigger)}, location unknown."
    else "$start SOS location was ${place(here)} at ${timeOf(if (trigger - here.at > 120000) here.at else trigger)}."
  }
}

private const val WINDOW = 1800000L
private const val RETAIN = 86400000L
private fun signalWait(attempt: Int) = if (attempt > 3) 120000L else 30000L

class SosEngine(private val clock: () -> Moment, private val store: SosStore, private val sender: SmsSender) {
  private var first = true

  private var pending: Emergency? = null

  @Synchronized fun start(uuid: String, id: Long, kind: String, seconds: Int, contacts: List<Recipient>, fix: Fix?,
    arm: (Long) -> Unit = {}, driver: String? = null, contactsUnavailable: Boolean = false): Emergency {
    val now = clock()
    val duration = if (kind == "manual") 10 else if (seconds in listOf(30,45,60)) seconds else 30
    if (pending == null) {
      pending = Emergency(uuid, id, kind, now, now.after(duration * 1000L), contacts.distinctBy { it.phone },
        betterFix(null, fix, now.wall), driver = driver, contactsUnavailable = contactsUnavailable)
    }
    return checkNotNull(commitPending(arm))
  }

  private fun commitPending(arm: (Long) -> Unit): Emergency? {
    val row = pending ?: return null
    val rows = store.read()
    val existing = rows.find { it.active || it.uuid == row.uuid }
    if (existing != null) {
      pending = null
      return existing
    }
    rows.forEach { it.superseded = true }
    row.requestCounter = rows.lastOrNull()?.requestCounter ?: 0
    rows.add(row)
    // Commit only after a wake is armed, including a retry of a failed initial write.
    arm(checkNotNull(delay(rows)))
    store.write(rows)
    pending = null
    return row
  }

  @Synchronized fun clear(): Boolean {
    val now = clock()
    if (pending != null || store.read().any { row ->
      row.active || clearPending(row) || row.contacts.any { r ->
        val smsPending = row.stage != Stage.CANCELLED &&
          (r.state == SmsState.QUEUED || r.state == SmsState.SUBMITTING || r.next != null ||
            (r.state == SmsState.SENT && r.deliveryUntil?.let { now.until(it) > 0 } == true))
        smsPending || r.clear == SmsState.SUBMITTING || !row.superseded && r.clearNext != null
      }
    }) return false
    store.write(emptyList())
    return true
  }

  @Synchronized fun mirrored(uuid: String) {
    val rows = store.read()
    val row = rows.find { it.uuid == uuid && !it.mirrored } ?: return
    row.mirrored = true
    store.write(rows)
  }

  @Synchronized fun command(uuid: String, cancel: Boolean, arm: (Long) -> Unit = {}): Emergency? {
    val rows = store.read()
    val row = rows.find { it.uuid == uuid && (it.stage == Stage.COUNTDOWN || it.decision) } ?: return null
    row.decision = false
    if (cancel) {
      if (row.contacts.any { it.attempt > 0 }) {
        row.stage = Stage.DISPATCHED
        row.contacts.forEach {
          if (it.state == SmsState.QUEUED) it.state = SmsState.FAILED
          it.next = null
        }
      } else row.stage = Stage.CANCELLED
      row.end = clock()
    } else {
      row.approved = clock()
      if (row.fix != null || row.stage != Stage.COUNTDOWN) begin(row)
      arm(if (row.stage == Stage.DISPATCHING) 0 else clock().until(row.sendAt))
    }
    store.write(rows)
    return row
  }

  // True when the SOS was only waiting for this location.
  @Synchronized fun improve(uuid: String, fix: Fix): Boolean {
    val rows = store.read()
    val row = rows.find { it.uuid == uuid && it.stage == Stage.COUNTDOWN } ?: return false
    val best = betterFix(row.fix, fix, clock().wall)
    if (best != row.fix) {
      row.fix = best
      store.write(rows)
    }
    return clock().until(row.sendAt) <= 0
  }

  // FR-SOS-6. "I'm OK" after the countdown: stop the SOS and tell everyone it reached,
  // or may have reached. Calling it again retries only the all clears that failed.
  @Synchronized fun allClear(uuid: String, arm: (Long) -> Unit = {}) {
    val rows = store.read()
    val row = rows.find { it.uuid == uuid && it.stage != Stage.CANCELLED } ?: return
    if (row.stage == Stage.COUNTDOWN && row.contacts.none { it.attempt > 0 }) return
    val now = clock()
    if (row.clearBody == null) row.clearBody = allClearBody(row.driver, now.wall, row.trigger.wall, row.fix)
    row.cleared = now
    row.superseded = false
    row.decision = false
    row.stage = Stage.DISPATCHED
    if (row.end == null) row.end = now
    for (r in row.contacts) {
      if (r.state == SmsState.QUEUED) r.state = SmsState.FAILED
      // An in-flight SOS keeps its timeout: its outcome decides the all clear.
      if (r.state != SmsState.SUBMITTING) r.next = null
      if (r.clear == SmsState.FAILED) {
        r.clear = SmsState.QUEUED
        r.clearNext = null
        r.clearRequeues = r.clearAttempt
      }
    }
    arm(10000)
    store.write(rows)
  }

  // The driver's "Retry" for one contact. Only a definite failure: never an unknown result.
  @Synchronized fun retry(uuid: String, contact: String, arm: (Long) -> Unit = {}) {
    val rows = store.read()
    val row = rows.find { it.uuid == uuid && it.cleared == null &&
      (it.stage == Stage.DISPATCHED || it.stage == Stage.DISPATCHING) } ?: return
    val r = row.contacts.find { it.id == contact && it.state == SmsState.FAILED && !it.confirmed } ?: return
    r.state = SmsState.QUEUED
    r.next = null
    r.requeues = r.attempt
    row.approved = clock()
    arm(10000)
    store.write(rows)
  }

  private fun begin(row: Emergency) {
    row.stage = Stage.DISPATCHING
    if (row.body == null) row.body = smsBody(row.kind, row.driver, row.trigger.wall, clock().wall, row.fix)
  }

  private fun failed(r: Recipient) {
    r.state = SmsState.FAILED
    r.next = if (r.attempt - r.requeues == 1) clock().after(30000) else null
  }

  // Null success means the carrier supplied no final evidence. noSignal means the radio
  // never sent it, so waiting for signal and sending again cannot duplicate.
  @Synchronized fun report(uuid: String, index: Int, attempt: Int, part: Int, delivery: Boolean, success: Boolean?, noSignal: Boolean = false) {
    val rows = store.read()
    val row = rows.find { it.uuid == uuid } ?: return
    val r = row.contacts.getOrNull(index) ?: return
    if (attempt != r.attempt || part !in 0 until r.parts || success == null ||
        r.state == SmsState.DELIVERED || r.state == SmsState.FAILED) return
    if (!success) {
      if (!delivery && part in r.sent || delivery && part in r.delivered) return
      if (noSignal && !delivery && !r.confirmed && r.sent.isEmpty() && row.cleared == null) {
        r.state = SmsState.QUEUED
        r.requeues++
        r.next = clock().after(signalWait(r.attempt))
      } else failed(r)
    } else {
      (if (delivery) r.delivered else r.sent).add(part)
      if (r.sent.size == r.parts) {
        r.confirmed = true
        if (r.delivered.size == r.parts) {
          r.state = SmsState.DELIVERED
          r.next = null
        } else if (r.state != SmsState.SENT) {
          r.state = SmsState.SENT
          r.next = if (attempt - r.requeues == 1) clock().after(60000) else null
          r.deliveryUntil = clock().after(90000)
        }
      }
    }
    // After the all clear the SOS is never sent again.
    if (row.cleared != null) r.next = null
    store.write(rows)
  }

  @Synchronized fun clearReport(uuid: String, index: Int, attempt: Int, part: Int, success: Boolean, noSignal: Boolean = false) {
    val rows = store.read()
    val r = rows.find { it.uuid == uuid }?.contacts?.getOrNull(index) ?: return
    if (attempt != r.clearAttempt || part !in 0 until r.clearParts ||
        r.clear != SmsState.SUBMITTING && r.clear != SmsState.UNKNOWN) return
    val sent = r.clearSent ?: mutableSetOf<Int>().also { r.clearSent = it }
    if (success) {
      sent.add(part)
      if (sent.size == r.clearParts) {
        r.clear = SmsState.SENT
        r.clearNext = null
      }
    } else {
      if (part in sent) return
      if (noSignal && sent.isEmpty()) {
        r.clear = SmsState.QUEUED
        r.clearRequeues++
        r.clearNext = clock().after(signalWait(r.clearAttempt))
      } else clearFailed(r)
    }
    store.write(rows)
  }

  private fun clearFailed(r: Recipient) {
    r.clear = SmsState.FAILED
    r.clearNext = if (r.clearAttempt - r.clearRequeues == 1) clock().after(30000) else null
  }

  private fun reached(r: Recipient) = r.confirmed ||
    r.state == SmsState.SENT || r.state == SmsState.DELIVERED || r.state == SmsState.UNKNOWN

  // Same write-before-submit rule as the SOS: an interrupted send is unknown, not repeated.
  private fun sendClears(rows: MutableList<Emergency>, row: Emergency, cleared: Moment): Boolean {
    var dirty = false
    val now = clock()
    for ((index, r) in row.contacts.withIndex()) {
      val due = r.clearNext?.let { now.until(it) <= 0 } == true
      if (r.clear == SmsState.SUBMITTING) {
        if (first || due) {
          r.clear = SmsState.UNKNOWN
          r.clearNext = null
          dirty = true
        }
        continue
      }
      val waiting = r.clear == null || r.clear == SmsState.QUEUED || r.clear == SmsState.FAILED && due
      if (!waiting || r.clear == SmsState.QUEUED && r.clearNext != null && !due) continue
      // Someone who got nothing gets no "I'm OK".
      if (!reached(r)) {
        if (r.clear != null) { r.clear = null; r.clearNext = null; dirty = true }
        continue
      }
      dirty = true
      if (row.superseded || now.until(cleared) < -WINDOW) {
        r.clear = SmsState.FAILED
        r.clearNext = null
        continue
      }
      r.clearAttempt++
      r.clearSent = mutableSetOf()
      r.clearParts = runCatching { sender.parts(checkNotNull(row.clearBody)) }.getOrDefault(0)
      if (r.clearParts <= 0) {
        clearFailed(r)
        continue
      }
      val ledger = rows.last()
      r.clearBase = ledger.requestCounter
      ledger.requestCounter += r.clearParts
      r.clear = SmsState.SUBMITTING
      r.clearNext = now.after(90000)
      store.write(rows)
      try {
        sender.submitClear(row, index)
      } catch (_: SecurityException) {
        clearFailed(r)
      } catch (_: Exception) {
        r.clear = SmsState.UNKNOWN
        r.clearNext = null
      }
    }
    return dirty
  }

  private fun clearPending(row: Emergency) = row.cleared != null && !row.superseded && row.contacts.any {
    reached(it) && (it.clear == null || it.clear == SmsState.QUEUED && it.clearNext == null)
  }

  @Synchronized fun recover(arm: (Long) -> Unit = {}, lastFix: () -> Fix? = { null }) {
    commitPending(arm)
    val rows = store.read()
    val now = clock()
    var dirty = false
    for (row in rows) {
      if (now.until(row.trigger.after(RETAIN)) <= 0) {
        if (hasPrivateData(row) || row.active) {
          row.archivedSent = row.contacts.count { it.confirmed }
          row.archivedUnknown = row.contacts.any { it.state == SmsState.UNKNOWN || it.state == SmsState.SUBMITTING }
          row.contacts = emptyList()
          row.body = null
          row.clearBody = null
          row.fix = null
          row.driver = null
          if (row.active) {
            row.decision = false
            row.stage = Stage.DISPATCHED
            row.end = now
          }
          dirty = true
        }
        continue
      }
      if (row.stage == Stage.CANCELLED || row.decision) continue
      val remaining = now.until(row.approved ?: row.deadline)
      if (remaining < -WINDOW && row.active) {
        row.contacts.filter { it.state == SmsState.SUBMITTING }.forEach {
          it.state = SmsState.UNKNOWN
          it.next = null
        }
        row.decision = true
        dirty = true
        continue
      }
      if (row.stage == Stage.COUNTDOWN) {
        if (row.fix == null) {
          row.fix = betterFix(null, lastFix(), clock().wall)
          dirty = dirty || row.fix != null
        }
        if (now.until(row.sendAt) > 0) continue
        begin(row)
        store.write(rows)
      }
      for ((index, r) in row.contacts.withIndex()) {
        val due = r.next?.let { now.until(it) <= 0 } == true
        if (r.state == SmsState.SUBMITTING) {
          if (first || due) {
            r.state = SmsState.UNKNOWN
            r.next = null
            dirty = true
          }
          continue
        }
        if (r.state != SmsState.QUEUED && !due) continue
        // Waiting for signal: not before its time, unless the window has closed.
        if (r.state == SmsState.QUEUED && r.next != null && !due && remaining >= -WINDOW) continue
        if (remaining < -WINDOW) {
          if (r.state == SmsState.QUEUED) r.state = SmsState.FAILED
          r.next = null
          dirty = true
          continue
        }
        r.attempt++
        r.sent.clear()
        r.delivered.clear()
        r.parts = runCatching { sender.parts(checkNotNull(row.body)) }.getOrDefault(0)
        if (r.parts <= 0) {
          failed(r)
          dirty = true
          continue
        }
        val ledger = rows.last()
        r.requestBase = ledger.requestCounter
        ledger.requestCounter += 2 * r.parts
        r.state = SmsState.SUBMITTING
        r.next = now.after(90000)
        store.write(rows)
        try {
          sender.submit(row, index)
        } catch (_: SecurityException) {
          failed(r)
        } catch (_: Exception) {
          r.state = SmsState.UNKNOWN
          r.next = null
        }
        dirty = true
      }
      if (row.stage == Stage.DISPATCHING) {
        row.stage = Stage.DISPATCHED
        row.end = clock()
        dirty = true
      }
      row.cleared?.let { dirty = sendClears(rows, row, it) || dirty }
    }
    if (dirty) store.write(rows)
    first = false
  }

  private fun hasPrivateData(row: Emergency) = row.contacts.isNotEmpty() || row.fix != null ||
    row.body != null || row.clearBody != null || row.driver != null

  fun delay(rows: List<Emergency>): Long? {
    val now = clock()
    return rows.flatMap { row ->
      val cleanup = listOfNotNull(row.trigger.takeIf { hasPrivateData(row) || row.active }?.let { now.until(it.after(RETAIN)) })
      cleanup + when {
        row.decision || row.stage == Stage.CANCELLED -> emptyList()
        row.active -> listOf(if (row.stage == Stage.COUNTDOWN) now.until(row.sendAt) else 0L)
        else -> row.contacts.mapNotNull { it.next?.let(now::until) } +
          row.contacts.mapNotNull { it.clearNext?.let(now::until) } +
          listOfNotNull(if (clearPending(row) || row.contacts.any { it.state == SmsState.QUEUED && it.next == null }) 0L else null)
      }
    }.minOrNull()
  }
}
