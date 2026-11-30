"""Dış zaman damgası (RFC 3161): blok hash'lerini bağımsız bir zaman otoritesine çapalamak.

Neden: Blok zamanını düğüm kendisi koyuyor; tek düğümde operatör blokları geriye tarihleyip
yeniden kazabilir (NOTLAR: "Düzeltme: zaman iddiası"). Bir zaman damgası otoritesi (TSA)
"şu özet en geç şu anda vardı" diye imzalı bir makbuz verir. Bloklar previous_hash ile
birbirine bağlı olduğu için bir bloğun makbuzu, ondan ÖNCEKİ bütün kayıtları da kapsar.

Dışarı giden tek şey bloğun hash'idir (32 bayt özet); görüntü, anahtar ya da eser bilgisi gitmez.
İstek oluşturma ve doğrulama OpenSSL ile (`openssl ts`); kök sertifikalar certifi paketinden.
"""
import base64
import calendar
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

import certifi
import requests

DIGICERT_TSA = "http://timestamp.digicert.com"
TIMEOUT = 15
_HEX64 = re.compile(r"^[0-9a-f]{64}$")
_MONTHS = {m: i for i, m in enumerate(calendar.month_abbr) if m}


class TimestampError(Exception):
    """Makbuz alınamadı (ağ, otorite ya da OpenSSL sorunu)."""


def _openssl(args, data=None):
    exe = shutil.which("openssl")
    if not exe:
        raise TimestampError("openssl bulunamadı")
    try:
        return subprocess.run([exe, *args], input=data, capture_output=True, timeout=30)
    except subprocess.TimeoutExpired as e:
        raise TimestampError("openssl zaman aşımı") from e


def _check_digest(digest_hex):
    if not isinstance(digest_hex, str) or not _HEX64.match(digest_hex):
        raise TimestampError("özet 64 karakterlik küçük harf hex olmalı")


def make_query(digest_hex):
    """RFC 3161 isteği (DER). -cert: makbuza otoritenin sertifikası da konsun."""
    _check_digest(digest_hex)
    r = _openssl(["ts", "-query", "-digest", digest_hex, "-sha256", "-cert"])
    if r.returncode != 0 or not r.stdout:
        raise TimestampError(f"istek oluşturulamadı: {r.stderr.decode(errors='replace').strip()}")
    return r.stdout


def request_token(digest_hex, tsa_url=DIGICERT_TSA):
    """Özeti otoriteye gönderir, makbuzu (TimeStampResp, DER) döndürür."""
    query = make_query(digest_hex)
    try:
        resp = requests.post(tsa_url, data=query, timeout=TIMEOUT,
                             headers={"Content-Type": "application/timestamp-query"})
    except requests.RequestException as e:
        raise TimestampError(f"otoriteye ulaşılamadı: {e}") from e
    if resp.status_code != 200 or not resp.content:
        raise TimestampError(f"otorite HTTP {resp.status_code} döndü")
    return resp.content


def _parse_time(text):
    # Ör: "Time stamp: Nov 30 22:58:56 2026 GMT" ya da kesirli saniyeyle "…22:58:56.123 2026 GMT"
    m = re.search(r"Time stamp: (\w{3})\s+(\d+) (\d\d):(\d\d):(\d\d)(?:\.(\d+))? (\d{4}) GMT", text)
    if not m:
        return None
    mon, day, hh, mm, ss, frac, year = m.groups()
    t = calendar.timegm((int(year), _MONTHS[mon], int(day), int(hh), int(mm), int(ss)))
    return t + (float("0." + frac) if frac else 0.0)


def _signer_name(tsr_path, workdir):
    """Makbuzu imzalayan sertifikanın adı (CN). Zincirde başka hiçbir sertifikayı
    imzalamamış olan sertifika imzacıdır. DigiCert gibi otoriteler TSA alanını boş
    bıraktığı için ad buradan okunur."""
    tok = Path(workdir) / "token.p7s"
    if _openssl(["ts", "-reply", "-in", str(tsr_path), "-token_out", "-out", str(tok)]).returncode != 0:
        return None
    out = _openssl(["pkcs7", "-inform", "DER", "-in", str(tok), "-print_certs", "-noout"])
    text = out.stdout.decode(errors="replace")
    subjects = re.findall(r"^subject=(.+)$", text, re.M)
    issuers = set(re.findall(r"^issuer=(.+)$", text, re.M))
    leaf = next((s for s in subjects if s not in issuers), None)
    if not leaf:
        return None
    cn = re.search(r"CN\s*=\s*([^,]+)", leaf)
    return (cn.group(1) if cn else leaf).strip()


def verify_token(response_der, digest_hex, cafile=None):
    """Makbuzu doğrular: imza geçerli mi, otoritenin sertifikası güvenilir köke bağlı mı,
    makbuzdaki özet bizim özetimiz mi. Dönen: {"ok", "time", "tsa", "error"}"""
    _check_digest(digest_hex)
    with tempfile.TemporaryDirectory() as d:
        path = Path(d) / "makbuz.tsr"
        path.write_bytes(response_der)
        check = _openssl(["ts", "-verify", "-digest", digest_hex, "-in", str(path),
                          "-CAfile", cafile or certifi.where()])
        info = _openssl(["ts", "-reply", "-in", str(path), "-text"])
        text = info.stdout.decode(errors="replace")
        m = re.search(r"TSA: (?:DirName:)?(.+)", text)
        tsa = m.group(1).strip() if m else None
        if not tsa or tsa == "unspecified":
            tsa = _signer_name(path, d)
    ok = check.returncode == 0 and b"Verification: OK" in check.stdout
    return {
        "ok": ok,
        "time": _parse_time(text) if ok else None,
        "tsa": tsa,
        "error": None if ok else (check.stderr.decode(errors="replace").strip().splitlines() or ["doğrulanamadı"])[-1],
    }


def timestamp_block(block_hash, tsa_url=DIGICERT_TSA, cafile=None):
    """Bir blok hash'i için makbuz alır ve doğrular. Saklanacak kaydı döndürür."""
    response = request_token(block_hash, tsa_url)
    result = verify_token(response, block_hash, cafile)
    if not result["ok"]:
        raise TimestampError(f"otoritenin makbuzu doğrulanamadı: {result['error']}")
    return {"tsa_url": tsa_url, "tsa": result["tsa"], "time": result["time"],
            "response": base64.b64encode(response).decode(), "received_at": time.time()}


def anchor_bounds(chain, verified):
    """Her blok indeksi için onu kapsayan EN ERKEN doğrulanmış makbuz.
    chain: Block listesi; verified: {blok_hash: {"time", "tsa"}} (sadece doğrulanmışlar).
    Bir makbuz kendi bloğunu ve (previous_hash zinciri sayesinde) ondan öncekileri kapsar."""
    bounds, best = {}, None
    for block in reversed(chain):
        a = verified.get(block.hash)
        if a and (best is None or a["time"] < best["time"]):
            best = {"time": a["time"], "tsa": a["tsa"], "block_index": block.index}
        bounds[block.index] = best
    return bounds
