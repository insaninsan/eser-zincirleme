"""Test/demo için örnek ara görüntüler üretir: adım adım çizilen basit bir ev resmi.

  python make_sample.py            -> samples/cizim/adim_01.png ... + samples/cizim_1piksel.png
"""
import os
import time
from pathlib import Path

from PIL import Image, ImageDraw

SIZE = (240, 180)


def _layers():
    """Her eleman bir çizim adımı: önceki adımların üstüne eklenir."""
    return [
        lambda d: d.rectangle([0, 0, 240, 120], fill=(170, 210, 245)),            # gökyüzü
        lambda d: d.rectangle([0, 120, 240, 180], fill=(110, 180, 90)),           # çimen
        lambda d: d.rectangle([70, 80, 170, 150], fill=(220, 190, 150)),          # duvar
        lambda d: d.polygon([(60, 82), (120, 35), (180, 82)], fill=(180, 70, 60)),  # çatı
        lambda d: (d.rectangle([108, 112, 132, 150], fill=(120, 80, 50)),         # kapı
                   d.rectangle([80, 95, 100, 112], fill=(250, 250, 200))),        # pencere
        lambda d: d.ellipse([190, 15, 225, 50], fill=(250, 215, 60)),             # güneş
    ]


def make_drawing_steps(folder, steps=6, start_ts=None, interval=40):
    """folder/adim_01.png ... üretir; dosya zamanlarını interval saniye arayla ayarlar."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    layers = _layers()[:steps]
    if start_ts is None:
        start_ts = time.time() - interval * len(layers) - 60
    image = Image.new("RGB", SIZE, "white")
    draw = ImageDraw.Draw(image)
    paths = []
    for i, layer in enumerate(layers, start=1):
        layer(draw)
        path = folder / f"adim_{i:02d}.png"
        image.save(path)
        ts = start_ts + (i - 1) * interval + (i * 7) % 11  # biraz düzensiz aralıklar
        os.utime(path, (ts, ts))  # "bu adım şu anda kaydedildi"
        paths.append(path)
    return paths


def change_one_pixel(src, dst):
    """Görüntünün tek bir pikselini değiştirip kaydeder (gözle fark edilmez)."""
    image = Image.open(src).convert("RGB")
    r, g, b = image.getpixel((0, 0))
    image.putpixel((0, 0), ((r + 1) % 256, g, b))
    image.save(dst)
    return Path(dst)


def compressed_copy(src, dst, scale=0.6, quality=60):
    """Küçültülüp JPEG olarak sıkıştırılmış kopya: baytları tamamen farklı, görünüşü aynı."""
    image = Image.open(src).convert("RGB")
    size = (max(1, int(image.width * scale)), max(1, int(image.height * scale)))
    image.resize(size, Image.LANCZOS).save(dst, "JPEG", quality=quality)
    return Path(dst)


def different_image(dst):
    """Ev resmiyle alakasız bir görsel (çapraz şeritler + daire)."""
    image = Image.new("RGB", SIZE, (30, 30, 60))
    draw = ImageDraw.Draw(image)
    for x in range(-SIZE[1], SIZE[0], 24):
        draw.line([(x, SIZE[1]), (x + SIZE[1], 0)], fill=(240, 120, 40), width=8)
    draw.ellipse([20, 20, 100, 100], fill=(60, 200, 220))
    image.save(dst)
    return Path(dst)


def make_sketch(dst, seed, size=(800, 560)):
    """Tuvalde serbest çizime benzeyen görsel: beyaz zemin, çizgiler, dolu şekiller."""
    import random
    rng = random.Random(seed)
    image = Image.new("RGB", size, "white")
    draw = ImageDraw.Draw(image)
    for _ in range(rng.randint(5, 25)):
        pts = [(rng.randint(0, size[0]), rng.randint(0, size[1])) for _ in range(2)]
        color = tuple(rng.randint(0, 255) for _ in range(3))
        box = [min(p[0] for p in pts), min(p[1] for p in pts), max(p[0] for p in pts), max(p[1] for p in pts)]
        kind = rng.random()
        if kind < 0.5:
            draw.line(pts, fill=color, width=rng.randint(2, 20))
        elif kind < 0.75:
            draw.rectangle(box, fill=color)
        else:
            draw.ellipse(box, fill=color)
    image.save(dst)
    return Path(dst)


if __name__ == "__main__":
    base = Path(__file__).parent / "samples"
    paths = make_drawing_steps(base / "cizim")
    changed = change_one_pixel(paths[-1], base / "cizim_1piksel.png")
    for p in paths:
        print(p.relative_to(base.parent), time.strftime("%H:%M:%S", time.localtime(p.stat().st_mtime)))
    print(changed.relative_to(base.parent), "(son adımın 1 pikseli değiştirilmiş kopyası)")
