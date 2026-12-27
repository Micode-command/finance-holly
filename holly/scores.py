"""台股雙分數：3 個月機會分數 + 風險溫度。純 pandas，不依賴畫面。

方法 (2026-10 用 2016~2026 數據研究決定)：
- 每個因子換算成「今天的值在過去 3 年排第幾」(百分位，只用過去資料，不偷看未來)
- 依方向翻轉後等權平均，再做指數平滑，避免分數天天大跳
- 回測 (排序相關，週取樣)：
  機會分數 vs 台股未來 60 日報酬：原 6 因子全期 +0.41、2022~26 +0.49 (95% 信賴區間約 +0.05~+0.76)；
  加入 3 個台股因子後全期 +0.48。舊版健康度只有 +0.03。
  風險溫度 vs 未來 20 日實際波動：原 6 因子 2019~26 +0.26；加入外資期貨與現貨後 +0.36 (2022~26 +0.47)。
- 等權重比「依歷史相關係數調權重」在樣本外更好 (避免過度擬合)，所以全部等權。
"""
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

WINDOW = 756        # 百分位的回看期：約 3 年交易日
MIN_PERIODS = 252   # 至少 1 年歷史才計算
OPP_SMOOTH = 10     # 機會分數平滑天數
RISK_SMOOTH = 5     # 風險溫度平滑天數
HORIZON = 60        # 機會分數對應的未來期間：60 個交易日 ≈ 3 個月
BUCKETS = [0, 30, 45, 55, 70, 100]


@dataclass(frozen=True)
class Factor:
    key: str
    label: str
    sign: int            # +1：數值越高分數越高；-1：越低分數越高
    build: object        # (df) -> Series
    why: str             # 白話說明為什麼這個因子有用
    fmt: object          # (value) -> 顯示文字


def _col(name):
    return lambda df: df[name] if name in df.columns else None


def _pct_change(name, n):
    return lambda df: df[name].pct_change(n) * 100 if name in df.columns else None


def _diff(name, n):
    return lambda df: df[name].diff(n) if name in df.columns else None


def _drawdown(df):
    if "TAIEX" not in df.columns:
        return None
    tw = df["TAIEX"]
    return -(tw / tw.rolling(252).max() - 1) * 100


OPPORTUNITY = [
    Factor("hy_level", "垃圾債利差", +1, _col("High_Yield_Spread"),
           "利差高代表信用市場害怕，歷史上往往是 3 個月後的好買點", lambda v: f"{v:.2f}%"),
    Factor("vix_level", "VIX 恐慌指數", +1, _col("VIX"),
           "恐慌越深，之後反彈的機率越高 (別人恐懼時貪婪)", lambda v: f"{v:.1f}"),
    Factor("net_liq", "淨流動性 13 週變化", +1, _pct_change("Net_Liquidity", 63),
           "Fed 與財政部放水越多，股市越有資金推升", lambda v: f"{v:+.1f}%"),
    Factor("dxy", "美元指數 60 日變化", -1, _pct_change("DXY", 60),
           "美元轉強時資金回流美國，台股等新興市場容易失血", lambda v: f"{v:+.1f}%"),
    Factor("dgs10", "10 年美債 60 日變化", -1, _diff("DGS10", 60),
           "長天期利率快速上升會壓縮股票估值", lambda v: f"{v:+.2f} 百分點"),
    Factor("copper", "銅價 60 日變化", +1, _pct_change("Copper", 60),
           "銅價上漲代表實體需求轉好 (銅博士)", lambda v: f"{v:+.1f}%"),
    Factor("margin", "融資餘額 20 日變化", +1, _col("TW_Margin_Chg20"),
           "散戶加碼融資代表市場情緒與動能轉強，歷史上 3 個月後偏多", lambda v: f"{v:+.1f}%"),
    Factor("ndc_leading", "景氣領先指標 3 個月變化", +1, _col("TW_NDC_Leading_Chg3"),
           "國發會領先指標走升，台灣景氣在未來幾個月偏好", lambda v: f"{v:+.2f}"),
    Factor("export_orders", "外銷訂單年增率", +1, _col("TW_Export_YoY"),
           "接單成長代表未來出貨與企業獲利成長，電子股尤其受惠", lambda v: f"{v:+.1f}%"),
]

