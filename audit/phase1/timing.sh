#!/usr/bin/env bash
# Timing fixture only. No tracking or accuracy claims.
set -euo pipefail
cd "$(dirname "$0")/../.."
dir=evidence/raw/phase1
mkdir -p "$dir"
clip="$dir/vfr.mov"
ffmpeg -y -v error -f lavfi -i 'testsrc2=s=320x180:d=1:r=120' \
  -f lavfi -i 'sine=frequency=440:duration=1' \
  -vf "select='lt(n,60)+not(mod(n,2))'" -fps_mode passthrough \
  -c:v libx265 -x265-params pools=none:frame-threads=1:log-level=error -tag:v hvc1 -c:a aac "$clip"
ffprobe -v error -show_entries stream=codec_name,r_frame_rate,avg_frame_rate,nb_frames "$clip"
ffprobe -v error -select_streams v:0 -show_entries frame=pts_time -of json "$clip" > "$dir/vfr-pts.json"
bun qa/ball-offline.mjs --video="$clip" --fps=120 --procWidth=320 --out="$dir/vfr.json"
python3 - "$dir" <<'PY'
import json, pathlib, sys
d = pathlib.Path(sys.argv[1])
pts = [float(f["pts_time"]) for f in json.loads((d/"vfr-pts.json").read_text())["frames"]]
qa = json.loads((d/"vfr.json").read_text())
clock = [f["f"]/qa["srcFps"] for f in qa["frames"]]
assert len(clock) == len(pts) == 90
print("frames, last PTS, last QA t, error ms:", len(clock), pts[-1], clock[-1], (clock[-1]-pts[-1])*1000)
PY
