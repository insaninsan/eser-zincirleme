"""Üretim ispatı komut satırı aracı (çalışan bir düğüme HTTP ile bağlanır).

  python cli.py record <klasör>   ara görüntüleri sırayla adım olarak kaydeder, sonuncusunu mühürler
  python cli.py record <dosya>    tek bir görseli tek adımda kaydedip mühürler
  python cli.py record <klasör> --package surec.zip   ara görüntüleri süreç paketi olarak da saklar
  python cli.py verify-package <surec.zip>            paketteki görüntüleri zincirle karşılaştırır
  python cli.py verify <dosya>    dosyanın hash'ini zincirde arar, üretim zaman çizelgesini yazdırır
"""
import argparse
import base64
import sys
import uuid
from datetime import datetime
from pathlib import Path

import requests

from blockchain import Blockchain
import embedding
from package import PackageError, build_package, check_package, read_package
from perceptual import phash_hex, phash_variants, similarity
from timestamping import anchor_bounds, verify_token
from recording import recording_for_work
from proof import Seal, Step, sha256_hex
from wallet import Wallet, address_from_public_key

DEFAULT_NODE = "http://127.0.0.1:5001"
DEFAULT_KEY = "creator.key"
IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif"}
TIMEOUT = 60  # kazma birkaç saniye sürebilir


class CliError(Exception):
    """Kullanıcıya gösterilecek, anlaşılır hata."""


# ---------- record ----------

def list_images(folder):
    """Klasördeki görüntüler (isim sırasıyla). Tek bir görüntü dosyası verilirse: tek adımlık eser."""
    folder = Path(folder)
    if folder.is_file():
        if folder.suffix.lower() not in IMAGE_SUFFIXES:
            raise CliError(f"görüntü dosyası değil: {folder}")
        return [folder]
    if not folder.is_dir():
        raise CliError(f"klasör ya da dosya bulunamadı: {folder}")
    files = sorted(p for p in folder.iterdir() if p.suffix.lower() in IMAGE_SUFFIXES)
    if not files:
        raise CliError(f"klasörde görüntü yok: {folder}")
    return files


def build_records(files, wallet, tool="cli"):
    """Dosyalardan imzalı step kayıtları + mühür üretir (ağa göndermeden).
    Adım zamanı = dosyanın değiştirilme zamanı (üreticinin beyanı)."""
    work_id = uuid.uuid4().hex
    steps, prev_hash, prev_ts = [], "", None
    for i, path in enumerate(files, start=1):
        ts = path.stat().st_mtime
        if prev_ts is not None and ts < prev_ts:
            # Zincir zamanın geriye gitmesini zaten reddeder; burada anlaşılır hata verelim
            raise CliError(f"dosya zamanları isim sırasıyla uyuşmuyor: {path.name} öncekinden eski")
        step = Step(work_id=work_id, step_no=i, prev_step_hash=prev_hash,
                    snapshot_hash=sha256_hex(path.read_bytes()), tool=tool, timestamp=ts).sign(wallet)
        steps.append(step)
        prev_hash, prev_ts = step.tx_id, ts
    seal = Seal(
        work_id=work_id,
        final_hash=steps[-1].snapshot_hash,  # son görüntü = bitmiş eser
        perceptual_hash=phash_hex(files[-1].read_bytes()),  # sıkıştırılmış kopyaları bulmak için
        # Yapay sinir ağı gömmesi (SSCD): kırpılmış / hafif döndürülmüş kopyalar için; model yoksa boş
        embedding=embedding.encode(embedding.embed(files[-1].read_bytes())) if embedding.available() else "",
        step_count=len(steps),
        first_step_at=steps[0].timestamp,
        last_step_hash=steps[-1].tx_id,
        timestamp=steps[-1].timestamp,       # bitiş anı = son dosyanın zamanı
    ).sign(wallet)
    return work_id, steps, seal


def record_folder(folder, node_url=DEFAULT_NODE, wallet=None, tool="cli"):
    files = list_images(folder)
    work_id, steps, seal = build_records(files, wallet, tool)
    # Kayıtları düğüme gönder: imza burada atıldı, düğüm sadece imzalı kaydı görür
    for record in steps + [seal]:
        r = requests.post(f"{node_url}/transactions", json=record.to_dict(), timeout=TIMEOUT)
        if r.status_code != 201:
            raise CliError(f"düğüm kaydı reddetti ({record.TYPE}): {r.text.strip()}")
    # Bekleyen kayıtları bloğa koy
    r = requests.post(f"{node_url}/mine", timeout=TIMEOUT)
    if r.status_code != 201:
        raise CliError(f"kazma başarısız: {r.text.strip()}")
    return {"work_id": work_id, "files": files, "steps": steps, "seal": seal,
            "block_index": r.json()["index"]}


