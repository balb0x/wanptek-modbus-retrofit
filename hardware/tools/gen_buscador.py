"""Lookup of TME bags -> board references (KiCad's Python).

Usage:  "C:\\Program Files\\KiCad\\10.0\\bin\\python.exe" gen_buscador.py
Reads BOM_TME_detalle.csv and the steps of gen_montaje.py and writes WanptekWifiBridge/montaje/buscador-tme.html:
type (or scan with a USB reader) the TME symbol or the manufacturer part number from the label and it
returns the circuit references, the value and the assembly plan step in which they are placed.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from gen_montaje import KIND, LABEL, OUT_DIR, PKG, SKIP_NOTE, STAGES, bom_tme_rows  # noqa: E402

OUT = os.path.join(OUT_DIR, "buscador-tme.html")


def main():
    step = {}
    for i, st in enumerate(STAGES):
        for refs, _ in st["lines"]:
            for r in refs:
                step[r] = (i + 1, st["title"])
    parts = []
    for row in bom_tme_rows():
        refs = row["Designator"].split(",")
        prefix = "".join(c for c in refs[0] if c.isalpha())
        steps = sorted({step[r] for r in refs if r in step})
        parts.append(dict(
            tme=row["TME symbol"], mpn=row["Manufacturer part number"], mfr=row["Manufacturer"],
            qty=int(row["Quantity"]), val=LABEL.get(refs[0], row["Value"]), refs=refs,
            kind=KIND.get(prefix, prefix), pkg=PKG.get(row["Footprint"], row["Footprint"]),
            steps=[f"Step {n} · {t}" for n, t in steps], changed=row["Changed from DigiKey"] == "yes",
            skip=[r for r in refs if r in SKIP_NOTE],
            note=row["Note"]))
    os.makedirs(OUT_DIR, exist_ok=True)
    with open(OUT, "w", encoding="utf-8", newline="\n") as f:
        f.write(TEMPLATE.replace("__DATA__", json.dumps(parts, ensure_ascii=False, separators=(",", ":"))))
    print(f"{OUT}: {len(parts)} bags")


TEMPLATE = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>TME bags → references</title>
<style>
:root { --bg: #f4f6f2; --surface: #fff; --fg: #1b231e; --muted: #5a685f; --line: #d6ddd6; --accent: #9a4f12;
  --accent-soft: #f6e6d6; --done: #23794a; --done-soft: #dcefe3; --warn: #8a5a00; --warn-soft: #fbefd2;
  --mono: "IBM Plex Mono", ui-monospace, "Cascadia Mono", Consolas, monospace;
  --body: "IBM Plex Sans", system-ui, -apple-system, "Segoe UI", sans-serif; }
@media (prefers-color-scheme: dark) { :root { --bg: #111613; --surface: #192019; --fg: #e4eae5; --muted: #98a79d;
  --line: #2b352f; --accent: #e39a58; --accent-soft: #3a2a1b; --done: #5cc58a; --done-soft: #1c3427; --warn: #e5b44f;
  --warn-soft: #362b13; color-scheme: dark; } }
* { box-sizing: border-box; }
body { margin: 0; background: var(--bg); color: var(--fg); font: 15px/1.5 var(--body); padding: 0 16px; }
.wrap { max-width: 860px; margin: 0 auto; padding: 24px 0 64px; display: grid; gap: 18px; }
h1 { margin: 0; font-size: 1.6rem; }
.sub { color: var(--muted); margin: 2px 0 0; }
.search { position: sticky; top: 0; background: var(--bg); padding: 10px 0; z-index: 2; display: grid; gap: 6px; }
#q { width: 100%; font: 600 1.5rem var(--mono); padding: 12px 14px; border: 2px solid var(--line); border-radius: 10px;
  background: var(--surface); color: var(--fg); }
#q:focus { outline: none; border-color: var(--accent); }
.hint { font-size: 0.82rem; color: var(--muted); display: flex; justify-content: space-between; gap: 10px; flex-wrap: wrap; }
.hit { background: var(--surface); border: 1px solid var(--line); border-radius: 12px; padding: 14px 16px; display: grid; gap: 6px; }
.hit.best { border: 2px solid var(--accent); }
.refs { font: 700 2rem/1.15 var(--mono); letter-spacing: .02em; }
.hit:not(.best) .refs { font-size: 1.3rem; }
.row { display: flex; flex-wrap: wrap; gap: 4px 14px; align-items: baseline; }
.val { font: 600 1.15rem var(--mono); }
.muted { color: var(--muted); font-size: 0.9rem; }
.mono { font-family: var(--mono); }
.pill { font: 600 0.75rem var(--mono); padding: 2px 8px; border-radius: 4px; background: var(--accent-soft); color: var(--accent); }
.pill.warn { background: var(--warn-soft); color: var(--warn); }
.note { font-size: 0.82rem; color: var(--muted); }
.none { color: var(--warn); font-weight: 600; }
label.tick { display: inline-flex; align-items: center; gap: 6px; font-size: 0.9rem; cursor: pointer; margin-left: auto; }
label.tick input { width: 18px; height: 18px; accent-color: var(--done); }
.hit.labeled { background: var(--done-soft); }
h2 { font-size: 1.1rem; margin: 12px 0 0; }
table { width: 100%; border-collapse: collapse; font-size: 0.88rem; }
td, th { text-align: left; padding: 6px 8px; border-bottom: 1px solid var(--line); vertical-align: top; }
th { color: var(--muted); font-weight: 600; }
tr { cursor: pointer; }
tr:hover td { background: var(--surface); }
tr.labeled td { color: var(--done); }
td.r { font-family: var(--mono); font-weight: 600; }
</style>
</head>
<body>
<div class="wrap">
  <header>
    <h1>TME bag → reference</h1>
    <p class="sub">Type or scan the TME symbol or the manufacturer part number from the label. Part of it is enough; dashes and spaces do not matter. A reference (R27) or a value (4k7) also works.</p>
  </header>
  <div class="search">
    <input id="q" autofocus autocomplete="off" spellcheck="false" placeholder="RC0603FR-0710K…" aria-label="TME symbol or manufacturer part number">
    <div class="hint"><span>Enter: select the text for the next bag · Esc: clear</span><span id="prog"></span></div>
  </div>
  <div id="out" style="display:grid;gap:10px"></div>
  <h2>All bags</h2>
  <table><thead><tr><th>References</th><th>Value</th><th>TME symbol</th><th>Manufacturer</th><th>Qty</th></tr></thead><tbody id="all"></tbody></table>
</div>
<script>
const P = __DATA__;
const KEY = 'wanptek-wifi-bolsas-tme';
let labeled = new Set();
try { labeled = new Set(JSON.parse(localStorage.getItem(KEY) || '[]')); } catch (e) {}
const save = () => { try { localStorage.setItem(KEY, JSON.stringify([...labeled])); } catch (e) {} };
const esc = s => String(s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c]);
const norm = s => String(s).toUpperCase().replace(/[^A-Z0-9]/g, '');
P.forEach(p => {
  p.keys = [...new Set([norm(p.tme), norm(p.mpn)])];
  p.vkey = norm(p.val.replace(/[.,]/g, ''));
});

function score(p, n) {
  if (!n) return 0;
  let s = 0;
  for (const k of p.keys) {
    if (n === k) s = Math.max(s, 100);
    else if (n.length >= 6 && n.includes(k)) s = Math.max(s, 90 + k.length / 100);   // whole scanned text
    else if (k.startsWith(n)) s = Math.max(s, 70);
    else if (n.length >= 3 && k.includes(n)) s = Math.max(s, 50);
  }
  if (p.refs.some(r => norm(r) === n)) s = Math.max(s, 95);
  if (p.vkey === n) s = Math.max(s, 60);
  return s;
}

function card(p, best) {
  const ok = labeled.has(p.tme);
  return `<div class="hit${best ? ' best' : ''}${ok ? ' labeled' : ''}">
    <div class="refs">${p.refs.map(esc).join(' ')}</div>
    <div class="row"><span class="val">${esc(p.val)}</span><span class="muted">${esc(p.kind)} · ${esc(p.pkg)} · ${p.refs.length - p.skip.length} on the board (ordered ${p.qty})</span>
      ${p.steps.map(s => `<span class="pill">${esc(s)}</span>`).join('')}
      ${p.changed ? '<span class="pill warn">substitute</span>' : ''}
      ${p.skip.length ? `<span class="pill warn">do not fit ${p.skip.map(esc).join(', ')}</span>` : ''}
      <label class="tick"><input type="checkbox" data-t="${esc(p.tme)}"${ok ? ' checked' : ''}>Bag labelled</label></div>
    <div class="muted">TME <span class="mono">${esc(p.tme)}</span> · ${esc(p.mfr)} <span class="mono">${esc(p.mpn)}</span></div>
    ${p.note ? `<div class="note">${esc(p.note)}</div>` : ''}
  </div>`;
}

const q = document.getElementById('q');
function search() {
  const n = norm(q.value);
  const hits = P.map(p => [score(p, n), p]).filter(x => x[0] > 0).sort((a, b) => b[0] - a[0]);
  const out = document.getElementById('out');
  if (!n) { out.innerHTML = ''; return; }
  if (!hits.length) { out.innerHTML = '<p class="none">No bag in the order matches.</p>'; return; }
  const top = hits[0][0];
  out.innerHTML = hits.slice(0, 6).map(([s, p], i) => card(p, i === 0 && (hits.length === 1 || s > hits[1][0]))).join('');
}

function table() {
  document.getElementById('all').innerHTML = P.map((p, i) => `<tr data-i="${i}" class="${labeled.has(p.tme) ? 'labeled' : ''}">
    <td class="r">${p.refs.map(esc).join(' ')}</td><td>${esc(p.val)}</td><td class="mono">${esc(p.tme)}</td>
    <td>${esc(p.mfr)} <span class="mono">${esc(p.mpn)}</span></td><td>${p.qty}</td></tr>`).join('');
  document.getElementById('prog').textContent = `${labeled.size} / ${P.length} bags labelled`;
}

q.addEventListener('input', search);
q.addEventListener('keydown', e => {
  if (e.key === 'Enter') { q.select(); }
  if (e.key === 'Escape') { q.value = ''; search(); }
});
document.addEventListener('change', e => {
  const t = e.target.dataset.t;
  if (!t) return;
  e.target.checked ? labeled.add(t) : labeled.delete(t);
  save(); search(); table(); q.focus(); q.select();
});
document.getElementById('all').addEventListener('click', e => {
  const tr = e.target.closest('tr');
  if (!tr) return;
  q.value = P[+tr.dataset.i].tme; search(); window.scrollTo({ top: 0 }); q.focus(); q.select();
});
table();
</script>
</body>
</html>
"""

if __name__ == "__main__":
    main()
