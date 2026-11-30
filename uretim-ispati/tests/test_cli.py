"""Aşama 2: record / verify komutları, gerçek bir HTTP düğümüne karşı."""
import os
import shutil

import pytest

from cli import CliError, format_report, main, record_folder, verify_file
from helpers import RunningNode
from make_sample import change_one_pixel, make_drawing_steps
from proof import Seal, Step
from wallet import Wallet

START = 1_700_000_000.0
INTERVAL = 40


@pytest.fixture
def node():
    n = RunningNode(difficulty=2)
    yield n
    n.stop()


@pytest.fixture
def drawing(tmp_path):
    return make_drawing_steps(tmp_path / "cizim", steps=6, start_ts=START, interval=INTERVAL)


@pytest.fixture
def alice():
    return Wallet()


# ---------- "Bitti" kriteri ----------

def test_recorded_work_is_found_by_verify(node, drawing, alice):
    rec = record_folder(drawing[0].parent, node.url, alice)
    report = verify_file(drawing[-1], node.url)
    assert len(report["results"]) == 1
    res = report["results"][0]
    assert res["role"] == "final" and res["work_id"] == rec["work_id"]
    work = res["work"]
    assert len(work["steps"]) == 6 and isinstance(work["seal"], Seal)
    assert work["creator_pubkey"] == alice.public_key_hex
    assert [s.step_no for s in work["steps"]] == [1, 2, 3, 4, 5, 6]


def test_one_pixel_changed_copy_is_not_an_exact_match(node, drawing, alice, tmp_path):
    # Aşama 2 kriteri: tam (SHA-256) eşleşme YOK. Aşama 4'ten beri görünüşü aynı olduğu
    # için algısal eşleşme olarak bulunur; "KAYIT BULUNDU" (tam eşleşme) asla denmez.
    record_folder(drawing[0].parent, node.url, alice)
    changed = change_one_pixel(drawing[-1], tmp_path / "degisik.png")
    report = verify_file(changed, node.url)
    assert all(r["role"] == "perceptual" for r in report["results"])
    assert report["perceptual"] is True
    text = format_report(report)
    assert "KAYIT BULUNDU" not in text and "ALGISAL EŞLEŞME" in text


# ---------- Diğer davranışlar ----------

def test_intermediate_snapshot_found_as_step(node, drawing, alice):
    record_folder(drawing[0].parent, node.url, alice)
    res = verify_file(drawing[2], node.url)["results"]
    assert [(r["role"], r.get("step_no")) for r in res] == [("step", 3)]


def test_timestamps_and_duration_come_from_files(node, drawing, alice):
    record_folder(drawing[0].parent, node.url, alice)
    work = verify_file(drawing[-1], node.url)["results"][0]["work"]
    assert work["steps"][0].timestamp == pytest.approx(drawing[0].stat().st_mtime)
    assert work["seal"].timestamp == pytest.approx(drawing[-1].stat().st_mtime)
    assert work["seal"].timestamp - work["steps"][0].timestamp > 5 * INTERVAL - 1


def test_same_image_recorded_again_in_one_step_listed_second(node, drawing, alice, tmp_path):
    # Önce çok adımlı gerçek üretim, sonra aynı son görüntü tek adımda başka biri tarafından
    record_folder(drawing[0].parent, node.url, alice)
    single = tmp_path / "tek"
    single.mkdir()
    shutil.copy(drawing[-1], single / "eser.png")
    record_folder(single, node.url, Wallet())
    res = verify_file(drawing[-1], node.url)["results"]
    assert [len(r["work"]["steps"]) for r in res] == [6, 1]  # en eski kayıt üstte
    assert res[0]["work"]["creator_pubkey"] == alice.public_key_hex


def test_unknown_file_not_found(node, alice, tmp_path):
    other = tmp_path / "baska.png"
    other.write_bytes(b"hic kaydedilmemis")
    assert verify_file(other, node.url)["results"] == []