def write_package(rec, path):
    """record_folder sonucundan süreç paketi yazar (üretici saklar, istediğinde gösterir)."""
    images = [(s.step_no, f.read_bytes(), f.suffix.lstrip(".").lower() or "png")
              for f, s in zip(rec["files"], rec["steps"])]
    data = build_package(rec["work_id"], rec["steps"][0].creator_pubkey, rec["seal"].final_hash, images)
    Path(path).write_bytes(data)
    return Path(path)


def verify_package_file(path, node_url=DEFAULT_NODE):
    """Paketi okur, eseri DOĞRULANMIŞ zincirden bulur ve her görüntüyü zincirdeki adımla karşılaştırır."""
    path = Path(path)
    if not path.is_file():
        raise CliError(f"dosya bulunamadı: {path}")
    try:
        manifest, files = read_package(path.read_bytes())
    except PackageError as e:
        raise CliError(f"paket okunamadı: {e}") from e
    bc = fetch_verified_chain(node_url)
    work = bc.get_work(manifest["work_id"])
    if work is None:
        raise CliError(f"paketteki eser zincirde yok: {manifest['work_id']}")
    return {"path": path, "work": work, "check": check_package(manifest, files, work)}


def format_package_report(report):
    work, check = report["work"], report["check"]
    lines = [f"Paket  : {report['path']}", f"Eser   : {work['work_id']}",
             f"Üretici: {address_from_public_key(work['creator_pubkey'])}", ""]
    if check["ok"]:
        lines.append(f"SÜREÇ DOĞRULANDI: {check['matched']}/{check['total']} adımın görüntüsü "
                     f"zincirdeki parmak iziyle birebir aynı.")
    else:
        lines.append(f"SÜREÇ UYUŞMUYOR: {check['matched']}/{check['total']} adım tuttu.")
    for r, s in zip(check["steps"], work["steps"]):
        mark = "✓" if r["ok"] else ("✗ eksik" if r["missing"] else "✗ farklı görüntü")
        lines.append(f"  #{r['step_no']:<3} {_fmt_time(s.timestamp)}  {r['expected'][:12]}…  {mark}")
    lines += [f"Not: {n}" for n in check["notes"]]
    return "\n".join(lines)


# ---------- verify ----------

def fetch_verified_chain(node_url=DEFAULT_NODE):
    """Zinciri indirir ve KENDİMİZ doğrularız: düğüme güvenmiyoruz."""
    data = requests.get(f"{node_url}/chain", timeout=TIMEOUT).json()
    bc = Blockchain(difficulty=data["difficulty"])
    if len(data["chain"]) > 1 and not bc.replace_chain(data["chain"]):
        raise CliError("düğümün zinciri geçersiz: doğrulama yapılamıyor")
    return bc


def fetch_verified_anchors(node_url, bc, cafile=None):
    """Düğümün verdiği dış zaman damgası makbuzlarını KENDİMİZ doğrularız (düğüme güvenmeden).
    Dönen: her blok indeksi için onu kapsayan en erken doğrulanmış zaman (anchor_bounds)."""
    try:
        raw = requests.get(f"{node_url}/anchors", timeout=TIMEOUT).json()
    except (requests.RequestException, ValueError):
        raw = {}
    in_chain = {b.hash for b in bc.chain}
    verified = {}
    for block_hash, rec in raw.items() if isinstance(raw, dict) else []:
        if block_hash not in in_chain:
            continue
        try:
            res = verify_token(base64.b64decode(rec["response"]), block_hash, cafile)
        except Exception:
            continue
        if res["ok"]:
            verified[block_hash] = {"time": res["time"], "tsa": res["tsa"]}
    return anchor_bounds(bc.chain, verified)


