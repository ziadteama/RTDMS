package expo.modules.sahinative

import java.io.Serializable
import java.math.BigDecimal
import java.math.RoundingMode
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

// SAH-7, FR-SOS-1/2/4/5. One process-wide engine. No cached mutable state
// survives a failed write. Store.read returns an independent snapshot.
data class Moment(val wall: Long, val elapsed: Long, val boot: Int) : Serializable {
  fun after(ms: Long) = Moment(wall + ms, elapsed + ms, boot)
  fun until(target: Moment) = if (boot == target.boot) target.elapsed - elapsed else target.wall - wall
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
  var next: Moment? = null, var confirmed: Boolean = false
) : Serializable {
  companion object { private const val serialVersionUID = 1L }
}

data class Emergency(
  val uuid: String, val id: Long, val kind: String, val trigger: Moment,
  val deadline: Moment, var contacts: List<Recipient>, var fix: Fix?,
  var stage: Stage = Stage.COUNTDOWN, var decision: Boolean = false,
  var body: String? = null, var end: Moment? = null, var approved: Moment? = null,
  var mirrored: Boolean = false, var requestCounter: Int = 0, var archivedSent: Int = 0, var archivedUnknown: Boolean = false
) : Serializable {
  val active get() = end == null
  companion object { private const val serialVersionUID = 1L }
}

interface SosStore {
  fun read(): MutableList<Emergency>
  fun write(rows: List<Emergency>)
}

interface SmsSender {
  fun parts(body: String): Int
  fun submit(row: Emergency, index: Int)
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

fun smsBody(kind: String, trigger: Long, now: Long, fix: Fix?): String {
  val time = SimpleDateFormat("hh:mm a", Locale.US).format(Date(trigger))
  val title = if (kind == "crash") "SAHI crash alert" else "SAHI alert"
  val message = if (kind == "unresponsive") "The driver is not responding." else "The driver may need help."
  fun coordinate(value: Double): String {
    val rounded = BigDecimal(value).setScale(5, RoundingMode.HALF_UP)
    return if (value < 0 && rounded.signum() == 0) "-0.00000" else rounded.toPlainString()
  }
  val location = if (fix == null || fix.lat !in -90.0..90.0 || fix.lon !in -180.0..180.0) "unknown."
    else {
      val old = if (now - fix.at !in 0L..120000L) "old, " else ""
      "(${old}paste in Maps): ${coordinate(fix.lat)},${coordinate(fix.lon)}"
    }
  return "$title $time. $message Location $location"
}

class SosEngine(private val clock: () -> Moment, private val store: SosStore, private val sender: SmsSender) {
  private var first = true

  @Synchronized fun start(uuid: String, id: Long, kind: String, seconds: Int, contacts: List<Recipient>, fix: Fix?, arm: (Long) -> Unit = {}): Emergency {
    val rows = store.read()
    rows.find { it.active || it.uuid == uuid }?.let { return it }
    val now = clock()
    val duration = if (kind == "manual") 10 else if (seconds in listOf(30,45,60)) seconds else 30
    val row = Emergency(uuid, id, kind, now, now.after(duration * 1000L), contacts.distinctBy { it.phone }, fix)
    row.requestCounter = rows.lastOrNull()?.requestCounter ?: 0
    rows.add(row)
    // An early wake before commit is harmless. A kill immediately after commit
    // must already have a wake scheduled, even before a service can start.
    arm(checkNotNull(delay(rows)))
    store.write(rows)
    return row
  }

  @Synchronized fun mirrored(uuid: String) {
    val rows = store.read()
    val row = rows.find { it.uuid == uuid && !it.mirrored } ?: return
    row.mirrored = true
    store.write(rows)
  }