def test_out_of_order_file_times_rejected_before_sending(node, drawing, alice):
    os.utime(drawing[3], (START - 1000, START - 1000))  # 4. dosya 1.'den eski
    with pytest.raises(CliError, match="zaman"):
        record_folder(drawing[0].parent, node.url, alice)
    assert node.get("/transactions/pending").json() == []  # hiçbir şey gönderilmedi


def test_empty_or_missing_folder(node, alice, tmp_path):
    (tmp_path / "bos").mkdir()
    with pytest.raises(CliError, match="görüntü yok"):
        record_folder(tmp_path / "bos", node.url, alice)
    with pytest.raises(CliError, match="bulunamadı"):
        record_folder(tmp_path / "yok", node.url, alice)


def test_verify_rejects_tampered_chain_from_node(node, drawing, alice):
    # verify düğüme güvenmez: zinciri indirip kendisi doğrular
    record_folder(drawing[0].parent, node.url, alice)
    node.app.blockchain.chain[1].transactions[1]["tool"] = "upload"
    with pytest.raises(CliError, match="geçersiz"):
        verify_file(drawing[-1], node.url)


def test_report_contains_timeline(node, drawing, alice):
    record_folder(drawing[0].parent, node.url, alice)
    text = format_report(verify_file(drawing[2], node.url))
    assert "KAYIT BULUNDU: 1 eser" in text
    assert "Adım sayısı : 6" in text and "mühürlü" in text
    assert "3. ara adım" in text
    for i in range(1, 7):
        assert f"#{i} " in text
    assert text.count("<- bu dosya") == 1


def test_main_record_and_verify_with_persistent_key(node, drawing, tmp_path, capsys):
    key = tmp_path / "creator.key"
    assert main(["--node", node.url, "record", str(drawing[0].parent), "--key", str(key)]) == 0
    first = capsys.readouterr().out
    assert "Yeni üretici anahtarı" in first and "Mühürlendi" in first
    # Aynı anahtarla ikinci kayıt: aynı üretici, yeni anahtar üretilmez
    other = tmp_path / "ikinci"
    make_drawing_steps(other, steps=2, start_ts=START + 5000)
    assert main(["--node", node.url, "record", str(other), "--key", str(key)]) == 0
    second = capsys.readouterr().out
    assert "Yeni üretici anahtarı" not in second
    creator_line = lambda out: next(line for line in out.splitlines() if line.startswith("Üretici"))
    assert creator_line(first) == creator_line(second)

    assert main(["--node", node.url, "verify", str(drawing[-1])]) == 0
    assert "KAYIT BULUNDU" in capsys.readouterr().out


def test_main_reports_unreachable_node(drawing, tmp_path, capsys):
    code = main(["--node", "http://127.0.0.1:1", "verify", str(drawing[-1])])
    assert code == 1
    assert "bağlanılamadı" in capsys.readouterr().err


def test_records_on_node_are_steps_and_seal(node, drawing, alice):
    rec = record_folder(drawing[0].parent, node.url, alice)
    chain = node.get("/chain").json()["chain"]
    types = [t["type"] for t in chain[rec["block_index"]]["transactions"]]
    assert types == ["step"] * 6 + ["seal"]  # blokta başka bir şey yok (ödül işlemi kalmadı)
    assert all(isinstance(s, Step) for s in rec["steps"])


def test_record_single_file_as_one_step_work(node, drawing, tmp_path):
    # Demo kolaylığı: indirilen tek dosya doğrudan kaydedilebilir
    rec = record_folder(drawing[-1], node.url, Wallet())
    assert len(rec["steps"]) == 1 and rec["seal"].final_hash == rec["steps"][0].snapshot_hash
    res = verify_file(drawing[-1], node.url)["results"]
    assert [len(r["work"]["steps"]) for r in res] == [1]
    other = tmp_path / "metin.txt"
    other.write_text("resim degil")
    with pytest.raises(CliError, match="görüntü dosyası değil"):
        record_folder(other, node.url, Wallet())
