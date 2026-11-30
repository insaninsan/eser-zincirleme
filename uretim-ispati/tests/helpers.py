import threading

import requests
from werkzeug.serving import make_server

from block import Block
from node import create_app
from proof import Step, sha256_hex


def chained_steps(wallet, work_id="w", n=1, t0=1_000_000.0):
    """Doğru zincirlenmiş, imzalı n adım (gerçek görüntü yerine sahte parmak izleri)."""
    steps, prev = [], ""
    for i in range(1, n + 1):
        s = Step(work_id=work_id, step_no=i, prev_step_hash=prev,
                 snapshot_hash=sha256_hex(f"{work_id}-{i}".encode()), tool="test",
                 timestamp=t0 + 30 * i).sign(wallet)
        steps.append(s)
        prev = s.tx_id
    return steps


def unmined_block(bc, records=()):
    """Doğru bağlanmış ama henüz kazılmamış (PoW'suz) bir sonraki blok."""
    txs = [r.to_dict() for r in records]
    block = Block(bc.last_block.index + 1, txs, bc.last_block.hash)
    # Tesadüfen PoW şartını sağlıyorsa bozalım
    while bc.has_valid_pow(block):
        block.nonce += 1
        block.hash = block.compute_hash()
    return block


class RunningNode:
    def __init__(self, difficulty=2, data_file=None, **kw):
        self.app = create_app(difficulty, data_file, **kw)
        self.server = make_server("127.0.0.1", 0, self.app, threaded=True)  # 0 = boş port
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        self.thread = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        self.thread.start()

    def get(self, path):
        return requests.get(self.url + path, timeout=10)

    def post(self, path, json=None):
        return requests.post(self.url + path, json=json, timeout=10)

    def post_raw(self, path, data):
        return requests.post(self.url + path, data=data, timeout=10)

    def chain(self):
        return self.get("/chain").json()["chain"]

    def mine(self):
        r = self.post("/mine")
        assert r.status_code == 201
        return r.json()

    def stop(self):
        self.server.shutdown()


class LocalTSA:
    """Testler için yerel, sahte bir RFC 3161 zaman damgası otoritesi (OpenSSL ile).
    Gerçek otoriteye (DigiCert) istek gitmesin diye. Kendi kök sertifikasını üretir:
    makbuzları sadece bu kökle (cafile) doğrulanır, gerçek köklerle doğrulanamaz."""

    def __init__(self, workdir, tsa_name=True):
        import subprocess
        from pathlib import Path
        d = Path(workdir)
        d.mkdir(parents=True, exist_ok=True)
        run = lambda *a: subprocess.run(["openssl", *a], cwd=d, check=True, capture_output=True)
        run("req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", "ca.key", "-out", "ca.crt",
            "-subj", "/CN=Test Kok CA", "-days", "2", "-addext", "basicConstraints=critical,CA:TRUE",
            "-addext", "keyUsage=critical,keyCertSign,cRLSign")
        run("req", "-newkey", "rsa:2048", "-nodes", "-keyout", "tsa.key", "-out", "tsa.csr", "-subj", "/CN=Test TSA")
        (d / "ext.cnf").write_text("basicConstraints=CA:FALSE\nkeyUsage=critical,digitalSignature\n"
                                   "extendedKeyUsage=critical,timeStamping\n")
        run("x509", "-req", "-in", "tsa.csr", "-CA", "ca.crt", "-CAkey", "ca.key", "-CAcreateserial",
            "-out", "tsa.crt", "-days", "2", "-extfile", "ext.cnf")
        (d / "serial").write_text("01\n")
        (d / "tsa.cnf").write_text(f"""[ tsa ]
default_tsa = tsa1
[ tsa1 ]
dir = {d}
serial = $dir/serial
crypto_device = builtin
signer_cert = $dir/tsa.crt
certs = $dir/ca.crt
signer_key = $dir/tsa.key
signer_digest = sha256
default_policy = 1.2.3.4.1
other_policies = 1.2.3.4.5
digests = sha256
accuracy = secs:1
ordering = yes
tsa_name = {'yes' if tsa_name else 'no'}
ess_cert_id_chain = no
ess_cert_id_alg = sha256
""")
        self.dir, self.cafile, self.requests = d, str(d / "ca.crt"), 0
        self.online = True  # False: ağ kesintisini taklit et (HTTP 503)

        def app(environ, start_response):
            if not self.online:
                start_response("503 Service Unavailable", [("Content-Type", "text/plain")])
                return [b"kapali"]
            size = int(environ.get("CONTENT_LENGTH") or 0)
            (d / "q.tsq").write_bytes(environ["wsgi.input"].read(size))
            subprocess.run(["openssl", "ts", "-reply", "-config", "tsa.cnf", "-queryfile", "q.tsq",
                            "-out", "r.tsr"], cwd=d, check=True, capture_output=True)
            self.requests += 1
            start_response("200 OK", [("Content-Type", "application/timestamp-reply")])
            return [(d / "r.tsr").read_bytes()]

        self.server = make_server("127.0.0.1", 0, app, threaded=False)
        self.url = f"http://127.0.0.1:{self.server.server_port}/tsr"
        threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True).start()

    def stop(self):
        self.server.shutdown()
