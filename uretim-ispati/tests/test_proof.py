"""Aşama 1: step / seal kayıtları ve zincir kuralları."""
import pytest

from blockchain import Blockchain
from helpers import unmined_block
from miner import mine_block, proof_of_work
from proof import Seal, Step, sha256_hex, tx_from_dict
from wallet import Wallet, address_from_public_key

DIFF = 2
T0 = 1_000_000.0  # sabit başlangıç zamanı: testler saate bağlı olmasın


def snap(n):
    """n. ara görüntünün parmak izi (gerçek dosya yerine sahte bayt)."""
    return sha256_hex(f"snapshot-{n}".encode())


def make_step(wallet, work_id, step_no, prev, ts=None, snapshot=None, tool="brush"):
    return Step(
        work_id=work_id, step_no=step_no, prev_step_hash=prev,
        snapshot_hash=snapshot or snap(step_no), tool=tool,
        timestamp=T0 + 30 * step_no if ts is None else ts,
    ).sign(wallet)


def make_steps(wallet, work_id, n):
    """Doğru zincirlenmiş n adım."""
    steps, prev = [], ""
    for i in range(1, n + 1):
        s = make_step(wallet, work_id, i, prev)
        steps.append(s)
        prev = s.tx_id
    return steps


def make_seal(wallet, work_id, steps, **override):
    fields = dict(
        work_id=work_id, final_hash=steps[-1].snapshot_hash, perceptual_hash="",
        step_count=len(steps), first_step_at=steps[0].timestamp,
        last_step_hash=steps[-1].tx_id, timestamp=steps[-1].timestamp + 5,
    )
    fields.update(override)
    return Seal(**fields).sign(wallet)


def direct_block(bc, records):
    """Bekleme listesini ATLAYAN (kötü niyetli) madencinin kazdığı blok."""
    return proof_of_work(unmined_block(bc, records), bc.difficulty)


@pytest.fixture
def bc():
    return Blockchain(difficulty=DIFF)


@pytest.fixture
def alice():
    return Wallet()


@pytest.fixture
def mallory():
    return Wallet()


# ---------- Durumsuz: biçim ve imza ----------

def test_signed_step_and_seal_are_valid(alice):
    steps = make_steps(alice, "w1", 2)
    assert all(s.is_valid() for s in steps)
    assert make_seal(alice, "w1", steps).is_valid()


def test_tampered_step_field_breaks_signature(alice):
    for field, value in [("snapshot_hash", snap(99)), ("timestamp", T0 - 1000),
                         ("tool", "upload"), ("work_id", "other")]:
        s = make_step(alice, "w1", 1, "")
        setattr(s, field, value)
        assert not s.is_valid(), field


def test_signature_with_other_key_but_victims_pubkey_invalid(alice, mallory):
    # Mallory, Alice'in açık anahtarını yazıp kendi anahtarıyla imzalıyor
    s = make_step(mallory, "w1", 1, "")
    s.creator_pubkey = alice.public_key_hex
    assert not s.is_valid()


def test_step_field_rules(alice):
    assert not make_step(alice, "w1", 1, "a" * 64).is_valid()     # ilk adımın öncesi olamaz
    assert not make_step(alice, "w1", 2, "").is_valid()           # sonraki adımın öncesi olmalı
    assert not make_step(alice, "w1", 0, "").is_valid()           # adım no >= 1
    assert not make_step(alice, "", 1, "").is_valid()             # work_id boş olamaz
    assert not make_step(alice, "w1", 1, "", snapshot="xyz").is_valid()  # hash biçimi


def test_seal_field_rules(alice):
    steps = make_steps(alice, "w1", 2)
    assert not make_seal(alice, "w1", steps, step_count=0).is_valid()
    assert not make_seal(alice, "w1", steps, final_hash="not-a-hash").is_valid()
    assert not make_seal(alice, "w1", steps, timestamp=T0).is_valid()  # ilk adımdan önce mühür


def test_step_dict_with_changed_type_is_unreadable(alice):
    # type değiştirilmiş bir step, seal olarak okunamaz (alanlar tutmaz). type ayrıca
    # imzanın içinde olduğu için alanlar uysaydı bile imza tutmazdı.
    d = make_step(alice, "w1", 1, "").to_dict()
    assert d["type"] == "step"
    d2 = dict(d, type="seal")
    with pytest.raises(KeyError):  # seal alanları yok -> zaten okunamıyor
        tx_from_dict(d2)


def test_tx_from_dict_dispatch(alice):
    s = make_steps(alice, "w1", 1)
    assert isinstance(tx_from_dict(s[0].to_dict()), Step)
    assert isinstance(tx_from_dict(make_seal(alice, "w1", s).to_dict()), Seal)
    with pytest.raises(ValueError):
        tx_from_dict({"type": "bilinmeyen"})
    # Ara projeden kalan para transferi (type alanı yok) artık tanınmıyor
    with pytest.raises(ValueError):
        tx_from_dict({"sender": "a", "recipient": "b", "amount": 1, "timestamp": 1.0})


