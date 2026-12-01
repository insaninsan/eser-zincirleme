"""Krita eklentisinin çekirdeği: imzalı adım/mühür kayıtları, düğüme gönderme, süreç paketi.

Krita'ya ve Qt'ye BAĞLI DEĞİL: projenin testleri bu dosyayı doğrudan çalıştırır.
Kayıt biçimi Üretim İspatı'yla birebir aynı olmalı:
  - imza: proof._SignedRecord (tx_id = imza hariç alanların sıralı JSON'unun SHA-256'sı,
    imza = secp256k1 ECDSA, mesaj tx_id metni, özet SHA-256)
  - paket: package.build_package (sıkıştırmasız zip, aynı manifest)
Krita'nın kendi Python'unda ecdsa kütüphanesi yok; eklentiyle birlikte gelen kopya
(vendor/, MIT lisanslı ecdsa ve six) kullanılır. Ağ için sadece standart kütüphane (urllib).
"""
import hashlib
import io
import json
import os
import sys
import time
import urllib.error
import urllib.request
import uuid
import zipfile
from pathlib import Path

try:
    from ecdsa import SECP256k1, SigningKey
except ImportError:  # Krita'nın Python'u: eklentiyle gelen kopyayı kullan
    sys.path.insert(0, str(Path(__file__).parent / "vendor"))
    from ecdsa import SECP256k1, SigningKey

DEFAULT_NODE = "http://127.0.0.1:5001"
DEFAULT_KEY = Path.home() / ".uretim-ispati" / "uretici.key"
TIMEOUT = 60  # sn; kazma (PoW) birkaç saniye sürebilir
TOOL = "krita"

STEP_FIELDS = ("work_id", "step_no", "prev_step_hash", "snapshot_hash", "tool", "timestamp")
SEAL_FIELDS = ("work_id", "final_hash", "perceptual_hash", "embedding", "step_count",
               "first_step_at", "last_step_hash", "timestamp")

PACKAGE_FORMAT = "uretim-ispati-paket/1"
_ZIP_TIME = (1980, 1, 1, 0, 0, 0)


class RecorderError(Exception):
    """Düğüme ulaşılamadı ya da düğüm kaydı reddetti."""


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


# ---------- Anahtar (özel anahtar sadece bu bilgisayarda) ----------

def load_or_create_key(path=DEFAULT_KEY):
    """wallet.Wallet ile aynı dosya biçimi: tek satır hex özel anahtar, izinler 600."""
    path = Path(path)
    if path.exists():
        return SigningKey.from_string(bytes.fromhex(path.read_text().strip()), curve=SECP256k1)
    key = SigningKey.generate(curve=SECP256k1)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(key.to_string().hex() + "\n")
    return key


def public_key_hex(key):
    return key.get_verifying_key().to_string().hex()  # 04 öneksiz x||y, 128 hex


def address(pub_hex):
    return hashlib.sha256(bytes.fromhex(pub_hex)).hexdigest()[:40]  # wallet.address_from_public_key


# ---------- Kayıtlar: proof._SignedRecord ile aynı ----------

def signed_record(key, record_type, fields):
    payload = {**fields, "type": record_type, "creator_pubkey": public_key_hex(key)}
    tx_id = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
    signature = key.sign(tx_id.encode(), hashfunc=hashlib.sha256).hex()
    return {**payload, "signature": signature}, tx_id


# ---------- Süreç paketi: package.build_package ile aynı ----------

