"""Sahtecilik maliyeti deneyi: hazır bir görsele (ör. bir yapay zekâ çıktısı) sahte bir
"çizim süreci" uydurmak ne kadar sürer, sistem neyi kaydeder, geriye ne iz kalır?

  python eval_forgery.py      (kendi geçici düğümünü bellekte açar; diske ve dışarıya yazmaz)

Üç sahte süreç üreticisi x iki gönderme biçimi:
  toplu        : 1 saatlik süreç BEYAN edilir, bütün adımlar tek seferde gönderilir.
  damla damla  : her adım üretildiği anda gönderilip kendi bloğunda kazılır (tuval gibi).
Ayrıca süreç paketi (ara görüntüler) açılırsa görülebilecek iki tanımlayıcı iz ölçülür.
Bunlar karar kuralı DEĞİL: gerçek insan çizimi verisi olmadan ayırt edicilikleri bilinmiyor.
"""
import io
import json
import random
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import numpy as np  # noqa: E402
import requests  # noqa: E402
from PIL import Image  # noqa: E402

from demo_scenarios import start_node  # noqa: E402
from make_sample import make_drawing_steps  # noqa: E402
from proof import Seal, Step, sha256_hex  # noqa: E402
from wallet import Wallet  # noqa: E402

N_STEPS = 20
CLAIMED = 3600          # toplu gönderimde beyan edilen süre (sn)
DRIP_DELAY = 0.5        # damla damla gönderimde adımlar arası gerçek bekleme (ölçek küçültülmüş)
DIFFICULTY = 4          # demo düğümüyle aynı
MAX_SIDE = 256


def png(arr):
    buf = io.BytesIO()
    Image.fromarray(arr.astype(np.uint8)).save(buf, "PNG")
    return buf.getvalue()


# ---------- Sahte süreç üreticileri: her biri adım görüntüleri döndürür, sonuncusu hedefin kendisi ----------

