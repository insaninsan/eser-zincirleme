"""Dış zaman damgası (RFC 3161). Gerçek otoriteye istek gitmez: yerel sahte otorite (LocalTSA)."""
import base64
import time

import pytest

from block import Block
from helpers import LocalTSA
from timestamping import TimestampError, anchor_bounds, request_token, timestamp_block, verify_token
from proof import sha256_hex


@pytest.fixture
def tsa(tmp_path):
    t = LocalTSA(tmp_path / "tsa")
    yield t
    t.stop()


DIGEST = sha256_hex(b"bir blok")


def test_token_roundtrip(tsa):
    resp = request_token(DIGEST, tsa.url)
    res = verify_token(resp, DIGEST, cafile=tsa.cafile)
    assert res["ok"] and "Test TSA" in res["tsa"]
    assert abs(res["time"] - time.time()) < 60  # otoritenin saati, bizimkiyle yakın


def test_authority_name_from_signer_certificate(tmp_path):
    # DigiCert makbuzlarında TSA alanı boş: ad, imzalayan sertifikadan okunmalı
    t = LocalTSA(tmp_path / "isimsiz", tsa_name=False)
    try:
        res = verify_token(request_token(DIGEST, t.url), DIGEST, cafile=t.cafile)
        assert res["ok"] and res["tsa"] == "Test TSA"
    finally:
        t.stop()


def test_token_for_other_digest_rejected(tsa):
    resp = request_token(DIGEST, tsa.url)
    res = verify_token(resp, sha256_hex(b"baska blok"), cafile=tsa.cafile)
    assert not res["ok"] and res["time"] is None


def test_untrusted_authority_rejected(tsa):
    # Sahte otoritenin makbuzu gerçek kök sertifikalarla (certifi) doğrulanamaz
    resp = request_token(DIGEST, tsa.url)
    assert not verify_token(resp, DIGEST)["ok"]


