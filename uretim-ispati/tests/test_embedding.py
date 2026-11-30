"""Yapay sinir ağı (SSCD) tabanlı benzerlik. Model dosyası yoksa testler atlanır."""
import pytest
from PIL import Image

import embedding
from cli import format_report, record_folder, verify_file
from helpers import RunningNode
from make_sample import make_sketch
from proof import Seal, Step
from wallet import Wallet

pytestmark = pytest.mark.skipif(not embedding.available(),
                                reason="SSCD modeli yok (models/sscd_disc_mixup.torchscript.pt)")

START = 1_700_000_000.0


@pytest.fixture
def node():
    n = RunningNode(difficulty=2)
    yield n
    n.stop()


@pytest.fixture
def sketch_work(tmp_path):
    """Tek adımlı bir tuval çizimi klasörü (SSCD testleri için büyük, serbest çizim)."""
    folder = tmp_path / "eser"
    folder.mkdir()
    return make_sketch(folder / "cizim.png", seed=5001)


def _save(image, path):
    image.save(path)
    return path


# ---------- Gömme ve saklama ----------

def test_encode_decode_keeps_similarity(sketch_work):
    v = embedding.embed(sketch_work.read_bytes())
    text = embedding.encode(v)
    assert len(text) == 684 and embedding.is_valid_encoding(text)
    assert embedding.cosine(embedding.decode(text), v) > 0.999  # int8 sıkıştırma kaybı önemsiz


def test_invalid_encodings_rejected():
    assert not embedding.is_valid_encoding("abc")
    assert not embedding.is_valid_encoding("A" * 684 + "!")
    w = Wallet()
    step = Step(work_id="w", step_no=1, prev_step_hash="", snapshot_hash="a" * 64,
                tool="t", timestamp=START).sign(w)
    seal = lambda emb: Seal(work_id="w", final_hash="a" * 64, perceptual_hash="", embedding=emb,
                            step_count=1, first_step_at=START, last_step_hash=step.tx_id,
                            timestamp=START).sign(w)
    assert seal("").is_valid()
    assert not seal("bozuk").is_valid()


def test_seal_without_embedding_field_defaults_to_empty():
    s = Seal(work_id="w", final_hash="a" * 64, perceptual_hash="", step_count=1,
             first_step_at=START, last_step_hash="b" * 64, timestamp=START)
    assert s.embedding == "" and "embedding" in s.to_dict()  # imzaya her zaman dahil


def test_record_stores_embedding(node, sketch_work):
    rec = record_folder(sketch_work.parent, node.url, Wallet())
    stored = embedding.decode(rec["seal"].embedding)
    assert embedding.cosine(stored, embedding.embed(sketch_work.read_bytes())) > 0.99


# ---------- pHash'in kaçırdığı kopyalar SSCD ile bulunuyor ----------

@pytest.mark.parametrize("name, transform", [
    ("sağdan %30 kırpma", lambda im: im.crop((0, 0, int(im.width * 0.7), im.height))),
    ("-8° döndürme", lambda im: im.rotate(-8, fillcolor=(255, 255, 255))),
    ("5° döndürme", lambda im: im.rotate(5, fillcolor=(255, 255, 255))),
])
def test_copies_missed_by_phash_found_by_sscd(node, sketch_work, tmp_path, name, transform):
    rec = record_folder(sketch_work.parent, node.url, Wallet())
    copy = _save(transform(Image.open(sketch_work).convert("RGB")), tmp_path / "kopya.png")
    report = verify_file(copy, node.url)
    assert report["perceptual"], name
    res = report["results"][0]
    assert res["work_id"] == rec["work_id"]
    assert "sscd" in res["methods"] and res["nn_similarity"] >= embedding.MIN_SIMILARITY
    if res["methods"] == ["sscd"]:
        assert "OLABİLİR" in format_report(report)


def test_phash_and_sscd_both_reported(node, sketch_work, tmp_path):
    rec = record_folder(sketch_work.parent, node.url, Wallet())
    image = Image.open(sketch_work).convert("RGB")
    copy = tmp_path / "k.jpg"
    image.save(copy, "JPEG", quality=60)
    res = verify_file(copy, node.url)["results"][0]
    assert res["work_id"] == rec["work_id"] and res["methods"] == ["phash", "sscd"]


def test_different_sketches_not_matched(node, sketch_work, tmp_path):
    record_folder(sketch_work.parent, node.url, Wallet())
    for seed in range(6000, 6010):
        other = make_sketch(tmp_path / f"baska{seed}.png", seed=seed)
        assert verify_file(other, node.url)["results"] == [], seed


# ---------- Düğüm uç noktaları ----------

def test_node_fingerprint(node, sketch_work):
    data = node.post_raw("/fingerprint", sketch_work.read_bytes()).json()
    assert len(data["phash"]) == 16 and embedding.is_valid_encoding(data["embedding"])
    assert node.post_raw("/fingerprint", b"resim degil").status_code == 400


def test_node_lookup_similar_uses_sscd(node, sketch_work, tmp_path):
    rec = record_folder(sketch_work.parent, node.url, Wallet())
    image = Image.open(sketch_work).convert("RGB")
    copy = tmp_path / "kirpik.png"
    image.crop((0, 0, int(image.width * 0.7), image.height)).save(copy)
    data = node.post_raw("/lookup_similar", copy.read_bytes()).json()
    assert data["nn"] is True
    assert [r["work_id"] for r in data["results"]] == [rec["work_id"]]
    assert data["results"][0]["nn_similarity"] >= embedding.MIN_SIMILARITY