def test_wallet_address_derived_from_public_key():
    w = Wallet()
    assert w.address == address_from_public_key(w.public_key_hex)
    assert len(w.address) == 40
    assert Wallet().address != w.address


def test_roundtrip_keeps_tx_id_and_validity(alice):
    s = make_steps(alice, "w1", 1)[0]
    s2 = tx_from_dict(s.to_dict())
    assert s2.tx_id == s.tx_id and s2.is_valid()


# ---------- "Bitti" kriteri: geçerli adımlar kabul ediliyor ----------

def test_valid_steps_and_seal_accepted_and_collected(bc, alice):
    steps = make_steps(alice, "w1", 3)
    for s in steps:
        assert bc.add_transaction(s)          # bloğa girmemiş adımın arkasına eklenebiliyor
    seal = make_seal(alice, "w1", steps)
    assert bc.add_transaction(seal)
    mine_block(bc)
    assert bc.is_valid()

    work = bc.get_work("w1")
    assert [s.step_no for s in work["steps"]] == [1, 2, 3]
    assert [s.tx_id for s in work["steps"]] == [s.tx_id for s in steps]
    assert work["seal"].tx_id == seal.tx_id
    assert work["creator_pubkey"] == alice.public_key_hex


def test_steps_across_multiple_blocks(bc, alice):
    steps = make_steps(alice, "w1", 3)
    for s in steps:
        assert bc.add_transaction(s)
        mine_block(bc)  # her adım ayrı blokta
    assert bc.add_transaction(make_seal(alice, "w1", steps))
    mine_block(bc)
    assert bc.is_valid()
    assert len(bc.get_work("w1")["steps"]) == 3


def test_get_work_unknown_and_pending_only(bc, alice):
    assert bc.get_work("yok") is None
    bc.add_transaction(make_steps(alice, "w1", 1)[0])
    assert bc.get_work("w1") is None  # sadece kazılmış kayıtlar sayılır


def test_two_works_of_two_creators_independent(bc, alice, mallory):
    a, m = make_steps(alice, "wa", 2), make_steps(mallory, "wm", 2)
    for s in [a[0], m[0], a[1], m[1]]:  # iç içe geçmiş sıra
        assert bc.add_transaction(s)
    mine_block(bc)
    assert bc.get_work("wa")["creator_pubkey"] == alice.public_key_hex
    assert bc.get_work("wm")["creator_pubkey"] == mallory.public_key_hex


def test_empty_block_and_no_mining_reward(bc):
    # Zincir bir kayıt defteri: bekleyen kayıt yoksa blok boş, madenci ödülü yok
    block = mine_block(bc)
    assert block.transactions == [] and bc.is_valid()


def test_old_coinbase_or_transfer_in_block_rejected(bc):
    coinbase = {"sender": "COINBASE", "recipient": "m", "amount": 50, "timestamp": 1.0,
                "public_key": None, "signature": None, "message": ""}
    assert bc.add_block(proof_of_work(unmined_block(bc), DIFF)) is True  # kontrol: boş blok
    block = unmined_block(bc)
    block.transactions = [coinbase]
    assert bc.add_block(proof_of_work(block, DIFF)) is False


def test_control_valid_record_via_direct_block_accepted(bc, alice):
    # Kontrol grubu: direct_block geçerli kayıtla kabul ediliyor -> aşağıdaki
    # redlerin sebebi gerçekten kayıt kuralları, yardımcı fonksiyon değil
    assert bc.add_block(direct_block(bc, make_steps(alice, "w1", 2))) is True
    assert len(bc.get_work("w1")["steps"]) == 2


# ---------- "Bitti" kriteri: yanlış prev_step_hash reddediliyor ----------

def test_wrong_prev_step_hash_rejected(bc, alice):
    s1 = make_steps(alice, "w1", 1)[0]
    bc.add_transaction(s1)
    bad = make_step(alice, "w1", 2, "f" * 64)
    assert bc.add_transaction(bad) is False
    mine_block(bc)
    assert bc.add_block(direct_block(bc, [bad])) is False


def test_prev_pointing_to_snapshot_instead_of_record_rejected(bc, alice):
    # Karar: prev_step_hash önceki KAYDIN tx_id'si, görüntünün hash'i değil
    s1 = make_steps(alice, "w1", 1)[0]
    bc.add_transaction(s1)
    assert bc.add_transaction(make_step(alice, "w1", 2, s1.snapshot_hash)) is False


def test_skipped_or_repeated_step_no_rejected(bc, alice):
    s1 = make_steps(alice, "w1", 1)[0]
    bc.add_transaction(s1)
    assert bc.add_transaction(make_step(alice, "w1", 3, s1.tx_id)) is False  # 2 atlandı
    # Aynı work_id ile ikinci bir "ilk adım": eser zaten var
    assert bc.add_transaction(make_step(alice, "w1", 1, "", snapshot=snap(42))) is False


