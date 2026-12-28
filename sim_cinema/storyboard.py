"""Generate a local dark-theatre interactive HTML screening room from a shot manifest."""

from __future__ import annotations

import json
import math
from html import escape
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from .style import current_style


def _url(value):
    if (
        not isinstance(value, str)
        or not value
        or value.strip() != value
        or "\\" in value
        or value.startswith("//")
        or any(ord(c) < 32 for c in value)
    ):
        raise ValueError("Use relative paths or HTTP(S) links")
    url = urlsplit(value)
    if url.scheme and (url.scheme.lower() not in ("http", "https") or not url.hostname):
        raise ValueError("Use relative paths or HTTP(S) links")
    return value


def build_storyboard_html(manifest: dict[str, Any], out_html: str | Path) -> Path:
    """Write a responsive HTML5 screening room with chapter jumps and shot breakdown.

    Expected manifest keys:
      title, author, video_src, poster (optional), description (optional),
      chapters: [{"time": float, "label": str, "tc": str}],
      shots: [{"tc": str, "t0": float, "name": str, "note": str, "url": optional str}]
    """
    for key, field in [("chapters", "time"), ("shots", "t0")]:
        prev = -1.0
        for item in manifest.get(key, []):
            t = item[field]
            if (
                not isinstance(t, (float, int))
                or not math.isfinite(t)
                or t < 0
                or (key == "chapters" and t <= prev)
            ):
                raise ValueError(f"Invalid {key} time: {t}")
            prev = t
            if item.get("url"):
                _url(item["url"])
    data_json = json.dumps(manifest, ensure_ascii=False, allow_nan=False).replace("<", "\\u003c")
    title = escape(str(manifest.get("title", "Simulation Showreel")))
    style = current_style()
    author = escape(str(manifest.get("author", style.credit)))
    desc = escape(str(manifest.get("description", "")))
    video_src = escape(_url(manifest["video_src"]))
    poster_attr = f' poster="{escape(_url(manifest["poster"]))}"' if manifest.get("poster") else ""
    lang = escape(str(manifest.get("lang", "en")))

    html = f"""<!doctype html>
<html lang="{lang}">
<head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title}{" · " + author if author else ""}</title>
<style>
:root{{--bg:{style.background};--panel:{style.panel};--ac:{style.accent};--ink:{style.text};--muted:{style.muted};--line:{style.line}}}
*{{box-sizing:border-box}}
body{{overflow-wrap:anywhere;margin:0;background:var(--bg);color:var(--ink);font:14px/1.55 system-ui,-apple-system,"Segoe UI",sans-serif}}
main{{width:min(94vw,1320px);margin:0 auto;padding:28px 0 56px}}
header{{display:flex;justify-content:space-between;align-items:baseline;gap:16px;padding-bottom:18px;border-bottom:1px solid var(--line)}}
h1{{margin:0;font-size:22px;letter-spacing:.02em}}
.author{{color:var(--ac);font-size:13px;font-weight:600}}
.desc{{color:var(--muted);margin:12px 0 18px;max-width:75ch}}
video{{width:100%;aspect-ratio:16/9;display:block;background:#191e1f;border-radius:4px;border:1px solid var(--line)}}
#chapters{{display:grid;grid-auto-flow:column;grid-auto-columns:1fr;gap:10px;margin:16px 0 28px}}
#chapters button{{background:none;border:0;border-top:2px solid var(--line);padding:10px 4px;text-align:left;color:var(--muted);cursor:pointer;font:inherit}}
#chapters button[aria-current=true]{{border-color:var(--ac);color:var(--ink)}}
#chapters time{{display:block;font-size:11px;color:var(--ac);font-variant-numeric:tabular-nums}}
#shots{{display:grid;gap:1px;background:var(--line);border:1px solid var(--line);border-radius:4px;overflow:hidden}}
.shot{{display:grid;grid-template-columns:110px 1fr auto;gap:16px;align-items:center;padding:14px 18px;background:var(--panel);cursor:pointer}}
.shot:hover{{background:var(--bg)}}
.shot time{{color:var(--ac);font-size:12px;font-variant-numeric:tabular-nums}}
.shot button{{background:transparent;color:inherit;border:0;padding:0;font:inherit;text-align:left;cursor:pointer;display:block;font-size:14px;margin-bottom:2px}}
.shot span{{color:var(--muted);font-size:13px}}
.shot a{{color:var(--ac);text-decoration:none;font-size:12px;padding:4px 10px;border:1px solid var(--line);border-radius:3px}}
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
</main>
<script>
const M = {data_json};
const v = document.getElementById('player'), ch = document.getElementById('chapters'), sh = document.getElementById('shots');
function node(tag,text){{const item=document.createElement(tag);item.textContent=text??"";return item}}
function jump(t){{v.currentTime = t; v.play().catch(()=>{{}}); window.scrollTo({{top:0,behavior:'smooth'}});}}
function sync(){{
  const t = v.currentTime + 0.000001;
  [...ch.children].forEach((b, i, a) => {{
    b.setAttribute('aria-current', String(t >= +b.dataset.t && (!a[i+1] || t < +a[i+1].dataset.t)));
  }});
}}
(M.chapters || []).forEach(c => {{
  const b = document.createElement('button');
  b.dataset.t = c.time;
  b.append(node("time",c.tc),document.createTextNode(c.label));
  b.onclick = () => jump(c.time);
  ch.append(b);
}});
(M.shots || []).forEach(s => {{
  const row = document.createElement('article');
  row.className = 'shot';
  const info=node("div");
  const jumpBtn=node("button",s.name);
  jumpBtn.type="button";
  info.append(jumpBtn,node("span",s.note));
  row.append(node("time",s.tc),info);
  if (s.url) {{
    const link=node("a","Source ↗");
    link.href=s.url; link.target="_blank"; link.rel="noopener noreferrer"; row.append(link);
  }}
  row.onclick = (e) => {{ if(e.target.tagName !== 'A') jump(s.t0); }};
  sh.append(row);
}});
v.addEventListener('timeupdate', sync);
v.addEventListener('seeked', sync);
sync();
</script>
</body>
</html>
"""
    out = Path(out_html)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html, encoding="utf8")
    return out
