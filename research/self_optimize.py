"""自我優化迴圈：每月回測「機會分數」和「風險溫度」，找有沒有明顯更好的版本，並記錄真實成績單。

原則（防止越優化越像背考古題）：
- 候選版本的範圍事先寫死（拿掉一個因子、回看期、平滑天數），不無限搜尋
- 用「挑選期」選出最強的候選，再到「最近 2 年保留期」跟現行版比賽；保留期不參與挑選
- 要贏過誤差範圍（區塊 bootstrap，90% 以上機率勝出、而且至少多 0.05），連續兩個月都是同一個候選勝出，才標「建議更換」
- 只產生報告，不改程式。要不要換由 Michael 確認後再改 holly/scores.py

用法：.venv/bin/python research/self_optimize.py [--no-fetch] [--month YYYY-MM]
輸出：research/out/（不進 git）；報告另存一份到 iCloud「家庭收支月報」
"""
import argparse, json, pickle, shutil, subprocess, sys
from dataclasses import dataclass, replace
from datetime import date
from pathlib import Path

import warnings
import numpy as np
warnings.filterwarnings("ignore")
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from holly import accuracy, data, scores             # noqa: E402
from holly.indicators import build_dataset            # noqa: E402

OUT = ROOT / "research/out"
SHARE = Path.home() / "Library/Mobile Documents/com~apple~CloudDocs/家庭收支月報"
HOLDOUT_YEARS = 2
STEP = 5                 # 每週取樣一次
BLOCK = 12               # bootstrap 區塊：12 週 ≈ 60 個交易日，處理前後重疊
N_BOOT = 1000
MIN_GAIN, MIN_PROB = 0.05, 0.90


@dataclass(frozen=True)
class Config:
    factors: tuple
    window: int
    smooth: int

    def label(self, base):
        diff = []
        gone = [k for k in base.factors if k not in self.factors]
        if gone:
            diff.append("拿掉 " + "、".join(LABEL[k] for k in gone))
        if self.window != base.window:
            diff.append(f"回看 {self.window / 252:.0f} 年")
        if self.smooth != base.smooth:
            diff.append(f"平滑 {self.smooth} 天")
        return "；".join(diff) or "現行版"


LABEL = {f.key: f.label for f in scores.OPPORTUNITY + scores.RISK}
KIND = {
    "opportunity": dict(factors=scores.OPPORTUNITY, base=Config(tuple(f.key for f in scores.OPPORTUNITY), scores.WINDOW, scores.OPP_SMOOTH),
                        windows=(504, 756, 1260), smooths=(5, 10, 20), horizon=60, target="未來 60 日報酬", name="3 個月機會分數"),
    "risk": dict(factors=scores.RISK, base=Config(tuple(f.key for f in scores.RISK), scores.WINDOW, scores.RISK_SMOOTH),
                 windows=(504, 756, 1260), smooths=(3, 5, 10), horizon=21, target="未來 20 日實際波動", name="風險溫度"),
}


def candidates(base):
    out = [base]
    for k in base.factors:                                       # 拿掉一個因子
        out.append(replace(base, factors=tuple(x for x in base.factors if x != k)))
    out += [replace(base, window=w) for w in KIND_W if w != base.window]
    out += [replace(base, smooth=s) for s in KIND_S if s != base.smooth]
    return out


def score_series(df, factor_defs, cfg):
    parts = []
    for f in factor_defs:
        if f.key not in cfg.factors:
            continue
        s = f.build(df)
        if s is None or s.dropna().empty:
            continue
        p = s.rolling(cfg.window, min_periods=scores.MIN_PERIODS).rank(pct=True)
        parts.append(p if f.sign > 0 else 1 - p)
    if len(parts) < 3:
        return None
    return (pd.concat(parts, axis=1).mean(axis=1, skipna=True) * 100).ewm(span=cfg.smooth).mean()


def targets(df):
    tw = df["TAIEX"]
    fwd60 = tw.shift(-60) / tw - 1
    r = tw.pct_change()
    vol20 = r[::-1].rolling(20).std()[::-1].shift(-1) * np.sqrt(252)     # 明天起 20 天的實際波動
    return {"opportunity": fwd60, "risk": vol20}


def spearman(a, b):
    return float(pd.Series(a).rank().corr(pd.Series(b).rank()))


