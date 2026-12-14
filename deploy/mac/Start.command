#!/bin/bash
set -euo pipefail
umask 077
cd "$(dirname "$0")"
root=$PWD
if [[ $(uname -s) != Darwin || $(uname -m) != arm64 ]]; then
  echo "請在 Apple Silicon Mac 的原生終端機啟動。"
  exit 1
fi
state="$HOME/Library/Application Support/PingPong Vision Phase 1"
mkdir -p "$state/bin" "$state/reports"
movie="$HOME/Downloads/IMG_2020.MOV"
export PATH="/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin"
server=
scratch=$(mktemp -d "$state/bootstrap.XXXXXX")
cleanup() {
  if [[ -n "$server" ]]; then kill "$server" 2>/dev/null || true; fi
  rm -f "$scratch/package.tgz" "$scratch/bin" "$scratch/server.log"
  rmdir "$scratch" 2>/dev/null || true
}
trap cleanup EXIT
trap 'exit 130' INT TERM
sha() { shasum -a 256 "$1" | cut -d ' ' -f 1; }
fetch_tool() {
  local name="$1" url="$2" entry="$3" archive="$4" digest="$5" dest="$state/bin/$1"
  if [[ -x "$dest" && $(sha "$dest") == "$digest" ]]; then return 0; fi
  echo "首次啟動，正在下載 $name 並核對 SHA-256…"
  curl --proto '=https' --proto-redir '=https' --retry 2 -fSL "$url" -o "$scratch/package.tgz" || return 1
  [[ $(sha "$scratch/package.tgz") == "$archive" ]] || return 1
  tar -xzOf "$scratch/package.tgz" "$entry" > "$scratch/bin" || return 1
  [[ $(sha "$scratch/bin") == "$digest" ]] || return 1
  chmod 700 "$scratch/bin" && mv -f "$scratch/bin" "$dest"
}
echo "PingPong Vision • Phase 1"
echo "正在檢查程式與模型…"
shasum -a 256 -c SHA256SUMS > /dev/null || { echo "檔案驗證失敗，請重新解壓縮。"; exit 1; }
fetch_tool bun https://registry.npmjs.org/@oven/bun-darwin-aarch64/-/bun-darwin-aarch64-1.4.5.tgz package/bin/bun \
  88c398ee13212e8b189119a2bddc7d240ae4f1252c1d0ae2ac1fd44c921fdcb1 \
  e2984124f1514e1e6bbda20adedbf07a02c443c6a5828853a15c7c7abf78e19f || { echo "Bun 下載或驗證失敗。"; exit 1; }
bun="$state/bin/bun"
probe=$(command -v ffprobe || true)
if [[ -z "$probe" ]] && fetch_tool ffprobe https://registry.npmjs.org/@ffprobe-installer/darwin-arm64/-/darwin-arm64-5.0.1.tgz package/ffprobe \
  27069fc32879761968823c3ce5353d3c6573f5df7d83d40b60bc2d878e886d39 \
  c846d5db9d3b5bc33f987725e21f3ea14953931221c191575918e907ad6c18ff; then
  probe="$state/bin/ffprobe"
fi
export PPV_SAVE_DIR="$state/saves" PPV_KEY_FILE="$state/key" PPV_SETUP_FILE="$state/setup.json"
export PPV_UPDATE_CHECK=off PPV_TOURNAMENT_URL='' PPV_QA=0 PORT=8791
url="http://127.0.0.1:$PORT"
cd "$root/vision"
"$bun" server.js >"$scratch/server.log" 2>&1 &
server=$!
ready=0
for ((i=0;i<80;i++)); do
  if ! kill -0 "$server" 2>/dev/null; then break; fi
  if grep -q 'pingpong-vision on' "$scratch/server.log" && curl --noproxy '*' -fsS "$url/healthz" >/dev/null; then
    ready=1
    break
  fi
  sleep 0.25
done
if [[ $ready != 1 ]]; then
  cat "$scratch/server.log"
  echo "無法啟動。若已有視窗執行中，請先按 Control+C 停止。"
  exit 1
fi
echo "本機網頁已就緒 $url/vision/"
echo "繁中預覽可選擇影片、校正球桌與指定選手。播放預覽不保證逐格追蹤。"
open -a Safari "$url/vision/" || echo "請用 Safari 開啟上面的網址。"
if [[ ! -f "$movie" || -L "$movie" || ! -r "$movie" ]]; then
  echo "找不到可讀取的 ~/Downloads/IMG_2020.MOV。請確認原檔位置及下載項目權限後重新啟動。"
elif [[ -z "$probe" ]]; then
  echo "無法取得 FFprobe，本次只有啟動網頁，尚未驗收。"
else
  echo "正在本機逐格檢查 IMG_2020.MOV，請保留此視窗。"
  "$bun" "$root/inspect.mjs" "$probe" "$movie" "$state/reports" || echo "影片檢查未通過，請查看上方訊息。"
  open "$state/reports" || true
fi
echo "按 Control+C 可停止服務。"
wait "$server"
