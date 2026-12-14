新功能見 [Phase 2B 橘球辨識、回放與測試](PHASE2B.md)。下列流程仍可單獨執行。

# Phase 2A ｜ 原尺寸逐格解碼

獨立於原版預覽與 QA。此階段只把可驗證的原生像素、時間戳、錯誤與音訊索引交給後續處理，不修改既有球路、骨架、播放或賽事程式。Mac 啟動方式見 [部署說明](../deploy/phase2a/README.md)。

## 重現

建議使用 CPython 3.12、FFmpeg 7（含 ffprobe、libx264、libx265）和鎖定的 PyAV。Linux x86_64 及 Apple Silicon 的套件雜湊見 requirements.txt。在專案根目錄執行下列指令。

```sh
python3 -m venv /tmp/ppv-decode
/tmp/ppv-decode/bin/python -m pip install --only-binary=:all: --require-hashes -r offline/requirements.txt
/tmp/ppv-decode/bin/python -B offline/test_decode.py
/tmp/ppv-decode/bin/python -B offline/decode.py data/videos/test_2.mp4 --reports /tmp/ppv2
# 將下面的 <run> 換成上一個命令印出的報告資料夾名稱
/tmp/ppv-decode/bin/python -B offline/check_luma.py data/videos/test_2.mp4 "/tmp/ppv2/<run>"
python3 deploy/phase2a/package.py /tmp/PingPong-Vision-Phase2A-Mac.zip
```

影片依 [Phase 1 重現步驟](../audit/phase1/REPRODUCE.md) 取得。範例不包含影片。CLI 只接受本機檔案。選項 `--stream` 是絕對串流編號，預設略過封面並要求唯一影片軌。`--threads` 限 1 到 8，預設 2。`--ffprobe` 可指定本機工具位置。完整通過退出碼 0，需檢查或失敗為 2，使用者中斷為 130。

## 資料交付

- FFprobe 套用正常 MOV/MP4 播放編輯，記錄每一格播放 PTS 與封包位移，另列音訊封包 PTS、DTS、duration 與各自 time_base。只讀取必要欄位，不收集 GPS。音軌本體保留在來源檔。本階段未驗證音畫同步。
- PyAV 使用 libavformat 的 `ignore_editlist=1` 取得完整媒體軌，並讓解碼器依顯示順序排好 B 幀。最後的空封包用於排出延遲影格。將每個封包的檔案位移與 PTS 隨解碼器的 opaque 欄位帶到對應影格。透過磁碟 SQLite 索引按位移找播放序號與時間。容器可能隱藏、重複播放或變速，不根據 FPS 或幀號猜時間。
- 從 `offline/` 匯入 `decode.audit(path, out, visit=callback)`，傳入本機影片和全新的空白輸出目錄（均為 pathlib.Path）。每個可解碼且未標記損壞的影格同步呼叫一次 callback(sample)。`sample.frame` 是原始尺寸 av.VideoFrame，`sample.index` 是從零起算的原始軌顯示序號。`sample.raw_time` 和 `sample.playback_time` 是 Fraction 秒，未知為 None。原始整數在 frame.pts 與 sample.playback_pts。回呼自行處理旋轉與色彩，避免長期持有像素。沒有縮圖、重複、時間取樣或像素格式強制轉換。
- 未帶回呼時，「處理成功」只代表原生幀通過解碼標記檢查並完成逐格紀錄。常見 YUV 格式另核對有效亮度位元組的 CRC32，略過行尾填補。RGB 等不適用時留空。CRC 相同不構成跳格或補幀證據。影像相同但時間不同的格照常傳遞。check_luma.py 是測試用獨立 FFmpeg CLI 交叉驗證，只限第一條非封面的 8-bit 平面 YUV。
- 核對採保守條件。要求每個原始格有唯一且同順序的播放對應、完整非遞減且不重複的 PTS、固定原始／播放起點差、封包與容器格數一致，以及檔案識別、尺寸、修改時間不變。非一封包對一影格的特殊封裝也會標示需檢查。已處理格數與軌道宣告格數的比例不等於通過。issues.csv 的處理錯誤可定位到幀，解碼錯誤盡可能記錄封包位置。中斷或解碼器沒交付格時，不將未知格虛構成已知序號。
- 記憶體只保留解碼重排所需影格、單格工作資料和有限索引快取。長度增加會增加磁碟用量。預設無硬體加速、無自動續傳。沒有感測器或可靠的拍攝時序映射時，capture_clock 為 null。慢動作和 VFR 均不得拿平均播放 FPS 推定真實速度。

