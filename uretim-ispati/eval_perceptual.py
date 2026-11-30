"""Algısal eşiklerin GERÇEK eserlerle ölçümü (pHash ≤ MAX_DISTANCE, SSCD ≥ MIN_SIMILARITY).

  python eval_data.py                 # önce veri: samples/gercek/ (CC0 müze eserleri)
  python eval_perceptual.py           # ölç (~10 dk; ham sonuç samples/gercek/olcum.json'a)
  python eval_perceptual.py --analiz  # sadece kayıtlı ölçümden tabloları yeniden üret

Ölçülen iki şey (doğrulamanın yaptığı gibi: sorgu 8 yönde denenir, kayıttaki gömme int8):
  1) Kopyalar bulunuyor mu?  Her eserin 15 türde değiştirilmiş kopyası.
  2) Farklı eserler yanlışlıkla eşleşiyor mu?  Her eser, diğer 112 esere karşı sorgulanır;
     aynı sanatçı / aynı grup (üslup, seri) ayrıca raporlanır.
"""
import argparse
import io
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))  # -I ile çalışırken proje modülleri bulunsun

import numpy as np  # noqa: E402
from PIL import Image, ImageDraw, ImageEnhance, ImageOps  # noqa: E402

import embedding  # noqa: E402
from bench_perceptual import center_crop, jpeg, to_bytes  # noqa: E402
from perceptual import MAX_DISTANCE, hamming, phash_hex, phash_variants  # noqa: E402

DATA = Path(__file__).parent / "samples" / "gercek"
RESULT = DATA / "olcum.json"


def copies(orig):
    """Özgün eserin değiştirilmiş kopyaları: ad -> bayt."""
    w, h = orig.size
    rot = lambda a: orig.rotate(a, fillcolor=(255, 255, 255))
    marked = orig.copy()
    ImageDraw.Draw(marked).text((w * 0.05, h * 0.85), "(c) kopyaci 2026", fill=(255, 255, 255))
    return {
        "JPEG, %50 boyut, kalite 50": jpeg(orig),
        "Ekran görüntüsü (%80, PNG)": to_bytes(orig.resize((int(w * 0.8), int(h * 0.8)))),
        "Gri tonlama": to_bytes(ImageOps.grayscale(orig)),
        "Parlaklık +%25": to_bytes(ImageEnhance.Brightness(orig).enhance(1.25)),
        "Filigran yazısı": to_bytes(marked),
        "Kenarlardan %5 kırpma": to_bytes(center_crop(orig, 0.9)),
        "Kenarlardan %20 kırpma": to_bytes(center_crop(orig, 0.6)),
        "Sağdan %30 kırpma": to_bytes(orig.crop((0, 0, int(w * 0.7), h))),
        "3° döndürme": to_bytes(rot(3)),
        "-8° döndürme": to_bytes(rot(-8)),
        "90° döndürme": to_bytes(orig.rotate(90, expand=True)),
        "180° döndürme": to_bytes(orig.rotate(180)),
        "Yatay ayna": to_bytes(ImageOps.mirror(orig)),
        "Ayna + 90° + JPEG": jpeg(ImageOps.mirror(orig).rotate(90, expand=True)),
        "Kırpma %10 + JPEG + ayna": jpeg(ImageOps.mirror(center_crop(orig, 0.8)), scale=0.7, quality=60),
    }


def query(data):
    """Doğrulamanın sorgu tarafı: 8 yönün pHash'leri ve SSCD gömmeleri."""
    return [h for _, h in phash_variants(data)], np.stack([v for _, v in embedding.embed_variants(data)])


def match(q, ref):
    """Sorgunun bir kayda en yakın hâli: (en küçük pHash mesafesi, en büyük SSCD benzerliği)."""
    hashes, vectors = q
    return min(hamming(h, ref["phash"]) for h in hashes), float((vectors @ ref["vec"]).max())


def measure():
    meta = json.loads((DATA / "eserler.json").read_text())
    items = [m for m in meta if (DATA / f"{m['id']}.jpg").exists()]
    print(f"{len(items)} eser; kayıtlar (mühürdeki pHash ve int8 gömme) hesaplanıyor…")
    t0 = time.time()
    refs, queries = [], []
    for m in items:
        data = (DATA / f"{m['id']}.jpg").read_bytes()
        refs.append({"phash": phash_hex(data),
                     "vec": embedding.decode(embedding.encode(embedding.embed(data)))})
        queries.append(query(data))

    # 2) Farklı eserler: j'yi sorgula, i'nin kaydıyla karşılaştır (i != j)
    pairs = []
    for i, mi in enumerate(items):
        for j, mj in enumerate(items):
            if i != j:
                d, s = match(queries[j], refs[i])
                pairs.append({"a": mi["id"], "b": mj["id"], "same_group": mi["group"] == mj["group"],
                              "same_artist": mi["creator"].split("(")[0] == mj["creator"].split("(")[0],
                              "phash": d, "sscd": round(s, 4)})
    print(f"  {len(pairs)} farklı-eser çifti ölçüldü ({time.time() - t0:.0f} sn)")

    # 1) Kopyalar
    found = []
    for k, m in enumerate(items):
        with Image.open(DATA / f"{m['id']}.jpg") as im:
            orig = im.convert("RGB")
        for name, data in copies(orig).items():
            d, s = match(query(data), refs[k])
            found.append({"id": m["id"], "copy": name, "phash": d, "sscd": round(s, 4)})
        if (k + 1) % 10 == 0:
            print(f"  kopyalar: {k + 1}/{len(items)} eser ({time.time() - t0:.0f} sn)")
    RESULT.write_text(json.dumps({"items": items, "copies": found, "pairs": pairs}, ensure_ascii=False))
    print(f"ham ölçüm kaydedildi: {RESULT}")


