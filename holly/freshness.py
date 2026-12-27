"""資料過期檢查：每個來源超過「正常公布間隔」還沒有新數據，就在首頁提醒，避免拿舊數據當新的看。"""
import pandas as pd

# 天數從「資料日期」算起，已含正常的公布落後與連假
LIMITS = {
    # 日資料
    **{c: 10 for c in ("SPY", "SOX", "SMH", "VIX", "DXY", "USDTWD", "Brent", "Gold", "Copper", "ON_RRP", "SOFR",
                       "DGS2", "DGS10", "DGS30", "High_Yield_Spread")},
    **{c: 16 for c in ("TAIEX", "TW_Foreign_Net_20D", "TW_Trust_Net_20D", "TW_Margin", "TW_Fut_Foreign_OI", "TW_PE_TSMC")},  # 農曆年
    **{c: 18 for c in ("Total_Assets", "TGA_Account", "Reserve_Balances")},                     # 每週
    **{c: 40 for c in ("TW_NDC_Score", "TW_NDC_Leading_Chg3", "TW_Export_YoY")},                # 每月 1 日採用
    **{c: 100 for c in ("CPI", "Core_PCE", "Unemployment_Rate")},                               # 月資料
    **{c: 290 for c in ("Corp_Equities", "US_GDP")},                                            # 季資料
}
LABELS = {
    "TW_Export_YoY": "外銷訂單", "TW_NDC_Score": "景氣燈號", "TW_NDC_Leading_Chg3": "景氣領先指標", "TW_Margin": "融資餘額",
    "TW_Fut_Foreign_OI": "外資台指期", "TW_Foreign_Net_20D": "外資買賣超", "TW_Trust_Net_20D": "投信買賣超", "TW_PE_TSMC": "台積電本益比",
    "TAIEX": "台股加權", "USDTWD": "美元兌台幣", "Total_Assets": "聯準會總資產", "TGA_Account": "財政部帳戶", "Reserve_Balances": "銀行準備金",
    "High_Yield_Spread": "垃圾債利差", "Unemployment_Rate": "失業率", "Core_PCE": "核心 PCE", "US_GDP": "美國 GDP", "Corp_Equities": "企業股權市值",
}


def stale_sources(obs_dates, today=None):
    today = pd.Timestamp(today) if today is not None else pd.Timestamp.now().normalize()
    out = []
    for column, limit in LIMITS.items():
        last = obs_dates.get(column)
        if last is not None and (today - last).days > limit:
            out.append({"id": column, "label": LABELS.get(column, column), "lastDate": last.strftime("%Y-%m-%d"), "days": (today - last).days})
    return out
