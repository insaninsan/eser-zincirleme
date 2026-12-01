// Taşınabilir kanıtı (kanit.json) TARAYICIDA, hiçbir düğüme sormadan doğrular. Python karşılığı: kanit.py
// Denetlenenler:
//   - blok metinlerinin SHA-256'sı ve iş ispatı (PoW)
//   - kayıt imzaları (secp256k1) ve adım/mühür sıra kuralları (blockchain._apply_step/_apply_seal)
//   - RFC 3161 makbuzları: CMS imzası ve sertifika zinciri, WebCrypto ile, sabitlenmiş bir köke kadar
// Bilinçli sınırlar: sertifika iptal (CRL/OCSP) denetimi yok; sadece RSA (PKCS#1 v1.5) imzalı makbuzlar.
import * as secp from "./vendor/noble-secp256k1-2.1.0.js";

export const FORMAT = "uretim-ispati-kanit/1";

// Güvenilen kök: DigiCert Trusted Root G4'ün açık anahtarı (SubjectPublicKeyInfo, DER, base64).
// Kaynak: certifi kök paketi; SHA-256: 59df317bfa9f4f0ab7ca514d7772296aa2c765b87664d08b96e57399e364729c
export const DEFAULT_ROOTS = [{ name: "DigiCert Trusted Root G4", spki: "MIICIjANBgkqhkiG9w0BAQEFAAOCAg8AMIICCgKCAgEAv+aQc2jeu+RdSjwwIjBpM+zCpyUuySE98orYWcLhKac9WKt2ms2uexuEDcQwH/MbpDgW61bGl20dq7J58soR0uRf1gU8Ug9SH8aeFaV+vp+pVxZZVXKvaJNwwrK6dZlqczKU0RBEEC7fgvMHhOZ0O21x4i0MG+4g1ckgHWMpLc7sXk7Ik/ghYZs06wXGXuxbGrzryc/NrDRAX7F6Zu53yEioZldXn1RYjgwrt0+nMNlW7sp7XeOtyU9e5TXnMcvak17cjo+A2raRmECQecN4x7axxLVqGDgDEI3Y1DekLgV9iPWCPhCRcKtVgkEy19sEcypukQF8IUzUvK4bA3VdeGbZOjFEmjNAvwjXWkmkwuapoGfdpCe8oU85tRFYF/ckXEaPZPfBaYh2mHY9WV1CdoeJl2l6SPDgohIbZpp0yt5LHucOY67m1O+SkjqePdwA5EUlibaaRBkrfsCUtNJhbesz2cXfSwQAzH0clcOP9yGyshG3u3/y1YxwLEFgqrFjGESVGnZifvaAsPvoZKYz0YkH4b235kOkGLimdwHhD5QMIR2yVCkliWzlDlJRR3S+Jqy2QXXeeqxfjT/JvNNBERJb5RBQ6zHFynIWIgnffEx1P2PsIV/EIFFrb7GrhotPwtZFX50g/KEexcCPorF+CiaZ9eRpL5gdLfXZqbId5RsCAwEAAQ==" }];

const enc = new TextEncoder();
const hex = (u8) => Array.from(u8, (b) => b.toString(16).padStart(2, "0")).join("");
const b64 = (s) => Uint8Array.from(atob(s), (c) => c.charCodeAt(0));
const eq = (a, b) => a.length === b.length && a.every((x, i) => x === b[i]);
const sha = async (alg, data) => new Uint8Array(await crypto.subtle.digest(alg, typeof data === "string" ? enc.encode(data) : data));
const sha256Hex = async (data) => hex(await sha("SHA-256", data));

// ---------- Python json.dumps(sort_keys=True) ile BİREBİR aynı metin ----------
// Sayılar metin olarak saklanır (1700000040.0 ile 1700000040 farklı yazılır): hash'ler tutsun diye.

class PyNum { constructor(raw) { this.raw = raw; } }
const NUM = /-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?/y;

