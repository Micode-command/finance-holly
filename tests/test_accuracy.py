import importlib.util
import json
import sys
from datetime import date, datetime
from pathlib import Path

import numpy as np
import pandas as pd

from holly import accuracy, opening_log, watchlist
from holly.market_clock import TPE, market_status
from holly.overnight import parse_finmind_night, reconcile_last_session
from holly.scores import walk_forward, walk_forward_band

ROOT = Path(__file__).resolve().parents[1]


def _self_optimize():
    spec = importlib.util.spec_from_file_location("self_optimize", ROOT / "research/self_optimize.py")
    m = importlib.util.module_from_spec(spec)
    sys.modules["self_optimize"] = m
    spec.loader.exec_module(m)
    return m


def _reverting(n=1500, seed=0):
    rng, x = np.random.default_rng(seed), np.zeros(n)
    for i in range(1, n):
        x[i] = 0.97 * x[i - 1] + rng.normal(0, 2)
    return pd.Series(50 + x, index=pd.bdate_range("2018-01-01", periods=n))


# ---------- 推估路徑 ----------

def test_walk_forward_never_uses_the_future():
    s = _reverting()
    changed = s.copy()
    changed.iloc[1000:] = 5.0
    for h in (5, 63):
        a, b = walk_forward(s, h), walk_forward(changed, h)
        assert np.allclose(a.iloc[:1000], b.iloc[:1000], equal_nan=True)
        assert np.allclose(walk_forward_band(s, a, h).iloc[:1000], walk_forward_band(changed, b, h).iloc[:1000], equal_nan=True)


def test_walk_forward_matches_plain_regression():
    s, h = _reverting(700), 21
    mu = s.mean()
    x, y = s.values[:-h] - mu, s.values[h:] - mu
    assert abs(walk_forward(s, h).iloc[-1] - (mu + (x @ y) / (x @ x) * (s.iloc[-1] - mu))) < 1e-6


def test_band_covers_about_68_percent():
    p = accuracy.path_accuracy(_reverting(6000), 21)
    assert 60 <= p["coverage"] <= 76 and p["model"] < p["stay"]


def test_market_backtest_never_uses_the_future():
    score, rng = _reverting(), np.random.default_rng(1)
    price = pd.Series(100 * np.exp(np.cumsum(rng.normal(0, 0.01, 1500))), index=score.index)
    changed = price.copy()
    changed.iloc[1000:] *= 3
    a, b = accuracy.market_backtest(score, price), accuracy.market_backtest(score, changed)
    cut = score.index[1000]
    assert len(a[a.index < cut]) > 50 and np.allclose(a[a.index < cut].pred, b[b.index < cut].pred)


def test_guide_only_recommends_what_beats_simple_guesses():
    path = lambda model: {"model": model, "stay": 10.0, "mean": 12.0}
    groups = [{"upRate": 40.0}, {"upRate": 60.0}, {"upRate": 85.0}]
    card = {"market": {"model": 8.0, "mean": 9.0, "groups": groups}, "paths": {"opportunity": path(9.0), "risk": path(8.0)},
            "shortPaths": {"opportunity": path(10.0), "risk": path(8.0)}}
    assert [g["level"] for g in accuracy.guide(card)] == ["use", "use", "skip"]
    card["market"]["groups"] = [{"upRate": 60.0}, {"upRate": 60.0}, {"upRate": 65.0}]      # 高低分沒差別 → 不推薦
    assert next(g for g in accuracy.guide(card) if "大盤" in g["title"])["level"] == "skip"


# ---------- 每月建議更換 ----------

def test_same_candidate_two_months_in_a_row_is_recommended_after_saving():
    so = _self_optimize()
    r = lambda label, passed=True: {"passed": passed, "gain": 0.06, "prob": 0.95, "best": {"label": label, "cfg": {"factors": ("a", "b")}}}
    save = lambda s: json.loads(json.dumps(s))                      # 存檔再讀回來，tuple 會變 list
    nov = save(so.update_state({}, r("回看 2 年"), "2026-11"))
    dec = save(so.update_state(nov, r("回看 2 年"), "2026-12"))
    assert not nov["recommend"] and dec["recommend"]
    again = so.update_state(dec, r("回看 2 年"), "2026-12")          # 同月重跑，結果不變、不重複記
    assert again["recommend"] and len(again["history"]) == 2
    assert not so.update_state(nov, r("回看 5 年"), "2026-12")["recommend"]
    assert not so.update_state(nov, r("回看 2 年"), "2027-01")["recommend"]      # 中間漏一個月不算連續


