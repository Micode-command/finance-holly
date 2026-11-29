"""年度展望：離線測試（不需網路、不需真的報告檔）。"""
import json
from datetime import date

from holly.outlook import build_outlook, load_outlook

DOC = {"expires": "2027-03-31",
       "events": [{"date": "2026-12-09", "label": "FOMC"}, {"date": "2027-01-15", "label": "台積電指引"}],
       "thresholds": [{"card": "High_Yield_Spread", "value": 4.5, "direction": "above", "label": "4.5%"},
                      {"card": "VIX", "value": 20, "direction": "below", "label": "20"},
                      {"card": "DXY", "value": 101.5, "direction": "below", "label": "101.5"}]}
LATEST = {"High_Yield_Spread": 3.52, "VIX": 18.0}.get


def test_events_marked_past_and_next():
    out = build_outlook(DOC, LATEST, today=date(2026, 12, 20))
    assert [e["past"] for e in out["events"]] == [True, False]
    assert out["nextEvent"]["label"] == "台積電指引"


def test_thresholds_compare_with_latest():
    out = build_outlook(DOC, LATEST, today=date(2026, 12, 1))
    hy, vix, dxy = out["thresholds"]
    assert hy["hit"] is False and "還沒超過" in hy["status"]
    assert vix["hit"] is True and "已低於" in vix["status"]
    assert dxy["hit"] is None and dxy["status"] == "目前沒有數據"


def test_expired_warning():
    assert build_outlook(DOC, LATEST, today=date(2027, 4, 1))["warning"]
    assert build_outlook(DOC, LATEST, today=date(2027, 3, 31))["warning"] is None


def test_load_prefers_env(tmp_path):
    f = tmp_path / "o.json"; f.write_text(json.dumps({"from": "file"}), encoding="utf-8")
    assert load_outlook(env_value=json.dumps({"from": "env"}), path=f)["from"] == "env"
    assert load_outlook(env_value="", path=f)["from"] == "file"
    assert load_outlook(env_value="", path=tmp_path / "none.json") is None