export function parsePy(text) {
  let i = 0;
  const ws = () => { while (i < text.length && " \t\n\r".includes(text[i])) i++; };
  const expect = (c) => { if (text[i] !== c) throw new Error("JSON okunamadı"); i++; };
  const str = () => {
    if (text[i] !== '"') throw new Error("JSON okunamadı");
    let j = i + 1;
    while (j < text.length && text[j] !== '"') j += text[j] === "\\" ? 2 : 1;
    const s = JSON.parse(text.slice(i, j + 1));
    i = j + 1;
    return s;
  };
  const value = () => {
    ws();
    const c = text[i];
    if (c === "{") {
      i++; const o = Object.create(null); ws();
      if (text[i] === "}") { i++; return o; }
      for (;;) { ws(); const k = str(); ws(); expect(":"); o[k] = value(); ws(); if (text[i] === ",") { i++; continue; } expect("}"); return o; }
    }
    if (c === "[") {
      i++; const a = []; ws();
      if (text[i] === "]") { i++; return a; }
      for (;;) { a.push(value()); ws(); if (text[i] === ",") { i++; continue; } expect("]"); return a; }
    }
    if (c === '"') return str();
    for (const [w, v] of [["true", true], ["false", false], ["null", null]]) if (text.startsWith(w, i)) { i += w.length; return v; }
    NUM.lastIndex = i;
    const m = NUM.exec(text);
    if (!m) throw new Error("JSON okunamadı");
    i += m[0].length;
    return new PyNum(m[0]);
  };
  const v = value(); ws();
  if (i !== text.length) throw new Error("JSON okunamadı");
  return v;
}

// Python ensure_ascii: boşluk (0x20) ile ~ (0x7E) dışındaki her karakter kaçışlı yazılır
const pyStr = (s) => JSON.stringify(s).replace(/[\u007f-\uffff]/g, (c) => "\\u" + c.charCodeAt(0).toString(16).padStart(4, "0"));

export function dumpPy(v) {
  if (v instanceof PyNum) return v.raw;
  if (v === null) return "null";
  if (v === true) return "true";
  if (v === false) return "false";
  if (typeof v === "string") return pyStr(v);
  if (Array.isArray(v)) return "[" + v.map(dumpPy).join(", ") + "]";
  if (typeof v === "object") return "{" + Object.keys(v).sort().map((k) => pyStr(k) + ": " + dumpPy(v[k])).join(", ") + "}";
  throw new Error("desteklenmeyen değer");
}

const plain = (v) => v instanceof PyNum ? Number(v.raw)
  : Array.isArray(v) ? v.map(plain)
  : v && typeof v === "object" ? Object.fromEntries(Object.entries(v).map(([k, x]) => [k, plain(x)])) : v;

// ---------- Kayıtlar: proof.py ve blockchain.py kurallarının aynısı ----------

const HEX64 = /^[0-9a-f]{64}$/, PUB = /^[0-9a-f]{128}$/, SIG = /^[0-9a-f]{128}$/, HEXANY = /^[0-9a-f]*$/;
const isNum = (v) => v instanceof PyNum;
const isInt = (v) => v instanceof PyNum && /^-?\d+$/.test(v.raw);
const num = (v) => Number(v.raw);
const shortStr = (v, max, empty = false) => typeof v === "string" && v.length <= max && (empty || v.length > 0);

