"""Tarayıcı doğrulayıcısı (static/kanit.js), Node.js ile: Python (kanit.py) ile aynı sonuç ve aynı redler."""
import base64
import json
import shutil
import subprocess
import time
from pathlib import Path

import pytest

from helpers import LocalTSA, RunningNode, chained_steps
from kanit import verify_proof
from test_kanit import _edit_block
from wallet import Wallet, address_from_public_key

ROOT = Path(__file__).parent
pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="Node.js yok")


def run_js(tmp_path, proof, roots=None, mode=None):
    p = tmp_path / "kanit.json"
    p.write_text(json.dumps(proof))
    args = ["node", str(ROOT / "kanit_node.mjs"), str(p)]
    if roots is not None:
        (tmp_path / "kokler.json").write_text(json.dumps(roots))
        args.append(str(tmp_path / "kokler.json"))
    elif mode:
        args.append("-")
    if mode:
        args.append(mode)
    out = subprocess.run(args, capture_output=True, text=True, check=True, timeout=60).stdout
    return json.loads(out)


def spki_b64(cafile):
    pub = subprocess.run(["openssl", "x509", "-in", cafile, "-pubkey", "-noout"], capture_output=True, check=True).stdout
    der = subprocess.run(["openssl", "pkey", "-pubin", "-outform", "DER"], input=pub, capture_output=True, check=True).stdout
    return base64.b64encode(der).decode()


@pytest.fixture
def tsa(tmp_path):
    t = LocalTSA(tmp_path / "tsa")
    yield t
    t.stop()


@pytest.fixture
def roots(tsa):
    return [{"name": "Test Kok CA", "spki": spki_b64(tsa.cafile)}]


@pytest.fixture
def proof(tsa):
    """3 adım + mühür, her biri ayrı blokta; Türkçe araç adı ve tam sayı görünümlü zamanlar dahil."""
    node = RunningNode(2, tsa_url=tsa.url, tsa_cafile=tsa.cafile, background_anchoring=False)
    try:
        alice = Wallet()
        steps = chained_steps(alice, "w", 3, t0=1_700_000_000.0)   # 1700000030.0 gibi zamanlar
        for s in steps:
            node.post("/transactions", s.to_dict())
            node.mine()
            node.app.anchor_tip()
            time.sleep(1.1)
        from proof import Seal
        seal = Seal(work_id="w", final_hash=steps[-1].snapshot_hash, perceptual_hash="", step_count=3,
                    first_step_at=steps[0].timestamp, last_step_hash=steps[-1].tx_id,
                    timestamp=steps[-1].timestamp + 5).sign(alice)
        node.post("/transactions", seal.to_dict())
        node.mine()
        node.app.anchor_tip()
        return node.get("/proof/w").json()["proof"]
    finally:
        node.stop()


def test_js_matches_python(tmp_path, proof, roots, tsa):
    py = verify_proof(proof, tsa.cafile)
    js = run_js(tmp_path, proof, roots)
    assert js.get("error") is None and js["ok"] and py["ok"]
    assert js["verifiedAnchors"] == py["verified_anchors"] == 4 and js["roots"] == ["Test Kok CA"]
    assert [s["step_no"] for s in js["work"]["steps"]] == [1, 2, 3] and js["work"]["seal"]
    py_steps = py["work"]["steps"]
    for s_js, s_py in zip(js["work"]["steps"], py_steps):
        a_py = py["work"]["blocks"][s_py.tx_id]["anchor"]
        assert s_js["block"]["anchor"]["time"] == pytest.approx(a_py["time"])
        assert s_js["block"]["anchor"]["block_index"] == a_py["block_index"]
    assert js["work"]["recording"]["text"] == py["work"]["recording"]["text"]
    assert js["work"]["creator_address"] == address_from_public_key(py["work"]["creator_pubkey"])


def test_js_python_json_roundtrip(tmp_path):
    texts = [json.dumps(v, sort_keys=True) for v in [
        {"timestamp": 1700000040.0, "n": 3, "f": 0.1, "e": 1e-05, "big": 1.5e+20},
        {"tool": "çizim ✓ 🎨", "kontrol": "a\u007fb\n\t\"\\", "boş": [], "iç": {}},
        {"liste": [1, 2.5, None, True, False, "x"]},
    ]]
    assert run_js(tmp_path, texts, mode="roundtrip") == [True, True, True]


@pytest.mark.parametrize("tamper, message", [
    (lambda p: _edit_block(p, 0, lambda c: c["transactions"][0].update(snapshot_hash="0" * 64)), "hash'iyle uyuşmuyor"),
    (lambda p: _edit_block(p, 0, lambda c: c["transactions"][0].update(snapshot_hash="0" * 64), remine=True), "imzası"),
    (lambda p: p["blocks"].pop(1), "sıra kurallarına"),
    (lambda p: p.update(format="baska/1"), "biçimi"),
])
def test_js_rejects_tampering(tmp_path, proof, roots, tamper, message):
    tamper(proof)
    assert message in run_js(tmp_path, proof, roots)["error"]


def test_js_tampered_receipt_and_untrusted_root(tmp_path, proof, roots):
    res = run_js(tmp_path, proof)                                   # varsayılan kök (DigiCert): sahte otorite tutmaz
    assert not res["ok"] and res["verifiedAnchors"] == 0 and "köke ulaşmıyor" in res["errors"][0]
    h, rec = next(iter(proof["anchors"].items()))
    der = bytearray(base64.b64decode(rec["response"]))
    der[-40] ^= 0x01                                                # imzanın içinden bir bit
    rec["response"] = base64.b64encode(bytes(der)).decode()
    res = run_js(tmp_path, proof, roots)
    assert not res["ok"] and res["verifiedAnchors"] == 3 and "makbuzu doğrulanamadı" in res["errors"][0]


# ---------- Gerçek DigiCert makbuzu (tests/fixtures/digicert_kanit.json) ----------
# 1 Aralık 2026'da gerçek otoriteden alındı (dışarı sadece blok hash'i gitti). Ağa çıkmadan test edilir.

def _digicert():
    return json.loads((ROOT / "fixtures" / "digicert_kanit.json").read_text())


def test_real_digicert_receipt_python():
    res = verify_proof(_digicert())                                  # certifi kökleri
    assert res["ok"] and res["verified_anchors"] == 1
    anchor = res["work"]["blocks"][res["work"]["seal"].tx_id]["anchor"]
    assert anchor["tsa"].startswith("DigiCert")


def test_real_digicert_receipt_browser_pinned_root(tmp_path, roots):
    res = run_js(tmp_path, _digicert())                              # varsayılan: DigiCert Trusted Root G4
    assert res.get("error") is None and res["ok"] and res["roots"] == ["DigiCert Trusted Root G4"]
    assert res["work"]["seal"]["block"]["anchor"]["tsa"].startswith("DigiCert")
    py = verify_proof(_digicert())["work"]
    assert res["work"]["seal"]["block"]["anchor"]["time"] == pytest.approx(
        py["blocks"][py["seal"].tx_id]["anchor"]["time"])
    other = run_js(tmp_path, _digicert(), roots)                     # başka bir köke güvenen doğrulayıcı
    assert not other["ok"] and "köke ulaşmıyor" in other["errors"][0]
