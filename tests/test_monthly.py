import importlib.util
import subprocess
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location("monthly", Path(__file__).resolve().parents[1] / "scripts/monthly.py")
monthly = importlib.util.module_from_spec(spec)
spec.loader.exec_module(monthly)


@pytest.fixture
def repo(tmp_path):
    run = lambda *a, cwd: subprocess.run(["git", *a], cwd=cwd, check=True, capture_output=True)
    remote, work = tmp_path / "remote.git", tmp_path / "work"
    run("init", "--bare", "-b", "main", str(remote), cwd=tmp_path)
    run("clone", str(remote), str(work), cwd=tmp_path)
    run("checkout", "-B", "main", cwd=work)
    run("config", "user.email", "t@example.com", cwd=work)
    run("config", "user.name", "t", cwd=work)
    (work / "data").mkdir()
    for f in [*monthly.DATA_FILES, "app.py"]:
        (work / f).write_text("1")
    run("add", ".", cwd=work)
    run("commit", "-m", "init", cwd=work)
    run("push", "origin", "main", cwd=work)
    return work


def test_runs_once_a_month_and_retries_only_what_failed():
    assert monthly.pending({}, "2027-01") == ["ran", "published"]
    assert monthly.pending({"ran": "2027-01", "published": "2026-12"}, "2027-01") == ["published"]
    assert monthly.pending({"ran": "2027-01", "published": "2027-01"}, "2027-01") == []


def test_publishes_only_data_files(repo):
    (repo / monthly.DATA_FILES[0]).write_text("2")
    (repo / "app.py").write_text("還沒改完")
    subprocess.run(["git", "add", "app.py"], cwd=repo, check=True)
    assert monthly.publish("2027-01", root=repo) is True
    assert monthly.git("show", "--name-only", "--format=", "origin/main", root=repo) == monthly.DATA_FILES[0]
    assert (repo / "app.py").read_text() == "還沒改完"
    assert monthly.publish("2027-01", root=repo) is False


def test_does_not_push_other_unpublished_commits(repo):
    (repo / "app.py").write_text("3")
    monthly.git("commit", "-am", "別的修改", root=repo)
    with pytest.raises(RuntimeError, match="其他修改"):
        monthly.publish("2027-01", root=repo)