function fieldsValid(r) {
  if (!shortStr(r.work_id, 64)) return false;
  if (r.type === "step") {
    if (!isInt(r.step_no) || num(r.step_no) < 1) return false;
    if (num(r.step_no) === 1 ? r.prev_step_hash !== "" : !(typeof r.prev_step_hash === "string" && HEX64.test(r.prev_step_hash))) return false;
    return typeof r.snapshot_hash === "string" && HEX64.test(r.snapshot_hash) && shortStr(r.tool, 32, true) && isNum(r.timestamp);
  }
  if (r.type === "seal") {
    if (!(typeof r.final_hash === "string" && HEX64.test(r.final_hash))) return false;
    if (!(shortStr(r.perceptual_hash, 64, true) && HEXANY.test(r.perceptual_hash))) return false;
    const emb = r.embedding ?? "";
    if (typeof emb !== "string" || emb.length > 700) return false;
    if (emb) { try { if (b64(emb).length !== 512) return false; } catch { return false; } }
    if (!isInt(r.step_count) || num(r.step_count) < 1) return false;
    if (!(typeof r.last_step_hash === "string" && HEX64.test(r.last_step_hash))) return false;
    return isNum(r.first_step_at) && isNum(r.timestamp) && num(r.timestamp) >= num(r.first_step_at);
  }
  return false;
}

async function checkRecord(r) {
  const payload = Object.create(null);
  for (const k of Object.keys(r)) if (k !== "signature") payload[k] = r[k];
  const txId = await sha256Hex(dumpPy(payload));
  if (!fieldsValid(r) || typeof r.creator_pubkey !== "string" || !PUB.test(r.creator_pubkey)
      || typeof r.signature !== "string" || !SIG.test(r.signature)) return { txId, ok: false };
  // Python: ecdsa.sign(tx_id, hashfunc=sha256) -> imzalanan özet sha256(tx_id); düşük-S zorunlu değil
  const msg = await sha("SHA-256", txId);
  let ok = false;
  try { ok = secp.verify(r.signature, msg, "04" + r.creator_pubkey, { lowS: false }); } catch { ok = false; }
  return { txId, ok };
}

function applyStep(s, works) {
  const w = works[s.work_id], n = num(s.step_no), ts = num(s.timestamp);
  if (!w) {
    if (n !== 1) return false;
    works[s.work_id] = { creator: s.creator_pubkey, count: 1, last: s.txId, first: s.timestamp.raw, firstNum: ts, lastTs: ts, sealed: false };
    return true;
  }
  if (w.sealed || s.creator_pubkey !== w.creator || n !== w.count + 1 || s.prev_step_hash !== w.last || ts < w.lastTs) return false;
  w.count += 1; w.last = s.txId; w.lastTs = ts;
  return true;
}

function applySeal(s, works) {
  const w = works[s.work_id];
  if (!w || w.sealed || s.creator_pubkey !== w.creator) return false;
  if (num(s.step_count) !== w.count || s.last_step_hash !== w.last) return false;
  if (num(s.first_step_at) !== w.firstNum || num(s.timestamp) < w.lastTs) return false;
  w.sealed = true;
  return true;
}

// ---------- Kayıt biçimi: recording.py'nin aynısı (aynı metin) ----------

const LIVE_RATIO = 0.8;
const pyRound = (x) => { const f = Math.floor(x), d = x - f; return d > 0.5 ? f + 1 : d < 0.5 ? f : (f % 2 === 0 ? f : f + 1); };
function dur(seconds) {
  const s = pyRound(seconds), mins = Math.floor(s / 60), h = Math.floor(mins / 60), m = mins % 60;
  return (h ? `${h} sa ` : "") + `${m} dk ${s % 60} sn`;
}

export function recordingMode(entries) {
  const n = entries.length, blocks = new Set(entries.map((e) => e.block_index)).size;
  const declared = n ? entries[n - 1].timestamp - entries[0].timestamp : 0;
  const anchored = n > 0 && entries.every((e) => e.anchor_time != null);
  const basis = anchored ? "anchor" : "node";
  const times = entries.map((e) => anchored ? e.anchor_time : e.block_time);
  const span = n ? times[n - 1] - times[0] : 0;
  const mode = n <= 1 ? "single" : (blocks === 1 || span < 1) ? "batch"
    : (declared <= 0 || span >= LIVE_RATIO * declared) ? "live" : "partial";
  return { mode, steps: n, blocks, declared, entry_span: span, basis };
}

