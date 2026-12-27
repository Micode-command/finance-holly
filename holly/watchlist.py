"""觀察名單：美股半導體 / 雲端公司的最新財報和新聞 (Yahoo 公開資料，不需要金鑰)。

倉庫和網站都是公開的，名單只放一般大型股；要換名單就設環境變數 WATCHLIST，例如 "NVDA,TSM,MU"。
"""
import re
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone

import feedparser
import pandas as pd
import requests

from holly.config import get_secret

DEFAULT = {"NVDA": "輝達", "TSM": "台積電 ADR", "MU": "美光", "AVGO": "博通", "NXPI": "恩智浦", "AMZN": "亞馬遜"}
# Yahoo 的個股新聞會混進不相關的公司，標題要提到這些字才顯示
KEYWORDS = {"NVDA": ["nvidia"], "TSM": ["tsmc", "taiwan semi"], "MU": ["micron"], "AVGO": ["broadcom"], "NXPI": ["nxp"],
            "AMZN": ["amazon", "aws"]}
RSS = "https://feeds.finance.yahoo.com/rss/2.0/headline"
TTL, RETRY_TTL = 6 * 3600, 600       # 有公司抓失敗時 10 分鐘後就重抓
NEWS_DAYS, NEWS_PER_STOCK, MAX_STOCKS = 7, 3, 10
_cache = {"at": 0.0, "ttl": 0, "data": None}


def tickers():
    custom = [t.strip().upper() for t in (get_secret("WATCHLIST") or "").split(",") if t.strip()]
    return custom[:MAX_STOCKS] or list(DEFAULT)


def _growth(new, old):
    return None if old is None or pd.isna(old) or old <= 0 or pd.isna(new) else round(float(new / old - 1) * 100, 1)


def quarter_summary(q):
    """yfinance 的季損益表 (欄 = 季底，新到舊) → 最新一季營收、年增率、毛利率與一年前比較。"""
    row = next((q.loc[k] for k in ("Total Revenue", "Operating Revenue") if k in q.index), None)
    if row is None or row.dropna().empty:
        return None
    end = row.dropna().index.max()
    year_ago = next((c for c in row.index if abs((end - c).days - 365) <= 20), None)
    gross = q.loc["Gross Profit"] if "Gross Profit" in q.index else None
    margin = lambda c: None if gross is None or c is None or pd.isna(gross[c]) or pd.isna(row[c]) else round(float(gross[c] / row[c] * 100), 1)
    return {"quarterEnd": end.strftime("%Y-%m-%d"), "revenueYoY": _growth(row[end], row[year_ago] if year_ago is not None else None),
            "grossMargin": margin(end), "grossMarginYearAgo": margin(year_ago)}


def newest_quarter(summary, info):
    """Yahoo 的季損益表常比財報公布晚好幾週；摘要裡已有更新一季時改用摘要 (它沒有單季毛利率，所以留空)。"""
    stamp, growth = info.get("mostRecentQuarter"), info.get("revenueGrowth")
    if not stamp or growth is None:
        return summary
    end = datetime.fromtimestamp(stamp, timezone.utc).date()
    if summary and (end - date.fromisoformat(summary["quarterEnd"])).days <= 20:
        return summary
    return {"quarterEnd": end.isoformat(), "revenueYoY": round(growth * 100, 1), "grossMargin": None, "grossMarginYearAgo": None}


def mentions(ticker, title):
    names = any(re.search(rf"\b{re.escape(w)}", title.lower()) for w in KEYWORDS.get(ticker, []))
    return names or re.search(rf"\b{re.escape(ticker)}\b", title) is not None        # 代號要完整、大寫


def parse_news(content, now=None, ticker=None):
    cutoff = (now or datetime.now(timezone.utc)) - timedelta(days=NEWS_DAYS)
    out = []
    for e in feedparser.parse(content).entries:
        if not e.get("published_parsed") or not str(e.get("link", "")).startswith("https://"):
            continue
        at = datetime(*e.published_parsed[:6], tzinfo=timezone.utc)
        if at >= cutoff and (ticker is None or mentions(ticker, e.title)):
            out.append({"title": e.title, "link": e.link, "published": at.strftime("%Y-%m-%dT%H:%M:%SZ")})
    return sorted(out, key=lambda x: x["published"], reverse=True)[:NEWS_PER_STOCK]


def _safe(label, fn):
    try:
        return fn(), False
    except Exception as e:
        print(f"⚠️ 觀察名單抓取失敗 [{label}]: {e}")
        return None, True


def _next_earnings(stock):
    days = [d for d in (stock.calendar or {}).get("Earnings Date", []) if d >= date.today()]
    return min(days).isoformat() if days else None


def fetch_one(ticker):
    import yfinance as yf
    stock = yf.Ticker(ticker)
    quarter, bad_quarter = _safe(f"{ticker} 財報", lambda: newest_quarter(quarter_summary(stock.quarterly_income_stmt), stock.info))
    upcoming, _ = _safe(f"{ticker} 財報日", lambda: _next_earnings(stock))

    def news():
        r = requests.get(RSS, params={"s": ticker, "region": "US", "lang": "en-US"}, headers={"User-Agent": "Mozilla/5.0"}, timeout=20)
        r.raise_for_status()
        return parse_news(r.content, ticker=ticker)
    items, bad_news = _safe(f"{ticker} 新聞", news)
    return {"ticker": ticker, "name": DEFAULT.get(ticker, ticker), "quarter": quarter, "nextEarnings": upcoming,
            "news": items or [], "failed": [n for n, bad in (("財報", bad_quarter or quarter is None), ("新聞", bad_news)) if bad]}


def watchlist():
    if _cache["data"] is None or time.time() - _cache["at"] > _cache["ttl"]:
        with ThreadPoolExecutor(4) as pool:
            stocks = list(pool.map(fetch_one, tickers()))
        _cache.update(at=time.time(), ttl=RETRY_TTL if any(s["failed"] for s in stocks) else TTL,
                      data={"stocks": stocks, "updatedAt": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")})
    return _cache["data"]
