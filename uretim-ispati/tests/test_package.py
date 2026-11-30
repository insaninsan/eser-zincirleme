"""Süreç paketi: ara görüntüler üreticide, doğruluk zincirden."""
import io
import json
import zipfile

import pytest

from cli import CliError, main, record_folder, verify_package_file, write_package
from helpers import RunningNode
from make_sample import make_drawing_steps
from package import FORMAT, PackageError, build_package, check_package, read_package
from wallet import Wallet

START = 1_700_000_000.0


@pytest.fixture
def node():
    n = RunningNode(difficulty=2)
    yield n
    n.stop()


@pytest.fixture
def recorded(node, tmp_path):
    files = make_drawing_steps(tmp_path / "cizim", steps=4, start_ts=START)
    rec = record_folder(files[0].parent, node.url, Wallet())
    pkg = write_package(rec, tmp_path / "surec.zip")
    return files, rec, pkg


def rewrite_zip(src, dst, change):
    """Paketi okuyup change(ad, bayt) -> (ad, bayt) | None ile yeniden yazar (sahte paket üretmek için)."""
    with zipfile.ZipFile(src) as zin, zipfile.ZipFile(dst, "w", zipfile.ZIP_STORED) as zout:
        for info in zin.infolist():
            out = change(info.filename, zin.read(info))
            if out is not None:
                zout.writestr(out[0], out[1])
    return dst


# ---------- Biçim ----------

def test_package_roundtrip_and_is_stored(recorded):
    files, rec, pkg = recorded
    manifest, contents = read_package(pkg.read_bytes())
    assert manifest["format"] == FORMAT and manifest["work_id"] == rec["work_id"]
    assert [s["step_no"] for s in manifest["steps"]] == [1, 2, 3, 4]
    assert contents[manifest["steps"][0]["file"]] == files[0].read_bytes()
    with zipfile.ZipFile(pkg) as zf:
        assert all(i.compress_type == zipfile.ZIP_STORED for i in zf.infolist())


def test_build_is_deterministic():
    imgs = [(1, b"a", "png"), (2, b"b", "png")]
    assert build_package("w", "p" * 128, "f" * 64, imgs) == build_package("w", "p" * 128, "f" * 64, imgs)


@pytest.mark.parametrize("data, msg", [
    (b"zip degil", "zip"),
    (None, "manifest"),
])
def test_bad_packages_rejected(tmp_path, data, msg):
    if data is None:  # manifest'siz zip
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("a.png", b"x")
        data = buf.getvalue()
    with pytest.raises(PackageError, match=msg):
        read_package(data)


def test_compressed_package_rejected():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("manifest.json", json.dumps({"format": FORMAT, "work_id": "w", "steps": []}))
    with pytest.raises(PackageError, match="sıkıştırmasız"):
        read_package(buf.getvalue())


# ---------- Zincirle karşılaştırma ----------

def test_genuine_package_verified(node, recorded):
    _, rec, pkg = recorded
    report = verify_package_file(pkg, node.url)
    assert report["check"]["ok"] and report["check"]["matched"] == 4
    assert report["work"]["work_id"] == rec["work_id"]


def test_swapped_image_detected(node, recorded, tmp_path):
    # Biri 3. adımın görüntüsünü başka bir görüntüyle değiştiriyor
    _, _, pkg = recorded
    fake = rewrite_zip(pkg, tmp_path / "sahte.zip",
                       lambda n, d: (n, d + b"\x00") if n.endswith("adim_003.png") else (n, d))
    check = verify_package_file(fake, node.url)["check"]
    assert not check["ok"] and check["matched"] == 3
    assert [r["ok"] for r in check["steps"]] == [True, True, False, True]


