"""Eklentinin denetleyicisi: Krita panelinin düğmeleri ve zamanlayıcısı bunu çağırır.

Qt'ye ve Krita'ya BAĞLI DEĞİL (testler doğrudan çalıştırır). Panel sadece iki şey verir:
  - görüntü: Krita belgesinin o anki birleşik hâli (GUI iş parçacığında alınır)
  - encode(görüntü) -> PNG baytları (arka planda çalışır)
Ağ, imza ve kazma (PoW) TEK bir arka plan işçisinde sırayla yapılır: Krita donmaz,
adımlar sıra dışı gönderilmez. Bir adım işlenirken gelen yeni zamanlayıcı tıkı atlanır.
"""
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .kayit import DEFAULT_KEY, DEFAULT_NODE, Recorder, RecorderError, address

STEP_SECONDS = 30  # CLAUDE.md: her 30 saniyede bir (değişiklik yoksa adım yok)


class Controller:
    def __init__(self, encode):
        self.encode = encode
        self._worker = ThreadPoolExecutor(max_workers=1)
        self._lock = threading.Lock()
        self._busy = False
        self.recorder = None
        self.status, self.ok = "Kayıt başlamadı.", True
        self.final_path = None

    # ---------- durum (panel her yarım saniyede okur) ----------

    @property
    def recording(self):
        return self.recorder is not None and self.recorder.seal is None

    @property
    def sealed(self):
        return self.recorder is not None and self.recorder.seal is not None

    def summary(self):
        r = self.recorder
        if not r:
            return {"work": "–", "steps": 0, "creator": "–", "block": "–"}
        last = r.steps[-1] if r.steps else None
        return {"work": r.work_id[:12] + "…", "steps": len(r.steps), "creator": address(r.pubkey)[:12] + "…",
                "block": f"#{last['block']}" if last and last["block"] is not None else "–"}

    def _set(self, text, ok=True):
        self.status, self.ok = text, ok

    def _run(self, job, *args):
        """İşi arka plan işçisine ver. Önceki iş bitmediyse adım tıkını atla (birikmesin)."""
        with self._lock:
            if self._busy:
                return None
            self._busy = True

        def wrapped():
            try:
                job(*args)
            except RecorderError as e:
                self._set(str(e), ok=False)
            except Exception as e:  # beklenmeyen: paneli çökertme, göster
                self._set(f"Beklenmeyen hata: {e!r}", ok=False)
            finally:
                with self._lock:
                    self._busy = False
        return self._worker.submit(wrapped)

    # ---------- eylemler ----------

    def start(self, image, node_url=DEFAULT_NODE, key_path=DEFAULT_KEY):
        """Yeni eser: anahtarı yükle (yoksa oluştur) ve ilk adımı hemen al."""
        if self.recording:
            return None
        self.recorder = Recorder(node_url, key_path)
        self.final_path = None
        self._set(f"Kayıt başladı: her {STEP_SECONDS} sn'de bir, değişiklik varsa adım alınır.")
        return self.step(image)

    def step(self, image):
        """Zamanlayıcı ya da 'Şimdi adım al' düğmesi."""
        if not self.recording:
            return None
        return self._run(self._step_job, image)

    def _step_job(self, image):
        try:
            step = self.recorder.take_step(self.encode(image))
        except RecorderError as e:
            self._set(f"Adım kaydedilemedi ({e}); {STEP_SECONDS} sn sonra yeniden denenecek.", ok=False)
            return
        if step:
            block = f"blok #{step['block']}" if step["block"] is not None else "kazma bekliyor"
            self._set(f"Adım {step['step_no']} kaydedildi ({block}).")
        else:
            self._set("Değişiklik yok: adım alınmadı.")

    def finish(self, image, path):
        """Son hâli mühürle ve hash'i alınan PNG'nin AYNISINI path'e yaz (doğrulamada bu
        dosya bulunur; yeniden dışa aktarılan bir kopya bayt bayt farklı olabilir)."""
        if not self.recording:
            return None
        return self._run(self._finish_job, image, Path(path))

    def _finish_job(self, image, path):
        self._set("Bitiriliyor: son hâl kaydediliyor ve mühürleniyor…")
        seal = self.recorder.finish(self.encode(image))
        path.write_bytes(seal["png"])
        self.final_path = path
        self._set(f"Mühürlendi: {len(self.recorder.steps)} adım. Dosya: {path.name}. "
                  f"Doğrulamada bu dosyayı kullan; süreç paketini de kaydetmeyi unutma.")

    def save_package(self, path):
        if not self.recorder or not self.recorder.steps:
            return None
        return self._run(self._package_job, Path(path))

    def _package_job(self, path):
        self._set("Süreç paketi hazırlanıyor: kanıt (bloklar ve zaman damgası makbuzları) alınıyor…")
        proof, complete = self.recorder.fetch_proof()
        path.write_bytes(self.recorder.package(proof))
        note = ("taşınabilir kanıtla: düğüm olmadan doğrulanır" if complete
                else "kanıt makbuzsuz: zaman damgası henüz gelmedi" if proof
                else "kanıtsız: düğüme ulaşılamadı")
        self._set(f"Süreç paketi kaydedildi: {path.name} ({len(self.recorder.steps)} adım, {note}).")
