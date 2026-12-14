# Phase 1 重現指南

在獨立目錄操作。已在 Linux x86_64 執行。macOS ARM64 指令待實機驗證。請使用原生 Git、Bun、FFmpeg 及 FFprobe（需支援 libx265、libvpx）、Python 3.10+、curl、unzip、shasum。版本見 baseline.json。這個階段只部署 Vision，不需 Tailscale、賽事伺服器、雲端帳號、開機服務或系統設定變更。

## 取得程式與模型

已有 audit/phase-1 工作樹時跳過 clone 及 switch。若只拿到稽核 ZIP，解壓後把 audit/ 放到下列 checkout 根目錄。

```bash
git clone https://github.com/orientpine/pingpong-vision.git
cd pingpong-vision
git switch -c audit/phase-1 1fd823bc319e1233a9575668635d123cba777ba7
bun install --frozen-lockfile --ignore-scripts
bash scripts/fetch-models.sh
```

模型腳本會檢查四個檔案的 SHA-256。兩個 RTMPose 檔案僅供原版 bench 頁使用。下列啟動方式把儲存目錄和暫用金鑰隔離在獨立資料夾，停用版本查詢，維持上游 127.0.0.1 綁定。請勿把金鑰納入 Git。

```bash
d=$(mktemp -d)
PPV_SAVE_DIR="$d/saves" PPV_KEY_FILE="$d/key" PPV_SETUP_FILE="$d/setup.json" \
  PPV_UPDATE_CHECK=off PPV_TOURNAMENT_URL='' PORT=8791 bun server.js
```

在另一個終端執行 `curl -fsS http://127.0.0.1:8791/healthz`，應收到 ok。瀏覽器開啟 http://127.0.0.1:8791/vision/ ，可切 English、選擇影片、按順序點己方左、己方右、對方右、對方左四角，再做精校。這是上游播放流程。Ctrl+C 停止。若需移除，先確認並備份個人檔案，再移除獨立 checkout 和上述臨時目錄，清除該 localhost 來源的網站資料。此流程沒有安裝常駐服務。自行安裝的共用工具與快取請按原安裝方式管理。

## 測試與量測

第一次需連網下載公開資料和測試瀏覽器。若要使用獨立的 Playwright 快取，安裝和測試請設定相同 PLAYWRIGHT_BROWSERS_PATH。上游測試會短暫開本機 HTTP 埠，pin-trust 另會測本機非 loopback 介面，使用代理時請讓本機位址直連。實際 Vision 服務只聽 loopback。

```bash
node_modules/.bin/playwright install chromium --only-shell
bash audit/phase1/prepare.sh
PPV_UPDATE_CHECK=off bun test --timeout 180000
bun audit/phase1/lock.mjs
bash audit/phase1/timing.sh
python3 audit/phase1/baseline.py
python3 audit/phase1/events.py
bash audit/phase1/diagnose.sh
```

- 下載目標在 data/videos/。已存在者不覆寫。若檢查碼錯誤，請先確認是否放錯檔名。原始標註與影片均不隨 Git 提交。
- baseline.py 固定使用 qa/eval-set.json 的 test_2 四角。先用 FFprobe 解碼檢查 PTS，再逐組啟動全新的原版 CLI，驗證影格索引，呼叫上游 scorer 並交叉檢查球位置計數。每次會覆寫 evidence/raw/phase1/ 下的同名輸出。失敗請勿採用先前的摘要。完整跑完 events.py 後比對 evidence/raw/phase1/baseline.json 與本次封存的 audit/phase1/baseline.json。
- lock.mjs 針對此版上游行為作斷言，應用於未修改的基準。timing.sh 的彩條只用來驗證時鐘，不用於準確率。diagnose.sh 只使用上游公開參數，另輸出 diagnostic.score.json，不混入基準。
- 正式比較效能時先關閉其他重負載工作，各設定至少三次、交錯順序並記錄冷啟與長時間降頻，另報中位數及範圍。Linux 與 macOS 的資源記帳不完全相同，不宜用這份數字換算 M4 速度。

## 來源和授權

- [orientpine/pingpong-vision](https://github.com/orientpine/pingpong-vision/tree/1fd823bc319e1233a9575668635d123cba777ba7) 原始碼 MIT © 2026 orientpine。保留 LICENSE、THIRD_PARTY_NOTICES.md、LICENSES/Apache-2.0.txt 和字型 OFL。MediaPipe Tasks Vision、Pose Landmarker、RTMPose 適用 Apache 2.0，ONNX Runtime Web 適用 MIT，Galmuri 適用 SIL OFL 1.1。上游 server.js 有 MediaPipe usage logger 的修補，更新依賴要重驗。
- [OpenTTGames](https://lab.osai.ai/datasets/openttgames/data/) 由 OSAI 提供，Voeikov、Falaleev、Baikulov，TTNet，CVPR Workshops 2020。[Extended OpenTTGames](https://github.com/moamal01/table_tennis_data/tree/36471a76b969a0340df59258a813bf8214e68e7c) 提供擊球側別與時間。依上游說明，兩者適用 [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/)。僅進行非商業測試，摘要為比對統計。重新散布改作素材須留意署名、相同方式分享及非商業條件。README 所列部分 docs/img 截圖也受此限制，商用之前應替換。FFmpeg 的散布條件依實際編譯選項與編碼器另行核對。
