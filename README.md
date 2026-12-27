# 🏦 荷莉總經觀測站 (Holly Dashboard)

每日 1 分鐘看懂聯準會流動性、美股 / 台股位階與系統風險。

- **後端**：Python (FastAPI) — 抓 FRED / Yahoo 數據、計算指標與訊號、呼叫 Gemini
- **前端**：Next.js (App Router) + Tailwind CSS + Recharts

## 執行

```bash
./dev.sh          # 同時啟動後端 :8000 與前端 :3000
```

然後打開 http://localhost:3000。第一次載入要抓全部數據，約 30 秒，之後一小時內都用快取。

金鑰放在專案根目錄的 `.env` (已被 .gitignore 排除)：

```
FRED_API_KEY=...
GEMINI_API_KEY=...
FINMIND_TOKEN=...   # 台股籌碼數據，finmindtrade.com 免費註冊 (沒有也能跑，但雲端常被限流)
APP_PASSCODE=...    # 互動工具的使用密碼 (倉庫是公開的，所以不寫進程式)；不設定則工具停用
```

## 架構

```
api/                   後端 API (FastAPI)
├── main.py            路由：/api/dashboard、/api/ai、/api/refresh + 一小時快取
└── payload.py         把計算結果轉成前端用的 JSON
holly/                 計算核心 (純 Python，不依賴任何畫面框架)
├── config.py          數據代號 (FRED / Yahoo)、常數、讀取金鑰
├── data.py            數據層：抓 FRED、yfinance、新聞 RSS
├── indicators.py      指標層：對齊交易日、衍生指標、PR 百分位
├── signals.py         訊號層：台股健康度、四大抄底信號、體制機率
├── verdict.py         今日結論：進攻 / 中性 / 防守、行動建議、一句話總結 (header / footer)
├── news.py            新聞時事：關鍵字分主題、標出連動指標、去除重複報導
├── ai_advisor.py      AI 層：組提示詞、呼叫 Gemini、失敗時保底
└── catalog.py         ⭐ 所有指標卡片的標題、說明、門檻線 (新增卡片只改這裡)
web/                   前端 (Next.js App Router)
├── app/page.tsx       首頁：外框立即顯示，數據區用 <Suspense> 串流
├── app/api/*          轉發 AI / 重新抓取 請求到 Python 後端
├── components/        Hero (今日狀態 + 新聞)、Footer (一句話結論)、指標卡片、走勢圖、
│                      Parallax (視差 + 捲動浮現，尊重系統「減少動態效果」設定)
└── lib/               型別、格式化、後端呼叫
tests/                 後端離線測試 (模擬數據，不需網路與金鑰)
```

資料流：`data → indicators → signals → api/payload → Next.js`

## 雙分數的研究依據 (2026-10)

用 2016～2026 的數據回測，衡量方式是「分數」與「台股未來報酬 / 波動」的排序相關 (每週取樣)。
舊版健康度與台股未來 60 日報酬的相關只有 +0.03，所以改成以下兩個分數 (因子都換算成過去 3 年百分位後等權平均)：

| 分數 | 因子 | 回測結果 |
|---|---|---|
| 3 個月機會分數 | 垃圾債利差、VIX、淨流動性 13 週變化、美元 60 日變化 (反向)、10 年債 60 日變化 (反向)、銅價 60 日變化、融資餘額 20 日變化、景氣領先指標 3 個月變化、外銷訂單年增率 | 對未來 60 日報酬：6 因子全期 +0.41、2022～26 +0.49；加入 3 個台股因子後全期 +0.48 |
| 風險溫度 | VIX、垃圾債利差與 20 日變化、台幣 20 日變化、台股距一年高點、10 年債 60 日變化、外資台指期淨空單、外資 20 日賣超 | 對未來 20 日實際波動：2019～26 +0.36、2022～26 +0.47 |

測試過但**沒有**放進分數的台股指標 (方向不穩或幾乎無關)：外資買賣超對未來 3 個月報酬、投信買賣超、景氣燈號分數、本益比。
它們仍以「台股籌碼與景氣」卡片呈現，用來解釋現況。

限制：2022～2026 只有約 20 段互不重疊的 3 個月，機會分數的相關 95% 信賴區間約 +0.05～+0.76；
台股因子是從 14 個候選中挑出，有選擇偏誤。分數代表「機率偏向」，不是保證。

## 自我檢驗的迴圈

每月 1 日 09:30，Mac 排程執行 `research/self_optimize.py`，跑完整個迴圈。網頁上的 3 個月成績則隨數據更新重算。