def boot_gain(x_new, x_old, y, seed=0):
    """區塊 bootstrap：新版相關係數 − 舊版，回傳 (差距, 新版勝出機率)"""
    rng = np.random.default_rng(seed)
    n = len(y)
    nb = max(1, n // BLOCK)
    gains = []
    for _ in range(N_BOOT):
        idx = np.concatenate([np.arange(s, min(s + BLOCK, n)) for s in rng.integers(0, max(1, n - BLOCK), nb)])
        gains.append(spearman(x_new[idx], y[idx]) - spearman(x_old[idx], y[idx]))
    gains = np.array(gains)
    return float(spearman(x_new, y) - spearman(x_old, y)), float((gains > 0).mean())


def evaluate(df, kind):
    global KIND_W, KIND_S
    k = KIND[kind]
    KIND_W, KIND_S = k["windows"], k["smooths"]
    y_all = targets(df)[kind]
    cut = y_all.dropna().index[-1] - pd.DateOffset(years=HOLDOUT_YEARS)
    days = y_all.index
    sel_end = days[days.searchsorted(cut) - k["horizon"]]            # 結果會落進保留期的日子，不能拿來挑選
    rows = []
    for cfg in candidates(k["base"]):
        s = score_series(df, k["factors"], cfg)
        if s is None:
            continue
        j = pd.concat([s.rename("s"), y_all.rename("y")], axis=1).dropna().iloc[::STEP]
        sel, hold = j[j.index < sel_end], j[j.index >= cut]
        rows.append(dict(cfg=cfg, s=s, sel=spearman(sel.s, sel.y), hold=spearman(hold.s, hold.y), hold_df=hold))
    base = rows[0]
    best = max(rows[1:], key=lambda r: r["sel"])                    # 只用挑選期選人
    h = base["hold_df"].join(best["hold_df"]["s"].rename("s2"), how="inner")
    gain, prob = boot_gain(h.s2.values, h.s.values, h.y.values)
    passed = gain >= MIN_GAIN and prob >= MIN_PROB and best["sel"] >= base["sel"]
    return dict(kind=kind, name=k["name"], target=k["target"], cut=cut.strftime("%Y-%m-%d"),
                base=dict(label="現行版", sel=base["sel"], hold=base["hold"]),
                best=dict(label=best["cfg"].label(k["base"]), cfg=best["cfg"].__dict__, sel=best["sel"], hold=best["hold"]),
                gain=gain, prob=prob, passed=passed, n_hold=len(h),
                table=sorted([(r["cfg"].label(k["base"]), r["sel"], r["hold"]) for r in rows], key=lambda x: -x[1]),
                live=base["s"])


def update_state(prev, r, month):
    """記下這個月的結果。上個月也是同一個候選通過，才建議更換；同一個月重跑，結果不變。"""
    before = [h for h in prev.get("history", []) if h[0] != month]
    last_month = str(pd.Period(month, "M") - 1)
    again = bool(before) and before[-1][0] == last_month and before[-1][1] == r["best"]["label"] and before[-1][3]
    return {"month": month, "passed": r["passed"], "best": r["best"]["cfg"], "label": r["best"]["label"],
            "recommend": bool(r["passed"] and again), "gain": r["gain"], "prob": r["prob"],
            "history": (before + [[month, r["best"]["label"], round(r["gain"], 3), r["passed"]]])[-24:]}


def scorecard(df, live_opp, live_risk, month):
    """真實成績單：每月記一筆現行版的分數，60 個交易日後補上實際結果"""
    p = OUT / "scorecard.csv"
    sc = pd.read_csv(p, parse_dates=["日期"]) if p.exists() else pd.DataFrame(columns=["月份", "日期", "機會分數", "風險溫度", "台股收盤", "60日後報酬%", "20日後實際波動%"])
    d = live_opp.dropna().index[-1]
    if month not in set(sc["月份"].astype(str)):
        sc.loc[len(sc)] = [month, d, round(float(live_opp.dropna().iloc[-1]), 1), round(float(live_risk.dropna().iloc[-1]), 1),
                           round(float(df["TAIEX"].dropna().iloc[-1]), 2), None, None]
    tw = df["TAIEX"].dropna()
    r = tw.pct_change()
    for i, row in sc.iterrows():
        pos = tw.index.searchsorted(pd.Timestamp(row["日期"]))
        if pd.isna(row["60日後報酬%"]) and pos + 60 < len(tw):
            sc.at[i, "60日後報酬%"] = round((tw.iloc[pos + 60] / tw.iloc[pos] - 1) * 100, 2)
        if pd.isna(row["20日後實際波動%"]) and pos + 21 < len(tw):
            sc.at[i, "20日後實際波動%"] = round(float(r.iloc[pos + 1:pos + 21].std() * np.sqrt(252) * 100), 1)
    sc.to_csv(p, index=False)
    return sc


def accuracy_html(opp, risk, price, cut):
    """3 個月預測的對答案：大盤、分數路徑。全期和最近 2 年都列。"""
    def row(name, a, b):
        return f"<tr><td>{name}</td>" + "".join(f"<td>{x}</td><td>{y}</td>" for x, y in zip(a, b)) + "</tr>"
    def head(first, cols):
        return f"<table><tr><th>{first}</th>" + "".join(f"<th>{c} 全期</th><th>近 {HOLDOUT_YEARS} 年</th>" for c in cols) + "</tr>"
    full, late = accuracy.market_accuracy(opp, price), accuracy.market_accuracy(opp, price, cut)
    cells = lambda g: (f"{g['upRate']:.0f}%" if g["weeks"] else "－", f"{g['avgReturn']:+.1f}%" if g["weeks"] else "－", g["weeks"])
    out = [f"""<h2>3 個月大盤預測準不準</h2>
<p>站在過去每一週，只用當時的資料預測 60 個交易日後的台股報酬。平均誤差 {full['model']} 個百分點，直接猜歷史平均是 {full['mean']}；最近 {HOLDOUT_YEARS} 年是 {late['model']} 對 {late['mean']}。</p>""",
           head("當時的機會分數", ("實際上漲", "平均報酬", "週數")),
           "".join(row(g["label"], cells(g), cells(h)) for g, h in zip(full["groups"], late["groups"])),
           f"""</table><p><small>全期只有約 {full['independent']} 段互不重疊的 3 個月。分數用的因子是 2026-10 看過全部歷史後挑的，所以這張表偏樂觀，真正的考驗是下面的真實成績單。</small></p>
<h2>風險地圖的 3 個月路徑準不準</h2>""", head("分數", ("路徑誤差", "假設不變", "猜平均", "落在 68% 範圍內"))]
    for name, s in (("機會", opp), ("風險", risk)):
        a, b = accuracy.path_accuracy(s), accuracy.path_accuracy(s, since=cut)
        vals = lambda d: (d["model"], d["stay"], d["mean"], f"{d['coverage']:.0f}%")
        out.append(row(name, vals(a), vals(b)))
    return "".join(out) + "</table>"


def opening_html():
    """隔日開盤預估的成績。抓不到資料時照實寫，不影響其他部分。"""
    sys.path.insert(0, str(ROOT / "research"))
    import opening_log
    try:
        s = opening_log.update()
        text = f"{s['from']} 起 {s['days']} 天：方向猜對 {s['hitRate']}%，落在預估區間內 {s['inBand']}%。"
    except Exception as e:
        print(f"開盤預估對答案失敗：{e}")
        text = f"這個月沒有更新成功（{e}）。"
    return f"<h2>隔日開盤預估準不準</h2><p>{text}</p>"


def html_report(month, res, state, sc, accuracy_part=""):
    def tbl(r):
        rows = "".join(f"<tr><td>{a}</td><td>{b:+.2f}</td><td>{c:+.2f}</td></tr>" for a, b, c in r["table"])
        return f"<table><tr><th>版本</th><th>挑選期</th><th>保留期</th></tr>{rows}</table>"
    parts = []
    for r in res:
        rec = state.get(r["kind"], {}).get("recommend")
        verdict = ("🟢 <b>建議更換</b>：連續兩個月都是「" + r["best"]["label"] + "」明顯勝出。跟大腦說「換上去」才會改。" if rec else
                   "🟡 這個月候選版勝出，但要連續兩個月才建議更換。" if r["passed"] else "⚪ 維持現行版：沒有候選版明顯更好。")
        parts.append(f"""<h2>{r['name']}</h2>
<p>對照：分數 vs {r['target']}，看排序相關（越高越好）。保留期是 {r['cut']} 之後、沒有參與挑選的資料，共 {r['n_hold']} 週。</p>
<p>現行版：挑選期 {r['base']['sel']:+.2f}、保留期 {r['base']['hold']:+.2f}。<br>
挑選期最強的候選「{r['best']['label']}」：挑選期 {r['best']['sel']:+.2f}、保留期 {r['best']['hold']:+.2f}，比現行版多 {r['gain']:+.2f}（勝出機率 {r['prob']:.0%}）。</p>
<p>{verdict}</p>{tbl(r)}""")
    done = sc.dropna(subset=["60日後報酬%"])
    if len(done) >= 6:
        live = f"已經有 {len(done)} 筆有結果。機會分數和 60 日後報酬的排序相關 {spearman(done['機會分數'], done['60日後報酬%']):+.2f}；風險溫度和實際波動 {spearman(done['風險溫度'], done['20日後實際波動%'].astype(float)):+.2f}。"
    else:
        live = f"目前 {len(sc)} 筆，{len(done)} 筆已經有 60 日後的結果。累積 6 筆以上才開始算相關（約半年）。"
    rows = "".join(f"<tr><td>{r['月份']}</td><td>{r['機會分數']}</td><td>{r['風險溫度']}</td><td>{r['台股收盤']:,}</td><td>{'' if pd.isna(r['60日後報酬%']) else r['60日後報酬%']}</td><td>{'' if pd.isna(r['20日後實際波動%']) else r['20日後實際波動%']}</td></tr>" for _, r in sc.iterrows())
    return f"""<!doctype html><html lang="zh-Hant"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>總經觀測站回測 {month}</title><style>
body{{font:16px/1.7 -apple-system,"PingFang TC",sans-serif;max-width:760px;margin:40px auto;padding:0 20px;color:#1d2733}}
h1{{font-size:26px}}h2{{font-size:20px;margin-top:36px}}table{{border-collapse:collapse;width:100%;font-size:14px;font-variant-numeric:tabular-nums}}
td,th{{border-bottom:1px solid #dde3ea;padding:5px 8px;text-align:right}}td:first-child,th:first-child{{text-align:left}}small{{color:#6b7785}}
@media(prefers-color-scheme:dark){{body{{background:#121a22;color:#e3e8ee}}td,th{{border-color:#2a3540}}}}</style></head><body>
<h1>總經觀測站 {month} 回測</h1>
<p><small>每月 1 日自動跑。只產生報告，不會自己改 App。規則：候選版要在沒參與挑選的最近 {HOLDOUT_YEARS} 年資料上，多 {MIN_GAIN} 以上而且勝出機率 {MIN_PROB:.0%} 以上，連續兩個月，才建議更換。</small></p>
{''.join(parts)}
{accuracy_part}
<h2>真實成績單</h2><p>{live}</p>
<table><tr><th>月份</th><th>機會分數</th><th>風險溫度</th><th>台股收盤</th><th>60 日後報酬 %</th><th>20 日後波動 %</th></tr>{rows}</table>
</body></html>"""


def refresh_snapshots():
    """更新網站要用的備份資料 (外銷訂單、雷達營收與本益比)。失敗只提醒，不影響回測。"""
    for script in ("update_export_orders.py", "update_radar_history.py"):
        r = subprocess.run([sys.executable, str(ROOT / "scripts" / script)], capture_output=True, text=True)
        print((r.stdout.strip().splitlines() or [""])[-1] if r.returncode == 0 else f"⚠️ {script} 失敗：{r.stderr.strip()[-200:]}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-fetch", action="store_true", help="用上次抓的資料")
    ap.add_argument("--month", default=date.today().strftime("%Y-%m"))
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    cache = OUT / "raw.pkl"
    if a.no_fetch and cache.exists():
        raw = pickle.loads(cache.read_bytes())
    else:
        refresh_snapshots()
        raw = data.load_raw()
        cache.write_bytes(pickle.dumps(raw))
    df = build_dataset(raw).df
    res = [evaluate(df, "opportunity"), evaluate(df, "risk")]

    sp = OUT / "state.json"
    state = json.loads(sp.read_text()) if sp.exists() else {}
    for r in res:
        state[r["kind"]] = update_state(state.get(r["kind"], {}), r, a.month)
    sp.write_text(json.dumps(state, ensure_ascii=False, indent=1))
    sc = scorecard(df, res[0]["live"], res[1]["live"], a.month)

    part = accuracy_html(res[0]["live"], res[1]["live"], df["TAIEX"], pd.Timestamp(res[0]["cut"])) + opening_html()
    html = html_report(a.month, res, state, sc, part)
    out = OUT / f"回測_{a.month}.html"
    out.write_text(html)
    try:
        SHARE.mkdir(parents=True, exist_ok=True)
        shutil.copy2(out, SHARE / f"總經觀測站回測_{a.month}.html")
    except Exception as e:
        print(f"放進 iCloud 失敗：{e}")
    rec = [r["name"] for r in res if state[r["kind"]]["recommend"]]
    msg = ("建議更換：" + "、".join(rec)) if rec else "維持現行版"
    subprocess.run(["osascript", "-e", f'display notification "{msg}，報告在 iCloud「家庭收支月報」" with title "總經觀測站回測 {a.month}"'])
    for r in res:
        print(f"{r['name']}：現行 保留期 {r['base']['hold']:+.3f}｜候選「{r['best']['label']}」{r['best']['hold']:+.3f}｜差 {r['gain']:+.3f} 機率 {r['prob']:.0%}｜{'通過' if r['passed'] else '未通過'}")
    print(msg, "→", out)


if __name__ == "__main__":
    main()
