#!/usr/bin/env bash
# Prepares one recording for the app: trims silence, sets about -16 LUFS, mono 96 kbps MP3.
# Usage: scripts/voice-clip.sh <recording.mp3> <clip name, e.g. phone>
set -euo pipefail
out="$(dirname "$0")/../assets/voice/$2.mp3"
trim="silenceremove=start_periods=1:start_threshold=-50dB:start_silence=0.03,areverse,silenceremove=start_periods=1:start_threshold=-50dB:start_silence=0.12,areverse"
loud=$(ffmpeg -nostdin -hide_banner -nostats -i "$1" -af "$trim,ebur128" -f null - 2>&1 | awk '/^ +I:/ {print $2}')
gain=$(awk "BEGIN{print -16-($loud)}")
ffmpeg -nostdin -y -loglevel error -i "$1" -map_metadata -1 -af "$trim,volume=${gain}dB,alimiter=limit=0.84:level=false" -ac 1 -ar 44100 -b:a 96k "$out"
echo "$2: $loud LUFS raised by $gain dB"
