#!/usr/bin/env bash
# One-factor diagnostic using the upstream CLI. Does not modify the app.
set -euo pipefail
cd "$(dirname "$0")/../.."
dir=evidence/raw/phase1
mkdir -p "$dir"
corners=$(bun -e 'console.log(JSON.stringify(require("./qa/eval-set.json").videos.find(v=>v.name==="test_2").corners))')
bun qa/ball-offline.mjs --video=data/videos/test_2.mp4 --fps=120 --corners="$corners" \
  --opts='{"trk":{"lockSpan":0.05}}' --out="$dir/diagnostic.json"
bun qa/score.mjs "$dir/diagnostic.json" data/videos/test_2 "$dir/diagnostic.score.json"