export function describeRecording(rec) {
  const basis = rec.basis === "anchor" ? "bağımsız zamana göre" : "düğüm saatine göre";
  if (rec.mode === "single") return "tek adım: süreç kaydı yok";
  if (rec.mode === "batch") return `toplu: ${rec.steps} adımın hepsi zincire aynı anda girdi (tek blok); adım zamanları ve ${dur(rec.declared)} süre yalnızca beyan`;
  const span = `${rec.blocks} blok, zincire giriş ${dur(rec.entry_span)} sürdü (${basis}); beyan ${dur(rec.declared)}`;
  return rec.mode === "live" ? `canlı: adımlar üretim sırasında zincire girdi (${span})` : `kısmen canlı: sürenin bir kısmı yalnızca beyan (${span})`;
}

// ---------- DER / X.509 / CMS (RFC 3161 makbuzu) ----------

function tlv(buf, pos) {
  if (pos + 2 > buf.length) throw new Error("DER okunamadı");
  const tag = buf[pos];
  let len = buf[pos + 1], hdr = 2;
  if (len & 0x80) {
    const n = len & 0x7f;
    if (n < 1 || n > 4) throw new Error("DER uzunluğu desteklenmiyor");
    len = 0;
    for (let k = 0; k < n; k++) len = len * 256 + buf[pos + 2 + k];
    hdr += n;
  }
  const start = pos + hdr, end = start + len;
  if (end > buf.length) throw new Error("DER taşması");
  return { tag, pos, start, end, buf };
}
const body = (n) => n.buf.subarray(n.start, n.end);
const raw = (n) => n.buf.subarray(n.pos, n.end);
function kids(n) {
  const out = [];
  for (let p = n.start; p < n.end;) { const c = tlv(n.buf, p); out.push(c); p = c.end; }
  return out;
}
function oid(n) {
  const b = body(n), parts = [Math.floor(b[0] / 40), b[0] % 40];
  let v = 0;
  for (let k = 1; k < b.length; k++) { v = v * 128 + (b[k] & 0x7f); if (!(b[k] & 0x80)) { parts.push(v); v = 0; } }
  return parts.join(".");
}
function asn1Time(n) {
  const s = new TextDecoder().decode(body(n));
  const m = n.tag === 0x17 ? /^(\d\d)(\d\d)(\d\d)(\d\d)(\d\d)(\d\d)Z$/.exec(s)
                           : /^(\d{4})(\d\d)(\d\d)(\d\d)(\d\d)(\d\d)(\.\d+)?Z$/.exec(s);
  if (!m) throw new Error("zaman okunamadı: " + s);
  let year = Number(m[1]);
  if (n.tag === 0x17) year += year < 50 ? 2000 : 1900;
  return Date.UTC(year, Number(m[2]) - 1, Number(m[3]), Number(m[4]), Number(m[5]), Number(m[6])) / 1000 + (m[7] ? Number(m[7]) : 0);
}

const OID = {
  signedData: "1.2.840.113549.1.7.2", tstInfo: "1.2.840.113549.1.9.16.1.4", contentType: "1.2.840.113549.1.9.3",
  messageDigest: "1.2.840.113549.1.9.4", rsa: "1.2.840.113549.1.1.1", sha256: "2.16.840.1.101.3.4.2.1",
  eku: "2.5.29.37", basicConstraints: "2.5.29.19", ski: "2.5.29.14", timeStamping: "1.3.6.1.5.5.7.3.8", cn: "2.5.4.3",
};
const DIGEST = { "2.16.840.1.101.3.4.2.1": "SHA-256", "2.16.840.1.101.3.4.2.2": "SHA-384", "2.16.840.1.101.3.4.2.3": "SHA-512" };
const RSA_SIG = { "1.2.840.113549.1.1.11": "SHA-256", "1.2.840.113549.1.1.12": "SHA-384", "1.2.840.113549.1.1.13": "SHA-512" };

