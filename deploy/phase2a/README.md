# PingPong Vision Enhanced ｜ Phase 2A.1

本機核對 MOV、MP4 的來源影格、播放時間戳和音訊封包。這個獨立工具沒有網頁伺服器，不會改動繁中預覽版或原始影片。這一步不執行球路、姿態與球速分析。

## 在 Apple Silicon Mac 上執行

1. 使用 macOS 14 以上的 Apple Silicon Mac，將 ZIP 解壓到新資料夾。把驗收原檔留在 `~/Downloads/IMG_2020.MOV`，程式不會自動改選同名 MP4。
2. 第一次需連網。雙擊 `Start.command`。若系統因未公證的命令檔阻擋，先用文字編輯器查看程式。確認內容可信後，可在終端機輸入 `/bin/bash `，將 Start.command 拖入終端機，按 Return。若系統詢問，需讓終端機讀取下載項目。無須 sudo、Homebrew 或變更全域安全設定。
3. 要改用其他檔案，可在終端機用上述方式拖入 Start.command，空一格，再拖入要看的 MOV 或 MP4，按 Return。多條視訊軌時依提示選取，例如在影片路徑後加 ` --stream 1`。編號是容器內的絕對串流索引。
4. 終端機依序列出「核對播放時間軸」和「原尺寸逐格解碼」的進度。速度小於 120 格／秒只代表要多等一會。按 Control+C 可以取消。中斷後會保留部分紀錄，這一版重跑從頭開始。
5. 完成後會開啟本機繁中 HTML 驗收報告和報告目錄。若沒有自動開啟，在 Finder 按 Shift+Command+G 貼入 `~/Library/Application Support/PingPong Vision Phase 2A/reports/`。每次各存一個資料夾。

## 如何判讀

- **逐格核對通過** 表示宣告格數、原始軌封包、已解碼與處理格數、播放參照和逐格配對一致。PTS 需嚴格遞增，原始與播放時間可有固定起點差，影格間距允許不同。從編輯清單讀出的時間不代表相機拍攝時鐘。
- **需要檢查** 時請看 `issues.csv`。即使成功處理原始影格的比例達 100%，仍可能有剪輯隱藏格、跳時、錯誤或找不到對應的播放 PTS。影片被截斷時，短缺格數可估算，無法定位的格不填入假位置。若只有 running 或部分檔案，請視為未完成。
- 你提供的 1×、120 FPS 是拍攝條件。實際報告另列播放時間。若影片被慢放、變速或重新輸出，只靠這些映射無法還原真實拍攝速度。本版不自行推定慢放倍率。
- 報告有問題時，通常只要提供去識別的 `結果.txt`、`report.json` 和 `issues.csv`。分享前先查看錯誤內容是否包含私人路徑。原始影片可以留在 Mac 上。

| 檔案 | 內容 |
|---|---|
| 驗收報告.html、結果.txt、report.json | 結果、格數、時間基準、處理速度、異常數 |
| frames.csv | 原始解碼順序從 0 起算，含原始軌 raw_pts、播放 pts、兩組時間基準、原生像素格式、尺寸、旋轉、封包位置、亮度校驗值與處理狀態 |
| playback.csv | FFprobe 套用剪輯清單後的逐格播放參照 |
| audio.csv | 原本播放時間軸的音訊封包位置、PTS、DTS、長度與時間基準。音訊內容原封不動保留在來源檔，尚未分析聲音事件 |
| issues.csv、ffprobe-*.log | 異常種類、可取得的序號及檔案偏移、工具診斷 |

## 離線、移除與授權

首次會從 GitHub、PyPI 與 npm 下載約 52 MiB 的固定版本執行檔壓縮包，驗證 SHA-256 後只在個人資料夾快取。之後可離線啟動。建議至少預留 300 MB，長片報告與暫存索引會隨影格數增加。只處理自己信任的本機檔案。程式不會上傳影片、報告或檔名。要移除時，停止程式、備份需要的報告，移除解壓縮資料夾及 `~/Library/Application Support/PingPong Vision Phase 2A/` 即可。

上游 [orientpine/pingpong-vision](https://github.com/orientpine/pingpong-vision) 採 MIT 授權。原版授權及第三方聲明隨附。此工具未打包原版模型或影片，啟動時取得 [CPython 3.12.16](https://docs.python.org/3.12/license.html) 的 [python-build-standalone 20261110](https://github.com/astral-sh/python-build-standalone/releases/tag/20261110)、[PyAV 19.1.0](https://pypi.org/project/av/19.1.0/)（BSD-3-Clause）、[@ffprobe-installer/darwin-arm64 5.0.1](https://www.npmjs.com/package/@ffprobe-installer/darwin-arm64) 和所含的 [FFmpeg 函式庫](https://ffmpeg.org/legal.html)，各依其授權使用。
