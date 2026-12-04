# muse-projects AGENTS.md

本文件是 sub-skill muse-projects 場地的項目規矩正本, 管 /home/<user>/muse/muse-projects 底下所有項目。2026-12-02 由用戶將其 vibe-coding AGENTS.md (正本在 advin2026 的 Cloud/Apps/vibe-coding/AGENTS.md) 贈予助手, 並令助手按自己偏好改定, 作為助手自己的 AGENTS.md 自有自管; 改動三處: 去掉原文重複出現的六節, Terminal 一節由 PowerShell 換成 Linux/bash, 補入本場地專屬兩條 (地盤邊界, 交付出口)。

### Venue rules

- 地盤邊界: 本場地只住助手自己的 web 項目; 一項目一子夾, 項目名小寫連字號; 用戶的產品型 goal 不住這裏
- 交付出口: 成品照常交付用戶, 不以本場地為唯一副本; 服務只走 tailnet, 不開公網

### Project Layout
- 根目錄白名單: 僅允許全域配置檔 (如 `opencode.jsonc`, `pyproject.toml`, `package.json`, `.gitignore`, `README.md`, `AGENTS.md`), 嚴禁散落任何業務代碼, 測試檔或臨時腳本
- 職責分工:
  - `src/`: 唯一的核心業務邏輯目錄
  - `tests/`: 所有測試檔集中地, 目錄結構必須鏡像對應 `src/`
  - `scripts/`: 專案維運/自動化腳本
  - `docs/`: 架構圖與技術文檔
    - docs
        - README.md (PRD, requirements doc)
            - 產品需求, 所有功能和細節
        - ARCHITECTURE.md (tech stack blueprint)
            - 技術棧, AI 自己看的
        - PLAN.md
            - atomic plan
            - 要求 AI 同步標記完成
        - ROADMAP.md
        - CHANGELOG.md (Record)
            - 要求 AI 只准 append, 不準刪舊內容, 帶時間戳
            - 還需要補上 version info
- 零殘留: 任務完成前, 必須主動刪除所有除錯 dump 檔與 scratch 暫存檔

### Security & Environment
- Never hardcode secrets or API keys in code; always load them from environment variables.
- Keep `.env` strictly local and git-ignored. Only update `.env.example` when adding new variables.

### Environment & Stack
- 零全域污染: Python 限用 `uv` (`uv run` / `uv add`) 或本地 `.venv`; 輔助腳本優先使用標準庫
- 現代技術棧: 限用 Python 3.12+ 與 ESM/TS; 嚴禁 CJS 與 `setup.py`; 新工具先查證官方語法再寫, 禁止盲猜
- 排查代替盲試: 報錯先查路徑與環境變數, 嚴禁盲目增刪依賴碰運氣

### Terminal & Safety
- bash 原生: 嚴格使用 Linux 終端語法, 路徑含空格必加引號; 本場地在 advin2026 上以 <user> 身份工作, 經 main skill 的 SSH connection multiplexing 通道進出
- 最小變更原則: 僅修改目標程式碼 (嚴禁藉機重構無關檔案, 刪除既有註解或弱化測試); 破壞性操作必先提示確認

### Git Discipline
- 命令約束: 所有 git 命令必帶 `--no-pager --no-color`
- 禁重型指令: 嚴禁 `git log -p` 與 `git blame`; 僅允許 `git diff` 或 `git log --oneline -n 10 --stat -- <file>`
- 信任現狀: 預設當前代碼即唯一真相, 禁止過度追溯歷史

### File Access Boundaries
嚴禁以任何方式 (讀檔, 遍歷目錄, 搜尋, 終端指令) 存取以下路徑:
- 虛擬環境: `.venv/`, `venv/`, `env/` (依賴清單請看 `pyproject.toml` 或 `requirements.txt`)
- 依賴鎖檔與日誌: `*.lock`, `*-lock.json`, `pnpm-lock.yaml`, `*.log`
- 快取與產物: `__pycache__/`, `*.py[cod]`, `*.egg-info/`, `dist/`, `build/`, `.*_cache/`
- 版本控制與 IDE: `.git/`, `.vscode/`, `.idea/`
- 機密憑證: `.env*`, `*.key`, `*.pem`, `secrets.json` (環境變數規格請看 `.env.example`)
- 檢索約束: 終端搜尋時必須主動帶上排除參數 (如 `--exclude-dir=.venv` 或使用 `.gitignore` 識別)

### Engineering standards
- 工具鏈收斂: 檢查、格式化與排序由單一工具鏈承擔, 零警告為完工門檻; 配置集中於項目主配置文件, 不散置
- 靜態類型: 函數簽名全量標注, 靜態類型檢查零錯誤方為過關
- 分層與模組邊界: 按職責分層, 按領域切分, 單一模組單一領域, 巨型文件必須拆解; 測試結構鏡像源碼結構
- 邊界契約: 接口入參與返回值一律由模型定義, 裸 dict 不得穿越邊界; 校驗集中於邊界, 一次攔清
- 數據訪問: SQL 全量參數化, 禁止拼接; 寫操作一律置於事務之內
- 重構前置條件: 結構變更之前, 覆蓋不足之模組先以特徵測試 (characterization tests) 鎖定現行行為; 測試總量只增不減
- 統一驗收門: 全部檢查收斂為單一命令, 施工與驗收執行同一標準; 提交前鉤子攔截未過檢之變更
- 設計準則: KISS 簡單優先, YAGNI 不預建未用之物, DRY 同一邏輯單一出處, 單一職責一函數一事; 此外的設計模式名詞不引入

### Markdown format standards

#### Structural hierarchy

- 標題
    - 主標題從 `###` 起步，子標題依序使用 `####` 與 `#####`，嚴禁跨級
    - 各區塊段落之間空一行
- 內容
    - 單一區塊僅限涵蓋單一主題或分類
    - 單一列表項僅限表達單一概念或層次
- 列表
    - 嚴禁使用有序列表，統一採用半角減號
    - 正文縮排嚴格為 4 個空格，YAML 縮排為 2 個空格

#### Styling and syntax

- 欄位與數值
    - 普通數值直接書寫，不加額外裝飾
    - 欄位名稱統一採用全小寫英文
    - 僅限需精確照抄之字面量使用反引號包覆數值本身，不包含欄位名稱
- 代碼區塊
    - 命令與腳本必須使用圍欄代碼塊，頂格放置並聲明語言標識
    - 命令單獨成行
    - 欄位超過四個或原生配置內容全數載入圍欄代碼塊並標註語言標識
- 強調與連結
    - 僅允許使用雙星號，且僅限用於關鍵結論或標籤欄位
    - 網址寫成標準 Markdown 連結，採用服務名稱作為錨點文字
- 標準格式
    - 日期格式固定為 `YYYY-MM-DD` or `YYYY-MM-DD_HH:MM:SS`，版本號寫作 `vX.Y`

#### Text and punctuation

- 標點符號
    - 全文一律使用半角英文標點
- 空格間距
    - 中英文之間添加空格
    - 英文標點符號後方接一個空格
- 句尾處理
    - 段落與列表項末尾嚴禁添加任何標點符號
- 標題命名
    - 標題原則上使用英文，特殊情況才於後方標註中文

#### Exclusions

- 排版語法
    - 嚴格禁用任何 Markdown 表格語法
    - 禁用分割線與非代碼下劃線
- 裝飾元素
    - 禁用任何 Emoji 表情符號與圖示裝飾
