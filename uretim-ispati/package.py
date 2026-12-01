"""Süreç paketi: eserin ara görüntülerini üreticide tutan, zincirle doğrulanabilen zip.

Zincirde sadece parmak izleri (hash) var; görüntüler hiçbir yere gönderilmiyor. Ama hash
listesi tek başına "süreç neye benziyordu?" sorusuna cevap vermez. Paket bu boşluğu kapatır:
üretici ara görüntüleri saklar ve istediğinde gösterir; herkes her görüntünün hash'ini
zincirdeki ilgili adımla karşılaştırabilir (commit-reveal: önce taahhüt, sonra ifşa).

Biçim: sıkıştırmasız (STORED) zip.
  manifest.json                {"format", "work_id", "creator_pubkey", "final_hash", "steps": [...]}
  kanit.json (isteğe bağlı)    taşınabilir kanıt: bloklar ve makbuzlar (kanit.py); varsa
                               paket hiçbir düğüme sormadan doğrulanır
  adimlar/adim_001.png ...     her adımın görüntüsü
Manifest'e GÜVENİLMEZ: sadece hangi dosyanın hangi adım olduğunu söyler. Doğruluk zincirden gelir.
Tarayıcıdaki karşılığı: static/zip.js (aynı biçimi yazar ve okur).
"""
import io
import json
import zipfile

from proof import sha256_hex

FORMAT = "uretim-ispati-paket/1"
MANIFEST = "manifest.json"
PROOF = "kanit.json"
MAX_ENTRIES = 2000
MAX_TOTAL_BYTES = 300 * 1024 * 1024
_ZIP_TIME = (1980, 1, 1, 0, 0, 0)  # sabit: aynı içerik aynı zip baytlarını versin


class PackageError(Exception):
    """Paket okunamadı ya da biçimi geçersiz."""


def step_file_name(step_no, ext="png"):
    return f"adimlar/adim_{step_no:03d}.{ext}"


def build_package(work_id, creator_pubkey, final_hash, step_images, proof=None):
    """step_images: [(step_no, bayt, uzantı)] -> zip baytları. proof: kanit.build_proof çıktısı."""
    manifest = {"format": FORMAT, "work_id": work_id, "creator_pubkey": creator_pubkey,
                "final_hash": final_hash, "steps": []}
    files = []
    for step_no, data, ext in step_images:
        name = step_file_name(step_no, ext)
        manifest["steps"].append({"step_no": step_no, "file": name, "snapshot_hash": sha256_hex(data)})
        files.append((name, data))
    head = [(MANIFEST, json.dumps(manifest, ensure_ascii=False, indent=2).encode())]
    if proof is not None:
        head.append((PROOF, json.dumps(proof, indent=1).encode()))
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_STORED) as zf:
        for name, data in head + files:
            zf.writestr(zipfile.ZipInfo(name, date_time=_ZIP_TIME), data)
    return buf.getvalue()


def read_package(data):
    """Zip baytlarından (manifest, {dosya adı: bayt}). Tarayıcı okuyucusuyla aynı kısıtlar:
    sadece sıkıştırmasız girdiler, makul sayı ve boyut."""
    try:
        zf = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile as e:
        raise PackageError(f"zip dosyası değil: {e}") from e
    infos = zf.infolist()
    if len(infos) > MAX_ENTRIES:
        raise PackageError("pakette çok fazla dosya var")
    if sum(i.file_size for i in infos) > MAX_TOTAL_BYTES:
        raise PackageError("paket çok büyük")
    if any(i.compress_type != zipfile.ZIP_STORED for i in infos):
        raise PackageError("paket sıkıştırmasız (STORED) olmalı")
    files = {i.filename: zf.read(i) for i in infos if not i.is_dir()}
    if MANIFEST not in files:
        raise PackageError("manifest.json yok")
    try:
        manifest = json.loads(files.pop(MANIFEST))
    except ValueError as e:
        raise PackageError(f"manifest.json okunamadı: {e}") from e
    if not isinstance(manifest, dict) or manifest.get("format") != FORMAT:
        raise PackageError("tanınmayan paket biçimi")
    if not isinstance(manifest.get("work_id"), str) or not isinstance(manifest.get("steps"), list):
        raise PackageError("manifest eksik: work_id ve steps gerekli")
    return manifest, files


def check_package(manifest, files, work):
    """Paketi ZİNCİRDEKİ eserle karşılaştırır. work: Blockchain.get_work() çıktısı.
    Dönen: {"steps": [adım başına sonuç], "matched", "total", "ok", "notes"}"""
    by_step = {}
    for entry in manifest["steps"]:
        if isinstance(entry, dict) and isinstance(entry.get("step_no"), int):
            by_step[entry["step_no"]] = entry
    results, notes = [], []
    for step in work["steps"]:
        entry = by_step.get(step.step_no)
        data = files.get(entry.get("file")) if entry else None
        actual = sha256_hex(data) if data is not None else None
        results.append({
            "step_no": step.step_no,
            "file": entry.get("file") if entry else None,
            "expected": step.snapshot_hash,   # zincirdeki parmak izi (doğru kaynak)
            "actual": actual,                 # paketteki görüntünün parmak izi
            "ok": actual == step.snapshot_hash,
            "missing": data is None,
        })
    extra = sorted(set(by_step) - {s.step_no for s in work["steps"]})
    if extra:
        notes.append(f"pakette zincirde olmayan adımlar var: {extra}")
    if manifest.get("creator_pubkey") not in (None, work["creator_pubkey"]):
        notes.append("manifest'teki üretici zincirdekiyle aynı değil (zincirdeki esas alındı)")
    matched = sum(r["ok"] for r in results)
    return {"steps": results, "matched": matched, "total": len(results),
            "ok": matched == len(results) and not extra, "notes": notes}
