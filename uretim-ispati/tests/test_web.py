"""Aşama 3: düğümün tuval / doğrulama sayfaları ve /lookup API'si."""
import pytest

from cli import record_folder
from helpers import RunningNode
from make_sample import make_drawing_steps
from proof import sha256_hex
from wallet import Wallet, address_from_public_key


@pytest.fixture
def node():
    n = RunningNode(difficulty=2)
    yield n
    n.stop()


@pytest.fixture
def recorded(node, tmp_path):
    files = make_drawing_steps(tmp_path / "cizim", steps=4, start_ts=1_700_000_000.0)
    wallet = Wallet()
    rec = record_folder(files[0].parent, node.url, wallet)
    return files, wallet, rec


@pytest.mark.parametrize("path, marker", [("/canvas", "<canvas"), ("/verify", 'type="file"'),
                                          ("/static/proof.js", "signRecord")])
def test_pages_are_served(node, path, marker):
    r = node.get(path)
    assert r.status_code == 200
    assert marker in r.text


def test_lookup_final_hash(node, recorded):
    files, wallet, rec = recorded
    data = node.get(f"/lookup/{sha256_hex(files[-1].read_bytes())}").json()
    assert len(data["results"]) == 1
    res = data["results"][0]
    assert res["role"] == "final" and res["work_id"] == rec["work_id"]
    assert res["creator_address"] == wallet.address
    assert res["creator_address"] == address_from_public_key(res["creator_pubkey"])
    assert [s["step_no"] for s in res["steps"]] == [1, 2, 3, 4]
    assert all(s["block"]["index"] == rec["block_index"] for s in res["steps"])
    assert res["seal"]["step_count"] == 4 and res["seal"]["block"]["index"] == rec["block_index"]


def test_lookup_intermediate_and_uppercase_hash(node, recorded):
    files, _, _ = recorded
    data = node.get(f"/lookup/{sha256_hex(files[1].read_bytes()).upper()}").json()
    assert [(r["role"], r["step_no"]) for r in data["results"]] == [("step", 2)]


def test_lookup_unknown_hash(node, recorded):
    data = node.get(f"/lookup/{'0' * 64}").json()
    assert data["results"] == []


def test_lookup_does_not_include_pending(node, tmp_path):
    # Mühürlenmiş ama kazılmamış kayıt aranırken çıkmamalı (sadece zincirdeki kayıtlar)
    from cli import build_records
    files = make_drawing_steps(tmp_path / "c", steps=2, start_ts=1_700_000_000.0)
    _, steps, seal = build_records(files, Wallet())
    for rec in steps + [seal]:
        assert node.post("/transactions", rec.to_dict()).status_code == 201
    assert node.get(f"/lookup/{seal.final_hash}").json()["results"] == []
    node.mine()
    assert len(node.get(f"/lookup/{seal.final_hash}").json()["results"]) == 1


def test_pages_work_offline_no_external_scripts(node):
    # Demo internetsiz de çalışmalı: imza kütüphanesi projede, hiçbir sayfa dış adres yüklemiyor
    lib = node.get("/static/vendor/noble-secp256k1-2.1.0.js")
    assert lib.status_code == 200 and "export {" in lib.text and "signAsync" in lib.text
    for path in ["/", "/canvas", "/verify", "/dugum", "/kaydet", "/deneyler", "/static/proof.js",
                 "/static/nav.js", "/static/paket.js", "/static/kanit.js"]:
        text = node.get(path).text
        assert "cdn." not in text and "https://" not in text.replace("https://eprint", ""), path