  @Synchronized fun command(uuid: String, cancel: Boolean) {
    val rows = store.read()
    val row = rows.find { it.uuid == uuid && (it.stage == Stage.COUNTDOWN || it.decision) } ?: return
    row.decision = false
    if (cancel) {
      if (row.contacts.any { it.attempt > 0 }) {
        row.stage = Stage.DISPATCHED
        row.contacts.filter { it.state == SmsState.QUEUED }.forEach { it.state = SmsState.FAILED }
      } else row.stage = Stage.CANCELLED
      row.end = clock()
    } else {
      row.approved = clock()
      begin(row)
    }
    store.write(rows)
  }

  @Synchronized fun improve(uuid: String, fix: Fix) {
    val rows = store.read()
    val row = rows.find { it.uuid == uuid && it.stage == Stage.COUNTDOWN } ?: return
    if (clock().wall - fix.at in 0L..5000L && fix.at >= (row.fix?.at ?: 0)) {
      row.fix = fix
      store.write(rows)
    }
  }

  private fun begin(row: Emergency) {
    row.stage = Stage.DISPATCHING
    if (row.body == null) row.body = smsBody(row.kind, row.trigger.wall, clock().wall, row.fix)
  }

  private fun failed(r: Recipient) {
    r.state = SmsState.FAILED
    r.next = if (r.attempt == 1) clock().after(30000) else null
  }

  // Null success means the carrier supplied no final evidence.
  @Synchronized fun report(uuid: String, index: Int, attempt: Int, part: Int, delivery: Boolean, success: Boolean?) {
    val rows = store.read()
    val row = rows.find { it.uuid == uuid } ?: return
    val r = row.contacts.getOrNull(index) ?: return
    if (attempt != r.attempt || part !in 0 until r.parts || success == null ||
        r.state == SmsState.DELIVERED || r.state == SmsState.FAILED) return
    if (!success) {
      if (!delivery && part in r.sent || delivery && part in r.delivered) return
      failed(r)
    } else {
      (if (delivery) r.delivered else r.sent).add(part)
      if (r.sent.size == r.parts) {
        r.confirmed = true
        if (r.delivered.size == r.parts) {
          r.state = SmsState.DELIVERED
          r.next = null
        } else if (r.state != SmsState.SENT) {
          r.state = SmsState.SENT
          r.next = if (attempt == 1) clock().after(60000) else null
        }
      }
    }
    store.write(rows)
  }

  @Synchronized fun recover() {
    val rows = store.read()
    val now = clock()
    var dirty = false
    for (row in rows) {
      val end = row.end
      if (end != null && now.until(end.after(86400000)) <= 0) {
        if (row.body != null || row.contacts.isNotEmpty() || row.fix != null) {
          row.archivedSent = row.contacts.count { it.confirmed }
          row.archivedUnknown = row.contacts.any { it.state == SmsState.UNKNOWN || it.state == SmsState.SUBMITTING }
          row.contacts = emptyList()
          row.body = null
          row.fix = null
          dirty = true
        }
        continue
      }
      if (row.stage == Stage.CANCELLED || row.decision) continue
      val remaining = now.until(row.approved ?: row.deadline)
      if (remaining < -1800000 && row.active) {
        row.contacts.filter { it.state == SmsState.SUBMITTING }.forEach {
          it.state = SmsState.UNKNOWN
          it.next = null
        }
        row.decision = true
        dirty = true
        continue
      }
      if (row.stage == Stage.COUNTDOWN) {
        if (remaining > 0) continue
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
        if (remaining < -1800000) {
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
    }
    if (dirty) store.write(rows)
    first = false
  }

  fun delay(rows: List<Emergency>): Long? {
    val now = clock()
    return rows.flatMap { row ->
      val end = row.end
      when {
        row.decision -> emptyList()
        end == null -> listOf(if (row.stage == Stage.COUNTDOWN) now.until(row.deadline) else 0L)
        else -> row.contacts.mapNotNull { it.next?.let(now::until) } +
          listOfNotNull(if (row.body != null || row.fix != null || row.contacts.isNotEmpty()) now.until(end.after(86400000)) else null)
      }
    }.minOrNull()
  }
}
