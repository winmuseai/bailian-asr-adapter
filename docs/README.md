# bailian-asr-adapter

OpenWhisper 的阿里云百炼 ASR 適配器: 單文件, 純 Python stdlib, 零依賴。

OpenWhisper 只支持 OpenAI 形狀的轉寫接口, 百煉新模型 qwen-audio-3.1-asr-flash 只走
DashScope 原生協議, 兩邊對不上。這個適配器夾在中間: 對 OpenWhisper 自稱
qwen3-asr-flash, 收 OpenAI 形狀的 POST /v1/audio/transcriptions, 背後轉成原生協議
打 qwen-audio-3.1-asr-flash, 把轉寫文字包回 {"text": ...} 交還。

## 怎麼跑

```bash
python3 src/bailian-asr-adapter.py
```

起來後聽 127.0.0.1:8765。沒有 key 就啟動不了 (見下), 會打印錯誤直接退出。

## key 放哪

代碼裏不寫 key。啟動時按順序找, 先命中先用:

- 環境變量 DASHSCOPE_API_KEY
- 腳本同目錄的 .env 文件裏的一行 DASHSCOPE_API_KEY=<key> (空行與 # 註釋行忽略, 值兩側的引號會被去掉)

## 部署到 PC01 的形狀

- 部署位置: PC01 的同步夾 G:\Cloud\Apps\open-whisper-script\ (與 muse-bailian-asr.bat 同夾)
- 落地兩個文件: bailian-asr-adapter.py 覆蓋同名舊文件, .env (含 DASHSCOPE_API_KEY 一行) 放同夾
- bat 與開機啟動不動: bat 本來就啟這個文件名, 同步到位後下次開機自動跑新版
- OpenWhisper 設置不動: Endpoint http://127.0.0.1:8765/v1, Model 填 qwen3-asr-flash,
  API Key 欄留空
