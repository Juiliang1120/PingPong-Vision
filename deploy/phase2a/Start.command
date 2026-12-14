#!/bin/bash
set -euo pipefail
umask 077
export PATH="/usr/bin:/bin:/usr/sbin:/sbin"
unset PYTHONHOME PYTHONPATH FFREPORT
movie="${1:-$HOME/Downloads/IMG_2020.MOV}"
if (( $# )); then shift; fi
if [[ "$movie" != /* ]]; then movie="$PWD/$movie"; fi
cd "$(dirname "$0")"
echo "PingPong Vision • Phase 2A.1　離線逐格解碼"
if [[ $(uname -s) != Darwin || $(uname -m) != arm64 || $(sw_vers -productVersion | cut -d. -f1) -lt 14 ]]; then
  echo "需要 macOS 14 以上的 Apple Silicon Mac，請使用原生終端機。"
  exit 1
fi
if [[ ! -f "$movie" || ! -r "$movie" || -L "$movie" ]]; then
  echo "請確認下載項目內有 IMG_2020.MOV 原檔，且終端機可讀取。指定其他影片的方法請見 README.md。"
  exit 1
fi
shasum -a 256 -c SHA256SUMS >/dev/null || { echo "檔案驗證失敗，請重新解壓縮。"; exit 1; }
state="$HOME/Library/Application Support/PingPong Vision Phase 2A"
cache="$state/cache"
reports="$state/reports"
mkdir -p "$cache" "$reports"
scratch=$(mktemp -d "$state/runtime.XXXXXXXX")
cleanup() {
  if [[ "$scratch" == "$state"/runtime.???????? && -d "$scratch" ]]; then
    rm -rf -- "$scratch"
  fi
}
trap cleanup EXIT
trap 'exit 130' INT TERM
source ./runtime.sh
prepare_runtime
echo "工具已就緒，按 Control+C 可中斷。中斷後重新啟動會從頭核對。"
rc=0
"$scratch/python/bin/python3.12" -E -s -B -u ./decode.py "$movie" --ffprobe "$scratch/ffprobe" --reports "$reports" --open-report "$@" || rc=$?
open "$reports" || true
exit "$rc"
