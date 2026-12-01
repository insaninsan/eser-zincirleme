"""Kontrol merkezi (tek web paneli): ortak menü, durum, Krita durumu, deney çalıştırıcı."""
import sys
import time
from pathlib import Path

import pytest

from cli import record_folder
from helpers import RunningNode
from make_sample import make_drawing_steps
from node import create_app
from panel import JobRunner, krita_status
from wallet import Wallet

PAGES = ["/", "/canvas", "/kaydet", "/verify", "/dugum", "/deneyler"]


@pytest.fixture
def quick_jobs():
    return JobRunner({
        "merhaba": {"title": "Merhaba", "about": "deneme", "cmd": [sys.executable, "-c", "print('merhaba dünya')"]},
        "hata": {"title": "Hata", "about": "deneme", "cmd": [sys.executable, "-c", "import sys; print('x'); sys.exit(3)"]},
    })


@pytest.fixture
def node(quick_jobs, tmp_path):
    paths = {"app": None, "pykrita": tmp_path / "pykrita", "rc": tmp_path / "kritarc"}
    n = RunningNode(2, jobs=quick_jobs, krita_paths=paths)
    yield n
    n.stop()


# ---------- Tek sistem: her sayfa aynı menüyü taşır ----------

@pytest.mark.parametrize("path", PAGES)
def test_every_page_has_shared_nav(node, path):
    r = node.get(path)
    assert r.status_code == 200
    assert '<header id="nav"></header>' in r.text and "/static/nav.js" in r.text


def test_nav_links_every_entry_point(node):
    nav = node.get("/static/nav.js").text
    for href in ["/canvas", "/kaydet", "/#krita", "/verify", "/dugum", "/deneyler"]:
        assert f'"{href}"' in nav


def test_control_center_lists_cli_equivalents(node):
    home = node.get("/").text
    for cmd in ["cli.py record", "cli.py verify", "verify-package", "update-package", "kur.sh",
                "node.py", "demo_scenarios.py", "demo.py", "eval_forgery.py", "eval_perceptual.py"]:
        assert cmd in home, cmd


# ---------- Durum ----------

def test_status_counts(node, tmp_path):
    s = node.get("/api/durum").json()
    assert s["blocks"] == 1 and s["works"] == 0 and s["timestamping"]["enabled"] is False
    files = make_drawing_steps(tmp_path / "c", steps=3, start_ts=1_700_000_000.0)
    record_folder(files[0].parent, node.url, Wallet())
    s = node.get("/api/durum").json()
    assert (s["blocks"], s["works"], s["sealed"], s["steps"], s["pending"]) == (2, 1, 1, 3, 0)


# ---------- Krita durumu (geçici klasörlerle; gerçek Krita klasörüne dokunulmaz) ----------

def test_krita_status_stages(tmp_path):
    paths = {"app": tmp_path / "krita.app", "pykrita": tmp_path / "pykrita", "rc": tmp_path / "kritarc"}
    assert krita_status(paths) == {"krita": False, "plugin": False, "up_to_date": False, "enabled": False,
                                   "plugin_dir": str(paths["pykrita"])}
    paths["app"].mkdir()
    src = Path(__file__).parent.parent / "krita_eklenti"
    import shutil
    shutil.copytree(src / "uretim_ispati", paths["pykrita"] / "uretim_ispati",
                    ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copy(src / "uretim_ispati.desktop", paths["pykrita"])
    paths["rc"].write_text("[python]\nenable_uretim_ispati=true\n")
    assert krita_status(paths) | {"plugin_dir": ""} == {"krita": True, "plugin": True, "up_to_date": True,
                                                          "enabled": True, "plugin_dir": ""}
    (paths["pykrita"] / "uretim_ispati" / "kayit.py").write_text("# eski sürüm\n")
    assert krita_status(paths)["up_to_date"] is False


def test_krita_endpoint_uses_given_paths(node):
    k = node.get("/api/krita").json()
    assert k["plugin"] is False and k["plugin_dir"].endswith("pykrita")


# ---------- Deney çalıştırıcı ----------

def _wait(node, name):
    for _ in range(100):
        s = node.get(f"/api/is/{name}").json()
        if not s["running"]:
            return s
        time.sleep(0.05)
    raise AssertionError("iş bitmedi")


def test_job_runs_and_reports_output(node):
    assert [j["name"] for j in node.get("/api/is").json()] == ["merhaba", "hata"]
    assert node.post("/api/is/merhaba").status_code == 202
    s = _wait(node, "merhaba")
    assert s["returncode"] == 0 and "merhaba dünya" in s["output"]
    s = (node.post("/api/is/hata"), _wait(node, "hata"))[1]
    assert s["returncode"] == 3 and "x" in s["output"]


def test_unknown_job_rejected(node):
    assert node.post("/api/is/rm-rf").status_code == 404
    assert node.get("/api/is/rm-rf").status_code == 404


def test_real_job_list_is_fixed():
    from panel import JOBS
    assert set(JOBS) == {"senaryolar", "ag", "sahtecilik", "algisal"}
    for spec in JOBS.values():
        assert spec["cmd"][0] == sys.executable and spec["cmd"][-1] != "-c"


def test_actions_only_from_this_machine(quick_jobs, tmp_path):
    # Betik çalıştıran / dosya yazan uç noktalar başka bir bilgisayardan gelen isteği reddeder
    app = create_app(2, jobs=quick_jobs, krita_paths={"app": None, "pykrita": tmp_path, "rc": tmp_path / "rc"})
    remote = app.test_client()
    env = {"REMOTE_ADDR": "10.0.0.7"}
    assert remote.post("/api/is/merhaba", environ_base=env).status_code == 403
    assert remote.post("/api/krita/kur", environ_base=env).status_code == 403
    assert remote.get("/api/durum", environ_base=env).status_code == 200   # okumak serbest