RISK = [
    Factor("vix_level", "VIX 恐慌指數", +1, _col("VIX"),
           "選擇權市場的避險需求，越高代表越恐慌", lambda v: f"{v:.1f}"),
    Factor("hy_level", "垃圾債利差", +1, _col("High_Yield_Spread"),
           "信用市場要求的風險補償，越高越緊張", lambda v: f"{v:.2f}%"),
    Factor("hy_change", "垃圾債利差 20 日變化", +1, _diff("High_Yield_Spread", 20),
           "利差快速擴大 = 銀行開始收緊銀根", lambda v: f"{v:+.2f} 百分點"),
    Factor("twd", "台幣 20 日變化", +1, _pct_change("USDTWD", 20),
           "美元兌台幣上升 = 台幣貶值 = 外資在賣台股匯出", lambda v: f"{v:+.2f}%"),
    Factor("drawdown", "台股距一年高點", +1, _drawdown,
           "從高點跌得越深，市場越動盪", lambda v: f"-{v:.1f}%"),
    Factor("dgs10", "10 年美債 60 日變化", +1, _diff("DGS10", 60),
           "利率急升常伴隨股市大幅波動", lambda v: f"{v:+.2f} 百分點"),
    Factor("fut_short", "外資台指期淨未平倉", -1, _col("TW_Fut_Foreign_OI"),
           "外資用期貨放空越多 (負越多)，台股接下來越容易大幅震盪", lambda v: f"{v:+,.0f} 口"),
    Factor("foreign_sell", "外資 20 日累計買賣超", -1, _col("TW_Foreign_Net_20D"),
           "外資連續大賣時，台股短期波動明顯放大", lambda v: f"{v:+,.0f} 億"),
]


def _pct_rank(s):
    return s.rolling(WINDOW, min_periods=MIN_PERIODS).rank(pct=True)


def composite(df, factors, smooth):
    """回傳 (分數歷史 Series 0~100, 各因子最新明細 list)。可用因子少於 3 個時回傳 (None, [])。"""
    parts, details = [], []
    for f in factors:
        s = f.build(df)
        if s is None or s.dropna().empty:
            continue
        p = _pct_rank(s)
        oriented = p if f.sign > 0 else 1 - p
        parts.append(oriented)
        latest_raw, latest_pct = s.dropna(), oriented.dropna()
        if not latest_raw.empty and not latest_pct.empty:
            details.append({
                "key": f.key, "label": f.label, "value": f.fmt(float(latest_raw.iloc[-1])),
                "score": round(float(latest_pct.iloc[-1]) * 100), "why": f.why,
            })
    if len(parts) < 3:
        return None, []
    # 每天用「當天有值的因子」平均 (等權)，早期資料不足的因子自動略過
    score = pd.concat(parts, axis=1).mean(axis=1, skipna=True) * 100
    return score.ewm(span=smooth).mean(), details


def bucket_label(x):
    for lo, hi in zip(BUCKETS, BUCKETS[1:]):
        if x < hi or hi == BUCKETS[-1]:
            return lo, hi


def historical_odds(score, price):
    """目前分數所在區間，歷史上 60 個交易日後的表現 (上漲機率、平均報酬、樣本數)"""
    fwd = price.shift(-HORIZON) / price - 1
    lo, hi = bucket_label(score.iloc[-1])
    mask = (score >= lo) & (score < hi if hi < 100 else score <= hi) & fwd.notna()
    n = int(mask.sum())
    if n < 20:
        return None
    return {"range": f"{lo}-{hi}", "upProb": round(float((fwd[mask] > 0).mean()) * 100),
            "avgReturn": round(float(fwd[mask].mean()) * 100, 1), "days": n,
            "baseUpProb": round(float((fwd.dropna() > 0).mean()) * 100)}


# 未來 3 個月的推估：分數有「往長期平均回歸」的傾向，用歷史資料估每個天期的回歸係數。
# 範圍用「過去 2 年、當時真的猜過又已經有結果」的誤差取 68% 分位數，所以畫面寫 68% 就要接近 68%。
# 2026-12 回測 (挑選期到 2024-11)：11 種推估法中，現行的平均回歸在 63 天的誤差最小，所以中線沒有換；
# 範圍以前乘 1.6 倍，63 天實際蓋住約 85%，改成這個做法後挑選期約 65~69%。
PROJECTION_STEPS = (5, 10, 21, 42, 63)
MIN_TRAIN = 400           # 至少這麼多天的分數才推估
BAND_WINDOW, BAND_MIN = 504, 120
BAND_LEVEL = 0.68