function cn(nameNode) {
  for (const rdn of kids(nameNode)) for (const atv of kids(rdn)) {
    const [t, v] = kids(atv);
    if (oid(t) === OID.cn) return new TextDecoder().decode(body(v));
  }
  return null;
}

function parseCert(n) {
  const [tbs, alg, sig] = kids(n);
  let t = kids(tbs);
  const ext = t.find((x) => x.tag === 0xa3);
  if (t[0].tag === 0xa0) t = t.slice(1);
  const [serial, , issuer, validity, subject, spki] = t;
  const [nb, na] = kids(validity);
  const c = { tbs: raw(tbs), sigAlg: oid(kids(alg)[0]), sig: body(sig).subarray(1), serial: body(serial),
              issuer: raw(issuer), subject: raw(subject), spki: raw(spki), notBefore: asn1Time(nb),
              notAfter: asn1Time(na), eku: [], ski: null, ca: false, cn: cn(subject) };
  if (ext) for (const e of kids(kids(ext)[0])) {
    const ek = kids(e), id = oid(ek[0]), val = body(ek[ek.length - 1]);
    if (id === OID.eku) c.eku = kids(tlv(val, 0)).map(oid);
    if (id === OID.ski) c.ski = body(tlv(val, 0));
    if (id === OID.basicConstraints) { const bc = kids(tlv(val, 0)); c.ca = bc.length > 0 && bc[0].tag === 0x01 && body(bc[0])[0] !== 0; }
  }
  return c;
}

async function rsaVerify(spki, hash, sig, data) {
  try {
    const key = await crypto.subtle.importKey("spki", spki, { name: "RSASSA-PKCS1-v1_5", hash }, false, ["verify"]);
    return await crypto.subtle.verify("RSASSA-PKCS1-v1_5", key, sig, data);
  } catch { return false; }
}

async function chainToTrusted(cert, certs, roots, at) {
  const pinned = await Promise.all(roots.map(async (r) => ({ name: r.name, der: b64(r.spki), fp: await sha256Hex(b64(r.spki)) })));
  let cur = cert;
  for (let depth = 0; depth < 6; depth++) {
    const fp = await sha256Hex(cur.spki);
    const own = pinned.find((r) => r.fp === fp);
    if (own) return own.name;
    if (at < cur.notBefore || at > cur.notAfter) throw new Error(`sertifika (${cur.cn}) makbuz zamanında geçerli değil`);
    const hash = RSA_SIG[cur.sigAlg];
    if (!hash) throw new Error("desteklenmeyen sertifika imza algoritması");
    for (const r of pinned) if (await rsaVerify(r.der, hash, cur.sig, cur.tbs)) return r.name;  // kök makbuzda olmasa da
    const issuer = certs.find((c) => c !== cur && eq(c.subject, cur.issuer));
    if (!issuer) throw new Error("sertifika zinciri güvenilen bir köke ulaşmıyor");
    if (!issuer.ca) throw new Error(`${issuer.cn} bir sertifika otoritesi değil`);
    if (!await rsaVerify(issuer.spki, hash, cur.sig, cur.tbs)) throw new Error("zincirdeki bir sertifikanın imzası geçersiz");
    cur = issuer;
  }
  throw new Error("sertifika zinciri çok uzun");
}