def verify_file(path, node_url=DEFAULT_NODE, tsa_cafile=None):
    path = Path(path)
    if not path.is_file():
        raise CliError(f"dosya bulunamadı: {path}")
    data = path.read_bytes()
    file_hash = sha256_hex(data)
    bc = fetch_verified_chain(node_url)
    report = {"path": path, "hash": file_hash, "phash": None, "perceptual": False}
    # 1) Tam eşleşme: dosyanın kendisi kayıtlı mı?
    matches = bc.find_by_hash(file_hash)
    # 2) Yoksa algısal: görünüşü kayıtlı bir esere çok benziyor mu? (sıkıştırılmış/küçültülmüş kopya)
    if not matches:
        try:
            # 8 yön (4 dönüş x ayna): döndürülmüş / aynalanmış kopyalar da bulunsun
            variants = phash_variants(data)
        except ValueError:
            variants = None  # görüntü değil: algısal karşılaştırma yapılamaz
        if variants:
            report["phash"] = variants[0][1]
            vectors = embedding.embed_variants(data) if embedding.available() else None
            report["nn"] = vectors is not None
            matches = bc.find_similar(variants, vectors)  # pHash + (varsa) SSCD
            report["perceptual"] = bool(matches)
    report["results"] = [{**m, "work": bc.get_work(m["work_id"])} for m in matches]
    report["anchors"] = fetch_verified_anchors(node_url, bc, tsa_cafile) if matches else {}
    return report


# ---------- çıktı ----------

def _fmt_time(ts):
    return datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M:%S")


def _fmt_duration(seconds):
    seconds = int(round(seconds))
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    return f"{h} sa {m} dk {s} sn" if h else f"{m} dk {s} sn"


def describe_similarity(res):
    """Algısal eşleşmenin hangi yöntemle, ne kadar güçlü olduğunu anlatan metin."""
    parts = []
    if "distance" in res:
        parts.append(f"pHash benzerliği %{similarity(res['distance']) * 100:.0f} ({res['distance']}/64 bit farklı)")
    if "nn_similarity" in res:
        parts.append(f"yapay sinir ağı (SSCD) benzerliği {res['nn_similarity']:.2f}")
    text = ", ".join(parts) + " — tam kopya DEĞİL"
    if res.get("methods") == ["sscd"]:
        # Sadece SSCD: kırpma/döndürme yakalar ama benzer kompozisyonları da karıştırabilir
        text += "; içerik çok benziyor, değiştirilmiş bir kopya OLABİLİR (zayıf kanıt)"
    if res.get("transform"):
        text += f"; kopya {res['transform']}"
    return text


def _independent_time_lines(bounds, steps, seal, blocks):
    """Dış zaman damgasından gelen 'en geç bu anda vardı' satırları."""
    first = bounds.get(blocks[steps[0].tx_id]["index"])
    last_rec = seal or steps[-1]
    last = bounds.get(blocks[last_rec.tx_id]["index"])
    if not first:
        return ["    Bağımsız zaman: YOK (dış zaman damgası alınmamış; zaman ve sıra düğüm operatörüne güvene bağlı)"]
    tsa = last["tsa"] if last else first["tsa"]
    lines = [f"    Bağımsız zaman (RFC 3161, {tsa}): ✓ doğrulandı",
             f"      İlk adım en geç: {_fmt_time(first['time'])}"]
    if last:
        lines.append(f"      {'Mühür' if seal else 'Son adım'} en geç: {_fmt_time(last['time'])}")
    # Beyan edilen zaman, kaydın var olduğunun kanıtlandığı andan SONRA olamaz
    if steps[0].timestamp > first["time"] + 120:
        lines.append("      ⚠ Beyan edilen ilk adım zamanı, bağımsız zamandan sonra: tutarsız beyan")
    return lines