def test_lying_manifest_does_not_help(node, recorded, tmp_path):
    # Manifest'teki hash'leri sahte görüntüye göre güncellemek işe yaramaz: doğruluk zincirden
    _, _, pkg = recorded

    def change(name, data):
        if name.endswith("adim_002.png"):
            return name, b"tamamen baska bir resim"
        if name == "manifest.json":
            m = json.loads(data)
            m["steps"][1]["snapshot_hash"] = "0" * 64
            return name, json.dumps(m).encode()
        return name, data
    check = verify_package_file(rewrite_zip(pkg, tmp_path / "yalan.zip", change), node.url)["check"]
    assert not check["ok"] and not check["steps"][1]["ok"]


def test_missing_step_reported(node, recorded, tmp_path):
    _, _, pkg = recorded
    fake = rewrite_zip(pkg, tmp_path / "eksik.zip",
                       lambda n, d: None if n.endswith("adim_004.png") else (n, d))
    check = verify_package_file(fake, node.url)["check"]
    assert check["steps"][3]["missing"] and check["matched"] == 3 and not check["ok"]


def test_reordered_images_detected(node, recorded, tmp_path):
    _, _, pkg = recorded
    with zipfile.ZipFile(pkg) as zf:
        one, two = zf.read("adimlar/adim_001.png"), zf.read("adimlar/adim_002.png")
    swap = {"adimlar/adim_001.png": two, "adimlar/adim_002.png": one}
    fake = rewrite_zip(pkg, tmp_path / "sira.zip", lambda n, d: (n, swap.get(n, d)))
    check = verify_package_file(fake, node.url)["check"]
    assert [r["ok"] for r in check["steps"]] == [False, False, True, True]


def test_package_for_unknown_work(node, tmp_path):
    pkg = tmp_path / "yok.zip"
    pkg.write_bytes(build_package("yok", "p" * 128, "f" * 64, [(1, b"x", "png")]))
    with pytest.raises(CliError, match="zincirde yok"):
        verify_package_file(pkg, node.url)


def test_extra_steps_noted(recorded):
    _, rec, pkg = recorded
    manifest, files = read_package(pkg.read_bytes())
    manifest["steps"].append({"step_no": 99, "file": "x.png", "snapshot_hash": "0" * 64})
    from blockchain import Blockchain  # noqa: F401  (sadece get_work şeklini taklit ediyoruz)
    work = {"steps": rec["steps"], "creator_pubkey": rec["steps"][0].creator_pubkey}
    check = check_package(manifest, files, work)
    assert not check["ok"] and "99" in check["notes"][0]


# ---------- Komut satırı ve düğüm ----------

def test_cli_record_with_package_and_verify(node, tmp_path, capsys):
    files = make_drawing_steps(tmp_path / "c", steps=3, start_ts=START)
    pkg = tmp_path / "p.zip"
    assert main(["--node", node.url, "record", str(files[0].parent), "--key", str(tmp_path / "k.key"),
                 "--package", str(pkg)]) == 0
    assert pkg.exists() and "Süreç paketi" in capsys.readouterr().out
    assert main(["--node", node.url, "verify-package", str(pkg)]) == 0
    assert "SÜREÇ DOĞRULANDI: 3/3" in capsys.readouterr().out
    bad = rewrite_zip(pkg, tmp_path / "b.zip",
                      lambda n, d: (n, d + b"!") if n.endswith("adim_001.png") else (n, d))
    assert main(["--node", node.url, "verify-package", str(bad)]) == 2
    assert "SÜREÇ UYUŞMUYOR: 2/3" in capsys.readouterr().out


def test_node_work_endpoint(node, recorded):
    _, rec, _ = recorded
    data = node.get(f"/work/{rec['work_id']}").json()
    assert data["work_id"] == rec["work_id"] and len(data["steps"]) == 4
    assert [s["snapshot_hash"] for s in data["steps"]] == [s.snapshot_hash for s in rec["steps"]]
    assert data["seal"] is not None and "block" in data["steps"][0]
    assert node.get("/work/yok").status_code == 404
