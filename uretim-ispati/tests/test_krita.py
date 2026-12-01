"""Krita eklentisinin Krita'dan bağımsız katmanları: kayit.py (imza, düğüm, paket) ve
kontrol.py (denetleyici). Krita'nın kendisi gerekmiyor; panel (docker.py) sadece bunları çağırır."""
import io
import json
import subprocess
import sys
import time
from pathlib import Path

import pytest
from PIL import Image, ImageDraw

PLUGIN_ROOT = Path(__file__).parent.parent / "krita_eklenti"
sys.path.insert(0, str(PLUGIN_ROOT))

from uretim_ispati import kayit  # noqa: E402
from uretim_ispati.kontrol import Controller  # noqa: E402

import package  # noqa: E402
from cli import format_report, verify_file, verify_package_file  # noqa: E402
from helpers import RunningNode  # noqa: E402
from proof import tx_from_dict  # noqa: E402
from wallet import Wallet  # noqa: E402


def drawing(n):
    """n. ara hâl: her adımda bir çizgi daha (gerçek PNG baytları)."""
    image = Image.new("RGB", (160, 120), "white")
    draw = ImageDraw.Draw(image)
    for i in range(n):
        draw.line((10 + 12 * i, 10, 150 - 9 * i, 110), fill=(30 * i % 255, 80, 160), width=4)
    buf = io.BytesIO()
    image.save(buf, "PNG")
    return buf.getvalue()


@pytest.fixture
def node():
    n = RunningNode(difficulty=2)
    yield n
    n.stop()


# ---------- Biçim uyumu: eklenti, projenin kendi doğrulayıcısından geçmeli ----------

def test_signed_records_valid_for_project(tmp_path):
    key = kayit.load_or_create_key(tmp_path / "k.key")
    fields = {"work_id": "w", "step_no": 1, "prev_step_hash": "", "snapshot_hash": "a" * 64,
              "tool": "krita", "timestamp": 1_700_000_000.25}
    record, tx_id = kayit.signed_record(key, "step", fields)
    step = tx_from_dict(record)
    assert step.is_valid() and step.tx_id == tx_id
    record["snapshot_hash"] = "b" * 64  # imzadan sonra değişirse geçersiz
    assert not tx_from_dict(record).is_valid()


def test_key_file_compatible_with_wallet(tmp_path):
    path = tmp_path / "anahtar" / "uretici.key"
    key = kayit.load_or_create_key(path)
    assert oct(path.stat().st_mode & 0o777) == "0o600"
    assert Wallet.load(path).public_key_hex == kayit.public_key_hex(key)
    assert Wallet.load(path).address == kayit.address(kayit.public_key_hex(key))
    assert kayit.public_key_hex(kayit.load_or_create_key(path)) == kayit.public_key_hex(key)  # aynı anahtar


def test_package_identical_to_project():
    imgs = [(1, drawing(1), "png"), (2, drawing(2), "png")]
    assert kayit.build_package("w", "p" * 128, "f" * 64, imgs) == package.build_package("w", "p" * 128, "f" * 64, imgs)


def test_vendored_ecdsa_works_on_bare_python():
    # Krita'nın Python'unda ecdsa yok: -S ile site-packages kapalı, eklentinin kopyası kullanılmalı
    code = (
        "import sys, json; sys.path.insert(0, sys.argv[1]);"
        "from uretim_ispati import kayit; import ecdsa;"
        "k = kayit.SigningKey.generate(curve=kayit.SECP256k1);"
        "rec, _ = kayit.signed_record(k, 'seal', {'work_id': 'w', 'final_hash': 'a'*64, 'perceptual_hash': '',"
        " 'embedding': '', 'step_count': 1, 'first_step_at': 1.0, 'last_step_hash': 'b'*64, 'timestamp': 2.0});"
        "print(ecdsa.__file__); print(json.dumps(rec))"
    )
    out = subprocess.run([sys.executable, "-I", "-S", "-c", code, str(PLUGIN_ROOT)],
                         capture_output=True, text=True, check=True).stdout.splitlines()
    assert "krita_eklenti/uretim_ispati/vendor/ecdsa" in out[0]
    assert tx_from_dict(json.loads(out[1])).is_valid()


# ---------- Recorder: düğümle uçtan uca ----------

