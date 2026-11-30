"""Ölçüm verisi: Cleveland Museum of Art Open Access (CC0) eserlerini indirir.

  python eval_data.py            -> samples/gercek/<id>.jpg (en uzun kenar 512 px) + eserler.json
  python eval_data.py --dry-run  -> sadece neyin indirileceğini listeler

Neden bu veri: algısal eşikler (pHash, SSCD) şimdiye kadar yapay şekillerle ölçüldü.
Gerçek eserlerde, özellikle aynı sanatçının aynı üsluptaki ya da aynı serideki eserlerinde
yanlış eşleşme olup olmadığını görmek için bu gruplar seçildi.
Dışarı giden: sadece arama istekleri ve görsel indirme (proje ya da kişisel bilgi yok).
"""
import argparse
import io
import json
import sys
import time
from pathlib import Path

import requests
from PIL import Image

API = "https://openaccess-api.clevelandart.org/api/artworks/"
OUT = Path(__file__).parent / "samples" / "gercek"
HEADERS = {"User-Agent": "uretim-ispati-eval/1.0"}
MAX_SIDE = 512

# (grup adı, arama parametreleri, sanatçı adında aranacak metin ya da None, kaç eser)
GROUPS = [
    ("rembrandt", {"q": "Rembrandt", "type": "Print"}, "Rembrandt", 12),
    ("goya", {"q": "Goya Caprichos", "type": "Print"}, "Goya", 12),
    ("piranesi", {"q": "Piranesi", "type": "Print"}, "Piranesi", 12),
    ("durer", {"q": "Dürer", "type": "Print"}, "Dürer", 12),
    ("hiroshige", {"q": "Hiroshige", "type": "Print"}, "Hiroshige", 12),
    ("monet", {"q": "Monet", "type": "Painting"}, "Monet", 12),
    ("homer", {"q": "Winslow Homer"}, "Homer", 12),
    ("degas", {"q": "Degas"}, "Degas", 12),
    ("cizim", {"type": "Drawing"}, None, 24),  # farklı sanatçılardan karışık çizimler
]


def search(params, limit=100):
    query = {**params, "has_image": 1, "cc0": 1, "limit": limit}
    r = requests.get(API, params=query, headers=HEADERS, timeout=30)
    r.raise_for_status()
    return r.json()["data"]


def pick(group, params, artist, n, seen):
    out = []
    for a in search(params):
        web = (a.get("images") or {}).get("web") or {}
        creator = ((a.get("creators") or [{}])[0] or {}).get("description") or ""
        if not web.get("url") or a["id"] in seen or a.get("share_license_status") != "CC0":
            continue
        if artist and artist.lower() not in creator.lower():
            continue
        seen.add(a["id"])
        out.append({"id": a["id"], "group": group, "title": a.get("title", ""), "creator": creator,
                    "type": a.get("type", ""), "url": web["url"], "license": "CC0"})
        if len(out) == n:
            break
    return out


def download(item):
    r = requests.get(item["url"], headers=HEADERS, timeout=60)
    r.raise_for_status()
    if not r.headers.get("Content-Type", "").startswith("image/"):
        raise ValueError(f"görsel değil: {r.headers.get('Content-Type')}")
    image = Image.open(io.BytesIO(r.content)).convert("RGB")
    image.thumbnail((MAX_SIDE, MAX_SIDE))
    image.save(OUT / f"{item['id']}.jpg", "JPEG", quality=95)
    return len(r.content)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    seen, items = set(), []
    for group, params, artist, n in GROUPS:
        got = pick(group, params, artist, n, seen)
        print(f"{group:10s} {len(got):3d} eser  (ör. {got[0]['creator'][:30] if got else '-'})")
        items += got
    print(f"toplam {len(items)} eser")
    if args.dry_run:
        return
    OUT.mkdir(parents=True, exist_ok=True)
    total, done = 0, []
    for i, item in enumerate(items, 1):
        if (OUT / f"{item['id']}.jpg").exists():
            done.append(item)
            continue
        try:
            total += download(item)
            done.append(item)
        except (requests.RequestException, OSError, ValueError) as e:
            print(f"  atlandı {item['id']}: {e}", file=sys.stderr)
        if i % 20 == 0:
            print(f"  {i}/{len(items)} ({total / 1e6:.1f} MB indirildi)")
        time.sleep(0.1)  # servisi yormayalım
    (OUT / "eserler.json").write_text(json.dumps(done, ensure_ascii=False, indent=1))
    print(f"bitti: {len(done)} eser, {total / 1e6:.1f} MB indirildi -> {OUT}")


if __name__ == "__main__":
    main()