// TimeStampResp (RFC 3161) -> { time, tsa, root }. Geçersizse hata fırlatır.
export async function verifyReceipt(resp, blockHash, roots = DEFAULT_ROOTS) {
  const [status, token] = kids(tlv(resp, 0));
  const st = body(kids(status)[0]);
  if (!(st.length === 1 && st[0] <= 1)) throw new Error("otorite isteği reddetmiş");
  if (!token) throw new Error("makbuzda zaman damgası yok");
  const [ctype, box] = kids(token);
  if (oid(ctype) !== OID.signedData) throw new Error("imzalı veri (CMS) değil");
  const sd = kids(kids(box)[0]);
  const [etype, ebox] = kids(sd[2]);
  if (oid(etype) !== OID.tstInfo) throw new Error("zaman damgası bilgisi (TSTInfo) yok");
  const tstDer = body(kids(ebox)[0]);
  const certsNode = sd.find((x) => x.tag === 0xa0);
  const certs = certsNode ? kids(certsNode).filter((x) => x.tag === 0x30).map(parseCert) : [];

  // 1) Makbuz bu bloğun hash'i için mi?
  const tst = kids(tlv(tstDer, 0));
  const [impAlg, impHash] = kids(tst[2]);
  if (oid(kids(impAlg)[0]) !== OID.sha256 || hex(body(impHash)) !== blockHash) throw new Error("makbuz bu bloğun hash'i için değil");
  const genTime = tst.find((x) => x.tag === 0x18);
  if (!genTime) throw new Error("makbuzda zaman yok");
  const time = asn1Time(genTime);

  // 2) Otoritenin imzası: imzalı özniteliklerdeki özet TSTInfo'ya uyuyor mu, imza geçerli mi?
  const si = kids(kids(sd[sd.length - 1])[0]);
  const sid = si[1], digest = DIGEST[oid(kids(si[2])[0])];
  const attrs = si.find((x) => x.tag === 0xa0);
  if (!digest || !attrs) throw new Error("desteklenmeyen imza biçimi");
  const sigAlg = oid(kids(si[si.indexOf(attrs) + 1])[0]), signature = body(si[si.indexOf(attrs) + 2]);
  if (sigAlg !== OID.rsa && !RSA_SIG[sigAlg]) throw new Error("desteklenmeyen imza algoritması (sadece RSA)");
  let md = null, ct = null;
  for (const a of kids(attrs)) {
    const [t, set] = kids(a), v = kids(set)[0];
    if (oid(t) === OID.messageDigest) md = hex(body(v));
    if (oid(t) === OID.contentType) ct = oid(v);
  }
  if (ct !== OID.tstInfo || md !== hex(await sha(digest, tstDer))) throw new Error("imzalı özet zaman damgası bilgisine uymuyor");
  let signer;
  if (sid.tag === 0x30) { const [iss, ser] = kids(sid); signer = certs.find((c) => eq(c.issuer, raw(iss)) && eq(c.serial, body(ser))); }
  else signer = certs.find((c) => c.ski && eq(c.ski, body(sid)));
  if (!signer) throw new Error("imzalayan sertifika makbuzda yok");
  const signed = new Uint8Array(raw(attrs));
  signed[0] = 0x31;  // [0] IMPLICIT -> SET OF: imza bu biçimin üzerine atılır
  if (!await rsaVerify(signer.spki, RSA_SIG[sigAlg] || digest, signature, signed)) throw new Error("otoritenin imzası geçersiz");
  if (!signer.eku.includes(OID.timeStamping)) throw new Error("imzalayan sertifika zaman damgası için değil");

  // 3) İmzalayan sertifika güvenilen köke bağlı mı?
  const root = await chainToTrusted(signer, certs, roots, time);
  return { time, tsa: signer.cn, root };
}

// ---------- Kanıtın tamamı ----------

const creatorAddress = async (pub) => (await sha256Hex(Uint8Array.from(pub.match(/../g), (x) => parseInt(x, 16)))).slice(0, 40);

