"""Aşama 5: dört demo senaryosu beklenen sonucu veriyor."""
import demo_scenarios
from helpers import RunningNode


def test_all_four_scenarios_pass(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(demo_scenarios, "OUT", tmp_path / "senaryolar")
    monkeypatch.setattr(demo_scenarios, "ROOT", tmp_path)
    node = RunningNode(difficulty=2)
    try:
        assert demo_scenarios.run_all(node.url) == [True, True, True, True]
    finally:
        node.stop()
    out = capsys.readouterr().out
    assert out.count("✓ beklendiği gibi") == 4
    assert "KABUL EDİLDİ!" not in out


def test_control_untampered_longer_chain_is_accepted():
    # Kontrol grubu (senaryo 4d): kurcalanmamış ama daha uzun zincir KABUL edilir.
    # Yani 4d'deki red, zincirin uzunluğundan değil sahte zamanın imzayı bozmasından.
    import requests
    from miner import mine_block

    honest = RunningNode(difficulty=2)
    rogue_url, rogue_app, rogue_server = demo_scenarios.start_node(2)
    try:
        honest.mine("alice")
        rogue = rogue_app.blockchain
        assert rogue.replace_chain(honest.get("/chain").json()["chain"])
        mine_block(rogue, "mallory")
        honest.post("/peers", {"peers": [rogue_url]})
        assert honest.post("/resolve").json()["replaced"] is True
    finally:
        honest.stop()
        rogue_server.shutdown()
