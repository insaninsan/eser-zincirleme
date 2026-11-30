"""Algısal eşleşmenin ölçümü: hangi kopyaları yakalıyor, alakasız görselleri yanlışlıkla eşliyor mu?

  python bench_perceptual.py

Projenin gerçek fonksiyonlarını kullanır (perceptual.phash_hex / phash_variants).
'tek yön' = sadece görüntünün kendisi; '8 yön' = 4 dönüş x ayna (doğrulamanın yaptığı).
"""
import io
import random
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageOps

from make_sample import different_image, make_drawing_steps
from perceptual import MAX_DISTANCE, hamming, phash_hex, phash_variants


def to_bytes(image, fmt="PNG", **kw):
    buf = io.BytesIO()
    image.save(buf, fmt, **kw)
    return buf.getvalue()


def jpeg(image, scale=0.5, quality=50):
    small = image.resize((int(image.width * scale), int(image.height * scale)))
    return to_bytes(small.convert("RGB"), "JPEG", quality=quality)


def center_crop(image, keep):
    w, h = image.size
    dx, dy = int(w * (1 - keep) / 2), int(h * (1 - keep) / 2)
    return image.crop((dx, dy, w - dx, h - dy))


def copies(orig):
    """Özgün görselin değiştirilmiş kopyaları: ad -> bayt."""
    w, h = orig.size
    rot = lambda a: orig.rotate(a, fillcolor=(255, 255, 255))
    return {
        "JPEG, %50 boyut, kalite 50": jpeg(orig),
        "Gri tonlama": to_bytes(ImageOps.grayscale(orig)),
        "Kenarlardan %5 kırpma": to_bytes(center_crop(orig, 0.9)),
        "Kenarlardan %20 kırpma": to_bytes(center_crop(orig, 0.6)),
        "Sağdan %30 kırpma": to_bytes(orig.crop((0, 0, int(w * 0.7), h))),
        "3° döndürme": to_bytes(rot(3)),
        "5° döndürme": to_bytes(rot(5)),
        "-8° döndürme": to_bytes(rot(-8)),
        "90° döndürme": to_bytes(orig.rotate(90, expand=True)),
        "180° döndürme": to_bytes(orig.rotate(180)),
        "Yatay ayna": to_bytes(ImageOps.mirror(orig)),
        "Dikey ayna": to_bytes(ImageOps.flip(orig)),
        "Ayna + 90° + JPEG": jpeg(ImageOps.mirror(orig).rotate(90, expand=True)),
    }


def unrelated(folder, steps, n=30, seed=1):
    """Alakasız görseller: farklı bir resim, rastgele şekiller ve ev çiziminin erken adımları."""
    rng = random.Random(seed)
    out = {"farklı resim": different_image(folder / "farkli.png").read_bytes()}
    for i in range(n):
        image = Image.new("RGB", (240, 180), tuple(rng.randint(0, 255) for _ in range(3)))
        draw = ImageDraw.Draw(image)
        for _ in range(rng.randint(2, 8)):
            x0, y0 = rng.randint(0, 200), rng.randint(0, 140)
            box = [x0, y0, x0 + rng.randint(10, 120), y0 + rng.randint(10, 100)]
            shape = draw.ellipse if rng.random() < 0.5 else draw.rectangle
            shape(box, fill=tuple(rng.randint(0, 255) for _ in range(3)))
        out[f"rastgele {i}"] = to_bytes(image)
    for i, path in enumerate(steps[:4], start=1):
        out[f"ev, {i}. adım"] = path.read_bytes()
    return out


