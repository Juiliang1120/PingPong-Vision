# 橘球分析室 ｜ Phase 2B

這是獨立的本機工具，適用於 macOS 14 以上、Apple Silicon 原生終端機。請保留舊版做對照。本版只追蹤一顆橘球，沒有姿態、擊球事件、落點或球速分析。

## 啟動

1. 解壓後進入 **PingPong-Vision-Phase2B**，雙擊 **Start.command**。選取本機 MOV 或 MP4，取消就會結束。首次需網路下載並核對工具，沿用 2A 的快取。完整版快取約 93 MiB，啟動時另外需要約 260 MiB 解壓空間。索引和報告隨影片長度增加。
2. 此命令檔未經 Apple 公證。如果 macOS 阻擋，先按「完成」，核對下載來源與 SHA-256 並查看命令內容。確認信任後才在終端機輸入 `/bin/bash `，將 Start.command 拖入並按 Return。若選檔視窗無法啟動，可在按 Return 前再加空格、拖入影片。多視訊軌請在影片後加 ` --stream 1` 等絕對串流編號。無須 sudo 或關閉系統保護。
3. 保持終端機開啟。準備預覽索引後，瀏覽器會開啟隨機連接埠的 127.0.0.1 網址。如果沒有自動開啟，請使用終端機顯示的完整網址。網址含本次工作階段的隨機識別碼，請勿分享。程式只開放所選影片的影格與分析操作，沒有上傳介面。

## 校正與檢視

1. 拉動滑桿找出球體清晰的畫面，再以 ← → 微調。把游標放在球心，參考放大鏡，按住拖到球緣放開。取樣來自解碼像素。若框得不準，可重新取樣或修改直徑。建議使用中場、沒有拖影或手部遮擋的球。
2. 依順時針或逆時針點選同一張桌面的四角。四角用於判斷候選與目標球桌的相對距離。若四角交叉、近乎共線或桌面占比小於畫面 0.2%，請重新選點或換拍攝角度。此步沒有推算空中三維位置。
3. 預設全畫面。可拖出「搜尋範圍」，上方和左右保留足夠的高吊球與桌外空間，再用「排除鄰桌」逐個框掉背景干擾。紅框內的目標球也會被排除。鏡頭移動、縮放或換場地時請重新校正。
4. 按「開始逐格分析」，從來源第一格完整處理，不受校正時所停影格影響。可取消，會保留部分結果，重跑從頭開始。短片可能很快完成。分析完成後可慢放、逐格前後、跳至下一段球路，勾選候選框或關閉標記看原圖。網頁預覽使用 JPEG，回放速度受電腦影響。
5. 綠圈為影像候選通過時序判斷的觀測，黃虛線為短缺口推估。藍框為保留候選。分數未用真實影片校準，不可當成機率。球身太暗、相似衣物、手臂、球拍、球色偏移、長遮擋或反方向擊球都可能造成誤判或斷軌。沒有標註不能由觀測比例推算辨識率。

## 結果與離線使用

點「開啟報告」或在 Finder 按 Shift+Command+G，貼入 `~/Library/Application Support/PingPong Vision Phase 2B/reports/`。每次建立獨立資料夾。請在結束工作階段前檢視疊加畫面，關閉後保留報告與資料，重新啟動需重新分析。

| 檔案 | 用途 |
|---|---|
| 驗收報告.html、report.json、結果.txt | 逐格核對、處理耗時與問題。核對通過只表示時間軸與格數符合檢查條件 |
| frames.csv、playback.csv、audio.csv、issues.csv | 原始與播放 PTS、封包位移、解碼狀態、音訊索引及異常。原始音訊留在影片內 |
| calibration.json | 色彩、尺寸、四角和選區，能供命令列重跑 |
| ball.csv、ball.json、tracks.sqlite | 逐格狀態、原尺寸顯示座標、分數、候選、統計及回放索引 |

按 Control+C 結束服務。移除時備份所需結果，再移除解壓資料夾與 `~/Library/Application Support/PingPong Vision Phase 2B/`。共用的 `~/Library/Application Support/PingPong Vision Phase 2A/cache/` 可另行移除，下次兩版啟動都需重新下載。切勿公開含檔名、畫面或本機資訊的記錄。

## 依賴與授權

包含上游 MIT 和第三方聲明。首次連網從原始發行來源取得各自授權的 [CPython 3.12.16](https://github.com/astral-sh/python-build-standalone/releases/tag/20261110)、[PyAV 19.1.0](https://pypi.org/project/av/19.1.0/)、[FFprobe 套件 5.0.1](https://www.npmjs.com/package/@ffprobe-installer/darwin-arm64)、[FFmpeg 函式庫](https://ffmpeg.org/legal.html)、[NumPy 2.2.6](https://pypi.org/project/numpy/2.2.6/) 及 [OpenCV Headless 4.12.0.88](https://pypi.org/project/opencv-python-headless/4.12.0.88/)。下載檔由 runtime.sh 核對 SHA-256。ZIP 不含上述二進位檔、模型或影片。
