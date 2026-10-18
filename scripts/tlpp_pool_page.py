#!/usr/bin/env python3
"""Write a table of every pool persona (rows link to the app's persona pages) to <TLPP root>/docs/tlpp/pool/personas.html.
Usage: python3 scripts/tlpp_pool_page.py /Users/rigs/Desktop/TLPP   (the app must answer on 127.0.0.1:8000)"""
import datetime, html, json, pathlib, sys, urllib.parse, urllib.request

base = "http://127.0.0.1:8000"
root = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else ".")


def get(path):
    return json.load(urllib.request.urlopen(base + path))


items, nxt = [], None
while True:
    d = get("/api/v1/pool/personas?limit=100" + (f"&cursor={urllib.parse.quote(nxt)}" if nxt else ""))
    items += d["items"]; nxt = d.get("next")
    if not nxt or not d["items"]:
        break
seeds = {s["id"]: (s.get("seed") or "seedless") for s in get("/api/v1/scans?limit=100")["items"]}
items = [i for i in items if i.get("population")]
items.sort(key=lambda i: (-i["population"], i["label"].lower()))
rows = []
for i in items:
    attrs = "; ".join(f"{a.get('key')}: {a.get('value')}" for a in (i.get("attributes") or [])[:3])
    scan = ", ".join(seeds.get(s, s[:8]) for s in i.get("scan_ids") or [])
    url = f"{base}/pool/personas/{i['id']}"
    rows.append(f'<tr data-href="{url}" tabindex="0"><td class="n">{i["population"]}</td><td class="label"><a href="{url}">{html.escape(i["label"])}</a></td>'
                f'<td>{html.escape(i.get("context") or "")}</td><td>{html.escape(i.get("role") or "")}</td><td class="n">{len(i.get("need_ids") or [])}</td>'
                f'<td class="n">{html.escape(str(i.get("grounding")))}</td><td class="attrs">{html.escape(attrs)}</td><td class="scan">{html.escape(scan)}</td></tr>')
people = sum(i["population"] for i in items)
stamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
page = f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Persona pool</title>
<style>
:root{{--bg:#fff;--fg:#1a1a1a;--muted:#666;--line:#e3e3e3;--hover:#f3f6fb;--accent:#1f5fbf}}
@media(prefers-color-scheme:dark){{:root{{--bg:#111;--fg:#eee;--muted:#aaa;--line:#2a2a2a;--hover:#1c2330;--accent:#8ab4f8}}}}
body{{margin:0;padding:16px;background:var(--bg);color:var(--fg);font:14px/1.45 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif}}
h1{{font-size:20px;margin:0 0 4px}} p.sub{{color:var(--muted);margin:0 0 12px}}
input{{width:100%;max-width:420px;padding:8px 10px;border:1px solid var(--line);border-radius:6px;background:var(--bg);color:var(--fg);margin-bottom:12px}}
table{{border-collapse:collapse;width:100%}} th,td{{text-align:left;padding:7px 8px;border-bottom:1px solid var(--line);vertical-align:top}}
th{{position:sticky;top:0;background:var(--bg);cursor:pointer;user-select:none;font-weight:600}} th.n,td.n{{text-align:right;white-space:nowrap}}
tr[data-href]{{cursor:pointer}} tr[data-href]:hover,tr[data-href]:focus{{background:var(--hover);outline:none}}
td.label a{{color:var(--accent);text-decoration:none;font-weight:500}} td.attrs,td.scan{{color:var(--muted);font-size:13px}}
@media(max-width:700px){{td.attrs,th.attrs,td.scan,th.scan{{display:none}}}}
</style></head><body>
<h1>Persona pool</h1>
<p class="sub">{len(items)} personas covering {people} people, from the TLPP pool at {stamp}. Click a row to open the persona in the app (the app must be running at 127.0.0.1:8000). Click a heading to sort.</p>
<input id="q" type="search" placeholder="Filter by label, attribute or scan" aria-label="Filter personas">
<table id="t"><thead><tr><th class="n">People</th><th>Persona</th><th>Context</th><th>Role</th><th class="n">Needs</th><th class="n">Grounding</th><th class="attrs">Attributes (first three)</th><th class="scan">Scan</th></tr></thead>
<tbody>{''.join(rows)}</tbody></table>
<script>
const tb=document.querySelector('#t tbody');
tb.addEventListener('click',e=>{{if(e.target.tagName==='A')return;const r=e.target.closest('tr[data-href]');if(r)location.href=r.dataset.href}});
tb.addEventListener('keydown',e=>{{if(e.key==='Enter'){{const r=e.target.closest('tr[data-href]');if(r)location.href=r.dataset.href}}}});
document.getElementById('q').addEventListener('input',e=>{{const q=e.target.value.toLowerCase();for(const r of tb.rows)r.style.display=r.textContent.toLowerCase().includes(q)?'':'none'}});
document.querySelectorAll('th').forEach((th,i)=>{{let asc=false;th.addEventListener('click',()=>{{asc=!asc;const num=th.classList.contains('n');
[...tb.rows].sort((a,b)=>{{const x=a.cells[i].textContent,y=b.cells[i].textContent;const c=num?(+x)-(+y):x.localeCompare(y);return asc?c:-c}}).forEach(r=>tb.appendChild(r))}})}});
</script></body></html>"""
out = root / "docs/tlpp/pool/personas.html"
out.parent.mkdir(parents=True, exist_ok=True)
out.write_text(page, encoding="utf-8")
print(len(items), "personas,", people, "people ->", out)
