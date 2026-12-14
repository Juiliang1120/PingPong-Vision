#!/usr/bin/env bash
# Public benchmark only. Keep all data under the upstream ignored directory.
set -euo pipefail
cd "$(dirname "$0")/../.."
mkdir -p data/videos/test_2
cd data/videos
base=https://lab.osai.ai/datasets/openttgames/data
fetch() {
  local url="$1" file="$2" temp
  if [[ ! -e "$file" ]]; then
    temp=$(mktemp "${file}.XXXXXX")
    curl -fSL --retry 2 "$url" -o "$temp"
    mv "$temp" "$file"
  fi
}
fetch "$base/test_2.mp4" test_2.mp4
fetch "$base/test_2.zip" test_2.zip
unzip -n test_2.zip ball_markup.json events_markup.json -d test_2
fetch https://raw.githubusercontent.com/moamal01/table_tennis_data/36471a76b969a0340df59258a813bf8214e68e7c/data/raw/game_data/test/test_2.json test_2/strokes.json
