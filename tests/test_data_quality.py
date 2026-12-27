"""2026-12 資料檢查找到的錯，每一個都留一個測試，避免再發生。"""
import numpy as np
import pandas as pd
import pytest

from api.payload import dashboard_payload
from holly import radar, watchlist
from holly.commentary import inflation, reserves
from holly.freshness import stale_sources
from holly.indicators import build_dataset, value_ago
from holly.scores import MarketScores
from holly.signals import volatility_heat
from holly.verdict import market_verdict


def _card(payload, column):
    return next(c for s in payload["sections"] for c in s["cards"] if c["id"] == column)


def test_three_month_change_of_monthly_data_really_spans_three_months(raw):
    ds = build_dataset(raw)
    cpi = raw["CPI"].dropna()
    expected = cpi.iloc[-1] - cpi.iloc[-4]
    card = _card(dashboard_payload(ds), "CPI_YoY")
    assert next(c["value"] for c in card["changes"] if c["label"] == "3 個月") == pytest.approx(expected, abs=1e-3)
    assert inflation(ds)["metric"]["change"].startswith(f"{expected:+.2f}pp")   # 評語和卡片要一致


@pytest.mark.parametrize("last", pd.date_range("2025-01-01", periods=12, freq="MS"))
def test_value_ago_is_right_for_every_month(last):
    s = pd.Series(range(24), index=pd.date_range(end=last, periods=24, freq="MS"), dtype=float)
    assert value_ago(s, 91) == 20 and value_ago(s, 365) == 11
    assert value_ago(s.drop(s.index[20]), 91) is None        # 那個月沒公布，就不硬湊別的月份


def test_date_matches_the_value_shown(raw):
    extra = pd.DataFrame({"USDTWD": [99.0]}, index=[raw.index[-1] + pd.Timedelta(days=1)])   # 美股休市日才有的匯率
    ds = build_dataset(pd.concat([raw, extra]))
    shown = ds.df["USDTWD"].iloc[-1]
    assert shown != 99.0 and raw.loc[ds.last_date("USDTWD"), "USDTWD"] == shown


def test_sahm_follows_official_monthly_definition():
    idx = pd.bdate_range("2023-01-02", "2025-06-30")
    u = pd.Series([4.0] * 26 + [4.3, 4.6, 4.9], index=pd.date_range("2023-01-02", periods=29, freq="MS") + pd.Timedelta(days=0))
    u.index = [idx[idx.searchsorted(d)] for d in u.index]
    ds = build_dataset(pd.DataFrame({"SPY": 1.0}, index=idx).join(u.rename("Unemployment_Rate")))
    assert ds.df["Sahm_Indicator"].iloc[-1] == pytest.approx(0.6)


def test_holidays_do_not_change_volatility():
    idx = pd.bdate_range("2024-01-01", periods=500)
    price = pd.Series(100 * np.exp(np.cumsum(np.random.default_rng(1).normal(0, 0.01, 500))), index=idx)
    price.iloc[-15:-8] = np.nan                                 # 台股連假，美股照開
    ds = build_dataset(pd.DataFrame({"SPY": 1.0, "TAIEX": price}))
    assert volatility_heat(ds.taiex_days()) == volatility_heat(price.dropna().to_frame("TAIEX"))


def test_headline_never_says_calm_when_market_is_stormy():
    scores = MarketScores(53, 63, 0, 0, odds=None)
    df = pd.DataFrame({"VIX": 18.0}, index=pd.bdate_range("2026-01-01", periods=30))
    assert "平穩" in market_verdict(df, scores, heat=1.0).headline
    assert "平穩" not in market_verdict(df, scores, heat=1.84).headline


def test_reserves_just_below_three_trillion_is_not_shown_as_three():
    idx = pd.date_range("2026-01-07", periods=5, freq="W-WED")
    note = reserves(build_dataset(pd.DataFrame({"SPY": 1.0, "Reserve_Balances": 2_995_713.0}, index=idx)))
    assert "2.996 兆" in note["zh"] and "3.00" not in note["zh"]


def test_stale_source_is_reported():
    dates = {"TW_Export_YoY": pd.Timestamp("2026-11-01"), "TW_NDC_Score": pd.Timestamp("2026-12-01"), "SPY": pd.Timestamp("2026-12-24")}
    assert [s["id"] for s in stale_sources(dates, "2026-12-28")] == ["TW_Export_YoY"]


def test_radar_refuses_to_pick_with_missing_months():
    months = pd.date_range("2025-06-01", periods=15, freq="MS")
    rev = pd.DataFrame({"1111": np.linspace(100, 200, 15)}, index=months)
    ly = pd.DataFrame({"1111": 100.0}, index=months)
    broken = (rev.drop(months[12:14]), ly.drop(months[12:14]))
    assert radar.missing_months((rev, ly), months[-1]) == []
    gaps = radar.missing_months(broken, months[-1])
    assert gaps == list(months[12:14])
    fetch = lambda y, m: pd.DataFrame({"code": ["1111"], "rev": [150.0], "rev_ly": [100.0]})
    assert radar.missing_months(radar.fill_months(broken, gaps, fetch), months[-1]) == []

    def down(y, m):
        raise OSError("連不上")
    assert radar.missing_months(radar.fill_months(broken, gaps, down), months[-1]) == gaps
    cur = pd.DataFrame({"name": ["甲"], "close": 100.0, "turnover": 1e9, "pe": 19.0, "pb": 2.0, "dy": 3.0, "date": "1151022"}, index=["1111"])
    latest = pd.DataFrame({"rev": [200.0], "rev_ly": [100.0], "industry": ["x"], "note": [""]}, index=["1111"])
    pe = pd.DataFrame({"1111": 20.0}, index=pd.date_range("2023-10-31", periods=36, freq="ME"))
    result = radar.build_radar(cur, pe, broken, months[-1], latest, [], None, None)
    assert result["stocks"] == [] and "2026/6、2026/7" in result["error"]


def test_watchlist_uses_newer_quarter_when_statement_lags():
    old = {"quarterEnd": "2026-07-31", "revenueYoY": 105.9, "grossMargin": 75.0, "grossMarginYearAgo": 72.4}
    stamp = lambda d: int(pd.Timestamp(d, tz="UTC").timestamp())
    new = watchlist.newest_quarter(old, {"mostRecentQuarter": stamp("2026-10-25"), "revenueGrowth": 1.032})
    assert new == {"quarterEnd": "2026-10-25", "revenueYoY": 103.2, "grossMargin": None, "grossMarginYearAgo": None}
    assert watchlist.newest_quarter(old, {"mostRecentQuarter": stamp("2026-07-26"), "revenueGrowth": 1.0}) is old
    assert watchlist.newest_quarter(old, {}) is old


def test_watchlist_news_must_mention_the_company():
    assert watchlist.mentions("NVDA", "5 AI Chip Stocks to Watch After the $250 Billion Nvidia Demand Report")
    assert not watchlist.mentions("NVDA", "Hormel Just Raised Its Dividend for the 61st Straight Year")
    assert watchlist.mentions("TSM", "Taiwan Semiconductor (TSMC) Makes Chips for Nvidia")
    assert not watchlist.mentions("MU", "Elon Musk says municipal bonds are fine")
