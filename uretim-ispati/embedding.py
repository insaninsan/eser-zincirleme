"""Yapay sinir ağı tabanlı görsel benzerlik: Meta'nın SSCD kopya tespit modeli.

Model görüntüyü 512 boyutlu bir vektöre (gömme / embedding) çevirir. Aynı görselin
değiştirilmiş kopyaları (kırpma, döndürme, renk, sıkıştırma) bu uzayda yakın düşer;
farklı içerikler uzak düşer. Benzerlik = kosinüs (1 aynı yön, 0 ilgisiz).

SSCD genel amaçlı bir model (CLIP gibi) DEĞİL: "aynı görselin kopyası mı?" sorusu için
eğitildi. Ölçüm: serbest çizimlerde kopyaları farklı çizimlerden temiz ayırıyor; ama aynı
şablondan çizilmiş benzer kompozisyonları (ör. hep aynı düzende ev resimleri) karıştırabiliyor.
Bu yüzden sonucu "kopya olabilir" diye gösteriyoruz, kesin kanıt olarak değil.

Model dosyası yoksa available() False döner; sistem pHash'e geri düşer.
"""
import base64
import io
import threading
import warnings
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError

MODEL_PATH = Path(__file__).parent / "models" / "sscd_disc_mixup.torchscript.pt"
DIM = 512
RESIZE = 288  # SSCD'nin önerdiği: kısa kenar 288 piksel
MEAN = np.array([0.485, 0.456, 0.406], dtype=np.float32)  # ImageNet normalizasyonu
STD = np.array([0.229, 0.224, 0.225], dtype=np.float32)
# Kalibrasyon (40 tuval benzeri çizim, 320 kopya, 1560 farklı çift): 0.65'te kopyaların
# %96.6'sı yakalandı, farklı çizimlerde yanlış eşleşme %0 (en yüksek 0.609).
MIN_SIMILARITY = 0.65

_model = None
_lock = threading.Lock()  # düğüm çok iş parçacıklı: model bir kez yüklensin


def available():
    return MODEL_PATH.exists()


def _load():
    global _model
    with _lock:
        if _model is None:
            import torch  # ağır: sadece gerektiğinde yükle
            with warnings.catch_warnings():  # torch.jit.load 'deprecated' uyarısı: model TorchScript olarak dağıtılıyor
                warnings.simplefilter("ignore", FutureWarning)
                _model = torch.jit.load(str(MODEL_PATH), map_location="cpu").eval()
    return _model


def _preprocess(image):
    image = image.convert("RGB")
    w, h = image.size
    scale = RESIZE / min(w, h)
    image = image.resize((max(1, round(w * scale)), max(1, round(h * scale))), Image.BILINEAR)
    array = (np.asarray(image, dtype=np.float32) / 255.0 - MEAN) / STD
    return array.transpose(2, 0, 1)  # HWC -> CHW


def embed_image(image):
    """PIL görüntüsünden birim uzunlukta 512'lik vektör."""
    import torch
    model = _load()
    batch = torch.from_numpy(_preprocess(image)).unsqueeze(0)
    # no_grad her çağrıda: torch'un gradyan ayarı iş parçacığına özel, düğüm ise
    # her isteği ayrı bir iş parçacığında işliyor
    with _lock, torch.no_grad():  # modeli aynı anda iki iş parçacığından çağırmayalım
        vector = model(batch)[0].numpy()
    return vector / np.linalg.norm(vector)


def embed(data: bytes):
    """Görüntü baytlarından gömme. Görüntü değilse ValueError."""
    try:
        with Image.open(io.BytesIO(data)) as image:
            image.load()
            return embed_image(image)
    except (UnidentifiedImageError, OSError) as e:
        raise ValueError(f"görüntü okunamadı: {e}") from e


def embed_variants(data: bytes):
    """8 yönün (4 dönüş x ayna) gömmeleri: [(açıklama, vektör), ...]. SSCD küçük açılara ve
    kırpmaya dayanıklı, ama 90°'lik dönüşlere değil; bunları sorgu tarafında deniyoruz."""
    from perceptual import _describe  # aynı açıklamalar: "90° döndürülmüş" vb.
    try:
        with Image.open(io.BytesIO(data)) as image:
            image.load()
            image = image.convert("RGB")
            out = []
            for mirror in (False, True):
                base = ImageOps.mirror(image) if mirror else image
                for rotation in (0, 90, 180, 270):
                    turned = base.rotate(rotation, expand=True) if rotation else base
                    out.append((_describe(mirror, rotation), embed_image(turned)))
            return out
    except (UnidentifiedImageError, OSError) as e:
        raise ValueError(f"görüntü okunamadı: {e}") from e


# ---------- Zincirde saklama: 512 x int8 -> base64 (~684 karakter) ----------

def encode(vector):
    """Vektörü 512 bayta sıkıştırır (int8). Kosinüs ölçekten bağımsız olduğu için
    her vektör kendi en büyük değerine göre ölçeklenir."""
    scale = 127 / max(np.abs(vector).max(), 1e-9)
    q = np.clip(np.round(vector * scale), -127, 127).astype(np.int8)
    return base64.b64encode(q.tobytes()).decode()


def decode(text):
    raw = base64.b64decode(text, validate=True)
    if len(raw) != DIM:
        raise ValueError("gömme 512 bayt olmalı")
    vector = np.frombuffer(raw, dtype=np.int8).astype(np.float32)
    return vector / max(np.linalg.norm(vector), 1e-9)


def is_valid_encoding(text):
    try:
        decode(text)
        return True
    except (ValueError, TypeError):
        return False


def cosine(a, b):
    return float(np.dot(a, b))  # ikisi de birim uzunlukta
