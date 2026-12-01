// static/kanit.js'i (tarayıcı doğrulayıcısı) Node.js'te çalıştırır: pytest JS tarafını böyle test eder.
// Kullanım: node tests/kanit_node.mjs <kanit.json> [kökler.json]   -> sonuç JSON olarak stdout'a
import { readFileSync } from "node:fs";
import { verifyProof, parsePy, dumpPy } from "../static/kanit.js";

const [proofPath, rootsPath, mode] = process.argv.slice(2);
try {
  if (mode === "roundtrip") {  // Python JSON metnini birebir yeniden üretebiliyor mu?
    const texts = JSON.parse(readFileSync(proofPath, "utf8"));
    console.log(JSON.stringify(texts.map((t) => dumpPy(parsePy(t)) === t)));
  } else {
    const proof = JSON.parse(readFileSync(proofPath, "utf8"));
    const opts = rootsPath && rootsPath !== "-" ? { roots: JSON.parse(readFileSync(rootsPath, "utf8")) } : {};
    console.log(JSON.stringify(await verifyProof(proof, opts)));
  }
} catch (err) {
  console.log(JSON.stringify({ error: err.message }));
}
