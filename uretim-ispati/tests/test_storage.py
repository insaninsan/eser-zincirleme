"""Zincirin diskte saklanması: düğüm kapansa da kayıtlar kaybolmasın."""
import json

import pytest

from blockchain import Blockchain
from cli import record_folder, verify_file
from helpers import RunningNode
from make_sample import make_drawing_steps
from miner import mine_block
from storage import ChainFileError, load_chain, save_chain
from wallet import Wallet

DIFF = 2


def chain_with_work(tmp_path):
    """İçinde 4 adımlı bir eser olan zincir (CLI'ın ürettiği kayıtlarla)."""
    from cli import build_records
    files = make_drawing_steps(tmp_path / "c", steps=4, start_ts=1_700_000_000.0)
    _, steps, seal = build_records(files, Wallet())
    bc = Blockchain(DIFF)
    for r in steps + [seal]:
        assert bc.add_transaction(r)
    mine_block(bc)
    return bc, seal


# ---------- save / load ----------

def test_missing_file_gives_fresh_chain(tmp_path):
    bc = load_chain(tmp_path / "yok.json", DIFF)
    assert len(bc.chain) == 1


def test_save_and_load_roundtrip(tmp_path):
    bc, seal = chain_with_work(tmp_path)
    path = tmp_path / "data" / "zincir.json"   # klasör yoksa oluşturulmalı
    save_chain(path, bc)
    loaded = load_chain(path, DIFF)
    assert [b.hash for b in loaded.chain] == [b.hash for b in bc.chain]
    assert loaded.is_valid()
    assert loaded.get_work(seal.work_id)["seal"].tx_id == seal.tx_id


def test_save_is_atomic_no_temp_files_left(tmp_path):
    bc, _ = chain_with_work(tmp_path)
    path = tmp_path / "zincir.json"
    save_chain(path, bc)
    save_chain(path, bc)
    assert [p.name for p in tmp_path.iterdir() if p.suffix == ".tmp"] == []


def test_tampered_file_refused(tmp_path):
    # Biri dosyayı açıp geçmişteki bir adımın zamanını değiştiriyor
    bc, _ = chain_with_work(tmp_path)
    path = tmp_path / "zincir.json"
    save_chain(path, bc)
    data = json.loads(path.read_text())
    data["chain"][1]["transactions"][1]["timestamp"] -= 3600
    path.write_text(json.dumps(data))
    with pytest.raises(ChainFileError, match="doğrulamadan geçmedi"):
        load_chain(path, DIFF)


def test_difficulty_mismatch_refused(tmp_path):
    path = tmp_path / "zincir.json"
    save_chain(path, Blockchain(DIFF))
    with pytest.raises(ChainFileError, match="zorluk"):
        load_chain(path, DIFF + 1)


@pytest.mark.parametrize("content", ["{bozuk json", "[]", '{"format": 99}',
                                     '{"format": 2, "difficulty": 2, "chain": [{"x": 1}]}',
                                     '{"format": 2, "difficulty": 2, "chain": []}'])
def test_corrupt_files_refused(tmp_path, content):
    path = tmp_path / "zincir.json"
    path.write_text(content)
    with pytest.raises(ChainFileError):
        load_chain(path, DIFF)


def test_old_coin_format_refused_with_clear_message(tmp_path):
    # Sadeleştirmeden önceki dosya (coinbase'li bloklar): anlaşılır hata, "kurcalanmış" değil
    path = tmp_path / "eski.json"
    path.write_text(json.dumps({"format": 1, "difficulty": DIFF, "chain": []}))
    with pytest.raises(ChainFileError, match="eski biçim"):
        load_chain(path, DIFF)


# ---------- Gerçek düğüm: kapat, aç, kayıtlar duruyor ----------

def test_node_survives_restart(tmp_path):
    path = tmp_path / "data" / "zincir_test.json"
    files = make_drawing_steps(tmp_path / "eser", steps=3, start_ts=1_700_000_000.0)

    node = RunningNode(DIFF, data_file=path)
    try:
        rec = record_folder(files[0].parent, node.url, Wallet())
        chain_before = node.chain()
    finally:
        node.stop()                      # düğüm kapandı
    assert path.exists()

    node = RunningNode(DIFF, data_file=path)  # aynı dosyayla yeniden açıldı
    try:
        assert node.chain() == chain_before
        res = verify_file(files[-1], node.url)["results"]
        assert [r["work_id"] for r in res] == [rec["work_id"]]
        node.mine()                      # yeni blok da dosyaya yazılıyor
        assert len(json.loads(path.read_text())["chain"]) == len(chain_before) + 1
    finally:
        node.stop()


def test_resolve_replacement_is_saved(tmp_path):
    path = tmp_path / "zincir_b.json"
    a, b = RunningNode(DIFF), RunningNode(DIFF, data_file=path)
    try:
        a.mine()
        a.mine()
        b.post("/peers", {"peers": [a.url]})
        assert b.post("/resolve").json()["replaced"] is True
        assert len(json.loads(path.read_text())["chain"]) == 3
    finally:
        a.stop()
        b.stop()


def test_memory_only_node_writes_nothing(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    node = RunningNode(DIFF)  # data_file yok
    try:
        node.mine()
    finally:
        node.stop()
    assert list(tmp_path.iterdir()) == []
