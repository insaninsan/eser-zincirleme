"""Kayıt biçimi: adımlar üretim sırasında mı (canlı) zincire girdi, sonradan toplu mu?"""
import time

import pytest

from cli import format_report, record_folder, verify_file
from helpers import RunningNode
from make_sample import make_drawing_steps
from proof import Step, sha256_hex
from recording import describe, recording_mode
from wallet import Wallet


def entries(declared, block_times, blocks=None, anchors=None):
    blocks = blocks or list(range(1, len(declared) + 1))
    anchors = anchors or [None] * len(declared)
    return [{"timestamp": d, "block_index": b, "block_time": t, "anchor_time": a}
            for d, b, t, a in zip(declared, blocks, block_times, anchors)]


# ---------- recording_mode ----------

def test_single_step():
    rec = recording_mode(entries([0.0], [100.0]))
    assert rec["mode"] == "single" and describe(rec).startswith("tek adım")


def test_batch_when_all_steps_in_one_block():
    # 1 saatlik süre beyan edilmiş ama hepsi aynı blokta: süre sadece beyan
    rec = recording_mode(entries([0, 1800, 3600], [5000.0] * 3, blocks=[7, 7, 7]))
    assert rec["mode"] == "batch" and rec["declared"] == 3600 and rec["entry_span"] == 0
    assert "yalnızca beyan" in describe(rec)


def test_live_when_entry_span_matches_declared():
    rec = recording_mode(entries([0, 60, 120], [1.0, 61.5, 121.2]))
    assert rec["mode"] == "live" and rec["basis"] == "node"


def test_partial_when_entry_span_much_shorter():
    # 2 saat beyan, ama zincire giriş 10 dakikaya sıkışmış
    rec = recording_mode(entries([0, 3600, 7200], [0, 300, 600]))
    assert rec["mode"] == "partial"


def test_independent_time_used_when_every_step_anchored():
    # Düğüm blok zamanlarını yaymış görünüyor, ama dış zaman damgalarının hepsi aynı an:
    # bağımsız zamana göre bloklar aslında birlikte zincire girmiş (operatör blok saatini uydurmuş)
    e = entries([0, 600, 1200], [0, 600, 1200], anchors=[5000.0, 5000.0, 5000.0])
    rec = recording_mode(e)
    assert rec["basis"] == "anchor" and rec["mode"] == "batch"
    # Bir adımda makbuz eksikse düğüm saatine dönülür
    e[0]["anchor_time"] = None
    assert recording_mode(e)["basis"] == "node"


# ---------- Uçtan uca ----------

@pytest.fixture
def node():
    n = RunningNode(difficulty=2)
    yield n
    n.stop()


def test_cli_folder_record_is_batch(node, tmp_path):
    files = make_drawing_steps(tmp_path / "c", steps=4, start_ts=1_700_000_000.0)
    rec = record_folder(files[0].parent, node.url, Wallet())
    work = node.get(f"/work/{rec['work_id']}").json()
    assert work["recording"]["mode"] == "batch"
    out = format_report(verify_file(files[-1], node.url))
    assert "Kayıt biçimi: toplu: 4 adımın hepsi zincire aynı anda girdi" in out


def test_step_by_step_record_is_live(node):
    # Tuvalin yaptığı gibi: her adım oluştuğu anda gönderilip kendi bloğunda kazılıyor
    alice, prev = Wallet(), ""
    for i in range(1, 4):
        s = Step(work_id="canli", step_no=i, prev_step_hash=prev, snapshot_hash=sha256_hex(bytes([i])),
                 tool="test", timestamp=time.time()).sign(alice)
        assert node.post("/transactions", s.to_dict()).status_code == 201
        node.mine()
        prev = s.tx_id
        time.sleep(0.6)
    rec = node.get("/work/canli").json()["recording"]
    assert rec["mode"] == "live" and rec["blocks"] == 3 and rec["text"].startswith("canlı")
