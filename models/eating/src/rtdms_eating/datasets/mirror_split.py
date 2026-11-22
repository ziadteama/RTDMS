"""Infer possible Drive&Act participants from mirror clip order."""

from collections import defaultdict
from collections.abc import Iterable, Mapping
from itertools import groupby

Clip = tuple[str, int, int]
ClipKey = tuple[str, int]
ChunkRows = Mapping[str, Iterable[Mapping[str, str]]]
ParticipantRanges = dict[ClipKey, frozenset[int]]


def _monotonic_anchors(anchors: list[tuple[int, int]], rank_count: int) -> list[tuple[int, int]]:
    """Keep the longest non-decreasing sequence, preferring earlier clip indices."""
    best_by_rank = [0] * rank_count
    lengths = [0] * len(anchors)
    for position in range(len(anchors) - 1, -1, -1):
        _, rank = anchors[position]
        lengths[position] = 1 + max(best_by_rank[rank:])
        best_by_rank[rank] = lengths[position]

    remaining = max(lengths, default=0)
    kept = []
    previous_rank = 0
    for anchor, length in zip(anchors, lengths, strict=True):
        if remaining == 0:
            break
        if anchor[1] >= previous_rank and length >= remaining:
            kept.append(anchor)
            previous_rank = anchor[1]
            remaining -= 1
    return kept


def analyze_participant_ranges(
    clips: list[Clip], chunks_by_activity: ChunkRows
) -> tuple[ParticipantRanges, dict[str, int]]:
    """Return inclusive bounds and the number of discarded anchors per activity."""
    possible: ParticipantRanges = {}
    discarded: dict[str, int] = {}
    for activity, group in groupby(sorted(clips), key=lambda clip: clip[0]):
        ordered_clips = list(group)
        participants: set[int] = set()
        candidates: dict[int, set[int]] = defaultdict(set)
        for row in chunks_by_activity.get(activity, ()):
            participant = int(row["participant_id"])
            participants.add(participant)
            length = int(row["frame_end"]) - int(row["frame_start"]) + 1
            candidates[length].add(participant)
            candidates[length - 1].add(participant)

        order = sorted(participants, key=lambda participant: f"vp{participant}")
        ranks = {participant: rank for rank, participant in enumerate(order)}
        anchors = [
            (index, ranks[next(iter(candidates[frames]))])
            for _, index, frames in ordered_clips
            if frames < 89 and len(candidates[frames]) == 1
        ]
        kept = _monotonic_anchors(anchors, len(order))
        discarded[activity] = len(anchors) - len(kept)

        lo = 0
        next_anchor = 0
        for _, index, _ in ordered_clips:
            if next_anchor < len(kept):
                anchor_index, hi = kept[next_anchor]
                if index == anchor_index:
                    lo = hi
                    next_anchor += 1
            else:
                hi = len(order) - 1
            possible[activity, index] = frozenset(order[lo : hi + 1])
    return possible, discarded


def participant_ranges(clips: list[Clip], chunks_by_activity: ChunkRows) -> ParticipantRanges:
    """Return the possible participant IDs for each activity and clip index."""
    return analyze_participant_ranges(clips, chunks_by_activity)[0]


def holdout_split(possible: ParticipantRanges, held_out: set[int]) -> dict[ClipKey, str]:
    """Assign clips to validation, training, or neither based on their possible drivers."""
    splits = {}
    for clip, participants in possible.items():
        if participants <= held_out:
            splits[clip] = "val"
        elif participants.isdisjoint(held_out):
            splits[clip] = "train"
        else:
            splits[clip] = "drop"
    return splits
