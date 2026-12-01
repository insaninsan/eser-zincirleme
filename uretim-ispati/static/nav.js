// Bütün sayfalarda aynı üst menü ve canlı düğüm durumu (tek sistem, tek gezinme).
// Kullanım: sayfada <header id="nav"></header> ve <script type="module" src="/static/nav.js"></script>
const GROUPS = [
  { items: [["/", "Kontrol Merkezi"]] },
  { label: "Kaydet", items: [["/canvas", "Tuval"], ["/kaydet", "Dosyalardan"], ["/#krita", "Krita"]] },
  { items: [["/verify", "Doğrula"]] },
  { items: [["/dugum", "Zincir"]] },
  { items: [["/deneyler", "Deneyler"]] },
];

const css = `
  header#nav { display: flex; align-items: center; gap: 6px 18px; flex-wrap: wrap; padding: 10px 20px;
    background: var(--panel); border-bottom: 1px solid var(--border); font: 14px/1.4 system-ui, sans-serif; }
  header#nav .brand { font-weight: 700; font-size: 16px; color: var(--text); text-decoration: none; margin-right: 6px; }
  header#nav nav { display: flex; gap: 4px 14px; flex-wrap: wrap; align-items: center; }
  header#nav .group { display: flex; gap: 10px; align-items: center; }
  header#nav .group + .group { border-left: 1px solid var(--border); padding-left: 14px; }
  header#nav .label { color: var(--muted); font-size: 12px; text-transform: uppercase; letter-spacing: .04em; }
  header#nav a.link { color: var(--accent); text-decoration: none; }
  header#nav a.link.active { color: var(--text); font-weight: 600; border-bottom: 2px solid var(--accent); }
  header#nav .node { margin-left: auto; color: var(--muted); font-size: 12px; white-space: nowrap; }
  header#nav .dot { display: inline-block; width: 8px; height: 8px; border-radius: 50%; margin-right: 5px; background: #9aa3b2; }
  header#nav .dot.ok { background: #1a8a4a; } header#nav .dot.err { background: #c0392b; }
  @media (max-width: 600px) { header#nav { padding: 10px 16px; } header#nav .node { margin-left: 0; } }
`;

function render() {
  const header = document.getElementById("nav");
  if (!header) return;
  const style = document.createElement("style");
  style.textContent = css;
  document.head.appendChild(style);
  const here = location.pathname;
  const groups = GROUPS.map((g) => {
    const links = g.items.map(([href, text]) => {
      const active = href === here || (href !== "/" && !href.includes("#") && here.startsWith(href));
      return `<a class="link${active ? " active" : ""}" href="${href}">${text}</a>`;
    }).join("");
    return `<span class="group">${g.label ? `<span class="label">${g.label}</span>` : ""}${links}</span>`;
  }).join("");
  header.innerHTML = `<a class="brand" href="/">Üretim İspatı</a><nav>${groups}</nav>
    <span class="node" id="nav-node"><span class="dot"></span>düğüm…</span>`;
}

async function refresh() {
  const el = document.getElementById("nav-node");
  if (!el) return;
  try {
    const s = await (await fetch("/api/durum")).json();
    const ts = s.timestamping.enabled ? `${s.timestamping.anchors} makbuz` : "zaman damgası kapalı";
    el.innerHTML = `<span class="dot ok"></span>${location.host} · ${s.blocks} blok · ${s.works} eser · ${ts}`;
  } catch {
    el.innerHTML = '<span class="dot err"></span>düğüme ulaşılamıyor';
  }
}

render();
refresh();
setInterval(refresh, 10000);