# ---------- 隔日開盤紀錄 ----------

def test_opening_rebuild_uses_only_data_before_the_open(tmp_path):
    days = {"2026-12-22": (100.0, 200.0), "2026-12-23": (201.0, 202.0), "2026-12-24": (200.0, 210.0)}
    nights = {"2026-12-22": {"last": 1.0, "pct": 1.0, "date": "20261222", "time": None}}
    us = lambda last: {k: pd.Series([100.0, 101.0, last], index=[date(2026, 12, 21), date(2026, 12, 22), date(2026, 12, 23)]) for k in ("ewt", "tsm", "sox")}
    rows = opening_log.rebuild(days, nights, us(102.0))
    assert [(r["開盤日"], r["模型"], r["實際%"]) for r in rows] == [("2026-12-23", "full", 0.5), ("2026-12-24", "us_only", -0.99)]
    changed = opening_log.rebuild({**days, "2026-12-23": (150.0, 999.0)}, nights, us(500.0))
    assert changed[0]["預估%"] == rows[0]["預估%"]                    # 12/23 當天才發生的事，不影響 12/23 開盤的預估
    path = tmp_path / "log.csv"
    opening_log.write_log(rows, path)
    s = opening_log.summary(opening_log.read_log(path))
    assert s["days"] == 2 and s["from"] == "2026-12-23" and opening_log.summary([]) is None


def test_opening_band_follows_recent_errors():
    rows = [{"開盤日": f"2026-11-{i:02d}", "模型": "full", "預估%": 0.0, "下緣%": -0.4, "上緣%": 0.4, "實際%": i / 10} for i in range(1, 31)]
    f = {"model": "full", "gapPct": 1.0, "low": 0.6, "high": 1.4, "band": 0.42, "hitRate": 92}
    wide = opening_log.calibrate(f, rows)
    assert 2.3 <= wide["band"] <= 2.5 and wide["low"] == round(1.0 - wide["band"], 2) and wide["hitRate"] == 0
    assert opening_log.calibrate(f, rows[:10]) == f                    # 天數不夠就用原本的範圍


def test_year_end_holiday_missing_from_calendar():
    """證交所 12 月就換成明年的休市清單，12/25 會被當成交易日：要用實際收盤日修正"""
    status = market_status(datetime(2026, 12, 27, 22, 0, tzinfo=TPE), {})
    assert status["lastClosedDay"] == "2026-12-25"
    closes = {date(2026, 12, 23): 37271.0, date(2026, 12, 24): 38040.0}
    assert reconcile_last_session(status, None, closes)["lastClosedDay"] == "2026-12-24"
    today = market_status(datetime(2026, 12, 28, 14, 0, tzinfo=TPE), {})            # 剛收盤、收盤價還沒更新 → 不能誤判成休市
    assert reconcile_last_session(today, None, closes)["lastClosedDay"] == "2026-12-28"


def test_finmind_night_session_is_attached_to_previous_close():
    row = lambda d, c, session, close, pct, vol: {"date": d, "contract_date": c, "trading_session": session, "close": close, "spread_per": pct, "volume": vol}
    df = pd.DataFrame([row("2026-12-24", "202701", "position", 38306.0, 2.5, 46609), row("2026-12-28", "202701", "after_market", 37988.0, -0.78, 19442),
                       row("2026-12-28", "202702", "after_market", 38100.0, -0.87, 90), row("2026-12-28", "202701/202702", "after_market", 99.0, 9.0, 99999)])
    assert parse_finmind_night(df) == {"last": 37988.0, "pct": -0.78, "date": "20261224", "time": None}


# ---------- 觀察名單 ----------

def test_quarter_summary_compares_same_quarter_last_year():
    cols = pd.to_datetime(["2026-09-30", "2026-06-30", "2026-03-31", "2025-12-31", "2025-09-30"])
    q = pd.DataFrame([[120.0, 1, 1, 1, 100.0], [60.0, 1, 1, 1, 40.0]], index=["Operating Revenue", "Gross Profit"], columns=cols)
    assert watchlist.quarter_summary(q) == {"quarterEnd": "2026-09-30", "revenueYoY": 20.0, "grossMargin": 50.0, "grossMarginYearAgo": 40.0}
    assert watchlist.quarter_summary(q.iloc[:, :4])["revenueYoY"] is None              # 沒有去年同季就不硬算