export async function verifyProof(proof, { roots = DEFAULT_ROOTS } = {}) {
  if (!proof || proof.format !== FORMAT) throw new Error("tanınmayan kanıt biçimi");
  const workId = proof.work_id, diff = proof.difficulty;
  if (typeof workId !== "string" || !Number.isInteger(diff) || diff < 0) throw new Error("kanıt eksik");

  // Bloklar: metnin hash'i, PoW ve metnin Python biçiminde olması (kayıt kimlikleri tutsun)
  const blocks = [], seen = new Set();
  for (const e of proof.blocks || []) {
    if (typeof e?.json !== "string" || typeof e?.hash !== "string") throw new Error("bozuk blok girdisi");
    if (await sha256Hex(e.json) !== e.hash) throw new Error("blok içeriği hash'iyle uyuşmuyor (kurcalanmış)");
    if (!e.hash.startsWith("0".repeat(diff))) throw new Error("blok iş ispatı (PoW) şartını sağlamıyor");
    if (seen.has(e.hash)) throw new Error("aynı blok iki kez var");
    seen.add(e.hash);
    const t = parsePy(e.json);
    if (dumpPy(t) !== e.json) throw new Error("blok metni beklenen biçimde değil");
    if (!isInt(t.index) || !isNum(t.timestamp) || typeof t.previous_hash !== "string" || !Array.isArray(t.transactions))
      throw new Error("blok okunamadı");
    blocks.push({ hash: e.hash, index: num(t.index), timestamp: num(t.timestamp), previous_hash: t.previous_hash, transactions: t.transactions });
  }
  if (!blocks.length) throw new Error("kanıtta blok yok");
  blocks.sort((a, b) => a.index - b.index);

  // Makbuzlar
  const verified = {}, errors = [];
  for (const [h, rec] of Object.entries(proof.anchors || {})) {
    const b = blocks.find((x) => x.hash === h);
    if (!b) continue;
    try { const r = await verifyReceipt(b64(rec.response), h, roots); verified[h] = r; }
    catch (err) { errors.push(`blok #${b.index} makbuzu doğrulanamadı: ${err.message}`); }
  }

  // Her blok için en erken bağımsız zaman (kendisi ya da previous_hash ile bağlı sonrakiler)
  const successor = new Map();
  for (const b of blocks) {
    if (successor.has(b.previous_hash)) throw new Error("kanıtta çatal var: iki blok aynı bloğa bağlanıyor");
    successor.set(b.previous_hash, b);
  }
  const bounds = new Map();
  for (const b of [...blocks].reverse()) {
    const own = verified[b.hash], cands = own ? [{ time: own.time, tsa: own.tsa, block_index: b.index }] : [];
    const nxt = successor.get(b.hash);
    if (nxt && nxt.index === b.index + 1 && bounds.get(nxt.hash)) cands.push(bounds.get(nxt.hash));
    bounds.set(b.hash, cands.length ? cands.reduce((x, y) => (y.time < x.time ? y : x)) : null);
  }

  // Kayıtlar
  const works = Object.create(null), steps = [];
  let seal = null;
  for (const b of blocks) for (const r of b.transactions) {
    if (!r || typeof r !== "object" || r.work_id !== workId) continue;
    const { txId, ok } = await checkRecord(r);
    if (!ok) throw new Error(`${r.type} kaydının imzası ya da alanları geçersiz`);
    const rec = Object.assign(Object.create(null), r, { txId });
    if (!(r.type === "step" ? applyStep(rec, works) : applySeal(rec, works))) throw new Error(`${r.type} kaydı sıra kurallarına uymuyor`);
    const out = { ...plain(r), block: { index: b.index, timestamp: b.timestamp, anchor: bounds.get(b.hash) } };
    if (r.type === "seal") seal = out; else steps.push(out);
  }
  if (!steps.length) throw new Error("kanıtta bu eserin kaydı yok");
  const recording = recordingMode(steps.map((s) => ({ timestamp: s.timestamp, block_index: s.block.index,
    block_time: s.block.timestamp, anchor_time: s.block.anchor ? s.block.anchor.time : null })));
  recording.text = describeRecording(recording);
  const work = { work_id: workId, creator_pubkey: steps[0].creator_pubkey,
                 creator_address: await creatorAddress(steps[0].creator_pubkey), steps, seal, recording };
  return { ok: errors.length === 0, errors, work, blocks: blocks.length, verifiedAnchors: Object.keys(verified).length,
           roots: [...new Set(Object.values(verified).map((v) => v.root))] };
}
