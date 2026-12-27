"""隔日開盤預估的成績：每月用當時已經有的資料重算每一天的預估，再跟證交所開盤指數比。

模型係數只用 2021 年以前的資料估計，所以事後重算和當天早上算的結果一樣，不需要每天記錄。
紀錄檔 data/opening_log.csv 由 research/opening_log.py 寫入 (每月回測時一起跑)；網頁只讀取、算命中率。
"""
import csv
import statistics
from datetime import date
from pathlib import Path

from holly.overnight import opening_forecast

LOG = Path(__file__).resolve().parents[1] / "data/opening_log.csv"
START = "2026-11-01"         # 模型 2026-10 完成，之後的日子才是真正沒看過的，成績只算這段
BAND_DAYS, BAND_MIN = 60, 30
FIELDS = ["開盤日", "基準收盤日", "模型", "預估%", "下緣%", "上緣%", "實際%"]


def read_log(path=LOG):
    if not path.exists():
        return []
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def write_log(rows, path=LOG):
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, FIELDS)
        w.writeheader()
        w.writerows(sorted(rows, key=lambda r: r["開盤日"]))


def calibrated_band(rows):
    """最近 60 天預估誤差的 80% 分位數：市場變動大時範圍自動變寬。天數不夠時回傳 None (沿用模型原本的範圍)。"""
    errors = [abs(float(r["預估%"]) - float(r["實際%"])) for r in rows[-BAND_DAYS:]]
    return round(statistics.quantiles(errors, n=10, method="inclusive")[7], 2) if len(errors) >= BAND_MIN else None


def measured_hit_rate(rows, model):
    """同一個模型所有對過答案的日子，方向猜對的比例"""
    hits = [(float(r["預估%"]) > 0) == (float(r["實際%"]) > 0) for r in rows if r["模型"] == model]
    return round(100 * sum(hits) / len(hits)) if len(hits) >= BAND_MIN else None


def calibrate(forecast, rows):
    """把預估的範圍和命中率換成對過答案的數字"""
    band = calibrated_band(rows)
    if not forecast or forecast.get("model") is None or band is None:
        return forecast
    gap = forecast["gapPct"]
    hit = measured_hit_rate(rows, forecast["model"])
    return {**forecast, "hitRate": forecast["hitRate"] if hit is None else hit, "band": band, "low": round(gap - band, 2), "high": round(gap + band, 2)}


def rebuild(days, nights, us):
    """days：{日期: (開盤, 收盤)}；nights：{基準收盤日: 夜盤}；us：{代號: 收盤 Series}。

    每個開盤日只給「開盤前」的資料：前一天為止的台股收盤、接續的夜盤、開盤日以前的美股。
    """
    order, rows = sorted(days), []
    for base, day in zip(order, order[1:]):
        opens = date.fromisoformat(day)
        closes = {date.fromisoformat(d): days[d][1] for d in order if d <= base}
        before = {k: s[[d < opens for d in s.index]] for k, s in us.items()}
        f = opening_forecast({"state": "pre_open", "lastClosedDay": base}, closes, {"night": nights.get(base)}, before)
        if f["model"] is None:
            continue
        f = calibrate(f, rows)                    # 只用這天以前的誤差
        rows.append({"開盤日": day, "基準收盤日": base, "模型": f["model"], "預估%": f["gapPct"], "下緣%": f["low"],
                     "上緣%": f["high"], "實際%": round((days[day][0] / days[base][1] - 1) * 100, 2)})
    return rows


def summary(rows):
    """網頁用：對過答案的天數、方向命中率、落在範圍內的比例。"""
    rows = [r for r in rows if r["開盤日"] >= START]
    done = [tuple(float(r[k]) for k in ("預估%", "下緣%", "上緣%", "實際%")) for r in rows]
    if not done:
        return None
    return {"days": len(done), "from": min(r["開盤日"] for r in rows),
            "hitRate": round(100 * sum((p > 0) == (a > 0) for p, _, _, a in done) / len(done)),
            "inBand": round(100 * sum(lo <= a <= hi for _, lo, hi, a in done) / len(done))}
