"""年度展望（券商與研究機構報告的整理）：只給輸入密碼的人看。

倉庫是公開的，所以內容不放進程式：
  - 本機：data/private/outlook_2027.json（.gitignore 排除）
  - 雲端：環境變數 OUTLOOK_JSON（同一份 JSON 的內容）
正本在第二大腦 knowledge/財商知識庫/2027展望/；更新時改那裡，再重產這份 JSON。

這裡只做三件事：讀資料、依今天日期標出事件狀態與是否過期、把報告門檻和指標的最新值放在一起比。
不做任何買賣建議。
"""
import json
from datetime import date
from pathlib import Path

from .config import get_secret

LOCAL_FILE = Path(__file__).resolve().parents[1] / "data" / "private" / "outlook_2027.json"


def load_outlook(env_value=None, path=None):
    """先讀環境變數，沒有再讀本機檔；都沒有回傳 None。"""
    path = path or LOCAL_FILE
    raw = env_value if env_value is not None else get_secret("OUTLOOK_JSON")
    if raw:
        return json.loads(raw)
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return None


def _threshold_state(t, latest):
    """回傳 (是否已越過門檻, 說明)。direction: above＝超過才算觸發；below＝低於才算觸發。"""
    if latest is None:
        return None, "目前沒有數據"
    latest = float(latest)  # 指標層給的是 numpy 數字，轉成一般 float 才能變成 JSON
    hit = bool(latest > t["value"] if t["direction"] == "above" else latest < t["value"])
    return hit, f"現在 {latest:.2f}，{'已' if hit else '還沒'}{'超過' if t['direction'] == 'above' else '低於'} {t['value']}"


def build_outlook(doc, latest_of, today=None):
    """把展望資料加上「今天」的狀態。latest_of(card_id) 回傳該指標最新值或 None。"""
    today = today or date.today()
    expired = today.isoformat() > doc["expires"]
    events = [{**e, "past": e["date"] < today.isoformat()} for e in doc.get("events", [])]
    upcoming = next((e for e in events if not e["past"]), None)
    thresholds = []
    for t in doc.get("thresholds", []):
        hit, status = _threshold_state(t, latest_of(t["card"]))
        thresholds.append({**t, "hit": hit, "status": status})
    return {**doc, "expired": expired, "events": events, "nextEvent": upcoming, "thresholds": thresholds,
            "warning": f"資料有效期限 {doc['expires']} 已過：請換新一年的報告。" if expired else None}
