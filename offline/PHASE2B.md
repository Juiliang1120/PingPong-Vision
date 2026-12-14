# Phase 2B ｜ 原尺寸橘球候選與短軌跡

[Mac 使用方式](../deploy/phase2b/README.md) · [2A 解碼流程](README.md)

## 資料流程與判讀

1. `studio.py` 用 PyAV 略過編輯清單建立磁碟預覽索引，供選取校正畫面。預覽以封包 PTS 排序，適用一個封包對應一格的 MOV／MP4，特殊封裝的格數以後續核對為準。檢視已分析影格時比對實際的原始 PTS 與封包位移，找不到對應就停止疊加。選球在本機解碼圖上取內圈中位色彩。瀏覽器只收本機預覽 PNG，分析不使用預覽圖 或瀏覽器播放時間。
2. `ball.py` 透過 `decode.audit(visit=...)` 逐格處理。保留 2A 的 FFprobe 獨立播放參照、原始格、雙 PTS、音訊封包與原生亮度 CRC。若 FFprobe 失敗而使用 PyAV 備援，仍標為需檢查。解碼或回呼失敗記在 issues.csv，失敗格不當成球未辨識。若解碼器完全無法交付影格，無法確定其索引時不造假補列。
3. `orange.py` 按 90 度倍數旋轉後，在原尺寸 ROI 分析。10-bit 來源以原格式核對，色彩偵測另轉 8-bit BGR／HSV，未做 HDR 色調映射。校正及輸出皆用旋轉後畫面的像素，原點在左上。以第一格初始化背景，後續每格用權重 0.018 更新移動平均。前景需相對背景及上一格有變化，首格、長時間靜止或與背景同色的球可能沒有觀測。
4. 先篩掉排除區、尺寸與形狀不符的色塊。評分考慮取樣色、球徑、長寬比、填充率、運動及桌面距離。四角只提供軟性位置權重，不把空中球心投影成真實座標。每格保留最多 12 個候選。啟動軌跡要求兩格移動一致、中心有足夠相近的飽和色且周圍同色不過密。追蹤中依原始 PTS 間距推算影像位移與搜尋半徑。兩個選項太接近時不強行指派。僅追蹤一顆球，鏡頭需固定。
5. 觀測沿用影像候選中心。僅在同段、前後都有觀測、相隔至多 75 毫秒且中間最多缺 3 格時，以原始 PTS 比例內插。估計分數為兩端較低分的一半。時間未知、不遞增或跨越處理失敗格就中斷追蹤。分數屬啟發式排序，不能解讀為成功率。原始 PTS 也不代表已驗證的拍攝時鐘。
6. `ball.csv` 每個已解碼格一列，包含原始與播放 PTS、時間基準、狀態、軌跡段、像素座標、信心及 JSON 候選清單。狀態為 observed、estimated、missing 或 error。軌跡段數不代表回合數。SQLite 儲存索引和推估回填，不需將影片載入記憶體。影片無法讀取、取消或檢查失敗時，請先查看 report.json、issues.csv。沒有完成的執行不能當作有效基準。

## 重現

使用 Python 3.12、FFmpeg 7（含 libx264、libx265）與 FFprobe，在專案根目錄執行。下載 Mac 套件的使用者不需另行安裝。

```sh
python3 -m venv /tmp/ppv-ball
PY=/tmp/ppv-ball/bin/python
"$PY" -m pip install --only-binary=:all: --require-hashes -r offline/requirements-ball.txt
"$PY" -B offline/test_decode.py
"$PY" -B offline/test_ball.py
"$PY" -B offline/test_display.py
# 在另有 Playwright 與 Chromium 的環境執行介面測試
python3 -B offline/test_studio.py "$PY"
# 依 audit/phase1/REPRODUCE.md 取得 OpenTTGames 公開測試片
"$PY" -B offline/ball.py data/videos/test_2.mp4 --config offline/public-orange.json --reports /tmp/ppv-check
# 互動校正，或將上行設定換為先前的 calibration.json 來重跑同一影片
"$PY" -B offline/studio.py data/videos/test_2.mp4 --no-browser
python3 deploy/phase2b/package.py /tmp/ppv.zip
bash deploy/phase2b/test-package.sh /tmp/ppv.zip
```

公開測試片僅用於橘色干擾檢查，校正檔為固定參數，請勿將這組參數直接套用在自己拍攝的影片。重跑時比較 ball.json 的統計和 ball.csv 的觀測座標，另將 frames.csv 與 2A 的同片結果逐位元組比對。CLI 完整核對退出碼為 0，需檢查或失敗為 2，中斷為 130。