## 2026-12-14 測試紀錄

Linux x86_64，CPython 3.12.14，PyAV 19.1.0，FFprobe 與 FFmpeg CLI 7.1.5。預設兩條解碼執行緒。公開 OpenTTGames test_2.mp4 的 SHA-256 為 `91df783ab4d26bf350faffaefabe9fb6c172584dfd053a866729b11cc3261c43`。

| 項目 | 最終驗收 |
|---|---|
| 原檔 | H.264、1920×1080、120 FPS、30 秒、無音軌 |
| 來源宣告／解碼／處理成功／播放配對 | 3,600／3,600／3,600／3,600，失敗 0 |
| 原始軌／播放首格 PTS | 256／0，時間基準均為 1/15360，間距均為 1/120 秒 |
| FFmpeg 獨立逐格亮度比對 | 3,600 格全部相符，兩次 frames.csv 位元組一致 |
| 播放參照／原生解碼含校驗／總耗時 | 28.45／50.88／79.33 秒，另行驗證 CRC 的時間不計入 |
| 全流程處理速度／Python 主程序尖峰 RSS | 45.38 格／秒、64.35 MiB，未含 FFprobe 子程序 |
| 自動化測試 | 10 項通過，詳見 test_decode.py |

合成片涵蓋 30、60、120、240 FPS，8 格 3840×2160 HEVC Main10 120 FPS 旋轉 MOV、未壓縮 RGB MOV、VFR、非零起始與 AAC、相同像素慢放、編輯隱藏格、多軌、截斷與非影片、輸入被修改、回呼錯誤與中斷。此處不是實際 iPhone 慢動作或 M4 的結果。使用者的 IMG_2020.MOV 仍需在當地驗收。

## Phase 2A.2 選檔與 FFprobe 相容性

雙擊 Mac 啟動器時透過系統選檔視窗選擇影片。傳入影片路徑可直接開始。取消或對話框失敗時都不會自動讀取其他影片。選檔發生在載入執行元件和建立報告之前。只在本機 HTML 顯示檔名。

- Mac 的 npm 安裝包 5.0.1 實際包含 FFprobe 4.4.1。使用此版在 Linux 上重現了 2A.1 讀取規格即失敗的情況，錯誤為 `No match for section 'stream_side_data'`。新版直接讀取解碼影格的旋轉資料，並支援 4.x 使用的 `pkt_pts` 與新版 `pts`。逐行讀取 FRAME 和 PACKET 區段，避開舊版 compact 把 side_data 接在封包位置後面的問題。
- 若 FFprobe 讀取規格時執行失敗，改用 PyAV 套用與略過編輯清單各解碼一次，保留音訊封包索引。報告會列出 FFprobe 的診斷及 `ffprobe_fallback`，這種結果不算獨立驗證通過。錯誤訊息不列出完整命令列。JSON 採 Unicode 跳脫避免本機瀏覽器自動判斷錯誤編碼。
- 在 Linux 分別使用 FFprobe 4.4.1 及 7.1.5 跑過 12 項測試。重跑舊版測試時只需把舊版 ffprobe 放在 PATH 前端，測試片仍用 FFmpeg 7 產生。以 Bash 3.2、5.2 執行 `bash deploy/phase2a/test-picker.sh` 與 `bash deploy/phase2a/test-runtime.sh`，涵蓋模擬選檔、中文路徑、取消、選檔失敗、命令列選片與快取。仍需實機確認 macOS 原生視窗及實際 iPhone 影片。
- 使用 FFprobe 4.4.1 重新核對公開 test_2.mp4，3,600 格全數對上，frames.csv 與 FFprobe 7.1.5 的基準逐位元組一致。