def test_new_work_must_start_at_step_one(bc, alice):
    assert bc.add_transaction(make_step(alice, "w1", 2, "a" * 64)) is False


def test_timestamp_cannot_go_backwards(bc, alice):
    s1 = make_step(alice, "w1", 1, "", ts=T0 + 100)
    bc.add_transaction(s1)
    assert bc.add_transaction(make_step(alice, "w1", 2, s1.tx_id, ts=T0 + 50)) is False


# ---------- "Bitti" kriteri: başka anahtarla imza reddediliyor ----------

def test_other_creator_cannot_continue_work(bc, alice, mallory):
    s1 = make_steps(alice, "w1", 1)[0]
    bc.add_transaction(s1)
    hijack = make_step(mallory, "w1", 2, s1.tx_id)  # imzası kendi anahtarıyla geçerli
    assert hijack.is_valid()
    assert bc.add_transaction(hijack) is False
    mine_block(bc)
    assert bc.add_block(direct_block(bc, [hijack])) is False


def test_other_creator_cannot_seal_work(bc, alice, mallory):
    steps = make_steps(alice, "w1", 2)
    for s in steps:
        bc.add_transaction(s)
    assert bc.add_transaction(make_seal(mallory, "w1", steps)) is False


# ---------- "Bitti" kriteri: mühürden sonra adım reddediliyor ----------

def test_step_after_seal_rejected(bc, alice):
    steps = make_steps(alice, "w1", 2)
    for s in steps:
        bc.add_transaction(s)
    bc.add_transaction(make_seal(alice, "w1", steps))
    late = make_step(alice, "w1", 3, steps[-1].tx_id)
    assert bc.add_transaction(late) is False   # mühür bekleme listesindeyken
    mine_block(bc)
    assert bc.add_transaction(late) is False   # mühür zincirdeyken
    assert bc.add_block(direct_block(bc, [late])) is False


def test_step_after_seal_in_same_block_rejected(bc, alice):
    steps = make_steps(alice, "w1", 2)
    seal = make_seal(alice, "w1", steps)
    late = make_step(alice, "w1", 3, steps[-1].tx_id)
    assert bc.add_block(direct_block(bc, steps + [seal, late])) is False
    assert bc.add_block(direct_block(bc, steps + [seal])) is True  # kontrol grubu


def test_double_seal_rejected(bc, alice):
    steps = make_steps(alice, "w1", 2)
    for s in steps:
        bc.add_transaction(s)
    bc.add_transaction(make_seal(alice, "w1", steps))
    assert bc.add_transaction(make_seal(alice, "w1", steps, timestamp=steps[-1].timestamp + 99)) is False


# ---------- Mührün tutarlılığı ----------

@pytest.mark.parametrize("override", [
    {"step_count": 3},
    {"last_step_hash": "e" * 64},
    {"first_step_at": T0},
    {"timestamp": T0 + 30},  # son adımdan önce
])
def test_inconsistent_seal_rejected(bc, alice, override):
    steps = make_steps(alice, "w1", 2)
    for s in steps:
        bc.add_transaction(s)
    assert bc.add_transaction(make_seal(alice, "w1", steps, **override)) is False


def test_seal_of_unknown_work_rejected(bc, alice):
    steps = make_steps(alice, "w1", 2)  # zincire hiç eklenmedi
    assert bc.add_transaction(make_seal(alice, "w1", steps)) is False


# ---------- Replay ve zincir bütünlüğü ----------

def test_replayed_step_rejected(bc, alice):
    s1 = make_steps(alice, "w1", 1)[0]
    bc.add_transaction(s1)
    assert bc.add_transaction(tx_from_dict(s1.to_dict())) is False
    mine_block(bc)
    assert bc.add_block(direct_block(bc, [s1])) is False


def test_tampered_step_inside_chain_detected(bc, alice):
    for s in make_steps(alice, "w1", 2):
        bc.add_transaction(s)
    mine_block(bc)
    assert bc.is_valid()
    # Saldırgan geçmişteki bir adımın zamanını değiştirip bloğu yeniden kazıyor
    bc.chain[1].transactions[1]["timestamp"] = T0 - 3600
    proof_of_work(bc.chain[1], DIFF)
    assert not bc.is_valid()


def test_peer_chain_with_hijacked_work_rejected(bc, alice, mallory):
    # Ağdan gelen zincir de aynı kurallardan geçer (replace_chain -> is_valid)
    s1 = make_steps(alice, "w1", 1)[0]
    evil = Blockchain(DIFF)
    evil.add_transaction(s1)
    mine_block(evil)
    evil.chain.append(direct_block(evil, [make_step(mallory, "w1", 2, s1.tx_id)]))
    mine_block(evil)  # zincir uzun görünsün
    assert bc.replace_chain(evil.to_list()) is False
    assert len(bc.chain) == 1
