#!/bin/bash
# Mock macOS-only commands, stop at the checksum boundary before starting any runtime.
set -euo pipefail
launcher="$(dirname "$0")/Start.command"
root=$(mktemp -d "${TMPDIR:-/tmp}/ppv-picker.XXXXXXXX")
trap 'rm -rf -- "$root"' EXIT
export HOME="$root"
mkdir "$root/Downloads"
printf mock > "$root/Downloads/IMG_2020.MOV"
picked="$root/其他 影片 '一倍' & 120.MoV"
printf mock > "$picked"
uname() { if [[ "$1" == "-m" ]]; then echo arm64; else echo Darwin; fi; }
sw_vers() { echo 14.0; }
osascript() {
  cat > "$root/picker"
  [[ "$mode" != failure ]] || return 1
  if [[ "$mode" == select ]]; then printf '%s\n' "$picked"; fi
}
shasum() {
  printf '%s' "$movie" > "$root/run"
  exit 0
}
launch() {
  local mode="$1"
  shift
  (source "$launcher") > "$root/log" 2>&1
}
launch cancel
grep -q 'choose file' "$root/picker"
grep -q '已取消' "$root/log"
[[ ! -e "$root/run" && ! -d "$HOME/Library" ]]
if launch failure; then exit 1; fi
[[ ! -e "$root/run" ]]
launch select
[[ $(cat "$root/run") == "$picked" ]]
mv "$root/picker" "$root/picker.old"
launch cli "$root/Downloads/IMG_2020.MOV"
[[ ! -e "$root/picker" && $(cat "$root/run") == "$root/Downloads/IMG_2020.MOV" ]]
if launch cli "$root/broken.mov"; then exit 1; fi
if launch cli "$root/unsupported.avi"; then exit 1; fi
echo 'PASS picker, cancel, dialog failure, explicit file and invalid paths'
