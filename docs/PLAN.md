# Plan

## 現行狀態

- 代碼就緒, 待部署 (2026-12-03): 單驅動版 1.0.0 已建項目, 單元測試全綠
- PC01 上現行跑的仍是 v1 (雙協議之前的老形狀, 只打 qwen3-asr-flash)

## 部署 (一次做完)

- 把 src/bailian-asr-adapter.py 覆蓋 PC01 同步夾的同名文件
  (G:\Cloud\Apps\open-whisper-script\bailian-asr-adapter.py)
- 同夾放入 .env (一行 DASHSCOPE_API_KEY=<key>, 值即現行 v1 文件裏的那把百煉 key, 搬家不換值)
- bat, 開機啟動, OpenWhisper 設置一律不動; 同步到位後 PC01 下次開機即跑新版
- 驗收: 開機後查 8765 端口在聽, OpenWhisper 聽寫一句出字正確

## 背景一句

- 老模型 qwen3-asr-flash 將於 2027-03-01 下線, 本項目是它的替換落地;
  預案與裁定正本在 goal openwhisper-asr (gm 台帳), 本文件只記項目側狀態
