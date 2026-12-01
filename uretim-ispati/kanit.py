"""Taşınabilir kanıt (kanit.json): bir eserin kanıtını düğümden bağımsız taşımak ve doğrulamak.

Neden: Kanıt düğümde yaşıyordu. Düğüm kapanır ya da operatör bir bloğu silerse, üreticinin
elinde görüntüler kalır ama imzalı kayıtlar ve zaman damgası makbuzları gider; doğrulayan da
düğümün söylediğine güvenmek zorunda kalır. Süreç paketinin içindeki kanit.json şunları taşır:
  - eserin kayıtlarını içeren blokların TAM metni (blok hash'i bu metnin SHA-256'sı)
  - her bloktan, zaman damgası alınmış ilk sonraki bloğa kadar aradaki bloklar
    (previous_hash bağı: sonraki bloğun makbuzu öncekileri de kapsar)
  - o blokların RFC 3161 makbuzları
Doğrulayan hiçbir düğüme sormadan: blok hash'lerini ve PoW'u yeniden hesaplar, kayıtların
imzalarını ve sıra kurallarını (zincirin kendi kural fonksiyonlarıyla) denetler, makbuzları
kök sertifikalara kadar doğrular. Güven düğümde değil: imzalarda (üretici) ve makbuzlarda
(zaman damgası otoritesi). Tarayıcıdaki karşılığı: static/kanit.js.
"""
import base64
import binascii
import hashlib
import json

from blockchain import Blockchain
from proof import Seal, Step, tx_from_dict
from recording import recording_for_work
from timestamping import TimestampError, verify_token

FORMAT = "uretim-ispati-kanit/1"
FILE = "kanit.json"


class ProofError(Exception):
    """Kanıt okunamadı ya da kurcalanmış (hash, PoW, imza ya da sıra kuralı tutmuyor)."""


# ---------- Düğüm tarafı: kanıtı oluştur ----------

def build_proof(blockchain, work_id, anchors):
    """anchors: {blok_hash: makbuz kaydı} (sadece DOĞRULANMIŞ olanlar).
    Dönen: (kanıt sözlüğü, complete) ya da eser yoksa None.
    complete: eserin her kaydı bir makbuzla kapsanıyor mu (yoksa sonra yeniden alınabilir)."""
    work = blockchain.get_work(work_id)
    if work is None:
        return None
    chain = blockchain.chain
    anchored = sorted(b.index for b in chain if b.hash in anchors)
    needed, complete = set(), True
    for info in work["blocks"].values():
        i = info["index"]
        j = next((k for k in anchored if k >= i), None)  # kaydı kapsayan ilk makbuzlu blok
        if j is None:
            needed.add(i)
            complete = False
        else:
            needed.update(range(i, j + 1))
    blocks = [chain[k] for k in sorted(needed)]
    proof = {
        "format": FORMAT,
        "work_id": work_id,
        "difficulty": blockchain.difficulty,
        "blocks": [{"hash": b.hash, "json": b.content_json()} for b in blocks],
        "anchors": {b.hash: anchors[b.hash] for b in blocks if b.hash in anchors},
    }
    return proof, complete


# ---------- Doğrulayan tarafı: düğümsüz doğrula ----------

def _parse_blocks(proof):
    difficulty = proof.get("difficulty")
    if not isinstance(difficulty, int) or isinstance(difficulty, bool) or difficulty < 0:
        raise ProofError("kanıtta zorluk (difficulty) yok")
    blocks, seen = [], set()
    for entry in proof.get("blocks") or []:
        text, h = (entry or {}).get("json"), (entry or {}).get("hash")
        if not isinstance(text, str) or not isinstance(h, str):
            raise ProofError("bozuk blok girdisi")
        if hashlib.sha256(text.encode()).hexdigest() != h:
            raise ProofError("blok içeriği hash'iyle uyuşmuyor (kurcalanmış)")
        if not h.startswith("0" * difficulty):
            raise ProofError("blok iş ispatı (PoW) şartını sağlamıyor")
        if h in seen:
            raise ProofError("aynı blok iki kez var")
        seen.add(h)
        try:
            content = json.loads(text)
            block = {"hash": h, "index": content["index"], "timestamp": content["timestamp"],
                     "previous_hash": content["previous_hash"], "transactions": list(content["transactions"])}
        except (ValueError, KeyError, TypeError) as e:
            raise ProofError(f"blok okunamadı: {e}") from e
        blocks.append(block)
    if not blocks:
        raise ProofError("kanıtta blok yok")
    return sorted(blocks, key=lambda b: b["index"])