def pct(n, total):
    return f"%{100 * n / total:5.1f} ({n}/{total})" if total else "-"


def analyze():
    res = json.loads(RESULT.read_text())
    items = {m["id"]: m for m in res["items"]}
    copies_, pairs = res["copies"], res["pairs"]
    hit = lambda r, d=MAX_DISTANCE, s=embedding.MIN_SIMILARITY: r["phash"] <= d or r["sscd"] >= s
    print(f"\nVeri: {len(items)} CC0 eser (Cleveland Museum of Art), "
          f"{len(copies_)} kopya, {len(pairs)} farklı-eser çifti")
    print(f"Eşikler: pHash ≤ {MAX_DISTANCE} bit, SSCD ≥ {embedding.MIN_SIMILARITY}\n")

    print("1) KOPYALAR BULUNUYOR MU? (doğru eşleşme oranı)")
    print(f"   {'kopya türü':28s} {'pHash':>16s} {'SSCD':>16s} {'ikisi birlikte':>16s}")
    for name in dict.fromkeys(r["copy"] for r in copies_):
        rows = [r for r in copies_ if r["copy"] == name]
        ph = sum(r["phash"] <= MAX_DISTANCE for r in rows)
        nn = sum(r["sscd"] >= embedding.MIN_SIMILARITY for r in rows)
        both = sum(hit(r) for r in rows)
        print(f"   {name:28s} {pct(ph, len(rows)):>16s} {pct(nn, len(rows)):>16s} {pct(both, len(rows)):>16s}")
    total = sum(hit(r) for r in copies_)
    print(f"   {'TOPLAM':28s} {'':>16s} {'':>16s} {pct(total, len(copies_)):>16s}")

    print("\n2) FARKLI ESERLER YANLIŞLIKLA EŞLEŞİYOR MU? (yanlış eşleşme oranı)")
    for label, rows in [("tüm çiftler", pairs),
                        ("aynı grup (sanatçı/seri)", [p for p in pairs if p["same_group"]]),
                        ("farklı grup", [p for p in pairs if not p["same_group"]])]:
        ph = sum(p["phash"] <= MAX_DISTANCE for p in rows)
        nn = sum(p["sscd"] >= embedding.MIN_SIMILARITY for p in rows)
        print(f"   {label:26s} pHash {pct(ph, len(rows)):>20s}   SSCD {pct(nn, len(rows)):>20s}")
    worst = sorted(pairs, key=lambda p: -p["sscd"])[:5]
    print("   En benzer farklı eser çiftleri (SSCD):")
    for p in worst:
        a, b = items[p["a"]], items[p["b"]]
        print(f"     {p['sscd']:.2f}  pHash {p['phash']:2d}  {a['title'][:32]!r} ~ {b['title'][:32]!r} ({a['group']}/{b['group']})")
    closest = min(pairs, key=lambda p: p["phash"])
    print(f"   En yakın pHash çifti: {closest['phash']} bit "
          f"({items[closest['a']]['title'][:30]!r} ~ {items[closest['b']]['title'][:30]!r})")

    print("\n3) EŞİK TARAMASI (kopyaların bulunma oranı / farklı eserlerin yanlış eşleşme oranı)")
    print("   pHash eşiği:  " + "  ".join(
        f"≤{d}: %{100 * np.mean([r['phash'] <= d for r in copies_]):.0f}/%{100 * np.mean([p['phash'] <= d for p in pairs]):.2f}"
        for d in (4, 6, 8, 10, 12, 14, 16)))
    print("   SSCD eşiği:   " + "  ".join(
        f"≥{s}: %{100 * np.mean([r['sscd'] >= s for r in copies_]):.0f}/%{100 * np.mean([p['sscd'] >= s for p in pairs]):.2f}"
        for s in (0.5, 0.55, 0.6, 0.65, 0.7, 0.75, 0.8)))
    neg = np.array([p["sscd"] for p in pairs])
    print(f"   Farklı eserlerde SSCD: ortalama {neg.mean():.2f}, %99'luk dilim {np.quantile(neg, 0.99):.2f}, "
          f"en yüksek {neg.max():.2f}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--analiz", action="store_true", help="ölçmeden, kayıtlı sonuçtan tablolar")
    args = parser.parse_args()
    if not args.analiz:
        if not embedding.available():
            sys.exit("SSCD modeli yok (models/); önce modeli kur")
        measure()
    analyze()
