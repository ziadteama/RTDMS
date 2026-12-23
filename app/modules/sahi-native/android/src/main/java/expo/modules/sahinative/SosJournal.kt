package expo.modules.sahinative

import java.io.*

// SAH-7. Keep the entire journal outside Auto Backup and device transfer.
internal class Journal(
  deviceDir: () -> File, private val legacyDir: () -> File?, private val syncDirectory: (File) -> Unit = {},
  private val lost: () -> Unit
) : SosStore {
  private val dir by lazy(deviceDir)
  private val file by lazy { File(dir, "sos-v1") }
  private val tmp by lazy { File(dir, "sos-v1.tmp") }
  private var migrated = false

  private fun migrate() {
    if (migrated) return
    val legacy = legacyDir() ?: return
    val old = File(legacy, file.name)
    if (old.exists()) {
      if (!file.exists()) {
        FileOutputStream(tmp).use { output ->
          old.inputStream().use { it.copyTo(output) }
          output.fd.sync()
        }
        commit()
      }
      syncDirectory(dir)
      // Keep the old file until the destination is committed. Never let it overwrite newer state.
      if (!old.delete()) throw IOException("Cannot remove legacy SOS journal")
    }
    val oldTemp = File(legacy, tmp.name)
    if (oldTemp.exists() && !oldTemp.delete()) throw IOException("Cannot remove legacy SOS temporary file")
    migrated = true
  }

  private fun commit() {
    if (!tmp.renameTo(file)) throw IOException("Cannot commit SOS journal")
  }

  override fun read(): MutableList<Emergency> {
    migrate()
    tmp.delete()
    if (!file.exists()) return mutableListOf()
    return try {
      @Suppress("UNCHECKED_CAST")
      ObjectInputStream(file.inputStream()).use { it.readObject() as MutableList<Emergency> }
    } catch (e: Exception) {
      // A damaged journal must not block every later SOS. Other I/O errors may
      // be temporary, so they keep the file and still surface to the caller.
      if (e !is ObjectStreamException && e !is EOFException && e !is ClassNotFoundException && e !is ClassCastException) throw e
      file.delete()
      lost()
      mutableListOf()
    }
  }
  override fun write(rows: List<Emergency>) {
    migrate()
    FileOutputStream(tmp).use { stream ->
      val out = ObjectOutputStream(stream)
      out.writeObject(ArrayList(rows))
      out.flush()
      stream.fd.sync()
    }
    commit()
  }
}
