"""每月更新一次：跑回測報告、更新網站的備份資料，再把資料檔推上 GitHub。

由 launchd 在「登入時」和「每天 09:30」叫醒，但這個月做完了就立刻結束，所以一個月只會真的跑一次；
電腦在 1 日沒開機，下次開機登入後會自動補跑。推送失敗時只重試推送，不重跑回測。
只會 commit DATA_FILES，其他還沒 commit 的修改不會被帶上去。
"""
import json
import subprocess
import sys
import time
import urllib.request
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATE = ROOT / "research/out/monthly.json"
DATA_FILES = ["data/opening_log.csv", "data/export_orders.csv", "data/radar_pe.csv.gz", "data/radar_rev.csv.gz"]
MESSAGE = "每月資料更新"


def git(*args, root=ROOT, check=True):
    r = subprocess.run(["git", "-c", "core.quotepath=off", *args], cwd=root, capture_output=True, text=True, timeout=600)
    if check and r.returncode:
        raise RuntimeError(f"git {args[0]} 失敗：{(r.stderr or r.stdout).strip()[-300:]}")
    return r.stdout.strip()


def notify(text):
    print(text, flush=True)
    subprocess.run(["osascript", "-e", "on run a", "-e", 'display notification (item 1 of a) with title "總經觀測站每月更新"', "-e", "end run", text])


def pending(state, month):
    """這個月還有哪些步驟沒做"""
    return [step for step in ("ran", "published") if state.get(step) != month]


def wait_for_network(tries=30, delay=20):
    for _ in range(tries):
        try:
            urllib.request.urlopen("https://api.github.com", timeout=10)
            return True
        except Exception:
            time.sleep(delay)
    return False


def check_data(root=ROOT):
    """資料變少或缺月，代表下載不完整，不能推上網站。"""
    sys.path.insert(0, str(ROOT))
    import pandas as pd
    for name in ("data/opening_log.csv", "data/export_orders.csv"):
        old, new = len(git("show", f"HEAD:{name}", root=root).splitlines()), len((root / name).read_text(encoding="utf-8-sig").splitlines())
        if new < old:
            raise RuntimeError(f"{name} 從 {old} 列變成 {new} 列，下載可能不完整")
    rev = pd.read_csv(root / "data/radar_rev.csv.gz", dtype={"code": str}, parse_dates=["month"])
    months = pd.DatetimeIndex(sorted(rev["month"].unique()))
    pe_months = pd.read_csv(root / "data/radar_pe.csv.gz", usecols=["date"])["date"].nunique()
    if len(months) < 15 or len(months) != len(pd.date_range(months[0], months[-1], freq="MS")) or pe_months < 36:
        raise RuntimeError("雷達歷史資料缺月，下載可能不完整")


def publish(month, root=ROOT):
    """只 commit 資料檔並推上 main。有別的未推送 commit 時停手，不替使用者決定要不要上線。"""
    if git("branch", "--show-current", root=root) != "main":
        raise RuntimeError("目前不在 main 分支")
    git("fetch", "origin", "main", root=root)
    others = [s for s in git("log", "origin/main..HEAD", "--format=%s", root=root).splitlines() if not s.startswith(MESSAGE)]
    if others:
        raise RuntimeError(f"有 {len(others)} 個其他修改還沒推上線，先不自動推送")
    if git("rev-list", "HEAD..origin/main", root=root):
        raise RuntimeError("GitHub 上有較新的版本，請先同步")
    if git("status", "--porcelain", "--", *DATA_FILES, root=root):
        git("commit", "-m", f"{MESSAGE} {month}", "--", *DATA_FILES, root=root)
    if git("rev-list", "origin/main..HEAD", root=root):
        git("push", "origin", "main", root=root)
        return True
    return False


def main():
    month = date.today().strftime("%Y-%m")
    state = json.loads(STATE.read_text()) if STATE.exists() else {}
    todo = pending(state, month)
    if not todo:
        return print(f"{month} 已經更新過")
    if not wait_for_network():
        return notify("沒有網路，下次開機或明天 09:30 再試。")

    def done(step):
        state[step] = month
        STATE.parent.mkdir(parents=True, exist_ok=True)
        STATE.write_text(json.dumps(state))
    try:
        if "ran" in todo:
            subprocess.run([sys.executable, "-W", "ignore", str(ROOT / "research/self_optimize.py")], cwd=ROOT, check=True, timeout=3600)
            done("ran")
        check_data()
        pushed = publish(month)
        done("published")
        notify(f"{month} 完成，" + ("網站資料已更新。" if pushed else "資料沒有變動。"))
    except Exception as e:
        notify(f"{month} 沒有完成，明天會再試：{str(e)[:150]}")
        sys.exit(1)


if __name__ == "__main__":
    main()