def walk_forward(score, h):
    """每一天只用當天以前的資料，推估 h 個交易日後的分數。回傳跟 score 同長度的 Series。"""
    v = score.to_numpy(float)
    n = len(v)
    out = np.full(n, np.nan)
    if n <= h:
        return pd.Series(out, score.index)
    mu = np.cumsum(v) / np.arange(1, n + 1)
    x, y = v[:-h], v[h:]                       # 第 j 對要到第 j+h 天才知道結果
    sx, sy, sxy, sxx = (np.cumsum(a) for a in (x, y, x * y, x * x))
    k = np.arange(1, n - h + 1)
    m = mu[h:]
    cov = sxy - m * (sx + sy) + k * m * m
    var = sxx - 2 * m * sx + k * m * m
    phi = np.divide(cov, var, out=np.zeros_like(cov), where=var > 1e-9)
    out[h:] = m + phi * (v[h:] - m)
    out[:MIN_TRAIN] = np.nan
    return pd.Series(out, score.index)


def walk_forward_band(score, mid, h):
    """每一天當時已經知道結果的推估誤差，取 68% 分位數當範圍的一半。"""
    known = (score - mid.shift(h)).abs()       # 今天才揭曉的，是 h 天前那次推估的誤差
    return known.rolling(BAND_WINDOW, min_periods=BAND_MIN).quantile(BAND_LEVEL)


def project(score, steps=PROJECTION_STEPS):
    """回傳 [[交易日數, 中位推估, 下緣, 上緣], ...]，起點是今天。資料不夠算範圍時回傳 []。"""
    s = score.dropna()
    if len(s) < MIN_TRAIN + max(steps) + BAND_MIN:
        return []
    now = float(s.iloc[-1])
    out = [[0, round(now, 1), round(now, 1), round(now, 1)]]
    for h in steps:
        mids = walk_forward(s, h)
        mid, band = float(mids.iloc[-1]), float(walk_forward_band(s, mids, h).iloc[-1])
        out.append([h, round(mid, 1), round(max(0.0, mid - band), 1), round(min(100.0, mid + band), 1)])
    return out


@dataclass
class MarketScores:
    opportunity: int
    risk: int
    opportunity_change_5d: int        # 一週前到現在的變化
    risk_change_5d: int
    opportunity_details: list = field(default_factory=list)
    risk_details: list = field(default_factory=list)
    odds: dict = None                 # historical_odds 的結果
    history: list = field(default_factory=list)   # [[日期, 機會, 風險], ...] 近 1 年，給走勢圖
    projection: dict = field(default_factory=dict)  # {"opportunity": [[交易日數, 中, 低, 高]...], "risk": [...]}


def market_scores(df):
    opp, opp_details = composite(df, OPPORTUNITY, OPP_SMOOTH)
    risk, risk_details = composite(df, RISK, RISK_SMOOTH)
    if opp is None or risk is None:
        return None
    opp, risk = opp.dropna(), risk.dropna()
    both = pd.concat([opp.rename("o"), risk.rename("r")], axis=1).dropna()
    recent = both[both.index >= both.index[-1] - pd.DateOffset(years=1)]
    return MarketScores(
        opportunity=round(float(opp.iloc[-1])),
        risk=round(float(risk.iloc[-1])),
        opportunity_change_5d=round(float(opp.iloc[-1] - opp.iloc[-6])) if len(opp) > 5 else 0,
        risk_change_5d=round(float(risk.iloc[-1] - risk.iloc[-6])) if len(risk) > 5 else 0,
        opportunity_details=opp_details,
        risk_details=risk_details,
        odds=historical_odds(opp, df["TAIEX"]) if "TAIEX" in df.columns else None,
        history=[[d.strftime("%Y-%m-%d"), round(float(o), 1), round(float(r), 1)] for d, (o, r) in recent.iterrows()],
        projection={"opportunity": project(opp), "risk": project(risk)},
    )
