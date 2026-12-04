# Changelog

## 1.0.2 - 2026-12-04

- key 加載統一為 .env 格式 (與姊妹項目 tr-openrouter-goldendict-ng 一致):
  key 只認腳本同目錄 .env 文件裏的 DASHSCOPE_API_KEY 一行 (stdlib 解析,
  空行與 # 註釋行忽略, 值兩側引號去除); 不讀環境變量, 無第二來源;
  廢除 bailian_api_key.txt 裸值文件; .env 缺失或無此行時, 啟動錯誤
  信息寫明 .env 文件路徑

## 1.0.1 - 2026-12-03

- 修復 AGY 代碼審查 (v1.0.0) 的全部 blocker 與 should-fix:
  空轉寫 (output.text 為空字串) 不再跌落回退解析引發 500, 直接回空字串;
  multipart 改用 stdlib email.parser.BytesParser 解析, 音頻尾字節恰為
  b'--' 不再損壞, part 標頭大小寫不敏感且保留 filename 與 content-type;
  回應回退解析全程防護 (choices 缺失, content 為 None 或含非 dict 項),
  形狀不符拋專用異常回 502
- 格式判定收斂為單一函數 (未知擴展名一律默認 wav, .wave 映射 wav),
  WAV 採樣率改用 stdlib wave 模塊解析, 失敗回 16000
- 上傳本地攔截: Content-Length 缺失回 411, 非法或負數回 400, 超過
  20 MB 回 413, 實讀長度不符回 400, 空音頻回 400
- 路由先去掉 query string 再比對; 錯誤路徑一律打 stderr 日誌, 上游
  URLError 回 502, TimeoutError 回 504; 成功回應移出 try 並專門捕
  客戶端斷開; HTTPError 句柄改用 with 讀取
- key 文件改以 utf-8-sig 讀取 (容忍 BOM), 啟動時驗證為單行可打印
  ASCII 無空白, 讀取或解碼錯誤明確報出
- 本地監聽加 Host 校验: 只接受本機 loopback 名加本服務端口, 其餘 403

## 1.0.0 - 2026-12-03

- 由 v2 雙驅動精簡為新模型單驅動: 只保留 DashScope 原生驅動打
  qwen-audio-3.1-asr-flash; 刪去 OpenAI 兼容驅動 (qwen3-asr-flash), DISPATCH 表,
  MODELS 列表與 ACTIVE_MODEL 開關
- API key 改外置: 環境變量 DASHSCOPE_API_KEY 或同目錄 bailian_api_key.txt,
  代碼裏不再有 key 欄位; 無 key 時啟動即報錯退出
- 對 OpenWhisper 自稱的名字保持 qwen3-asr-flash (APP_MODEL), 應用側設置零改動