def build_package(work_id, creator_pubkey, final_hash, step_images, proof=None):
    """step_images: [(step_no, bayt, uzantı)] -> zip baytları. proof: düğümün /proof çıktısı
    (taşınabilir kanıt; varsa paket hiçbir düğüme sormadan doğrulanır)."""
    manifest = {"format": PACKAGE_FORMAT, "work_id": work_id, "creator_pubkey": creator_pubkey,
                "final_hash": final_hash, "steps": []}
    files = []
    for step_no, data, ext in step_images:
        name = f"adimlar/adim_{step_no:03d}.{ext}"
        manifest["steps"].append({"step_no": step_no, "file": name, "snapshot_hash": sha256_hex(data)})
        files.append((name, data))
    head = [("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2).encode())]
    if proof is not None:
        head.append(("kanit.json", json.dumps(proof, indent=1).encode()))
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_STORED) as zf:
        for name, data in head + files:
            zf.writestr(zipfile.ZipInfo(name, date_time=_ZIP_TIME), data)
    return buf.getvalue()


# ---------- Düğüm ----------

def _request(url, data=None, content_type="application/json"):
    req = urllib.request.Request(url, data=data, method="POST" if data is not None else "GET",
                                 headers={"Content-Type": content_type} if data is not None else {})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            return json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        try:
            msg = json.loads(e.read()).get("error", "")
        except ValueError:
            msg = ""
        raise RecorderError(f"düğüm reddetti (HTTP {e.code}{': ' + msg if msg else ''})") from e
    except (urllib.error.URLError, OSError) as e:
        raise RecorderError(f"düğüme ulaşılamadı: {getattr(e, 'reason', e)}") from e


class Recorder:
    """Tek bir eserin kaydı: adımlar, mühür, süreç paketi.
    Tuvaldeki gibi her adım oluştuğu anda gönderilir ve kendi bloğunda kazılır
    (doğrulamada "Kayıt biçimi: canlı" görünsün diye)."""

    def __init__(self, node_url=DEFAULT_NODE, key_path=DEFAULT_KEY, tool=TOOL):
        self.node_url = node_url.rstrip("/")
        self.key = load_or_create_key(key_path)
        self.pubkey = public_key_hex(self.key)
        self.tool = tool
        self.work_id = uuid.uuid4().hex
        self.steps = []   # [{"step_no", "tx_id", "snapshot_hash", "timestamp", "block", "png"}]
        self.seal = None  # {"tx_id", "final_hash", "block", "png"}

    @property
    def last_hash(self):
        return self.steps[-1]["snapshot_hash"] if self.steps else None

    def _post(self, path, record):
        return _request(self.node_url + path, json.dumps(record).encode())

    def _mine(self):
        """Bekleyen kayıtları bloğa koy. Başarısızsa kayıt düğümde bekler; bir sonraki
        kazmada bloğa girer (kayıt kaybolmaz)."""
        try:
            return _request(self.node_url + "/mine", b"")["index"]
        except (RecorderError, KeyError):
            return None

    def take_step(self, png, now=None):
        """Görüntü son adımdan farklıysa yeni adım kaydeder. Değişiklik yoksa None."""
        if self.seal:
            raise RecorderError("eser mühürlendi: yeni adım eklenemez")
        snapshot = sha256_hex(png)
        if snapshot == self.last_hash:
            return None
        prev = self.steps[-1] if self.steps else None
        fields = {"work_id": self.work_id, "step_no": len(self.steps) + 1,
                  "prev_step_hash": prev["tx_id"] if prev else "", "snapshot_hash": snapshot,
                  "tool": self.tool, "timestamp": time.time() if now is None else now}
        if prev and fields["timestamp"] < prev["timestamp"]:
            fields["timestamp"] = prev["timestamp"]  # zincir zamanın geriye gitmesini reddeder
        record, tx_id = signed_record(self.key, "step", fields)
        self._post("/transactions", record)  # reddedilirse RecorderError: adım eklenmez
        step = {"step_no": fields["step_no"], "tx_id": tx_id, "snapshot_hash": snapshot,
                "timestamp": fields["timestamp"], "block": self._mine(), "png": png}
        self.steps.append(step)
        return step

    def finish(self, png, now=None):
        """Son hâli (gerekirse son adım olarak) kaydeder ve mühürler. Dönen: mühür bilgisi.
        Doğrulamada bulunması için paylaşılacak dosya TAM OLARAK bu png baytları olmalı."""
        if self.seal:
            return self.seal
        self.take_step(png, now)
        if not self.steps:
            raise RecorderError("kaydedilmiş adım yok")
        # Algısal hash ve SSCD gömmesi düğümde hesaplanır (tuvaldeki gibi); görüntü saklanmaz
        try:
            fp = _request(self.node_url + "/fingerprint", png, "application/octet-stream")
        except RecorderError:
            fp = {}
        last = self.steps[-1]
        fields = {"work_id": self.work_id, "final_hash": last["snapshot_hash"],
                  "perceptual_hash": fp.get("phash", ""), "embedding": fp.get("embedding", ""),
                  "step_count": len(self.steps), "first_step_at": self.steps[0]["timestamp"],
                  "last_step_hash": last["tx_id"],
                  "timestamp": max(time.time() if now is None else now, last["timestamp"])}
        record, tx_id = signed_record(self.key, "seal", fields)
        self._post("/transactions", record)
        self.seal = {"tx_id": tx_id, "final_hash": last["snapshot_hash"], "block": self._mine(), "png": png}
        return self.seal

    def fetch_proof(self, wait=20.0):
        """Düğümden taşınabilir kanıt (bloklar + makbuzlar). Makbuz henüz yoksa 'wait' sn'ye
        kadar bekler. Dönen: (kanıt ya da None, complete). Düğüme ulaşılamazsa (None, False)."""
        deadline = time.time() + wait
        while True:
            try:
                data = _request(f"{self.node_url}/proof/{self.work_id}")
            except RecorderError:
                return None, False
            if data.get("complete") or not data.get("timestamping") or time.time() >= deadline:
                return data.get("proof"), bool(data.get("complete"))
            time.sleep(1)

    def package(self, proof=None):
        """Süreç paketi (zip baytları): ara görüntüler üreticide kalır. proof verilirse paket
        taşınabilir kanıtı da taşır ve hiçbir düğüme sormadan doğrulanabilir."""
        final = self.seal["final_hash"] if self.seal else (self.last_hash or "")
        return build_package(self.work_id, self.pubkey, final,
                             [(s["step_no"], s["png"], "png") for s in self.steps], proof)