def format_report(report):
    lines = [f"Dosya   : {report['path']}", f"SHA-256 : {report['hash']}"]
    if report.get("phash"):
        lines.append(f"pHash   : {report['phash']}")
    lines.append("")
    results = report["results"]
    if not results:
        lines.append("KAYIT YOK: bu dosyanın parmak izi zincirde bulunamadı"
                     + (" ve görsel olarak benzeyen bir eser de yok." if report.get("phash") else "."))
        return "\n".join(lines)

    if report.get("perceptual"):
        lines.append(f"ALGISAL EŞLEŞME: dosyanın kendisi kayıtlı değil, ama görünüşü {len(results)} "
                     f"kayıtlı esere çok benziyor (sıkıştırılmış, kırpılmış ya da döndürülmüş bir kopya olabilir). "
                     f"En yakını üstte.")
    else:
        lines.append(f"KAYIT BULUNDU: {len(results)} eser (zincire giriş sırasıyla, en eskisi üstte)")
    for n, res in enumerate(results, start=1):
        work = res["work"]
        steps, seal, blocks = work["steps"], work["seal"], work["blocks"]
        if res["role"] == "final":
            role = "bitmiş eser (mühürdeki final_hash)"
        elif res["role"] == "perceptual":
            role = describe_similarity(res)
        else:
            role = f"{res['step_no']}. ara adım"
        end_ts = seal.timestamp if seal else steps[-1].timestamp
        first_block = blocks[steps[0].tx_id]
        lines += [
            "",
            f"[{n}] Eser {work['work_id']}",
            f"    Bu dosya    : {role}",
            f"    Üretici     : {address_from_public_key(work['creator_pubkey'])}",
            f"    Durum       : {'mühürlü' if seal else 'MÜHÜRLENMEMİŞ (hâlâ açık)'}",
            f"    Adım sayısı : {len(steps)}",
            f"    İlk adım    : {_fmt_time(steps[0].timestamp)}   (beyan)",
            f"    Mühür       : {_fmt_time(seal.timestamp) if seal else '-'}   (beyan)",
            f"    Süre        : {_fmt_duration(end_ts - steps[0].timestamp)}",
            # Beyan edilen zaman üreticinin iddiası. Blok zamanını da düğüm koyuyor: tek düğümde
            # operatöre güven gerektirir (NOTLAR: "Düzeltme: zaman iddiası")
            f"    Zincire giriş: {_fmt_time(first_block['timestamp'])} (blok #{first_block['index']})",
            f"    Kayıt biçimi: {recording_for_work(steps, blocks, report.get('anchors', {}))['text']}",
        ]
        lines += _independent_time_lines(report.get("anchors", {}), steps, seal, blocks)
        lines += ["    Zaman çizelgesi:"]
        for s in steps:
            offset = _fmt_duration(s.timestamp - steps[0].timestamp)
            mark = "  <- bu dosya" if s.snapshot_hash == report["hash"] else ""
            lines.append(f"      #{s.step_no:<3} {_fmt_time(s.timestamp)}  (+{offset:>10})  "
                         f"{s.tool:<6} {s.snapshot_hash[:12]}…  blok #{blocks[s.tx_id]['index']}{mark}")
    return "\n".join(lines)


# ---------- komut satırı ----------

def main(argv=None):
    parser = argparse.ArgumentParser(description="Üretim ispatı: kaydet ve doğrula")
    parser.add_argument("--node", default=DEFAULT_NODE, help=f"düğüm adresi (varsayılan {DEFAULT_NODE})")
    sub = parser.add_subparsers(dest="command", required=True)
    p_rec = sub.add_parser("record", help="klasördeki ara görüntüleri (ya da tek bir görseli) kaydet ve mühürle")
    p_rec.add_argument("folder", help="ara görüntülerin klasörü ya da tek bir görüntü dosyası")
    p_rec.add_argument("--key", default=DEFAULT_KEY, help="üreticinin özel anahtar dosyası")
    p_rec.add_argument("--tool", default="cli", help="adımlarda görünecek araç adı")
    p_rec.add_argument("--package", help="ara görüntüleri bu süreç paketine (.zip) de yaz")
    p_ver = sub.add_parser("verify", help="bir dosyanın kaydını zincirde ara")
    p_ver.add_argument("file")
    p_ver.add_argument("--tsa-ca", help="zaman damgası makbuzları için güvenilen kök sertifikalar (varsayılan: certifi)")
    p_pkg = sub.add_parser("verify-package", help="süreç paketindeki görüntüleri zincirle karşılaştır")
    p_pkg.add_argument("package")
    args = parser.parse_args(argv)

    try:
        if args.command == "record":
            wallet, created = Wallet.load_or_create(args.key)
            if created:
                print(f"Yeni üretici anahtarı oluşturuldu: {args.key} (gizli tut!)")
            print(f"Üretici: {wallet.address}")
            res = record_folder(args.folder, args.node, wallet, args.tool)
            for f, s in zip(res["files"], res["steps"]):
                print(f"  adım {s.step_no}: {f.name}  {_fmt_time(s.timestamp)}  {s.snapshot_hash[:12]}…")
            print(f"Mühürlendi: eser {res['work_id']}, {len(res['steps'])} adım, blok #{res['block_index']}")
            if args.package:
                print(f"Süreç paketi: {write_package(res, args.package)} (sende kalır; sürecini göstermek için)")
        elif args.command == "verify-package":
            report = verify_package_file(args.package, args.node)
            print(format_package_report(report))
            return 0 if report["check"]["ok"] else 2
        else:
            print(format_report(verify_file(args.file, args.node, args.tsa_ca)))
    except CliError as e:
        print(f"HATA: {e}", file=sys.stderr)
        return 1
    except requests.ConnectionError:
        print(f"HATA: düğüme bağlanılamadı ({args.node}). Önce: python node.py --port 5001",
              file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