def _verify_anchors(proof, blocks, cafile):
    by_hash = {b["hash"]: b for b in blocks}
    verified, errors = {}, []
    anchors = proof.get("anchors") or {}
    if not isinstance(anchors, dict):
        raise ProofError("bozuk makbuz listesi")
    for h, rec in anchors.items():
        if h not in by_hash:
            continue
        try:
            res = verify_token(base64.b64decode(rec["response"], validate=True), h, cafile)
        except (KeyError, TypeError, ValueError, binascii.Error, TimestampError) as e:
            res = {"ok": False, "error": str(e)}
        if res["ok"]:
            verified[h] = {"time": res["time"], "tsa": res["tsa"]}
        else:
            errors.append(f"blok #{by_hash[h]['index']} makbuzu doğrulanamadı: {res['error']}")
    return verified, errors


def _bounds(blocks, verified):
    """Her blok için onu kapsayan en erken doğrulanmış makbuz: kendisininki ya da
    previous_hash bağıyla ona bağlı sonraki bloklarınki (timestamping.anchor_bounds gibi)."""
    successor = {}
    for b in blocks:
        if b["previous_hash"] in successor:
            raise ProofError("kanıtta çatal var: iki blok aynı bloğa bağlanıyor")
        successor[b["previous_hash"]] = b
    bounds = {}
    for b in reversed(blocks):
        own = verified.get(b["hash"])
        candidates = [{**own, "block_index": b["index"]}] if own else []
        nxt = successor.get(b["hash"])
        if nxt is not None and nxt["index"] == b["index"] + 1 and bounds.get(nxt["hash"]):
            candidates.append(bounds[nxt["hash"]])
        bounds[b["hash"]] = min(candidates, key=lambda a: a["time"]) if candidates else None
    return bounds


def verify_proof(proof, cafile=None):
    """Kanıtı HİÇBİR DÜĞÜME SORMADAN doğrular.
    Dönen: {"ok", "errors", "work" (Blockchain.get_work biçimi + "recording"),
            "blocks", "verified_anchors"}. Kurcalanmış kanıtta ProofError."""
    if not isinstance(proof, dict) or proof.get("format") != FORMAT:
        raise ProofError("tanınmayan kanıt biçimi")
    work_id = proof.get("work_id")
    if not isinstance(work_id, str):
        raise ProofError("kanıtta eser kimliği yok")
    blocks = _parse_blocks(proof)
    verified, errors = _verify_anchors(proof, blocks, cafile)
    bounds = _bounds(blocks, verified)

    steps, seal, rec_blocks, works = [], None, {}, {}
    for b in blocks:
        for d in b["transactions"]:
            if not isinstance(d, dict) or d.get("work_id") != work_id:
                continue
            try:
                record = tx_from_dict(d)
            except (KeyError, TypeError, ValueError) as e:
                raise ProofError(f"kayıt okunamadı: {e}") from e
            if not record.is_valid():
                raise ProofError(f"{record.TYPE} kaydının imzası ya da alanları geçersiz")
            # Zincirin kendi kuralları: sıra, önceki adıma bağ, aynı üretici, mühürden sonra adım yok
            apply = Blockchain._apply_step if isinstance(record, Step) else Blockchain._apply_seal
            if not apply(record, works):
                raise ProofError(f"{record.TYPE} kaydı sıra kurallarına uymuyor")
            rec_blocks[record.tx_id] = {"index": b["index"], "timestamp": b["timestamp"],
                                        "anchor": bounds[b["hash"]]}
            if isinstance(record, Seal):
                seal = record
            else:
                steps.append(record)
    if not steps:
        raise ProofError("kanıtta bu eserin kaydı yok")
    by_index = {v["index"]: v["anchor"] for v in rec_blocks.values()}
    work = {"work_id": work_id, "creator_pubkey": steps[0].creator_pubkey, "steps": steps,
            "seal": seal, "blocks": rec_blocks,
            "recording": recording_for_work(steps, rec_blocks, by_index)}
    return {"ok": not errors, "errors": errors, "work": work, "blocks": len(blocks),
            "verified_anchors": len(verified)}
