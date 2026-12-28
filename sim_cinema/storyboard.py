"""Generate a self-contained dark-theatre interactive HTML screening room from a shot manifest."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def build_storyboard_html(manifest: dict[str, Any], out_html: str | Path) -> Path:
    """Write a responsive HTML5 screening room with chapter jumps and shot breakdown.

    Expected manifest keys:
      title, author, video_src, poster (optional), description (optional),
      chapters: [{"time": float, "label": str, "tc": str}],
      shots: [{"tc": str, "t0": float, "name": str, "note": str, "url": optional str}]
    """
    data_json = json.dumps(manifest, ensure_ascii=False).replace("</", "<\\/")
    title = manifest.get("title", "Simulation Showreel")
    author = manifest.get("author", "")
    desc = manifest.get("description", "")
    video_src = manifest.get("video_src", "")
    poster_attr = f' poster="{manifest["poster"]}"' if manifest.get("poster") else ""

    html = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title} · {author}</title>
<style>
:root{{--bg:#09090d;--panel:#15141d;--ac:#c2a7ff;--ink:#f5f4fa;--muted:#9e9bad;--line:#2a2835}}
*{{box-sizing:border-box}}
body{{margin:0;background:var(--bg);color:var(--ink);font:14px/1.55 system-ui,-apple-system,"Segoe UI",sans-serif}}
main{{width:min(94vw,1320px);margin:0 auto;padding:28px 0 56px}}
header{{display:flex;justify-content:space-between;align-items:baseline;gap:16px;padding-bottom:18px;border-bottom:1px solid var(--line)}}
h1{{margin:0;font-size:22px;letter-spacing:.02em}}
.author{{color:var(--ac);font-size:13px;font-weight:600}}
.desc{{color:var(--muted);margin:12px 0 18px;max-width:75ch}}
video{{width:100%;aspect-ratio:16/9;display:block;background:#000;border-radius:10px;border:1px solid var(--line)}}
#chapters{{display:grid;grid-auto-flow:column;grid-auto-columns:1fr;gap:10px;margin:16px 0 28px}}
#chapters button{{background:none;border:0;border-top:2px solid #3f3d4c;padding:10px 4px;text-align:left;color:var(--muted);cursor:pointer;font:inherit}}
#chapters button[aria-current=true]{{border-color:var(--ac);color:var(--ink)}}
#chapters time{{display:block;font-size:11px;color:var(--ac);font-variant-numeric:tabular-nums}}
#shots{{display:grid;gap:1px;background:var(--line);border:1px solid var(--line);border-radius:10px;overflow:hidden}}
.shot{{display:grid;grid-template-columns:110px 1fr auto;gap:16px;align-items:center;padding:14px 18px;background:var(--panel);cursor:pointer}}
.shot:hover{{background:#1c1a26}}
.shot time{{color:var(--ac);font-size:12px;font-variant-numeric:tabular-nums}}
.shot strong{{display:block;font-size:14px;margin-bottom:2px}}
.shot span{{color:var(--muted);font-size:13px}}
.shot a{{color:var(--ac);text-decoration:none;font-size:12px;padding:4px 10px;border:1px solid #3b3552;border-radius:6px}}
footer{{margin-top:28px;color:var(--muted);font-size:12px}}
@media(max-width:720px){{#chapters{{grid-auto-flow:row;grid-template-columns:1fr 1fr}}.shot{{grid-template-columns:1fr}}}}
</style>
</head>
<body>
<main>
<header><h1>{title}</h1><span class="author">{author}</span></header>
<p class="desc">{desc}</p>
<video id="player" controls playsinline preload="metadata" src="{video_src}"{poster_attr}></video>
<div id="chapters"></div>
<section id="shots"></section>
<footer>Generated with <a href="https://github.com/Krist21a/sim-cinema-kit" style="color:var(--ac)">sim-cinema-kit</a>. All timing references recorded simulation frames.</footer>
</main>
<script>
const M = {data_json};
const v = document.getElementById('player'), ch = document.getElementById('chapters'), sh = document.getElementById('shots');
function jump(t){{v.currentTime = t; v.play().catch(()=>{{}}); window.scrollTo({{top:0,behavior:'smooth'}});}}
function sync(){{
  const t = v.currentTime + 0.05;
  [...ch.children].forEach((b, i, a) => {{
    b.setAttribute('aria-current', String(t >= +b.dataset.t && (!a[i+1] || t < +a[i+1].dataset.t)));
  }});
}}
(M.chapters || []).forEach(c => {{
  const b = document.createElement('button');
  b.dataset.t = c.time;
  b.innerHTML = `<time>${{c.tc}}</time>${{c.label}}`;
  b.onclick = () => jump(c.time);
  ch.append(b);
}});
(M.shots || []).forEach(s => {{
  const row = document.createElement('article');
  row.className = 'shot';
  row.innerHTML = `<time>${{s.tc}}</time><div><strong>${{s.name}}</strong><span>${{s.note}}</span></div>` +
    (s.url ? `<a href="${{s.url}}" target="_blank" rel="noopener">Source ↗</a>` : '');
  row.onclick = (e) => {{ if(e.target.tagName !== 'A') jump(s.t0); }};
  sh.append(row);
}});
v.addEventListener('timeupdate', sync);
sync();
</script>
</body>
</html>
"""
    out = Path(out_html)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html, encoding="utf8")
    return out