def test_recorder_end_to_end(node, tmp_path):
    r = kayit.Recorder(node.url, tmp_path / "k.key")
    assert r.take_step(drawing(1))["step_no"] == 1
    assert r.take_step(drawing(1)) is None              # değişiklik yok: adım yok
    assert r.take_step(drawing(2))["step_no"] == 2
    seal = r.finish(drawing(3))                          # son hâl de adım olur, sonra mühür
    assert len(r.steps) == 3 and seal["final_hash"] == r.steps[-1]["snapshot_hash"]
    blocks = [s["block"] for s in r.steps]
    assert blocks == sorted(set(blocks))                 # her adım kendi bloğunda (tuval gibi)
    with pytest.raises(kayit.RecorderError, match="mühürlendi"):
        r.take_step(drawing(4))

    final = tmp_path / "eser.png"
    final.write_bytes(seal["png"])
    report = verify_file(final, node.url)
    res = report["results"][0]
    assert res["role"] == "final" and len(res["work"]["steps"]) == 3
    assert {s.tool for s in res["work"]["steps"]} == {"krita"}
    assert "KAYIT BULUNDU" in format_report(report)
    work = node.get(f"/work/{r.work_id}").json()
    assert work["seal"]["perceptual_hash"]               # düğümün /fingerprint'i mühre girdi

    pkg = tmp_path / "surec.zip"
    pkg.write_bytes(r.package())
    assert verify_package_file(pkg, node.url)["check"]["ok"]


def test_recorder_survives_node_outage(node, tmp_path):
    r = kayit.Recorder("http://127.0.0.1:1", tmp_path / "k.key")  # kimse dinlemiyor
    with pytest.raises(kayit.RecorderError, match="ulaşılamadı"):
        r.take_step(drawing(1))
    assert r.steps == []                                 # başarısız adım eklenmedi
    r.node_url = node.url                                # düğüm geri geldi
    assert r.take_step(drawing(1))["step_no"] == 1       # aynı adım numarasıyla devam
    assert node.get(f"/work/{r.work_id}").status_code == 200


# ---------- Denetleyici (panelin çağırdığı katman) ----------

def test_controller_flow(node, tmp_path):
    c = Controller(encode=lambda img: img)               # testte "görüntü" zaten PNG baytları
    c.start(drawing(1), node.url, tmp_path / "k.key").result()
    assert c.recording and c.summary()["steps"] == 1
    c.step(drawing(1)).result()
    assert c.status.startswith("Değişiklik yok")
    time.sleep(1.1)
    c.step(drawing(2)).result()
    assert c.ok and c.summary()["steps"] == 2
    c.finish(drawing(3), tmp_path / "eser.png").result()
    assert c.sealed and (tmp_path / "eser.png").read_bytes() == drawing(3)
    assert c.step(drawing(4)) is None                    # mühürden sonra adım alınmaz
    c.save_package(tmp_path / "surec.zip").result()
    assert verify_package_file(tmp_path / "surec.zip", node.url)["check"]["matched"] == 3
    work = node.get(f"/work/{c.recorder.work_id}").json()
    assert work["recording"]["mode"] == "live"           # adımlar çizim sırasında zincire girdi


def test_controller_skips_tick_while_busy_and_reports_errors(node, tmp_path):
    def slow(img):
        time.sleep(0.5)
        return img
    c = Controller(encode=slow)
    first = c.start(drawing(1), node.url, tmp_path / "k.key")
    assert c.step(drawing(2)) is None                    # önceki adım sürerken tık atlanır
    first.result()
    c.recorder.node_url = "http://127.0.0.1:1"
    c.step(drawing(2)).result()
    assert not c.ok and "yeniden denenecek" in c.status and c.summary()["steps"] == 1


# ---------- Panel (docker.py): sahte krita ve PyQt5 modülleriyle duman testi ----------
# Gerçek Krita olmadan panelin bağlantılarını (düğme -> denetleyici, zamanlayıcı, dosya
# diyaloğu) dener. Qt'nin kendisini test ETMEZ: o kısım ancak Krita içinde denenebilir.

import types  # noqa: E402


class _Signal:
    def __init__(self):
        self.slots = []

    def connect(self, slot):
        self.slots.append(slot)


class _Widget:
    def __init__(self, *args, **kw):
        self.text_ = args[0] if args and isinstance(args[0], str) else ""
        self.enabled, self.clicked, self.timeout = True, _Signal(), _Signal()

    def __getattr__(self, name):  # setWordWrap, addWidget, addRow, addStretch, setStyleSheet…
        return lambda *a, **k: None

    def setText(self, t):
        self.text_ = t

    def text(self):
        return self.text_

    def setEnabled(self, v):
        self.enabled = v


class _Timer(_Widget):
    def start(self, ms):
        self.interval = ms

    def stop(self):
        self.interval = None


class _FileDialog:
    answer = ("", "")

    @staticmethod
    def getSaveFileName(*a, **k):
        return _FileDialog.answer


class _Doc:
    def __init__(self, png):
        self.png, self.closed = png, False

    def width(self):
        return 160

    def height(self):
        return 120

    def projection(self, *a):
        if self.closed:
            raise RuntimeError("belge kapandı")
        return self.png  # gerçek Krita'da QImage; testte doğrudan PNG baytları


