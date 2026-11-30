// Tuval ve doğrulama sayfalarının ortak kodu: hash, Python uyumlu JSON, cüzdan, kayıt imzalama.
// İmza kütüphanesi projede (static/vendor): demo internetsiz de çalışsın
import * as secp from "/static/vendor/noble-secp256k1-2.1.0.js";

export const { bytesToHex, hexToBytes } = secp.etc;
const WALLET_KEY = "uretim-ispati-creator";

// ---------- Hash ----------

export async function sha256Hex(bytes) {
  return bytesToHex(new Uint8Array(await crypto.subtle.digest("SHA-256", bytes)));
}

// ---------- Python ile birebir aynı JSON ----------
// Python: json.dumps(obj, sort_keys=True) -> ayraçlar ", " ve ": ", ASCII dışı -> \uXXXX.
// İmzalanan tx_id bu metnin hash'i; tek bayt farkı imzayı geçersiz kılar.
function pyStringify(v) {
  return JSON.stringify(v).replace(/[\u0080-￿]/g,
    (c) => "\\u" + c.charCodeAt(0).toString(16).padStart(4, "0"));
}
export function pythonJson(obj) {
  return "{" + Object.keys(obj).sort()
    .map((k) => pyStringify(k) + ": " + pyStringify(obj[k])).join(", ") + "}";
}

// ---------- Cüzdan (özel anahtar sadece bu tarayıcıda) ----------

async function walletFromPrivate(priv) {
  const pub = bytesToHex(secp.getPublicKey(priv, false)).slice(2);  // ecdsa: 04'süz x||y
  const address = (await sha256Hex(hexToBytes(pub))).slice(0, 40);  // wallet.address_from_public_key
  return { priv, pub, address };
}

export async function loadOrCreateWallet() {
  let priv = null;
  try { priv = localStorage.getItem(WALLET_KEY); } catch {}
  if (!priv) {
    priv = bytesToHex(secp.utils.randomPrivateKey());
    try { localStorage.setItem(WALLET_KEY, priv); } catch {}
  }
  return walletFromPrivate(priv);
}

// ---------- Kayıt imzalama: proof._SignedRecord ile aynı ----------

export async function signRecord(wallet, type, fields) {
  const payload = { ...fields, type, creator_pubkey: wallet.pub };
  const txId = await sha256Hex(new TextEncoder().encode(pythonJson(payload)));
  // Python: vk.verify(sig, tx_id, hashfunc=sha256) -> imzalanan şey sha256(tx_id)
  const msgHash = await sha256Hex(new TextEncoder().encode(txId));
  const sig = await secp.signAsync(msgHash, wallet.priv);
  return { record: { ...payload, signature: sig.toCompactHex() }, txId };
}

// ---------- Küçük yardımcılar ----------

export async function api(method, path, body) {
  const r = await fetch(path, { method, headers: { "Content-Type": "application/json" },
                                body: body === undefined ? undefined : JSON.stringify(body) });
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(data.error || `HTTP ${r.status}`);
  return data;
}

export function esc(s) {
  return String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

export function fmtTime(ts) {
  return new Date(ts * 1000).toLocaleString("tr-TR");
}

export function fmtDuration(seconds) {
  const s = Math.round(seconds), h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60);
  return (h ? `${h} sa ` : "") + `${m} dk ${s % 60} sn`;
}
