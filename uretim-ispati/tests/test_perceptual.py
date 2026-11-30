"""Aşama 4: algısal hash (pHash) ile sıkıştırılmış kopyaları bulma."""
import pytest

from blockchain import Blockchain
from cli import format_report, record_folder, verify_file
from helpers import RunningNode
from make_sample import change_one_pixel, compressed_copy, different_image, make_drawing_steps
from miner import mine_block
from perceptual import MAX_DISTANCE, hamming, phash_hex, similarity
from proof import Seal, Step, sha256_hex
from wallet import Wallet

START = 1_700_000_000.0


@pytest.fixture
def drawing(tmp_path):
    return make_drawing_steps(tmp_path / "cizim", steps=6, start_ts=START)


@pytest.fixture
def node():
    n = RunningNode(difficulty=2)
    yield n
    n.stop()


# ---------- pHash'in kendisi ----------

def test_phash_is_deterministic_hex(drawing):
    h = phash_hex(drawing[-1].read_bytes())
    assert h == phash_hex(drawing[-1].read_bytes())
    assert len(h) == 16 and int(h, 16) >= 0


def test_phash_of_non_image_raises():
    with pytest.raises(ValueError):
        phash_hex(b"bu bir resim degil")


def test_hamming_and_similarity():
    assert hamming("0000000000000000", "0000000000000000") == 0
    assert hamming("0000000000000000", "000000000000000f") == 4
    assert hamming("ffffffffffffffff", "0000000000000000") == 64
    assert similarity(0) == 1 and similarity(64) == 0


def test_compressed_copy_is_close_but_bytes_differ(drawing, tmp_path):
    copy = compressed_copy(drawing[-1], tmp_path / "kopya.jpg")
    assert sha256_hex(copy.read_bytes()) != sha256_hex(drawing[-1].read_bytes())
    d = hamming(phash_hex(copy.read_bytes()), phash_hex(drawing[-1].read_bytes()))
    assert d <= MAX_DISTANCE


def test_unrelated_image_is_far(drawing, tmp_path):
    other = different_image(tmp_path / "baska.png")
    d = hamming(phash_hex(other.read_bytes()), phash_hex(drawing[-1].read_bytes()))
    assert d > MAX_DISTANCE


def test_seal_perceptual_hash_must_be_hex():
    w = Wallet()
    s = Step(work_id="w", step_no=1, prev_step_hash="", snapshot_hash="a" * 64,
             tool="t", timestamp=START).sign(w)
    seal = lambda ph: Seal(work_id="w", final_hash="a" * 64, perceptual_hash=ph, step_count=1,
                           first_step_at=START, last_step_hash=s.tx_id, timestamp=START).sign(w)
    assert seal("").is_valid() and seal("e6b119cecc3172c6").is_valid()
    assert not seal("not-hex!").is_valid()


# ---------- Zincirde arama ----------

def _record(bc, wallet, work_id, phash, snapshot="a" * 64):
    step = Step(work_id=work_id, step_no=1, prev_step_hash="", snapshot_hash=snapshot,
                tool="t", timestamp=START).sign(wallet)
    seal = Seal(work_id=work_id, final_hash=snapshot, perceptual_hash=phash, step_count=1,
                first_step_at=START, last_step_hash=step.tx_id, timestamp=START).sign(wallet)
    assert bc.add_transaction(step) and bc.add_transaction(seal)


def test_find_by_phash_sorted_and_thresholded():
    bc, w = Blockchain(2), Wallet()
    base = 0x0F0F0F0F0F0F0F0F
    _record(bc, w, "uzak", f"{base ^ 0xFFFF:016x}")       # 16 bit farklı -> dışarıda
    _record(bc, w, "orta", f"{base ^ 0x7:016x}", "b" * 64)  # 3 bit
    _record(bc, w, "ayni", f"{base:016x}", "c" * 64)        # 0 bit
    _record(bc, w, "bos", "", "d" * 64)                     # pHash yok -> yok sayılır
    mine_block(bc, "m")
    found = bc.find_by_phash(f"{base:016x}")
    assert [(m["work_id"], m["distance"]) for m in found] == [("ayni", 0), ("orta", 3)]


# ---------- "Bitti" kriteri: JPEG + yeniden boyutlandırılmış kopya bulunuyor ----------

def test_record_stores_phash_of_final_file(node, drawing):
    rec = record_folder(drawing[0].parent, node.url, Wallet())
    assert rec["seal"].perceptual_hash == phash_hex(drawing[-1].read_bytes())


def test_compressed_resized_copy_found_perceptually(node, drawing, tmp_path):
    rec = record_folder(drawing[0].parent, node.url, Wallet())
    copy = compressed_copy(drawing[-1], tmp_path / "kopya.jpg", scale=0.5, quality=50)
    report = verify_file(copy, node.url)
    assert report["perceptual"] is True
    assert [r["work_id"] for r in report["results"]] == [rec["work_id"]]
    assert report["results"][0]["role"] == "perceptual"
    text = format_report(report)
    assert "ALGISAL EŞLEŞME" in text and "tam kopya DEĞİL" in text


def test_exact_match_takes_precedence(node, drawing):
    record_folder(drawing[0].parent, node.url, Wallet())
    report = verify_file(drawing[-1], node.url)
    assert report["perceptual"] is False and report["results"][0]["role"] == "final"


def test_unrelated_image_not_found(node, drawing, tmp_path):
    record_folder(drawing[0].parent, node.url, Wallet())
    report = verify_file(different_image(tmp_path / "baska.png"), node.url)
    assert report["results"] == []
    assert "benzeyen bir eser de yok" in format_report(report)


