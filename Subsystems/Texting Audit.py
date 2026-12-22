"""Count Drive&Act mirror annotations. Takes the official activities archive, never video."""
import csv
import io
import sys
import zipfile


def count(archive, suffix):
    path = f"activities_3s/inner_mirror/midlevel.chunks_90{suffix}.csv"
    rows = list(csv.DictReader(io.StringIO(archive.read(path).decode("utf-8-sig"))))
    people = {r["participant_id"] for r in rows}
    print(suffix or "all", "participants", len(people))
    for label in ("interacting_with_phone", "talking_on_phone"):
        selected = [r for r in rows if r["activity"] == label]
        groups = {(r["file_id"], r["annotation_id"]) for r in selected}
        print(label, "chunks", len(selected), "annotations", len(groups))
    return people


if __name__ == "__main__":
    with zipfile.ZipFile(sys.argv[1]) as archive:
        everyone = count(archive, "")
        parts = [count(archive, ".split_0." + part) for part in ("train", "val", "test")]
        if set.union(*parts) != everyone or sum(map(len, parts)) != len(everyone):
            raise ValueError("Participant split is incomplete or overlapping")