## 2026-12-14 驗證

Linux x86_64，Python 3.12.14、PyAV 19.1.0、NumPy 2.2.6、OpenCV Headless 4.12.0.88、FFmpeg 7.1.5。預設兩條解碼執行緒，OpenCV 一條執行緒，無 GPU 加速。

- FFprobe 7.1.5 和 4.4.1 各通過 12 項解碼及 7 項橘球測試。涵蓋兩種時間軸、錯誤及中斷、靜態物、弱色干擾、排除區、競爭候選、斷軌與回放定位。Bash 3.2.57 與 5.2.37 通過模擬選檔、快取及損壞下載拒絕測試。已核對並解壓 Apple Silicon 套件、確認二進位架構，尚未在 macOS 執行。
- 合成片為 48 格 1920×1080 HEVC Main10 MOV，含 AAC。相鄰 PTS 交替為 19/2400 和 21/2400 秒。包含同時移動的鄰桌橘球（手動排除）、靜態橘色物體、白球與橢圓拖影。以生成座標為真值，觀測球心誤差 ≤5 px 算命中，推估不計命中。42 個可見格皆命中，誤報 0、漏報 0，另有 2 格推估及 4 格未辨識。這是單一受控案例，無法代表實拍橘球表現。
- 公開 OpenTTGames test_2.mp4（SHA-256 見 [2A 基準](README.md)）為 1920×1080 H.264 白球片。固定使用 public-orange.json，全畫面搜尋，未畫排除區。3,600 格全數解碼、處理與配對，失敗 0，frames.csv 與 2A 基準逐位元組一致，SHA-256 為 `412d1a5d3c30e876b34eb969c7c1f7d6075d70f7a7859aa4967727b5e19b2f95`。含核對和輸出耗時 167.07 秒，約 21.55 格／秒，Python 主程序尖峰 RSS 172.93 MiB，不含 FFprobe。測試環境同時有其他工作，數字僅供參考。
- 內部初版在這段白球片產生 245 格橘球觀測與 56 格推估。檢查誤追後加入中心飽和色、周邊同色密度及連續兩格強證據要求，最終該片橘球觀測及推估均為 0 格。此片用過調參，不是獨立測試集。門檻也可能漏掉模糊、低飽和或只短暫出現的真橘球，尚無實拍橘球的 Precision、Recall 或 F1。請用不同實拍影片與獨立人工標註再驗收。
- 解壓下載 ZIP 後以 Linux Chromium 無頭測試本機服務、來源限制、取樣、四角、ROI、排除、分析、切換疊加、推估格、跳段與窄螢幕。尚未驗證 Safari、實機選檔、M4 長時間效能或私人影片。


## 2B.1 預覽與分析進度

`display.py` 分開處理預覽與取樣。依影格的矩陣及色階範圍轉換，標記為 HLG／PQ 時先取得 16 位元 RGB 工作資料。HLG 使用參考峰值 1000 nit 的近似 OOTF，PQ 使用 ST 2084，漫射白參照值 203 nit。已知的 BT.2020 或 P3 D65 原色會在直線光域轉至 sRGB，HDR 高光依 RGB 峰值計算共同增益再壓縮，輸出有 sRGB 標記的 8 位元 PNG。這是 SDR 顯示近似，無動態中繼資料或顯示器校正。未知轉換曲線不套用 HDR 映射，標記錯誤仍會影響畫面。辨識用色彩沿用 `orange.pixels`，手動取樣、偵測及 CRC 都不經預覽圖。

網頁分別顯示時間軸核對與逐格辨識的進度，最後匯出結果。分析執行緒最多保留一個最新快照供瀏覽器請求，每隔至少 1.5 秒更新一次。快照時間及觀測數依當時實測，與定期寫入的進度可能略有時間差。階段剩餘時間用該階段平均處理速度估計，未取得總格數時不顯示百分比。

新增合成 HLG／PQ HEVC Main10 MOV、全／有限範圍灰階、未知曲線、PNG 像素一致性、快照及顯示不影響取樣測試。Chromium 測試涵蓋原尺寸、色彩切換、核對時固定畫面與分析時更新快照。未使用私人影片或實機 Mac，尚未驗證 Safari 與 QuickTime 的色彩差異。上述 3,600 格基準屬於 2B，沒有當作 2B.1 的效能數字。