def test_one_pixel_change_has_zero_distance(drawing, tmp_path):
    changed = change_one_pixel(drawing[-1], tmp_path / "p.png")
    assert hamming(phash_hex(changed.read_bytes()), phash_hex(drawing[-1].read_bytes())) == 0


# ---------- Düğüm uç noktaları ----------

def test_node_phash_matches_python(node, drawing):
    data = drawing[-1].read_bytes()
    r = node.post_raw("/phash", data)
    assert r.status_code == 200 and r.json()["phash"] == phash_hex(data)
    assert node.post_raw("/phash", b"resim degil").status_code == 400


def test_node_lookup_phash(node, drawing, tmp_path):
    rec = record_folder(drawing[0].parent, node.url, Wallet())
    copy = compressed_copy(drawing[-1], tmp_path / "k.jpg")
    data = node.get(f"/lookup_phash/{phash_hex(copy.read_bytes())}").json()
    assert [r["work_id"] for r in data["results"]] == [rec["work_id"]]
    res = data["results"][0]
    assert res["role"] == "perceptual" and 0 < res["similarity"] <= 1
    assert len(res["steps"]) == 6
    assert node.get("/lookup_phash/xyz").status_code == 400


# ---------- 1. tur iyileştirme: 8 yön (4 dönüş x ayna) ----------

import io  # noqa: E402

from PIL import Image, ImageOps  # noqa: E402

from perceptual import phash_variants  # noqa: E402


def _save(img, path, fmt="PNG"):
    img.save(path, fmt)
    return path


def test_phash_variants_has_eight_and_first_is_original(drawing):
    data = drawing[-1].read_bytes()
    variants = phash_variants(data)
    assert len(variants) == 8 and variants[0] == ("", phash_hex(data))
    assert len({label for label, _ in variants}) == 8


def test_find_by_phash_list_prefers_untransformed_on_tie():
    bc, w = Blockchain(2), Wallet()
    _record(bc, w, "eser", "0f0f0f0f0f0f0f0f")
    mine_block(bc, "m")
    found = bc.find_by_phash([("90° döndürülmüş", "0f0f0f0f0f0f0f0f"), ("", "0f0f0f0f0f0f0f0f")])
    assert found[0]["distance"] == 0 and found[0]["transform"] == ""
    found = bc.find_by_phash([("", "ffffffffffffffff"), ("aynalanmış", "0f0f0f0f0f0f0f0e")])
    assert found[0]["distance"] == 1 and found[0]["transform"] == "aynalanmış"


@pytest.mark.parametrize("name, transform, expected_label", [
    ("90", lambda im: im.rotate(90, expand=True), "90° döndürülmüş"),
    ("180", lambda im: im.rotate(180), "180° döndürülmüş"),
    ("270", lambda im: im.rotate(270, expand=True), "270° döndürülmüş"),
    ("ayna", ImageOps.mirror, "aynalanmış"),
    # aynala sonra 90° döndür = 270° döndür sonra aynala (aynı görüntü)
    ("ayna+90", lambda im: ImageOps.mirror(im).rotate(90, expand=True), "270° döndürülmüş ve aynalanmış"),
    ("dikey ayna", ImageOps.flip, "180° döndürülmüş ve aynalanmış"),  # dikey ayna = 180° + yatay ayna
])
def test_rotated_or_mirrored_copy_found(node, drawing, tmp_path, name, transform, expected_label):
    rec = record_folder(drawing[0].parent, node.url, Wallet())
    copy = _save(transform(Image.open(drawing[-1]).convert("RGB")), tmp_path / f"{name}.png")
    report = verify_file(copy, node.url)
    assert report["perceptual"] and report["results"][0]["work_id"] == rec["work_id"]
    assert report["results"][0]["transform"] == expected_label
    assert f"kopya {expected_label}" in format_report(report)


def test_rotated_jpeg_copy_found(node, drawing, tmp_path):
    rec = record_folder(drawing[0].parent, node.url, Wallet())
    rotated = _save(Image.open(drawing[-1]).convert("RGB").rotate(90, expand=True), tmp_path / "r.png")
    copy = compressed_copy(rotated, tmp_path / "r.jpg", scale=0.5, quality=50)
    report = verify_file(copy, node.url)
    assert [r["work_id"] for r in report["results"]] == [rec["work_id"]]


def test_unrelated_images_not_matched_by_any_variant(node, drawing, tmp_path):
    record_folder(drawing[0].parent, node.url, Wallet())
    candidates = [different_image(tmp_path / "baska.png")] + drawing[:4]  # ev çiziminin erken adımları
    for path in candidates:
        variants = phash_variants(path.read_bytes())
        bc = Blockchain(2)
        bc.replace_chain(node.get("/chain").json()["chain"])
        assert bc.find_by_phash(variants) == [], path.name


def test_node_lookup_similar(node, drawing, tmp_path):
    rec = record_folder(drawing[0].parent, node.url, Wallet())
    buf = io.BytesIO()
    ImageOps.mirror(Image.open(drawing[-1]).convert("RGB")).save(buf, "PNG")
    data = node.post_raw("/lookup_similar", buf.getvalue()).json()
    assert [r["work_id"] for r in data["results"]] == [rec["work_id"]]
    assert data["results"][0]["transform"] == "aynalanmış" and data["results"][0]["distance"] == 0
    assert node.post_raw("/lookup_similar", b"resim degil").status_code == 400
