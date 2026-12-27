"""預測成績單：站在過去每一週，只用當時的資料預測 3 個月後，再跟實際結果比。純計算，不連網。

網頁和每月回測報告 (research/self_optimize.py) 共用這裡，兩邊的數字才會一致。
"""
import numpy as np
import pandas as pd

from holly.scores import (HORIZON, OPP_SMOOTH, OPPORTUNITY, RISK, RISK_SMOOTH, _pct_rank, composite, walk_forward,
                          walk_forward_band)

STEP = 5                  # 每週取一次
PATH_HORIZON = 63         # 跟風險地圖的終點一致
MIN_HISTORY = 504         # 至少 2 年分數才開始預測大盤
RECENT_YEARS = 2
WORKS = 0.10               # 排序相關至少這麼多才算有用；反向超過這個數字算失靈
BETTER = 0.95              # 誤差至少比最好的笨方法小 5% 才算有用
GROUPS = [("低分 (45 以下)", 0, 45), ("中間 (45～55)", 45, 55), ("高分 (55 以上)", 55, 100.01)]


def _r(x, digits=1):
    return None if x is None or pd.isna(x) else round(float(x), digits)


def path_accuracy(score, h=PATH_HORIZON, since=None):
    """分數路徑：推估誤差、兩個笨方法的誤差、實際落在範圍內的比例。"""
    s = score.dropna()
    mid = walk_forward(s, h)
    t = pd.DataFrame({"actual": s.shift(-h), "mid": mid, "stay": s, "mean": s.expanding().mean(),
                      "band": walk_forward_band(s, mid, h)}).dropna().iloc[::STEP]
    if since is not None:
        t = t[t.index >= since]
    if t.empty:
        return None
    err = lambda c: (t[c] - t.actual).abs()
    return {"model": _r(err("mid").mean()), "stay": _r(err("stay").mean()), "mean": _r(err("mean").mean()),
            "coverage": _r((err("mid") <= t.band).mean() * 100, 0), "weeks": len(t), "independent": max(1, len(t) * STEP // h)}


def market_backtest(score, price, h=HORIZON):
    """用機會分數推估 h 天後的台股報酬 (%)。每一列是當時做的一次預測，只用當時已知結果的日子估算。"""
    d = pd.DataFrame({"s": score, "y": (price.shift(-h) / price - 1) * 100}).dropna(subset=["s"])
    x, y = d.s.to_numpy(float), d.y.to_numpy(float)
    rows = []
    for i in range(MIN_HISTORY, len(d) - h, STEP):
        if np.isnan(y[i]):
            continue
        a, b = x[:i - h + 1], y[:i - h + 1]
        ok = ~np.isnan(b)
        slope, base = np.polyfit(a[ok], b[ok], 1)
        rows.append((d.index[i], x[i], y[i], slope * x[i] + base, b[ok].mean()))
    return pd.DataFrame(rows, columns=["date", "score", "actual", "pred", "mean"]).set_index("date")


def market_accuracy(score, price, since=None):
    t = market_backtest(score, price)
    if since is not None:
        t = t[t.index >= since]
    if t.empty:
        return None
    groups = []
    for label, lo, hi in GROUPS:
        g = t[(t.score >= lo) & (t.score < hi)]
        groups.append({"label": label, "weeks": len(g), "upRate": _r((g.actual > 0).mean() * 100, 0) if len(g) else None,
                       "avgReturn": _r(g.actual.mean()) if len(g) else None})
    return {"model": _r((t.pred - t.actual).abs().mean()), "mean": _r((t["mean"] - t.actual).abs().mean()),
            "upRate": _r((t.actual > 0).mean() * 100, 0), "groups": groups, "from": t.index[0].strftime("%Y-%m-%d"),
            "weeks": len(t), "independent": max(1, len(t) * STEP // HORIZON)}


def targets(df):
    """機會看未來 60 日報酬；風險看明天起 20 天的實際波動。"""
    r = df["TAIEX"].pct_change()
    return {"opportunity": df["TAIEX"].shift(-HORIZON) / df["TAIEX"] - 1, "risk": r[::-1].rolling(20).std()[::-1].shift(-1)}


def _corr(d):
    return float(d.x.rank().corr(d.y.rank())) if len(d) >= 20 else np.nan


def factor_health(df, factors, target):
    """每個因子跟它要預測的結果，全期和最近 2 年的排序相關 → 還靈 / 變弱 / 最近失靈。"""
    out = []
    for f in factors:
        s = f.build(df)
        if s is None or s.dropna().empty:
            continue
        d = pd.DataFrame({"x": _pct_rank(s) * f.sign, "y": target}).dropna().iloc[::STEP]
        if d.empty:
            continue
        full, recent = _corr(d), _corr(d[d.index >= d.index[-1] - pd.DateOffset(years=RECENT_YEARS)])
        if np.isnan(full) or np.isnan(recent):
            continue
        state = "works" if full >= WORKS and recent >= WORKS else "reversed" if recent <= -WORKS else "weak"
        out.append({"key": f.key, "label": f.label, "full": round(full, 2), "recent": round(recent, 2), "state": state})
    return sorted(out, key=lambda x: -x["recent"])


def _path_level(p):
    return "use" if p["model"] <= BETTER * min(p["stay"], p["mean"]) else "skip"


def guide(card):
    """依對答案的結果，決定現在哪些數字值得看。level：use 先看、skip 先別看。"""
    m, g = card["market"], card["market"]["groups"]
    low, high = g[0]["upRate"], g[-1]["upRate"]
    works = m["model"] <= BETTER * m["mean"] and low is not None and high is not None and high - low >= 20
    out = [{"level": "use" if works else "skip", "title": "機會分數 → 3 個月後的大盤",
            "text": f"高分後上漲 {high:.0f}%，低分後上漲 {low:.0f}%" if low is not None and high is not None else "高分或低分的紀錄還不夠"}]
    for title, paths in (("地圖上的 3 個月路徑", card["paths"]), ("地圖上的 1 週路徑", card["shortPaths"])):
        o, r = paths["opportunity"], paths["risk"]
        simple = lambda p: min(p["stay"], p["mean"])
        out.append({"level": "use" if _path_level(o) == _path_level(r) == "use" else "skip", "title": title,
                    "text": f"機會平均差 {o['model']} 分、風險差 {r['model']} 分；最簡單的猜法差 {simple(o)} 分和 {simple(r)} 分"})
    return sorted(out, key=lambda x: x["level"] == "skip")


def scorecard(df):
    """網頁用的成績單；數據不足時回傳 None。"""
    opp, _ = composite(df, OPPORTUNITY, OPP_SMOOTH)
    risk, _ = composite(df, RISK, RISK_SMOOTH)
    if opp is None or risk is None or "TAIEX" not in df.columns:
        return None
    market = market_accuracy(opp, df["TAIEX"])
    paths = {"opportunity": path_accuracy(opp), "risk": path_accuracy(risk)}
    short = {"opportunity": path_accuracy(opp, 5), "risk": path_accuracy(risk, 5)}
    if not market or not all(paths.values()) or not all(short.values()):
        return None
    y = targets(df)
    card = {"market": market, "paths": paths, "shortPaths": short,
            "factors": {"opportunity": factor_health(df, OPPORTUNITY, y["opportunity"]), "risk": factor_health(df, RISK, y["risk"])}}
    return {**card, "guide": guide(card)}
