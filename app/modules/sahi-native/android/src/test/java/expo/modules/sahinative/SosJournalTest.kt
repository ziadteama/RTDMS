package expo.modules.sahinative

import org.junit.Assert.*
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder
import java.io.File
import java.io.IOException

class SosJournalTest {
  @get:Rule val folder = TemporaryFolder()

  @Test fun migratesOnlyWhenUnlockedAndRecoversTheSameJournalWhileLocked() {
    val credential = folder.newFolder("credential")
    val device = folder.newFolder("device")
    val trigger = Moment(0, 1000, 1)
    val row = Emergency("original", 1, "crash", trigger, trigger.after(30000),
      listOf(Recipient("a", "test", "000")), null)
    Journal({ credential }, { null }) { fail("legacy journal damaged") }.write(listOf(row))

    var unlocked = false
    val journal = Journal({ device }, { if (unlocked) credential else null }) { fail("journal damaged") }
    assertTrue(journal.read().isEmpty())
    assertTrue(File(credential, "sos-v1").exists())
    unlocked = true
    assertEquals(row, journal.read().single())
    assertFalse(File(credential, "sos-v1").exists())

    val rebooted = Journal({ device }, { null }) { fail("journal damaged after reboot") }
    assertEquals(row, rebooted.read().single())
  }

  @Test fun interruptedMigrationKeepsTheOldFileUntilTheNewJournalIsSynced() {
    val credential = folder.newFolder("credential")
    val device = folder.newFolder("device")
    val legacy = Journal({ credential }, { null }) { fail("legacy journal damaged") }
    val at = Moment(0, 1000, 1)
    val row = Emergency("original", 1, "manual", at, at.after(10000), emptyList(), null)
    legacy.write(listOf(row))
    val interrupted = Journal({ device }, { credential }, { throw IOException("sync failed") }) { fail() }
    assertThrows(IOException::class.java) { interrupted.read() }
    assertEquals(row, legacy.read().single())

    val restarted = Journal({ device }, { credential }) { fail("new journal damaged") }
    assertEquals(row, restarted.read().single())
    assertTrue(legacy.read().isEmpty())
  }
}
