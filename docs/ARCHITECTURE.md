# Architecture

單文件 src/bailian-asr-adapter.py, 兩層:

- SHELL (對 OpenWhisper 的一面): parse_multipart 解析 multipart 上傳, Handler 提供
  POST /v1/audio/transcriptions 與 GET /v1/models, 純 http.server
- DRIVER (對百煉的一面): transcribe_native 一個函數, 把音頻包成 data URI, 按
  DashScope 原生協議 POST /api/v1/services/aigc/multimodal-generation/generation,
  從回應的 output.text 取轉寫文字 (回應形狀不同時退到 choices 內容拼接)

## 為何兩個模型名分開

- APP_MODEL = qwen3-asr-flash: 對 OpenWhisper 自稱的名字。OpenWhisper 那邊的設置
  (端點, 模型名) 從 v1 時代起就是這個, 適配器保住這個名字, 應用側永遠不用改設置,
  GET /v1/models 的校驗也過得去
- BACKEND_MODEL = qwen-audio-3.1-asr-flash: 背後真打的模型。只有它出現在發往
  DashScope 的請求 payload 裏

應用看到的名字與真實後端解耦: 日後再換後端模型, 只改 BACKEND_MODEL 一行,
OpenWhisper 側零改動。

## key 外置

load_api_key() 在啟動時解析一次: 環境變量 DASHSCOPE_API_KEY 優先, 其次腳本同目錄
的 .env 文件裏的 DASHSCOPE_API_KEY 一行。兩處都沒有, 主程序打印錯誤並以退出碼 1
結束, 不帶病運行。.env 被 .gitignore 排除, 永不入倉。