def other_houses(n=12, seed=7):
    """'Benzer ama farklı': başka kişilerin çizdiği başka ev resimleri (kopya DEĞİL).
    Gökyüzü, çimen, ev, çatı, kapı, pencere, güneş; ama renk, konum ve oranlar farklı."""
    rng = random.Random(seed)
    out = {}
    for i in range(n):
        image = Image.new("RGB", (240, 180), "white")
        d = ImageDraw.Draw(image)
        horizon = rng.randint(100, 140)
        d.rectangle([0, 0, 240, horizon], fill=(rng.randint(120, 200), rng.randint(180, 230), 245))
        d.rectangle([0, horizon, 240, 180], fill=(rng.randint(60, 140), rng.randint(150, 200), rng.randint(60, 110)))
        x0 = rng.randint(20, 120); wd = rng.randint(70, 110); top = horizon - rng.randint(40, 70)
        d.rectangle([x0, top, x0 + wd, horizon + 25], fill=(rng.randint(180, 240), rng.randint(150, 210), rng.randint(110, 170)))
        d.polygon([(x0 - 10, top + 2), (x0 + wd // 2, top - rng.randint(30, 55)), (x0 + wd + 10, top + 2)],
                  fill=(rng.randint(140, 200), rng.randint(40, 90), rng.randint(40, 80)))
        dx = x0 + rng.randint(30, wd - 30)
        d.rectangle([dx, horizon - 10, dx + 22, horizon + 25], fill=(110, 70, 45))
        d.rectangle([x0 + 8, top + 12, x0 + 28, top + 30], fill=(250, 250, 200))
        sx, sy = rng.randint(150, 205), rng.randint(5, 30)
        d.ellipse([sx, sy, sx + 32, sy + 32], fill=(250, rng.randint(190, 225), 60))
        out[f"başka ev {i}"] = to_bytes(image)
    return out


def single(data, stored):
    return hamming(phash_hex(data), stored)


def eight(data, stored):
    return min(hamming(h, stored) for _, h in phash_variants(data))


def main():
    folder = Path(tempfile.mkdtemp())
    steps = make_drawing_steps(folder / "ev", steps=6, start_ts=1_700_000_000)
    orig = Image.open(steps[-1]).convert("RGB")
    stored = phash_hex(steps[-1].read_bytes())  # mühüre yazılan
    mark = lambda d: "eşleşir" if d <= MAX_DISTANCE else "kaçar"

    print(f"Eşik: ≤ {MAX_DISTANCE} farklı bit (64 bitten)\n")
    print(f"{'Kopya':28s} {'tek yön':>8s}  {'8 yön':>6s}  sonuç")
    for name, data in copies(orig).items():
        d1, d8 = single(data, stored), eight(data, stored)
        print(f"{name:28s} {d1:8d}  {d8:6d}  {mark(d8)}")

    others = unrelated(folder, steps)
    d1s = [single(d, stored) for d in others.values()]
    d8s = [eight(d, stored) for d in others.values()]
    print(f"\nAlakasız görseller ({len(others)} adet), en küçük mesafe:")
    print(f"  tek yön: {min(d1s)}   8 yön: {min(d8s)}   "
          f"yanlış eşleşme (8 yön, ≤{MAX_DISTANCE}): {sum(d <= MAX_DISTANCE for d in d8s)}")

    houses = other_houses()
    h8 = [eight(d, stored) for d in houses.values()]
    print(f"\n'Benzer ama farklı' ({len(houses)} başka ev çizimi), pHash 8 yön en küçük mesafe: {min(h8)}  "
          f"yanlış eşleşme: {sum(d <= MAX_DISTANCE for d in h8)}")

    import embedding
    if not embedding.available():
        print("\n(SSCD modeli yok: models/ klasörüne indirilmedi, yapay sinir ağı ölçümü atlandı)")
        return
    from make_sample import make_sketch

    T = embedding.MIN_SIMILARITY

    def nn8(data, ref):  # doğrulamadaki gibi: 8 yönün en benzeri
        return max(embedding.cosine(v, ref) for _, v in embedding.embed_variants(data))

    # Projenin asıl kullanım alanı: tuvalde serbest çizim (800x560)
    sketch_path = make_sketch(folder / "tuval.png", seed=5001)
    sketch = Image.open(sketch_path).convert("RGB")
    s_ref = embedding.decode(embedding.encode(embedding.embed(sketch_path.read_bytes())))  # zincirdeki gibi
    s_phash = phash_hex(sketch_path.read_bytes())
    print(f"\n=== Tuval çizimi (800x560): pHash + yapay sinir ağı (SSCD, eşik ≥ {T}) ===")
    print(f"{'Kopya':28s} {'pHash 8 yön':>11s} {'SSCD':>6s}  birleşik sonuç")
    for name, data in copies(sketch).items():
        d8, s = eight(data, s_phash), nn8(data, s_ref)
        how = [m for m, ok in (("pHash", d8 <= MAX_DISTANCE), ("SSCD", s >= T)) if ok]
        print(f"{name:28s} {d8:11d} {s:6.2f}  {' + '.join(how) if how else 'kaçar'}")
    others_sk = [make_sketch(folder / f"baska{i}.png", seed=6000 + i).read_bytes() for i in range(20)]
    sk_sims = [nn8(d, s_ref) for d in others_sk]
    sk_ph = [eight(d, s_phash) for d in others_sk]
    print(f"{'Farklı tuval çizimleri (20)':28s} pHash en yakın {min(sk_ph)}, SSCD en yüksek {max(sk_sims):.2f}  "
          f"yanlış eşleşme: {sum(s >= T for s in sk_sims) + sum(d <= MAX_DISTANCE for d in sk_ph)}")

    # Bilinen sınır: aynı şablondaki (aynı kompozisyon) farklı çizimler
    big = lambda b: to_bytes(Image.open(io.BytesIO(b)).convert("RGB").resize((800, 600), Image.NEAREST))
    h_ref = embedding.embed(big(steps[-1].read_bytes()))
    h_sims = [nn8(big(d), h_ref) for d in houses.values()]
    print(f"\nBİLİNEN SINIR: aynı şablondaki {len(houses)} başka ev çizimi, SSCD en yüksek {max(h_sims):.2f}, "
          f"yanlış eşleşme {sum(s >= T for s in h_sims)}/{len(h_sims)} (pHash: {sum(d <= MAX_DISTANCE for d in h8)})")


if __name__ == "__main__":
    main()
