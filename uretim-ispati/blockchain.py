import embedding
from block import Block
from perceptual import MAX_DISTANCE, hamming
from proof import Seal, Step, tx_from_dict
from transaction import Transaction


class ChainState:
    """Zinciri baştan uygulayınca ortaya çıkan durum."""

    def __init__(self):
        self.balances = {}       # adres -> coin
        self.seen_tx_ids = set()  # replay (aynı işlemi tekrar gönderme) engeli
        # work_id -> {creator, step_count, last_step_hash, first_step_at, last_timestamp, sealed}
        self.works = {}


class Blockchain:
    def __init__(self, difficulty=4):
        # difficulty: hash'in başında olması gereken '0' (hex) sayısı
        self.difficulty = difficulty
        self.chain = [self.create_genesis_block()]
        self.pending_transactions = []  # henüz bloğa girmemiş, doğrulanmış işlemler

    @staticmethod
    def create_genesis_block():
        # Sabit değerler: her düğüm aynı genesis bloğuyla başlasın.
        # Genesis kazılmaz; geçerliliği sabit olmasından gelir.
        return Block(index=0, transactions=[], previous_hash="0" * 64, timestamp=0)

    @property
    def last_block(self):
        return self.chain[-1]

    def has_valid_pow(self, block):
        return block.hash.startswith("0" * self.difficulty)

    # ---------- Eser (step / seal) kuralları ----------

    @staticmethod
    def _apply_step(step, works):
        work = works.get(step.work_id)
        if work is None:
            # Yeni eser: ilk adım olmalı (prev_step_hash'in boş olduğunu Step zaten kontrol etti)
            if step.step_no != 1:
                return False
            works[step.work_id] = {
                "creator": step.creator_pubkey,
                "step_count": 1,
                "last_step_hash": step.tx_id,
                "first_step_at": step.timestamp,
                "last_timestamp": step.timestamp,
                "sealed": False,
            }
            return True
        if work["sealed"]:                                # mühürden sonra adım yok
            return False
        if step.creator_pubkey != work["creator"]:        # başkası devam edemez
            return False
        if step.step_no != work["step_count"] + 1:        # adım atlanamaz / tekrarlanamaz
            return False
        if step.prev_step_hash != work["last_step_hash"]:  # önceki adıma bağlanmalı
            return False
        if step.timestamp < work["last_timestamp"]:       # zaman geriye gidemez
            return False
        work["step_count"] += 1
        work["last_step_hash"] = step.tx_id
        work["last_timestamp"] = step.timestamp
        return True

    @staticmethod
    def _apply_seal(seal, works):
        work = works.get(seal.work_id)
        if work is None or work["sealed"]:
            return False
        if seal.creator_pubkey != work["creator"]:
            return False
        # Mühürdeki özet bilgiler zincirdeki kayıtlarla birebir tutmalı
        if seal.step_count != work["step_count"]:
            return False
        if seal.last_step_hash != work["last_step_hash"]:
            return False
        if seal.first_step_at != work["first_step_at"]:
            return False
        if seal.timestamp < work["last_timestamp"]:
            return False
        work["sealed"] = True
        return True

    # ---------- İşlem kuralları ----------

    @classmethod
    def _apply_tx(cls, tx, state):
        """Tek bir işlemi duruma uygular. Kural ihlali varsa False (durum yarım kalabilir:
        çağıran her zaman taze bir durumla çalışır)."""
        if not tx.is_valid():  # biçim + imza
            return False
        if tx.is_coinbase:
            state.balances[tx.recipient] = state.balances.get(tx.recipient, 0) + tx.amount
            return True
        if tx.tx_id in state.seen_tx_ids:  # aynı işlem ikinci kez (replay)
            return False

        if isinstance(tx, Transaction):
            if state.balances.get(tx.sender, 0) < tx.amount:  # yetersiz bakiye
                return False
            # .get: hiç bakiyesi olmamış adres 0 coin'lik mesaj gönderebilir (KeyError olmasın)
            state.balances[tx.sender] = state.balances.get(tx.sender, 0) - tx.amount
            state.balances[tx.recipient] = state.balances.get(tx.recipient, 0) + tx.amount
        elif isinstance(tx, Step):
            if not cls._apply_step(tx, state.works):
                return False
        elif isinstance(tx, Seal):
            if not cls._apply_seal(tx, state.works):
                return False
        else:
            return False

        state.seen_tx_ids.add(tx.tx_id)
        return True

    @classmethod
    def _apply_transactions(cls, block, state):
        """Bloğun işlemlerini sırayla uygular. Kural ihlali varsa False döner."""
        try:
            txs = [tx_from_dict(d) for d in block.transactions]
        except (KeyError, TypeError, ValueError, AttributeError):
            return False  # bozuk biçimli işlem

        # İlk işlem tam olarak bir coinbase olmalı, başka coinbase olmamalı
        if not txs or not txs[0].is_coinbase:
            return False
        if any(tx.is_coinbase for tx in txs[1:]):
            return False
        return all(cls._apply_tx(tx, state) for tx in txs)

    def _scan_chain(self):
        """Zinciri baştan uygulayıp durumu döndürür (zincirin geçerli olduğu varsayılır)."""
        state = ChainState()
        for block in self.chain[1:]:
            self._apply_transactions(block, state)
        return state

    def get_balance(self, address):
        return self._scan_chain().balances.get(address, 0)

    def get_work(self, work_id):
        """Bir eserin zincirdeki (kazılmış) adımlarını ve mührünü toplar. Yoksa None."""
        steps, seal, blocks = [], None, {}
        for block in self.chain[1:]:
            for d in block.transactions:
                if d.get("work_id") != work_id or d.get("type") not in ("step", "seal"):
                    continue
                record = tx_from_dict(d)
                # Kaydın girdiği blok (blok zamanını düğüm koyar; dış zaman damgası olmadan kanıt değil)
                blocks[record.tx_id] = {"index": block.index, "timestamp": block.timestamp}
                if isinstance(record, Step):
                    steps.append(record)
                else:
                    seal = record
        if not steps:
            return None
        return {
            "work_id": work_id,
            "creator_pubkey": steps[0].creator_pubkey,
            "steps": steps,  # zincir geçerliyse step_no sırasıyla gelir
            "seal": seal,
            "blocks": blocks,  # tx_id -> {"index", "timestamp"}
        }

    def find_by_hash(self, file_hash):
        """Bir dosya hash'inin geçtiği eserleri, zincire giriş sırasıyla döndürür.
        Her eser bir kez listelenir; bitmiş eser (final) eşleşmesi ara adımdan önceliklidir."""
        matches = {}  # work_id -> eşleşme (dict sırası = ilk görülme sırası)
        for block in self.chain[1:]:
            for d in block.transactions:
                kind = d.get("type")
                if kind == "seal" and d.get("final_hash") == file_hash:
                    matches[d["work_id"]] = {"work_id": d["work_id"], "role": "final"}
                elif kind == "step" and d.get("snapshot_hash") == file_hash:
                    if d["work_id"] not in matches:  # final'i ezmesin
                        matches[d["work_id"]] = {"work_id": d["work_id"], "role": "step",
                                                 "step_no": d["step_no"]}
        return list(matches.values())

    def find_by_phash(self, phashes, max_distance=MAX_DISTANCE):
        """Mühürlerdeki algısal hash'lere göre benzer eserler: en yakından uzağa
        (eşitlikte zincire giriş sırasıyla). Tam kopya değil, 'görünüşü benzer' demek.

        phashes: tek bir hex pHash ya da [(açıklama, hex), ...] varyant listesi
        (örn. perceptual.phash_variants: döndürülmüş/aynalanmış kopyaları bulmak için).
        Her eser için en yakın varyant ve onun açıklaması ('transform') döner."""
        if isinstance(phashes, str):
            phashes = [("", phashes)]
        matches = []
        for block in self.chain[1:]:
            for d in block.transactions:
                if d.get("type") != "seal" or not d.get("perceptual_hash"):
                    continue
                distance, transform = min((hamming(h, d["perceptual_hash"]), label)
                                          for label, h in phashes)
                if distance <= max_distance:
                    matches.append({"work_id": d["work_id"], "role": "perceptual",
                                    "distance": distance, "transform": transform})
        return sorted(matches, key=lambda m: m["distance"])  # sorted kararlı: sıra korunur

    def find_by_embedding(self, vectors, min_similarity=None):
        """Yapay sinir ağı (SSCD) gömmelerine göre benzer eserler, en benzerden aşağı.
        vectors: [(açıklama, birim vektör), ...] (embedding.embed_variants)."""
        if min_similarity is None:
            min_similarity = embedding.MIN_SIMILARITY
        matches = []
        for block in self.chain[1:]:
            for d in block.transactions:
                if d.get("type") != "seal" or not d.get("embedding"):
                    continue
                ref = embedding.decode(d["embedding"])
                # Eşitlikte dönüşümsüz hâl ("") tercih edilsin
                sim, _, transform = max((embedding.cosine(v, ref), label == "", label)
                                        for label, v in vectors)
                if sim >= min_similarity:
                    matches.append({"work_id": d["work_id"], "role": "perceptual",
                                    "nn_similarity": round(sim, 4), "transform": transform})
        return sorted(matches, key=lambda m: -m["nn_similarity"])

    def find_similar(self, phashes, vectors=None):
        """pHash ve (varsa) SSCD sonuçlarını birleştirir; her eser bir kez.
        Önce pHash ile bulunanlar (daha güçlü kanıt), sonra sadece SSCD ile bulunanlar.
        'methods': hangi yöntem(ler)in eşleştiği."""
        found = {}
        for m in self.find_by_phash(phashes):
            found[m["work_id"]] = {**m, "methods": ["phash"]}
        for m in (self.find_by_embedding(vectors) if vectors else []):
            if m["work_id"] in found:
                found[m["work_id"]]["methods"].append("sscd")
                found[m["work_id"]]["nn_similarity"] = m["nn_similarity"]
            else:
                found[m["work_id"]] = {**m, "methods": ["sscd"]}
        return list(found.values())

    # ---------- Blok kuralları ----------

    def _is_valid_next_block(self, block, previous):
        # 1) Blok içeriği değişmiş mi? (saklanan hash yeniden hesaplananla aynı olmalı)
        if block.hash != block.compute_hash():
            return False
        # 2) Proof of Work şartını sağlıyor mu?
        if not self.has_valid_pow(block):
            return False
        # 3) Bir öncekine doğru bağlanmış mı?
        if block.previous_hash != previous.hash:
            return False
        # 4) Index sırası doğru mu?
        if block.index != previous.index + 1:
            return False
        return True

    def add_block(self, block):
        """Bloğu sadece geçerliyse ekler. Eklendiyse True, reddedildiyse False döner."""
        if not self._is_valid_next_block(block, self.last_block):
            return False
        if not self._apply_transactions(block, self._scan_chain()):
            return False
        self.chain.append(block)
        # Bloğa giren işlemleri bekleme listesinden çıkar
        included = {tx_from_dict(d).tx_id for d in block.transactions}
        self.pending_transactions = [t for t in self.pending_transactions if t.tx_id not in included]
        return True

    def is_valid(self):
        # Genesis bloğu beklenenle aynı mı?
        if self.chain[0].hash != self.create_genesis_block().hash:
            return False
        state = ChainState()
        for i in range(1, len(self.chain)):
            if not self._is_valid_next_block(self.chain[i], self.chain[i - 1]):
                return False
            if not self._apply_transactions(self.chain[i], state):
                return False
        return True

    # ---------- Konsensüs ----------

    def to_list(self):
        return [b.to_dict() for b in self.chain]

    def replace_chain(self, chain_dicts):
        """En uzun geçerli zincir kuralı: gelen zincir daha uzun VE geçerliyse onu benimse."""
        if len(chain_dicts) <= len(self.chain):
            return False
        try:
            candidate = Blockchain(self.difficulty)
            candidate.chain = [Block.from_dict(d) for d in chain_dicts]
            if not candidate.is_valid():
                return False
        except Exception:
            return False  # peer'dan gelen bozuk veri: reddet, çökme
        old_pending = self.pending_transactions
        self.chain = candidate.chain
        self.pending_transactions = []
        # Bekleyen işlemleri yeni zincire göre tekrar doğrula
        for tx in old_pending:
            self.add_transaction(tx)
        return True

    # ---------- Bekleyen işlemler ----------

    def add_transaction(self, tx):
        """İmzalı işlemi (transfer, step, seal) bekleme listesine ekler. Kabul edildiyse True.
        Kontrol: zincirin durumu + bekleyen işlemler sırayla uygulanmış hâli üzerinde.
        Böylece bloğa girmemiş 2. adımın arkasına 3. adım eklenebilir; aynı coin
        bloğa girmeden iki kez harcanamaz."""
        if tx.is_coinbase:
            return False
        state = self._scan_chain()
        for pending in self.pending_transactions:
            self._apply_tx(pending, state)
        if not self._apply_tx(tx, state):
            return False
        self.pending_transactions.append(tx)
        return True
