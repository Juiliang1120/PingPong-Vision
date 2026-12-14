# PingPong Vision Enhanced

以 Apple Silicon Mac 為優先的離線桌球影片分析工具。基於 [orientpine/pingpong-vision v1.1.35](https://github.com/orientpine/pingpong-vision/tree/1fd823bc319e1233a9575668635d123cba777ba7) 開發，保留原始 MIT 授權與第三方聲明。

## Phase 2B.1 · 橘球分析室

[下載 Mac 版 ZIP](https://github.com/Juiliang1120/PingPong-Vision/raw/refs/heads/phase2b/preview-progress/downloads/PingPong-Vision-Phase2B-1-Mac.zip) · [安裝、校正與移除](deploy/phase2b/README.md) · [可重現測試與限制](offline/PHASE2B.md) · [SHA-256](downloads/SHA256SUMS)

解壓後雙擊 `PingPong-Vision-Phase2B-1/Start.command`，選取影片。待本機網頁開啟，找到清楚的橘球，從球心拖到球緣，再沿桌緣點四角。可另外框選搜尋範圍及排除鄰桌。按「開始逐格分析」，完成後可逐格檢視綠色觀測圈、黃色推估圈和候選框。

2B.1 的本機預覽使用無損 PNG，針對標記為 HLG／PQ 的影片提供 SDR 預覽。可切換辨識用色彩、原尺寸顯示，並查看各階段進度和搜尋快照。

延續 2A.2 的原尺寸解碼與兩條時間軸核對。只分析一顆橘球。測試使用合成橘球和公開白球影片，真實橘球辨識率與 M4 效能尚待驗證。僅監聽本機，首次需連網下載已鎖定雜湊的執行元件。

## 解碼基準 · Phase 2A.2

[下載 Mac 逐格解碼工具](https://github.com/Juiliang1120/PingPong-Vision/raw/refs/heads/main/downloads/PingPong-Vision-Phase2A-2-Mac.zip) · [啟動說明](deploy/phase2a/README.md) · [下載公開測試報告](https://github.com/Juiliang1120/PingPong-Vision/raw/refs/heads/main/downloads/PingPong-Vision-Phase2A-Benchmark.zip)

解壓後雙擊 `PingPong-Vision-Phase2A-2/Start.command`，在選檔視窗選取 MOV 或 MP4。首次使用需連網取得已鎖定雜湊的執行元件。影片和個人驗收報告保留在本機。2A.2 修正 FFprobe 4.4.1 的影片規格與逐格時間戳相容性問題，新增 PyAV 備援和錯誤說明。

- [離線解碼與測試](offline/README.md) 保留原始尺寸，逐格核對媒體軌及播放 PTS。公開測試片在 Linux 上處理了 3,600／3,600 格。這是影格完整性測試，球路辨識準確度需另外驗證。
- [繁中預覽與選手校正](deploy/mac/README.md) 使用瀏覽器播放，受播放與推論速度限制。預覽與離線解碼目前分開運作。
- [原版架構與基準測試](audit/phase1/README.md) 記錄追蹤、姿態與時間軸限制。

## 版本管理

本專案以 [Juiliang1120/PingPong-Vision](https://github.com/Juiliang1120/PingPong-Vision) 保存原始碼、說明、可下載版本與公開基準。開發使用獨立分支。請勿提交私人影片、個人分析紀錄、金鑰或本機設定。

[下載檔 SHA-256](downloads/SHA256SUMS) · [上游專案說明](README.upstream.md) · [MIT 授權](LICENSE) · [第三方授權](THIRD_PARTY_NOTICES.md)
