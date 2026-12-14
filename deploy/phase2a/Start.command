#!/bin/bash
set -euo pipefail
umask 077
export PATH="/usr/bin:/bin:/usr/sbin:/sbin"
unset PYTHONHOME PYTHONPATH FFREPORT
echo "PingPong Vision • Phase 2A.2　離線逐格解碼"
if [[ $(uname -s) != Darwin || $(uname -m) != arm64 || $(sw_vers -productVersion | cut -d. -f1) -lt 14 ]]; then
  echo "需要 macOS 14 以上的 Apple Silicon Mac，請使用原生終端機。"
  exit 1
fi
if (( $# )); then
  movie="$1"
  shift
  if [[ "$movie" != /* ]]; then movie="$PWD/$movie"; fi
else
  echo "請在選檔視窗選擇一部 MOV 或 MP4 影片。"
  if ! movie=$(osascript - <<'APPLESCRIPT'
use scripting additions
try
    activate
    set videoFile to choose file with prompt "選擇桌球影片（MOV 或 MP4）" of type {"com.apple.quicktime-movie", "public.mpeg-4", "mov", "mp4"} default location (path to downloads folder)
    return POSIX path of videoFile
on error number -128
    return ""
end try
APPLESCRIPT
  ); then
    echo "無法開啟選檔視窗。可在終端機輸入 /bin/bash，依序拖入 Start.command 和影片，兩者之間留一格空白。"
    exit 1
  fi
  if [[ -z "$movie" ]]; then echo "已取消，未讀取影片。"; exit 0; fi
fi
case "$movie" in
  *.[mM][oO][vV]|*.[mM][pP]4) ;;
  *) echo "請重新執行，選擇 MOV 或 MP4 影片。"; exit 1 ;;
esac
if [[ ! -f "$movie" || ! -r "$movie" || ! -s "$movie" || -L "$movie" ]]; then
  echo "影片是空檔或無法讀取。請確認原檔已下載至本機，且終端機可讀取該資料夾。"
  exit 1
fi
printf '已選取 %s\n' "${movie##*/}"
cd "$(dirname "$0")"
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
"$scratch/python/bin/python3.12" -E -s -B -u -X utf8 ./decode.py "$movie" --ffprobe "$scratch/ffprobe" --reports "$reports" --open-report "$@" || rc=$?
if [[ "$rc" != 130 ]]; then open "$reports" || true; fi
exit "$rc"