def test_tampered_token_rejected(tsa):
    resp = bytearray(request_token(DIGEST, tsa.url))
    resp[len(resp) // 2] ^= 0x01
    assert not verify_token(bytes(resp), DIGEST, cafile=tsa.cafile)["ok"]


def test_bad_digest_and_offline(tsa):
    with pytest.raises(TimestampError):
        request_token("xyz", tsa.url)
    tsa.online = False
    with pytest.raises(TimestampError, match="HTTP 503"):
        request_token(DIGEST, tsa.url)
    with pytest.raises(TimestampError, match="ulaşılamadı"):
        request_token(DIGEST, "http://127.0.0.1:1/tsr")


def test_timestamp_block_record(tsa):
    rec = timestamp_block(DIGEST, tsa.url, cafile=tsa.cafile)
    assert rec["tsa_url"] == tsa.url and rec["time"] and base64.b64decode(rec["response"])


def test_anchor_bounds_cover_earlier_blocks():
    # 5 blok; 2. ve 4. bloğun makbuzu var. 0-2 -> en erken 2.'nin zamanı; 3-4 -> 4.'nün; 5 -> yok
    chain = [Block(i, [], "0" * 64, timestamp=i) for i in range(6)]
    verified = {chain[2].hash: {"time": 100.0, "tsa": "A"}, chain[4].hash: {"time": 200.0, "tsa": "B"}}
    b = anchor_bounds(chain, verified)
    assert [b[i] and b[i]["time"] for i in range(6)] == [100.0, 100.0, 100.0, 200.0, 200.0, None]
    assert b[3]["block_index"] == 4


# ---------- Düğüm: arka planda çapalama, saklama, /anchors, eser cevapları ----------

import json  # noqa: E402

from block import Block as _Block  # noqa: E402
from cli import record_folder  # noqa: E402
from helpers import RunningNode  # noqa: E402
from make_sample import make_drawing_steps  # noqa: E402
from miner import mine_block, proof_of_work  # noqa: E402
from wallet import Wallet  # noqa: E402


def _node(tsa, data_file=None, **kw):
    kw.setdefault("background_anchoring", False)  # testte elle tetikle: kararlı olsun
    return RunningNode(2, data_file=data_file, tsa_url=tsa.url, tsa_cafile=tsa.cafile, **kw)


def test_mined_tip_anchored_and_reported(tsa, tmp_path):
    node = _node(tsa)
    try:
        files = make_drawing_steps(tmp_path / "c", steps=3, start_ts=time.time() - 120)
        rec = record_folder(files[0].parent, node.url, Wallet())
        assert node.app.anchor_tip() is True
        assert node.app.anchor_tip() is False  # uç zaten çapalı: ikinci istek yok
        assert tsa.requests == 1
        anchors = node.get("/anchors").json()
        tip = node.chain()[-1]["hash"]
        assert list(anchors) == [tip] and anchors[tip]["tsa"].endswith("Test TSA")
        step = node.get(f"/work/{rec['work_id']}").json()["steps"][0]
        assert step["block"]["anchor"]["block_index"] == rec["block_index"]
        assert abs(step["block"]["anchor"]["time"] - time.time()) < 60
    finally:
        node.stop()


def test_later_anchor_covers_earlier_blocks(tsa):
    node = _node(tsa)
    try:
        node.mine("a")              # blok 1: çapasız
        node.mine("b")              # blok 2
        node.app.anchor_tip()       # sadece blok 2 çapalandı
        from timestamping import anchor_bounds
        bounds = anchor_bounds(node.app.blockchain.chain, node.app.verified_anchors)
        assert bounds[1]["block_index"] == 2 and bounds[2]["block_index"] == 2
    finally:
        node.stop()


def test_anchors_persist_and_are_reverified(tsa, tmp_path):
    path = tmp_path / "zincir.json"
    node = _node(tsa, data_file=path)
    try:
        node.mine("a")
        node.app.anchor_tip()
    finally:
        node.stop()
    data = json.loads(path.read_text())
    assert len(data["anchors"]) == 1
    node = _node(tsa, data_file=path)                       # yeniden aç: makbuz doğrulanarak yüklendi
    try:
        assert len(node.app.verified_anchors) == 1
    finally:
        node.stop()
    # Dosyadaki makbuz başka bir bloğun makbuzuyla değiştirilirse sayılmaz
    h = next(iter(data["anchors"]))
    other = Block(9, [], "f" * 64, timestamp=1).hash
    data["anchors"][h]["response"] = base64.b64encode(request_token(other, tsa.url)).decode()
    path.write_text(json.dumps(data))
    node = _node(tsa, data_file=path)
    try:
        assert node.app.verified_anchors == {}
    finally:
        node.stop()


def test_background_worker_retries_after_outage(tsa):
    tsa.online = False
    node = _node(tsa, background_anchoring=True, anchor_retry=0.2)
    try:
        node.mine("a")
        time.sleep(0.6)
        assert node.app.verified_anchors == {}              # otorite kapalı: makbuz yok
        tsa.online = True
        deadline = time.time() + 5
        while not node.app.verified_anchors and time.time() < deadline:
            time.sleep(0.1)
        assert len(node.app.verified_anchors) == 1           # açılınca kendiliğinden alındı
    finally:
        node.stop()


def test_backdating_is_exposed_by_anchor(tsa):
    """SWOT'taki saldırı: operatör blokları 1 yıl geriye tarihleyip yeniden kazıyor.
    Eski makbuzlar yeni blok hash'lerine uymaz; yeni makbuzun zamanı ise BUGÜN."""
    node = _node(tsa)
    try:
        node.mine("a")
        node.app.anchor_tip()
        bc = node.app.blockchain
        old = bc.chain[1]
        forged = _Block(1, old.transactions, bc.chain[0].hash, timestamp=old.timestamp - 365 * 86400)
        proof_of_work(forged, bc.difficulty)
        bc.chain[1:] = [forged]                              # operatör kendi düğümünde yeniden yazdı
        assert bc.is_valid()
        from timestamping import anchor_bounds
        assert anchor_bounds(bc.chain, node.app.verified_anchors)[1] is None   # eski makbuz tutmuyor
        node.app.anchor_tip()                                # sahte bloğu çapalarsa zaman bugündür
        bound = anchor_bounds(bc.chain, node.app.verified_anchors)[1]
        assert bound["time"] - forged.timestamp > 300 * 86400  # beyan: 1 yıl önce, kanıt: şimdi
    finally:
        node.stop()


def test_node_without_tsa_has_no_anchors():
    node = RunningNode(2)
    try:
        node.mine("a")
        assert node.app.anchor_tip() is False and node.get("/anchors").json() == {}
    finally:
        node.stop()


# ---------- CLI: makbuzları kendisi doğrular ----------

from cli import format_report, verify_file  # noqa: E402


def test_cli_verify_shows_independent_time(tsa, tmp_path):
    node = _node(tsa)
    try:
        files = make_drawing_steps(tmp_path / "c", steps=2, start_ts=time.time() - 60)
        record_folder(files[0].parent, node.url, Wallet())
        text = format_report(verify_file(files[-1], node.url, tsa.cafile))
        assert "Bağımsız zaman: YOK" in text           # henüz makbuz yok
        node.app.anchor_tip()
        text = format_report(verify_file(files[-1], node.url, tsa.cafile))
        assert "Bağımsız zaman (RFC 3161" in text and "✓ doğrulandı" in text and "Mühür en geç" in text
        assert "tutarsız" not in text
        # Güvenilen kök verilmezse (gerçek kökler) sahte otoritenin makbuzu kabul edilmez
        assert "Bağımsız zaman: YOK" in format_report(verify_file(files[-1], node.url))
    finally:
        node.stop()


def test_cli_ignores_forged_anchor_from_node(tsa, tmp_path):
    node = _node(tsa)
    try:
        files = make_drawing_steps(tmp_path / "c", steps=2, start_ts=time.time() - 60)
        record_folder(files[0].parent, node.url, Wallet())
        tip = node.app.blockchain.last_block.hash
        # Kötü niyetli düğüm: başka bir özet için alınmış makbuzu bu bloğunmuş gibi sunuyor
        other = sha256_hex(b"baska bir sey")
        node.app.anchors[tip] = {"response": base64.b64encode(request_token(other, tsa.url)).decode(),
                                 "tsa": "x", "time": 0}
        assert "Bağımsız zaman: YOK" in format_report(verify_file(files[-1], node.url, tsa.cafile))
    finally:
        node.stop()


def test_cli_flags_declared_time_after_proof(tsa, tmp_path):
    # Dosya zamanları GELECEKTE: beyan edilen zaman, kanıtlanan andan sonra -> tutarsız
    node = _node(tsa)
    try:
        files = make_drawing_steps(tmp_path / "c", steps=2, start_ts=time.time() + 3600)
        record_folder(files[0].parent, node.url, Wallet())
        node.app.anchor_tip()
        assert "tutarsız beyan" in format_report(verify_file(files[-1], node.url, tsa.cafile))
    finally:
        node.stop()
