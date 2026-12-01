// Süreç paketi: tuval, "Dosyalardan kaydet" ve doğrulama sayfasının (kanıtı yenile) ortak kodu.
// Biçim package.py ile aynı: manifest.json + (varsa) kanit.json + adimlar/adim_NNN.png, sıkıştırmasız zip.
import { api } from "/static/proof.js";
import { makeZip } from "/static/zip.js";

export const PACKAGE_FORMAT = "uretim-ispati-paket/1";
const enc = new TextEncoder();
export const stepFileName = (n, ext = "png") => `adimlar/adim_${String(n).padStart(3, "0")}.${ext}`;

// steps: [{ stepNo, snapshotHash, bytes: Uint8Array, ext }]  ->  Blob (zip)
export function buildPackage({ workId, creatorPubkey, finalHash, steps, proof }) {
  const manifest = {
    format: PACKAGE_FORMAT, work_id: workId, creator_pubkey: creatorPubkey, final_hash: finalHash,
    steps: steps.map((s) => ({ step_no: s.stepNo, file: stepFileName(s.stepNo, s.ext), snapshot_hash: s.snapshotHash })),
  };
  const entries = [{ name: "manifest.json", bytes: enc.encode(JSON.stringify(manifest, null, 2)) }];
  // Taşınabilir kanıt (bloklar + zaman damgası makbuzları): paket düğüm olmadan da doğrulanır
  if (proof) entries.push({ name: "kanit.json", bytes: enc.encode(JSON.stringify(proof, null, 1)) });
  for (const s of steps) entries.push({ name: stepFileName(s.stepNo, s.ext), bytes: s.bytes });
  return makeZip(entries);
}

// Düğüm makbuzu arka planda alıyor: mühürden hemen sonra henüz gelmemiş olabilir, kısa bir süre bekle.
// Dönen: { proof, complete, timestamping } ya da düğüme ulaşılamazsa null.
export async function fetchProof(workId, onWait = () => {}, waitSeconds = 20) {
  for (let i = 0; ; i++) {
    let r;
    try { r = await api("GET", `/proof/${encodeURIComponent(workId)}`); } catch { return null; }
    if (r.complete || !r.timestamping || i >= waitSeconds) return r;
    onWait(i + 1);
    await new Promise((res) => setTimeout(res, 1000));
  }
}

export const proofNote = (got) => !got ? "kanıtsız: düğüme ulaşılamadı"
  : got.complete ? "taşınabilir kanıtla: düğüm olmadan doğrulanır"
  : "kanıt makbuzsuz: zaman damgası henüz gelmedi";

export function download(blob, name) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = name;
  document.body.appendChild(a); a.click(); a.remove();
}
