"""Zinciri diskte saklama: düğüm kapansa da kayıtlar kaybolmasın.

Dosya biçimi (JSON): {"format": 2, "difficulty": 4, "chain": [blok sözlükleri],
                      "anchors": {blok_hash: dış zaman damgası makbuzu}}  (anchors isteğe bağlı)
Yüklerken zincir BAŞTAN doğrulanır (PoW, bağlar, imzalar, eser kuralları): dosya elle
değiştirilmişse düğüm açılmayı reddeder. Bekleyen (kazılmamış) işlemler saklanmaz.
"""
import json
import os
import tempfile
from pathlib import Path

from block import Block
from blockchain import Blockchain

FORMAT = 2  # 1: sadeleştirmeden önceki, coin ve transfer içeren zincir


class ChainFileError(Exception):
    """Kayıt dosyası okunamadı ya da geçersiz: kullanıcıya gösterilecek anlaşılır hata."""


def save_chain(path, blockchain, anchors=None):
    """Zinciri dosyaya ATOMİK yazar: önce geçici dosya, sonra tek hamlede yer değiştirme.
    Yazma yarıda kesilse bile eski dosya bozulmadan kalır."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    data = {"format": FORMAT, "difficulty": blockchain.difficulty, "chain": blockchain.to_list()}
    if anchors:
        data["anchors"] = anchors  # makbuzlar; yüklenirken YENİDEN doğrulanır, güvenilmez
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w") as f:
            json.dump(data, f, ensure_ascii=False)
            f.flush()
            os.fsync(f.fileno())  # veri gerçekten diske yazılsın
        os.replace(tmp, path)     # aynı klasörde: işletim sistemi bunu tek adımda yapar
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def load_anchors(path):
    """Dosyadaki dış zaman damgası makbuzları (doğrulanmamış ham hâli). Yoksa {}."""
    path = Path(path)
    if not path.exists():
        return {}
    try:
        anchors = json.loads(path.read_text()).get("anchors", {})
    except (OSError, ValueError, AttributeError):
        return {}
    return anchors if isinstance(anchors, dict) else {}


def load_chain(path, difficulty):
    """Dosya yoksa yeni (sadece genesis) zincir döner. Varsa yükler ve baştan doğrular."""
    path = Path(path)
    if not path.exists():
        return Blockchain(difficulty)
    try:
        data = json.loads(path.read_text())
    except (OSError, ValueError) as e:
        raise ChainFileError(f"{path} okunamadı: {e}") from e
    if isinstance(data, dict) and data.get("format") == 1:
        raise ChainFileError(
            f"{path}: eski biçim (sadeleştirmeden önceki, coin ve transfer içeren zincir). "
            f"Bu sürüm onu okuyamaz; başka bir --data dosyası kullan ya da bu dosyayı "
            f"yedekleyip kaldır.")
    if not isinstance(data, dict) or data.get("format") != FORMAT:
        raise ChainFileError(f"{path}: tanınmayan dosya biçimi")
    if data.get("difficulty") != difficulty:
        raise ChainFileError(
            f"{path} zorluk {data.get('difficulty')} ile kaydedilmiş, düğüm zorluk {difficulty} ile "
            f"başlatılıyor. Aynı zorlukla başlat (--difficulty {data.get('difficulty')}) "
            f"ya da başka bir --data dosyası kullan.")
    blockchain = Blockchain(difficulty)
    try:
        blockchain.chain = [Block.from_dict(d) for d in data["chain"]]
        valid = bool(blockchain.chain) and blockchain.is_valid()
    except Exception as e:  # bozuk blok verisi
        raise ChainFileError(f"{path}: blok verisi bozuk ({e})") from e
    if not valid:
        raise ChainFileError(
            f"{path}: zincir doğrulamadan geçmedi (dosya değiştirilmiş olabilir). "
            f"Düğüm bu dosyayla açılmıyor; dosyayı inceleyin ya da yedekleyip kaldırın.")
    return blockchain
