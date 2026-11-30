"""Kayıt biçimi: adımlar üretim SIRASINDA mı zincire girdi, yoksa sonradan TOPLU mu?

Adım zamanları (timestamp) üreticinin beyanı. Ama her adımın zincire GİRDİĞİ an ayrıca
belli: bloğun zamanı ve (varsa) bloğun dış zaman damgası. Tuvalde her adım çizim
sırasında ayrı bir bloğa girer; hazır bir görsele sonradan uydurulmuş süreç ise
genellikle tek seferde gönderilir ve bütün adımlar aynı bloğa düşer (sahtecilik deneyi:
NOTLAR, "Değerlendirme"). Bu modül ikisini karşılaştırır. HÜKÜM VERMEZ: "canlı" kayıt da
bir betikle taklit edilebilir; sadece beyan edilen süre kadar gerçek zaman harcatır.
"""

LIVE_RATIO = 0.8  # zincire giriş yayılımı, beyan edilen sürenin en az bu kadarı ise "canlı"


def recording_mode(entries):
    """entries: zincir sırasıyla adımlar için
       [{"timestamp": beyan, "block_index": int, "block_time": float, "anchor_time": float|None}]
    Dönen: {"mode": "single"|"batch"|"partial"|"live", "steps", "blocks",
            "declared": beyan edilen süre (sn), "entry_span": zincire giriş yayılımı (sn),
            "basis": "anchor" (hepsinde dış zaman damgası var) | "node" (blok zamanı)}"""
    n = len(entries)
    blocks = len({e["block_index"] for e in entries})
    declared = entries[-1]["timestamp"] - entries[0]["timestamp"] if n else 0.0
    if n and all(e.get("anchor_time") is not None for e in entries):
        basis, times = "anchor", [e["anchor_time"] for e in entries]
    else:
        basis, times = "node", [e["block_time"] for e in entries]
    span = times[-1] - times[0] if n else 0.0
    if n <= 1:
        mode = "single"
    elif blocks == 1 or span < 1:
        mode = "batch"
    elif declared <= 0 or span >= LIVE_RATIO * declared:
        mode = "live"
    else:
        mode = "partial"
    return {"mode": mode, "steps": n, "blocks": blocks, "declared": declared,
            "entry_span": span, "basis": basis}


def recording_for_work(steps, blocks, bounds):
    """Bir eserin kayıt biçimi. steps: Step nesneleri (zincir sırasıyla);
    blocks: tx_id -> {"index", "timestamp"}; bounds: blok indeksi -> {"time", …} | None
    (timestamping.anchor_bounds). Dönen: recording_mode sonucu + "text"."""
    entries = []
    for s in steps:
        b = blocks[s.tx_id]
        a = bounds.get(b["index"])
        entries.append({"timestamp": s.timestamp, "block_index": b["index"],
                        "block_time": b["timestamp"], "anchor_time": a["time"] if a else None})
    rec = recording_mode(entries)
    return {**rec, "text": describe(rec)}


def _dur(seconds):
    s = round(seconds)
    h, m = divmod(s // 60, 60)
    return (f"{h} sa " if h else "") + f"{m} dk {s % 60} sn"


def describe(rec):
    """Kullanıcıya gösterilecek tek satır (CLI ve doğrulama sayfası aynı metni kullanır)."""
    basis = "bağımsız zamana göre" if rec["basis"] == "anchor" else "düğüm saatine göre"
    if rec["mode"] == "single":
        return "tek adım: süreç kaydı yok"
    if rec["mode"] == "batch":
        return (f"toplu: {rec['steps']} adımın hepsi zincire aynı anda girdi (tek blok); "
                f"adım zamanları ve {_dur(rec['declared'])} süre yalnızca beyan")
    span = f"{rec['blocks']} blok, zincire giriş {_dur(rec['entry_span'])} sürdü ({basis}); beyan {_dur(rec['declared'])}"
    if rec["mode"] == "live":
        return f"canlı: adımlar üretim sırasında zincire girdi ({span})"
    return f"kısmen canlı: sürenin bir kısmı yalnızca beyan ({span})"
