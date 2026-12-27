"""替隔日開盤預估對答案：從 2022 年起重算每一天的預估並跟實際開盤比。

每月 1 日由 self_optimize.py 呼叫；也可以單獨執行：.venv/bin/python research/opening_log.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from holly import opening_log as log                                          # noqa: E402
from holly.overnight import US_TICKERS, finmind_nights                        # noqa: E402
from holly.taiwan import _finmind                                             # noqa: E402

WARMUP = "2022-01-01"        # 模型係數用 2021 年以前估計，從這之後開始對答案


def closes(ticker, column="Close"):
    import yfinance as yf
    s = yf.Ticker(ticker).history(start=WARMUP, interval="1d")[column].dropna()
    s.index = [d.date() for d in s.index]
    return s


def update():
    nights = finmind_nights(_finmind("TaiwanFuturesDaily", WARMUP, data_id="TX"))
    opened, closed = closes("^TWII", "Open"), closes("^TWII")
    days = {d.isoformat(): (float(opened[d]), float(closed[d])) for d in closed.index if d in opened.index}
    rows = log.rebuild(days, nights, {k: closes(v) for k, v in US_TICKERS.items()})
    if len(rows) < len(log.read_log()):
        raise RuntimeError("這次抓到的天數比上次少，保留舊紀錄。過幾分鐘再執行一次")
    log.write_log(rows)
    return log.summary(rows)


if __name__ == "__main__":
    print(update())
