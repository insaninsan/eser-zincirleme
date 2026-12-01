"""Taşınabilir kanıt (kanit.json): düğüm olmadan, düğüm kapansa ya da zinciri değiştirse de doğrulama."""
import base64
import json
import sys
import time
from pathlib import Path

import pytest

from block import Block
from cli import CliError, main, record_folder, update_package, verify_file, verify_package_file, write_package
from helpers import LocalTSA, RunningNode, chained_steps
from kanit import FORMAT, ProofError, verify_proof
from make_sample import make_drawing_steps
from miner import proof_of_work
from package import read_package
from proof import Step, sha256_hex
from wallet import Wallet

DEAD = "http://127.0.0.1:1"  # kimse dinlemiyor: "düğüm yok"


@pytest.fixture
def tsa(tmp_path):
    t = LocalTSA(tmp_path / "tsa")
    yield t
    t.stop()


def _node(tsa, background=False):
    return RunningNode(2, tsa_url=tsa.url, tsa_cafile=tsa.cafile, background_anchoring=background)


def _recorded(node, tmp_path, steps=3):
    files = make_drawing_steps(tmp_path / "cizim", steps=steps, start_ts=time.time() - 300)
    return files, record_folder(files[0].parent, node.url, Wallet())


def _proof(node, work_id):
    data = node.get(f"/proof/{work_id}").json()
    return data["proof"], data["complete"]


# ---------- Oluşturma ve düğümsüz doğrulama ----------

def test_proof_roundtrip_without_node(tsa, tmp_path):
    node = _node(tsa)
    try:
        _, rec = _recorded(node, tmp_path)
        proof, complete = _proof(node, rec["work_id"])
        assert proof["format"] == FORMAT and not complete      # henüz makbuz yok
        node.app.anchor_tip()
        proof, complete = _proof(node, rec["work_id"])
        assert complete and len(proof["blocks"]) == 1 and len(proof["anchors"]) == 1
    finally:
        node.stop()
    res = verify_proof(proof, tsa.cafile)                       # düğüm kapalı
    work = res["work"]
    assert res["ok"] and res["verified_anchors"] == 1
    assert [s.step_no for s in work["steps"]] == [1, 2, 3] and work["seal"] is not None
    assert work["blocks"][work["seal"].tx_id]["anchor"]["tsa"].endswith("Test TSA")
    assert work["recording"]["mode"] == "batch"                 # klasörden toplu kayıt


def test_live_recording_each_block_anchored(tsa):
    node = _node(tsa)
    try:
        alice, prev = Wallet(), ""
        for i in range(1, 4):                                   # tuval gibi: her adım ayrı blok
            s = Step(work_id="canli", step_no=i, prev_step_hash=prev, snapshot_hash=sha256_hex(bytes([i])),
                     tool="canvas", timestamp=time.time()).sign(alice)
            assert node.post("/transactions", s.to_dict()).status_code == 201
            node.mine()
            node.app.anchor_tip()
            prev = s.tx_id
            time.sleep(1.1)  # makbuz zamanı saniye çözünürlüklü: adımlar en az ~1 sn arayla
        proof, complete = _proof(node, "canli")
    finally:
        node.stop()
    res = verify_proof(proof, tsa.cafile)
    assert complete and res["blocks"] == 3 and res["verified_anchors"] == 3
    rec = res["work"]["recording"]
    assert rec["mode"] == "live" and rec["basis"] == "anchor"   # bağımsız zamana göre canlı


def test_later_anchor_covers_earlier_block(tsa, tmp_path):
    node = _node(tsa)
    try:
        _, rec = _recorded(node, tmp_path)                      # blok 1: eser
        node.mine()                                             # blok 2: boş
        node.app.anchor_tip()                                   # sadece blok 2'nin makbuzu var
        proof, complete = _proof(node, rec["work_id"])
    finally:
        node.stop()
    assert complete and len(proof["blocks"]) == 2               # 1'den 2'ye bağ da kanıtta
    anchor = verify_proof(proof, tsa.cafile)["work"]["blocks"][rec["seal"].tx_id]["anchor"]
    assert anchor["block_index"] == 2


# ---------- Asıl amaç: düğüm kapansa ya da zinciri değiştirse de kanıt ayakta ----------

def test_package_survives_node_shutdown_and_rewrite(tsa, tmp_path, capsys):
    node = _node(tsa, background=True)                          # makbuzu arka plan işçisi alır
    try:
        files = make_drawing_steps(tmp_path / "c", steps=3, start_ts=time.time() - 300)
        pkg = tmp_path / "surec.zip"
        assert main(["--node", node.url, "record", str(files[0].parent), "--key", str(tmp_path / "k.key"),
                     "--package", str(pkg)]) == 0
        assert "makbuzsuz" not in capsys.readouterr().out
        # Operatör eseri içeren bloğu siliyor (zinciri genesis'e geri sarıyor)
        node.app.blockchain.chain[1:] = []
        assert verify_file(files[-1], node.url)["results"] == []   # düğüme göre: KAYIT YOK
    finally:
        node.stop()                                             # ve düğüm tamamen kapanıyor
    assert main(["--node", DEAD, "verify-package", str(pkg), "--tsa-ca", tsa.cafile]) == 0
    out = capsys.readouterr().out
    assert "SÜREÇ DOĞRULANDI: 3/3" in out and "DÜĞÜMSÜZ doğrulandı" in out
    assert "Bağımsız zaman (RFC 3161" in out and "Kayıt biçimi:" in out