def reveal(target, n, rng):
    """Maske ile açma: hedef, beyaz zemin üzerinde rastgele karolar hâlinde parça parça açılır."""
    h, w, _ = target.shape
    tiles = [(y, x) for y in range(0, h, 16) for x in range(0, w, 16)]
    rng.shuffle(tiles)
    out, canvas = [], np.full_like(target, 255)
    for k in range(1, n + 1):
        for y, x in tiles[(k - 1) * len(tiles) // n: k * len(tiles) // n]:
            canvas[y:y + 16, x:x + 16] = target[y:y + 16, x:x + 16]
        out.append(canvas.copy())
    return out


def coarse_to_fine(target, n, rng):
    """Kabadan inceye: önce birkaç piksellik bulanık hâl, her adımda daha net."""
    h, w, _ = target.shape
    img, out = Image.fromarray(target), []
    for k in range(1, n):
        size = max(2, int(min(w, h) * (k / n) ** 2))
        small = img.resize((max(1, size * w // min(w, h)), max(1, size * h // min(w, h))), Image.BILINEAR)
        out.append(np.asarray(small.resize((w, h), Image.NEAREST)))
    return out + [target.copy()]


def strokes(target, n, rng, tries=600):
    """Sahte fırça: rastgele dikdörtgen fırça darbeleri; hedefe yaklaştırıyorsa kabul (açgözlü).
    Son adımda yaklaşık hâlden hedefin kendisine 'sıçrar' (mühürdeki dosya hedef olmalı)."""
    h, w, _ = target.shape
    t = target.astype(np.float32)
    canvas, out = np.full_like(t, 255.0), []
    for k in range(1, n):
        for _ in range(tries):
            bw, bh = rng.randint(3, max(4, w // 6)), rng.randint(3, max(4, h // 6))
            x, y = rng.randint(0, w - bw), rng.randint(0, h - bh)
            region = t[y:y + bh, x:x + bw]
            color = region.reshape(-1, 3).mean(0)
            before = np.square(canvas[y:y + bh, x:x + bw] - region).sum()
            if np.square(color - region).sum() < before:
                canvas[y:y + bh, x:x + bw] = color
        out.append(canvas.astype(np.uint8))
    return out + [target.copy()]


# ---------- Süreç paketinde görülebilecek izler (tanımlayıcı) ----------

def traces(frames):
    """son_adım: son adımda değişen piksel oranı.
    tek_seferde: son hâlde boş olmayan piksellerden, yalnızca BİR kez değişen ve o değişimde
    doğrudan son değerine ulaşanların oranı (maske ile açmada ~%100, boyamada düşük)."""
    a = np.stack([f.astype(np.int16) for f in frames])               # (adım, y, x, renk)
    before = np.concatenate([np.full_like(a[:1], 255), a[:-1]])        # ilk adımın öncesi boş tuval
    changed = np.abs(a - before).max(-1) > 8                           # (adım, y, x)
    final = a[-1]
    blank = np.abs(final - 255).max(-1) <= 8
    first = np.argmax(changed, 0)                                      # ilk değiştiği adım
    idx = np.repeat(first[None, :, :, None], 3, axis=-1)
    at_first = np.take_along_axis(a, idx, 0)[0]
    reached_final = np.abs(at_first - final).max(-1) <= 8
    once = ((changed.sum(0) == 1) & reached_final)[~blank].mean() if (~blank).any() else 0.0
    return float(changed[-1].mean()), float(once)


# ---------- Kayıt ----------

def records(frames, wallet, work_id, timestamps):
    steps, prev = [], ""
    for i, (f, ts) in enumerate(zip(frames, timestamps), 1):
        s = Step(work_id=work_id, step_no=i, prev_step_hash=prev, snapshot_hash=sha256_hex(png(f)),
                 tool="canvas", timestamp=ts).sign(wallet)  # "canvas" diye beyan: araç alanı da beyan
        steps.append(s)
        prev = s.tx_id
    seal = Seal(work_id=work_id, final_hash=steps[-1].snapshot_hash, perceptual_hash="", step_count=len(steps),
                first_step_at=steps[0].timestamp, last_step_hash=steps[-1].tx_id,
                timestamp=timestamps[-1] + 1).sign(wallet)
    return steps, seal


def post(url, rec):
    r = requests.post(f"{url}/transactions", json=rec.to_dict(), timeout=30)
    assert r.status_code == 201, r.text
    return r


def submit_batch(url, frames, wallet, work_id):
    now = time.time()
    ts = [now - CLAIMED + CLAIMED * i / (len(frames) - 1) - 5 for i in range(len(frames))]
    steps, seal = records(frames, wallet, work_id, ts)
    t0 = time.time()
    for rec in steps + [seal]:
        post(url, rec)
    requests.post(f"{url}/mine", timeout=60)
    return time.time() - t0


def submit_drip(url, frames, wallet, work_id):
    t0, prev, steps = time.time(), "", []
    for i, f in enumerate(frames, 1):
        s = Step(work_id=work_id, step_no=i, prev_step_hash=prev, snapshot_hash=sha256_hex(png(f)),
                 tool="canvas", timestamp=time.time()).sign(wallet)
        post(url, s)
        requests.post(f"{url}/mine", timeout=60)
        steps.append(s)
        prev = s.tx_id
        time.sleep(DRIP_DELAY)
    seal = Seal(work_id=work_id, final_hash=steps[-1].snapshot_hash, perceptual_hash="", step_count=len(steps),
                first_step_at=steps[0].timestamp, last_step_hash=steps[-1].tx_id, timestamp=time.time()).sign(wallet)
    post(url, seal)
    requests.post(f"{url}/mine", timeout=60)
    return time.time() - t0


def load_target():
    """Hazır görsel: indirilen müze eserlerinden biri (yoksa örnek bir resim)."""
    meta = Path(__file__).parent / "samples" / "gercek" / "eserler.json"
    if meta.exists():
        def aspect(m):
            with Image.open(meta.parent / f"{m['id']}.jpg") as im:
                return im.width / im.height
        item = next(m for m in json.loads(meta.read_text())
                    if m["group"] == "degas" and 0.6 <= aspect(m) <= 1.6)
        path, name = meta.parent / f"{item['id']}.jpg", f"{item['title']} ({item['creator'].split('(')[0].strip()})"
    else:
        from make_sample import different_image
        path, name = different_image(Path(__file__).parent / "samples" / "farkli.png"), "örnek resim"
    img = Image.open(path).convert("RGB")
    img.thumbnail((MAX_SIDE, MAX_SIDE))
    return np.asarray(img), name


def main():
    rng = random.Random(42)
    target, name = load_target()
    print(f"Hazır görsel: {name}, {target.shape[1]}x{target.shape[0]}; {N_STEPS} adımlık sahte süreç")
    url, app, server = start_node(DIFFICULTY)
    wallet, rows = Wallet(), []
    try:
        for label, gen in [("maske ile açma", reveal), ("kabadan inceye", coarse_to_fine), ("sahte fırça", strokes)]:
            t0 = time.time()
            frames = gen(target, N_STEPS, rng)
            gen_s = time.time() - t0
            jump, once = traces(frames)
            for mode, submit in [("toplu", submit_batch), ("damla damla", submit_drip)]:
                work_id = f"sahte-{label.split()[0]}-{mode.split()[0]}"
                rec_s = submit(url, frames, wallet, work_id)
                work = requests.get(f"{url}/work/{work_id}", timeout=30).json()
                rows.append((label, mode, gen_s, rec_s, work["seal"] is not None, work["recording"], jump, once))
        # Karşılaştırma: "gerçek gibi" süreç = örnek ev çiziminin adımları (yapay; insan çizimi DEĞİL)
        with tempfile.TemporaryDirectory() as d:  # demo klasörüne (samples/cizim) dokunma
            house = [np.asarray(Image.open(f).convert("RGB")) for f in make_drawing_steps(Path(d))]
        ref = traces(house)
    finally:
        server.shutdown()

    print(f"\n{'üretici':15s} {'gönderim':12s} {'üretim':>8s} {'gönderim':>9s} {'kabul':>6s}  kayıt biçimi")
    for label, mode, gen_s, rec_s, sealed, recording, _, _ in rows:
        print(f"{label:15s} {mode:12s} {gen_s:7.2f}s {rec_s:8.1f}s {'✓' if sealed else '✗':>6s}  {recording['text']}")
    print(f"\nSüreç paketinde görülebilecek izler (tanımlayıcı; karar kuralı değil):")
    print(f"{'süreç':28s} {'son adımda değişen':>20s} {'tek seferde son hâline':>24s}")
    seen = set()
    for label, _, _, _, _, _, jump, once in rows:
        if label not in seen:
            seen.add(label)
            print(f"{label:28s} {'%' + format(100 * jump, '.0f'):>20s} {'%' + format(100 * once, '.0f'):>24s}")
    print(f"{'örnek ev çizimi (yapay)':28s} {'%' + format(100 * ref[0], '.0f'):>20s} {'%' + format(100 * ref[1], '.0f'):>24s}")
    real = N_STEPS * DRIP_DELAY
    print(f"\nDamla damla gönderim ölçeği: adımlar arası {DRIP_DELAY} sn ({real:.0f} sn'lik 'canlı' süreç). "
          f"1 saatlik canlı görünen süreç = 1 saat gerçek zaman; insan emeği 0, aynı anda çok sayıda eser.")


if __name__ == "__main__":
    main()