@pytest.fixture
def fake_krita(monkeypatch):
    doc = _Doc(drawing(1))
    app = types.SimpleNamespace(activeDocument=lambda: doc)
    krita = types.ModuleType("krita")
    krita.DockWidget = _Widget
    krita.Krita = types.SimpleNamespace(instance=lambda: app)
    core, widgets = types.ModuleType("PyQt5.QtCore"), types.ModuleType("PyQt5.QtWidgets")
    core.QBuffer, core.QIODevice, core.QTimer = _Widget, types.SimpleNamespace(WriteOnly=1), _Timer
    for name in ("QFormLayout", "QLabel", "QLineEdit", "QPushButton", "QScrollArea", "QVBoxLayout", "QWidget"):
        setattr(widgets, name, _Widget)
    widgets.QFileDialog = _FileDialog
    widgets.QMessageBox = types.SimpleNamespace(information=lambda *a: None)
    for name, mod in [("krita", krita), ("PyQt5", types.ModuleType("PyQt5")),
                      ("PyQt5.QtCore", core), ("PyQt5.QtWidgets", widgets)]:
        monkeypatch.setitem(sys.modules, name, mod)
    # Her testte taze yükle: önceki testin modülü paket özniteliği olarak kalmasın
    import importlib
    import uretim_ispati
    monkeypatch.delitem(sys.modules, "uretim_ispati.docker", raising=False)
    monkeypatch.delattr(uretim_ispati, "docker", raising=False)
    return importlib.import_module("uretim_ispati.docker"), doc


def _flush(panel):
    panel.controller._worker.submit(lambda: None).result()  # tek işçi: sıradaki her iş bitti


def test_docker_panel_wiring(fake_krita, node, tmp_path, monkeypatch):
    docker, doc = fake_krita
    monkeypatch.setattr(docker, "DEFAULT_KEY", tmp_path / "k.key")
    panel = docker.UretimIspatiDocker()
    panel.controller.encode = lambda img: img
    panel.node_edit.setText(node.url)
    assert not panel.step_btn.enabled and panel.start_btn.enabled

    panel.start_btn.clicked.slots[0]()                    # "Kaydı başlat"
    _flush(panel)
    panel.refresh()
    assert panel.steps_label.text() == "1" and panel.step_timer.interval == 30_000
    assert not panel.start_btn.enabled and panel.finish_btn.enabled

    doc.png = drawing(2)
    panel.step_timer.timeout.slots[0]()                   # 30 sn'lik tık
    _flush(panel)
    _FileDialog.answer = (str(tmp_path / "eser.png"), "PNG (*.png)")
    doc.png = drawing(3)
    panel.finish_btn.clicked.slots[0]()                   # "Bitir ve PNG kaydet…"
    _flush(panel)
    assert (tmp_path / "eser.png").read_bytes() == drawing(3) and panel.step_timer.interval is None
    _FileDialog.answer = (str(tmp_path / "surec.zip"), "")
    panel.package_btn.clicked.slots[0]()
    _flush(panel)
    panel.refresh()
    assert panel.steps_label.text() == "3" and panel.start_btn.enabled  # yeni eser başlatılabilir
    assert verify_package_file(tmp_path / "surec.zip", node.url)["check"]["ok"]
    assert verify_file(tmp_path / "eser.png", node.url)["results"][0]["role"] == "final"


def test_docker_stops_when_document_closes(fake_krita, node, tmp_path, monkeypatch):
    docker, doc = fake_krita
    monkeypatch.setattr(docker, "DEFAULT_KEY", tmp_path / "k.key")
    panel = docker.UretimIspatiDocker()
    panel.controller.encode = lambda img: img
    panel.node_edit.setText(node.url)
    panel.start()
    _flush(panel)
    doc.closed = True
    panel.step_now()
    assert panel.step_timer.interval is None and "Belge kapatıldı" in panel.controller.status


def test_install_script_into_temp_home(tmp_path):
    # kur.sh gerçek Krita klasörüne değil, geçici bir HOME'a kurulur
    env = {"HOME": str(tmp_path), "PATH": "/usr/bin:/bin", "XDG_DATA_HOME": str(tmp_path / "xdg")}
    subprocess.run(["sh", str(PLUGIN_ROOT / "kur.sh")], env=env, check=True, capture_output=True)
    dest = next(p for p in [tmp_path / "Library/Application Support/krita/pykrita",
                            tmp_path / "xdg/krita/pykrita"] if p.exists())
    assert (dest / "uretim_ispati.desktop").exists() and (dest / "uretim_ispati/vendor/ecdsa").is_dir()
    assert not list(dest.rglob("__pycache__"))
    # Kurulan kopya, site-packages olmadan (Krita'nın Python'u gibi) içe aktarılabiliyor
    subprocess.run([sys.executable, "-I", "-S", "-c",
                    "import sys; sys.path.insert(0, sys.argv[1]); from uretim_ispati import kayit, kontrol",
                    str(dest)], check=True)