def test_update_package_adds_missing_receipt(tsa, tmp_path):
    node = _node(tsa)
    try:
        _, rec = _recorded(node, tmp_path)
        info = {}
        pkg = write_package(rec, tmp_path / "p.zip", node.url, wait=0, info=info)
        assert info["proof"] == "makbuzsuz"
        assert verify_package_file(pkg, DEAD, tsa.cafile)["offline"]["verified_anchors"] == 0
        node.app.anchor_tip()
        assert update_package(pkg, node.url) is True
    finally:
        node.stop()
    report = verify_package_file(pkg, DEAD, tsa.cafile)
    assert report["ok"] and report["offline"]["verified_anchors"] == 1 and report["check"]["matched"] == 3


def test_package_without_proof_still_uses_node(tsa, tmp_path):
    node = _node(tsa)
    try:
        _, rec = _recorded(node, tmp_path)
        pkg = write_package(rec, tmp_path / "eski.zip")         # kanıtsız (eski biçim)
        report = verify_package_file(pkg, node.url)
        assert report["ok"] and report["offline"] is None
    finally:
        node.stop()
    with pytest.raises(Exception):                              # düğüm yoksa doğrulanamaz
        verify_package_file(pkg, DEAD)


# ---------- Kurcalama ----------

@pytest.fixture
def anchored_proof(tsa):
    node = _node(tsa)
    try:
        alice, prev = Wallet(), ""
        for s in chained_steps(alice, "w", 3, t0=time.time() - 100):
            node.post("/transactions", s.to_dict())
            node.mine()                                          # her adım ayrı blok
        node.app.anchor_tip()
        proof, _ = _proof(node, "w")
    finally:
        node.stop()
    assert verify_proof(proof, tsa.cafile)["ok"]                 # kontrol: kurcalanmamış hâli geçerli
    return proof


def _edit_block(proof, i, change, remine=False):
    content = json.loads(proof["blocks"][i]["json"])
    change(content)
    block = Block(content["index"], content["transactions"], content["previous_hash"],
                  content["timestamp"], content["nonce"])
    if remine:
        proof_of_work(block, proof["difficulty"])
    proof["blocks"][i] = {"hash": block.hash if remine else proof["blocks"][i]["hash"],
                          "json": block.content_json()}


def test_tampered_block_text_rejected(anchored_proof):
    _edit_block(anchored_proof, 0, lambda c: c["transactions"][0].update(snapshot_hash="0" * 64))
    with pytest.raises(ProofError, match="hash'iyle uyuşmuyor"):
        verify_proof(anchored_proof)


def test_remined_tampered_block_caught_by_signature(anchored_proof, tsa):
    # Saldırgan bloğu değiştirip PoW'u da yeniden yapıyor: üreticinin imzası tutmaz
    _edit_block(anchored_proof, 0, lambda c: c["transactions"][0].update(snapshot_hash="0" * 64), remine=True)
    with pytest.raises(ProofError, match="imzası"):
        verify_proof(anchored_proof, tsa.cafile)


def test_missing_step_rejected(anchored_proof, tsa):
    del anchored_proof["blocks"][1]                              # 2. adımın bloğu çıkarıldı
    with pytest.raises(ProofError, match="sıra kurallarına"):
        verify_proof(anchored_proof, tsa.cafile)


def test_tampered_receipt_not_counted(anchored_proof, tsa):
    h, rec = next(iter(anchored_proof["anchors"].items()))
    raw = bytearray(base64.b64decode(rec["response"]))
    raw[len(raw) // 2] ^= 0x01
    rec["response"] = base64.b64encode(bytes(raw)).decode()
    res = verify_proof(anchored_proof, tsa.cafile)
    assert not res["ok"] and res["verified_anchors"] == 0 and "makbuzu doğrulanamadı" in res["errors"][0]


def test_receipt_from_untrusted_authority_not_counted(anchored_proof):
    res = verify_proof(anchored_proof)                           # gerçek kökler (certifi): sahte otorite tutmaz
    assert not res["ok"] and res["verified_anchors"] == 0


def test_wrong_format_and_foreign_work(anchored_proof, tsa):
    with pytest.raises(ProofError, match="biçimi"):
        verify_proof({**anchored_proof, "format": "baska/1"})
    with pytest.raises(ProofError, match="kaydı yok"):
        verify_proof({**anchored_proof, "work_id": "baska-eser"}, tsa.cafile)


# ---------- Krita eklentisi de kanıtlı paket yazıyor ----------

def test_krita_recorder_package_with_proof(tsa, tmp_path):
    sys.path.insert(0, str(Path(__file__).parent.parent / "krita_eklenti"))
    from uretim_ispati import kayit
    from test_krita import drawing
    node = _node(tsa, background=True)
    try:
        r = kayit.Recorder(node.url, tmp_path / "k.key")
        r.take_step(drawing(1))
        r.finish(drawing(2))
        proof, complete = r.fetch_proof(wait=10)
        assert complete
        (tmp_path / "krita.zip").write_bytes(r.package(proof))
    finally:
        node.stop()
    report = verify_package_file(tmp_path / "krita.zip", DEAD, tsa.cafile)
    assert report["ok"] and report["offline"]["verified_anchors"] >= 1
    assert {s.tool for s in report["work"]["steps"]} == {"krita"}
    manifest, files = read_package((tmp_path / "krita.zip").read_bytes())
    assert "kanit.json" in files
