"""Kontrol merkezinin (web paneli) yardımcıları: Krita durumu ve arka planda betik çalıştırma.

Panel YENİ bir iş mantığı içermez: komut satırından çalışan betikleri (demo_scenarios.py,
demo.py, eval_forgery.py, eval_perceptual.py, krita_eklenti/kur.sh) aynen çalıştırır ve
çıktılarını gösterir. Sadece aşağıdaki sabit listedeki işler çalıştırılabilir; düğüm de
bu uç noktaları yalnızca bu bilgisayardan gelen isteklere açar (node.py: local_only).
"""
import os
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).parent
PLUGIN_SRC = ROOT / "krita_eklenti" / "uretim_ispati"
MAX_OUTPUT = 200_000   # karakter: çıktı sınırsız büyümesin
JOB_TIMEOUT = 900      # sn: takılan bir betik sonsuza kadar çalışmasın

# Panelden çalıştırılabilen işler (başka hiçbir komut çalıştırılmaz)
JOBS = {
    "senaryolar": {"title": "Dört demo senaryosu", "cmd": [sys.executable, "demo_scenarios.py"],
                   "about": "Kendi geçici düğümünde: çok adımlı eser, tek adımlık kopya, sıkıştırılmış kopya, "
                            "geçmişe sahte adım ekleme denemeleri. Bu düğümün zincirine dokunmaz."},
    "ag": {"title": "Üç düğümlü ağ", "cmd": [sys.executable, "demo.py"],
           "about": "A, B, C düğümleri boş portlarda bellekte açılır: kayıtlar yayılır, mühürden sonra adım "
                    "reddedilir, geride kalan düğüm en uzun zinciri yakalar."},
    "sahtecilik": {"title": "Sahtecilik maliyeti deneyi", "cmd": [sys.executable, "-I", "eval_forgery.py"],
                   "about": "Hazır bir görsele üç yöntemle sahte süreç uydurulur; toplu ve damla damla gönderilir. "
                            "Kendi geçici düğümünde, ~1-2 dakika."},
    "algisal": {"title": "Algısal eşik ölçümü (kayıtlı sonuç)",
                "cmd": [sys.executable, "-I", "eval_perceptual.py", "--analiz"],
                "about": "113 gerçek müze eseriyle yapılmış ölçümün tabloları (ham sonuç: samples/gercek/olcum.json). "
                         "Ölçümün kendisi ~13 dk sürdüğü için panelden değil komut satırından yapılır."},
}


class JobRunner:
    """Her iş için en fazla bir çalışan süreç; çıktı satır satır biriktirilir."""

    def __init__(self, jobs=None, cwd=ROOT):
        self.jobs, self.cwd = jobs if jobs is not None else JOBS, cwd
        self._state, self._lock = {}, threading.Lock()

    def start(self, name):
        spec = self.jobs[name]  # bilinmeyen iş: KeyError (çağıran 404 döner)
        with self._lock:
            state = self._state.get(name)
            if state and state["running"]:
                return dict(state)
            state = {"name": name, "title": spec["title"], "running": True, "output": "",
                     "returncode": None, "started": time.time(), "finished": None}
            self._state[name] = state
        threading.Thread(target=self._run, args=(state, spec["cmd"]), daemon=True).start()
        return dict(state)

    def _run(self, state, cmd):
        try:
            proc = subprocess.Popen(cmd, cwd=self.cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                    text=True, env={**os.environ, "PYTHONUNBUFFERED": "1"})
            killer = threading.Timer(JOB_TIMEOUT, proc.kill)
            killer.start()
            for line in proc.stdout:
                if len(state["output"]) < MAX_OUTPUT:
                    state["output"] += line
            state["returncode"] = proc.wait()
            killer.cancel()
        except OSError as e:
            state["output"] += f"\nHATA: başlatılamadı ({e})"
            state["returncode"] = -1
        finally:
            state["finished"] = time.time()
            state["running"] = False

    def get(self, name):
        with self._lock:
            state = self._state.get(name)
            return dict(state) if state else None


# ---------- Krita ----------

def krita_paths(home=None, platform=None):
    home, platform = Path(home or Path.home()), platform or sys.platform
    if platform == "darwin":
        return {"app": Path("/Applications/krita.app"),
                "pykrita": home / "Library/Application Support/krita/pykrita",
                "rc": home / "Library/Preferences/kritarc"}
    data = Path(os.environ.get("XDG_DATA_HOME", home / ".local/share"))
    app = shutil.which("krita")
    return {"app": Path(app) if app else None, "pykrita": data / "krita/pykrita", "rc": home / ".config/kritarc"}


def _files(folder):
    return {p.relative_to(folder): p for p in folder.rglob("*")
            if p.is_file() and "__pycache__" not in p.parts}


def krita_status(paths=None, source=PLUGIN_SRC):
    """Krita kurulu mu, eklenti kurulu ve güncel mi, Krita'da etkin mi?"""
    paths = paths or krita_paths()
    installed_dir = paths["pykrita"] / "uretim_ispati"
    plugin = installed_dir.is_dir() and (paths["pykrita"] / "uretim_ispati.desktop").is_file()
    up_to_date = False
    if plugin:
        src, dst = _files(source), _files(installed_dir)
        up_to_date = set(src) <= set(dst) and all(src[k].read_bytes() == dst[k].read_bytes() for k in src)
    rc = paths["rc"]
    enabled = rc.is_file() and "enable_uretim_ispati=true" in rc.read_text(errors="replace")
    return {"krita": bool(paths["app"] and Path(paths["app"]).exists()), "plugin": plugin,
            "up_to_date": up_to_date, "enabled": enabled, "plugin_dir": str(paths["pykrita"])}


def install_krita_plugin():
    """krita_eklenti/kur.sh'i çalıştırır (komut satırındakinin aynısı). Dönen: (başarılı mı, çıktı)."""
    r = subprocess.run(["sh", str(ROOT / "krita_eklenti" / "kur.sh")], capture_output=True, text=True, timeout=60)
    return r.returncode == 0, (r.stdout + r.stderr).strip()