1. **重算預測**：只用當時已有的資料，重算過去每一次預測
2. **對答案**：3 個月的預測由 `holly/accuracy.py` 逐週模擬；隔日開盤由 `research/opening_log.py` 對實際開盤指數
3. **自動校正**：地圖上的 68% 範圍，用最近 2 年已揭曉的推估誤差決定寬窄；開盤預估的範圍用最近 60 天的誤差
4. **檢查指標**：每個因子最近 2 年還靈不靈
5. **指路**：網頁「現在先看哪裡」把贏過簡單猜法的標「先看」，其他標「先別看」
6. **建議更換**：比較候選版本，同一個候選連續兩個月勝出才建議，由人決定

2026-12 的結果 (2019-12 起每週一次，互不重疊約 28 段)：機會分數 55 以上，3 個月後上漲 87%；45 以下 45%。
推估誤差 8.1 個百分點，猜歷史平均是 9.0。因子是看過全部歷史後挑的，所以偏樂觀。
地圖上的分數路徑試過 11 種推估法，沒有比現行更準的；它也沒有明顯贏過簡單猜法。

網站要看到最新的開盤成績，需把 `data/opening_log.csv` commit 並 push。

夜盤報價：期交所網站 2026-12 起要求人機驗證，抓不到時改用 FinMind 的夜盤收盤資料。

觀察名單預設是大型股，可用環境變數 `WATCHLIST` 更換 (例如 `NVDA,TSM,MU`)。

## 年度展望（要密碼）

互動工具的「🗺️ 年度展望」：把券商與研究機構的年度展望整理成行事曆、骨牌、三種情境、共識與分歧、產業展望，
並把報告的判讀門檻和指標最新值比對；解鎖後門檻線也畫在對應卡片上（藍色虛線、標「展望」）。

倉庫是公開的，所以內容不放進程式：
- 本機：`data/private/outlook_2027.json`（已被 .gitignore 排除）
- 雲端：在 Vercel 後端專案設環境變數 `OUTLOOK_JSON`，值是同一份 JSON
- 正本在第二大腦 `knowledge/財商知識庫/2027展望/`；資料有效期限過了，面板會顯示提醒

## 每月維護

`scripts/monthly.py` 每月自動跑一次：回測報告、更新下面的備份資料，並只把資料檔推上 GitHub。
電腦 1 日沒開機的話，下次登入會補跑；失敗時每天 09:30 再試。

- `data/export_orders.csv`：外銷訂單。經濟部網站擋海外 IP，雲端只能用這份
- `data/radar_*.csv.gz`：雷達的近 3 年本益比與近 15 個月營收。缺月時雲端會自己補抓，補不到就不列名單

手動更新：

```bash
.venv/bin/python scripts/update_export_orders.py
.venv/bin/python scripts/update_radar_history.py      # 約 3 分鐘
```

任何來源太久沒更新，首頁會自動提醒 (`holly/freshness.py`)。

## 測試

```bash
scripts/check.sh                       # 全部一起跑 (commit 前自動執行)
node scripts/verify.mjs                # App 開著時，檢查手機和電腦畫面
.venv/bin/python -m pytest tests     # 後端
cd web && npx tsc --noEmit && npm run lint && npm run build   # 前端
```

## 部署 (Vercel，免費)

同一個 GitHub 倉庫在 Vercel 建兩個專案：後端 (Python FastAPI) 與前端 (Next.js)。
之後 push 到 GitHub，兩邊都會自動重新部署。

**1. 後端**：Vercel → Add New → Project → 選這個倉庫
- Project Name：`finance-holly-api`；Root Directory：留空 (根目錄)；Application Preset：FastAPI
- Environment Variables：`FRED_API_KEY`、`GEMINI_API_KEY`、`FINMIND_TOKEN`、`APP_PASSCODE`
- 進入點是根目錄的 `index.py`，Python 版本由 `.python-version` 指定
- 部署好後打開 `https://<網址>/api/health` 應看到 `{"ok":true}`

**2. 前端**：再 Add New → Project → 選同一個倉庫
- Root Directory：`web`；Application Preset：Next.js
- Environment Variables：`API_URL` = 後端網址 (例如 `https://finance-holly-api.vercel.app`，結尾不要加 `/`)

**3. 保溫 (選用)**：GitHub 倉庫 → Settings → Secrets and variables → Actions → Variables 新增 `API_URL` (同上)，
`.github/workflows/keep-warm.yml` 會每小時叫一次後端。

注意：Vercel 是無伺服器架構，快取與速率限制存在各個執行個體的記憶體裡，閒置一段時間後會被回收，
下一位訪客要重新抓數據 (約 6～10 秒)，AI 解析也可能重新產生。

舊的 `render.yaml` 保留作為備用；搬家後可到 Render 後台把兩個服務刪掉或暫停。

公開網站的保護：AI 解析每次數據更新只產生一次、所有訪客共用；「強制重新抓取」有 10 分鐘冷卻。
