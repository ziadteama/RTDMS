/** Where downloaded clips live. A clip is `<id>.part` until every byte is there, then `<id>.mp4`. */
import { Directory, File, FileMode, Paths } from 'expo-file-system';

const dir = () => new Directory(Paths.document, 'clips');
const safe = (id: string) => id.replace(/[^A-Za-z0-9_-]/g, '_');
const file = (id: string, ext: 'mp4' | 'part' | 'etag') => new File(dir(), `${safe(id)}.${ext}`);
const drop = (f: File) => {
  if (f.exists) f.delete();
};

export type ClipFiles = {
  partSize(id: string): number;
  /** Size of the finished file, or null when there is none. */
  doneSize(id: string): number | null;
  doneUri(id: string): string;
  etag(id: string): string | null;
  /** Empties the partial file and remembers which version of the clip it belongs to. */
  restart(id: string, etag: string | null): void;
  append(id: string, at: number, bytes: Uint8Array): Promise<void>;
  /** Partial → playable, in one rename. Returns its uri. */
  finish(id: string): string;
  remove(id: string): void;
  freeSpace(): number;
};

export const clipFiles: ClipFiles = {
  partSize: (id) => (file(id, 'part').exists ? file(id, 'part').size : 0),
  doneSize: (id) => (file(id, 'mp4').exists ? file(id, 'mp4').size : null),
  doneUri: (id) => file(id, 'mp4').uri,
  etag: (id) => (file(id, 'etag').exists ? file(id, 'etag').textSync() || null : null),
  restart(id, etag) {
    const d = dir();
    if (!d.exists) d.create();
    drop(file(id, 'part'));
    drop(file(id, 'etag'));
    file(id, 'part').create();
    file(id, 'etag').create();
    file(id, 'etag').write(etag ?? '');
  },
  async append(id, at, bytes) {
    const handle = file(id, 'part').open(FileMode.ReadWrite);
    try {
      handle.offset = at;
      await handle.writeBytes(bytes);
    } finally {
      handle.close();
    }
  },
  finish(id) {
    drop(file(id, 'mp4'));
    const part = file(id, 'part');
    part.rename(`${safe(id)}.mp4`);
    drop(file(id, 'etag'));
    return file(id, 'mp4').uri;
  },
  remove(id) {
    for (const ext of ['mp4', 'part', 'etag'] as const) drop(file(id, ext));
  },
  freeSpace: () => Paths.availableDiskSpace,
};

/** Best effort: a missing file system (web build) must not stop a delete of the database row. */
export function removeClipFiles(id: string): void {
  try {
    clipFiles.remove(id);
  } catch {
    // nothing on disk to remove
  }
}

/** FR-SET-3: the last export holds trips, so it goes with them. */
export function removeExport(): void {
  drop(new File(Paths.cache, 'sahi-trips.json'));
}

export function writeExport(text: string): string {
  const out = new File(Paths.cache, 'sahi-trips.json');
  drop(out);
  out.create();
  out.write(text);
  return out.uri;
}
