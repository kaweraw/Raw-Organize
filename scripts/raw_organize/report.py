"""Relatório HTML estático (_REVIEW/relatorio.html) para revisar os takes no navegador."""
from __future__ import annotations

import html
import json
from pathlib import Path

from .project import REVIEW_DIR, Project

LABELS = {"select": "Select", "usavel": "Usável", "descarte": "Descarte", "especial": "Especial",
          "copia": "Cópia", "duplicado": "Duplicado"}


def _fmt_dur(s: float | None) -> str:
    if not s:
        return "–"
    m, sec = divmod(int(round(s)), 60)
    return f"{m}:{sec:02d}"


def build(proj: Project) -> Path:
    out_dir = proj.root / REVIEW_DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    videos = sorted((c for c in proj.clips.values() if c.get("kind") == "video"),
                    key=lambda c: -(c.get("score") or 0))
    cards = []
    for c in videos:
        rating = c.get("rating_override") or c.get("rating") or "usavel"
        cam = c.get("camera") or {}
        sheet = ""
        if c.get("contact_sheet"):
            rel = Path(c["contact_sheet"]).relative_to(REVIEW_DIR) if c["contact_sheet"].startswith(REVIEW_DIR) \
                else Path("..") / c["contact_sheet"]
            sheet = f'<img loading="lazy" src="{html.escape(rel.as_posix())}" alt="folha de contato">'
        tech = " · ".join(str(x) for x in [
            f"{c.get('width')}x{c.get('height')}" if c.get("width") else None,
            f"{c.get('fps')}fps" if c.get("fps") else None,
            c.get("codec"), f"{c.get('bit_depth')}-bit" if c.get("bit_depth") else None,
            cam.get("log_profile"), cam.get("slow_motion") and f"slow {cam['slow_motion']}",
        ] if x)
        reasons = "".join(f"<li>{html.escape(r)}</li>" for r in c.get("reasons", []))
        notes = "".join(f"<li class=note>{'🤖' if n['by'] == 'ia' else '✍️'} {html.escape(n['text'])}</li>"
                        for n in c.get("notes", []))
        override = " <span class=tag>manual</span>" if c.get("rating_override") else ""
        title = html.escape(c.get("display_name") or Path(c["path"]).name)
        sub = html.escape(Path(c["path"]).name) if c.get("display_name") else ""
        named = ""
        if c.get("comment"):
            named += f"<div class=comment>💬 {html.escape(c['comment'])}</div>"
        if c.get("ai_name") and c.get("ai_name") != c.get("display_name"):
            named += (f"<div class=suggest>🤖 nome sugerido: <b>{html.escape(c['ai_name'])}</b>"
                      + (f" — {html.escape(c['ai_comment'])}" if c.get("ai_comment") else "") + "</div>")
        ai = f" <span class=tag>IA sugere {LABELS.get(c['ai_suggestion'], c['ai_suggestion'])}</span>" \
            if c.get("ai_suggestion") else ""
        cards.append(f"""
<article class="card {rating}" data-rating="{rating}" data-cam="{html.escape(cam.get('label', '?'))}">
  {sheet}
  <div class=body>
    <div class=row><strong>{title}</strong>
      <span class="score">{c.get('score', '–')}</span></div>
    {f"<div class=orig>{sub}</div>" if sub else ""}{named}
    <div class=meta><span class="pill {rating}">{LABELS.get(rating, rating)}</span>{override}{ai}
      {html.escape(cam.get('name') or '?')} · {_fmt_dur(c.get('duration'))}</div>
    <div class=tech>{html.escape(tech)}</div>
    <ul>{reasons}{notes}</ul>
    <code>{html.escape(c['path'])}</code>
  </div>
</article>""")
    cams = sorted({(c.get("camera") or {}).get("label", "?") for c in videos})
    cam_buttons = "".join(f'<button data-cam="{html.escape(x)}">{html.escape(x)}</button>' for x in cams)
    counts = {k: sum(1 for c in videos if (c.get("rating_override") or c.get("rating")) == k) for k in LABELS}
    rating_buttons = "".join(f'<button data-rating="{k}">{LABELS[k]} ({n})</button>'
                             for k, n in counts.items() if n)
    page = f"""<!doctype html>
<html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Revisão de takes — {html.escape(proj.meta['name'])}</title>
<style>
:root {{ --bg:#f6f6f4; --fg:#1b1b1b; --card:#fff; --muted:#6b6b6b; --line:#e2e2de;
  --sel:#1f8a4c; --usa:#b7791f; --des:#b83232; --esp:#5b5bd6; }}
@media (prefers-color-scheme: dark) {{ :root {{ --bg:#141414; --fg:#eee; --card:#1e1e1e; --muted:#9a9a9a;
  --line:#2c2c2c; --sel:#3fbf75; --usa:#e0a43a; --des:#e05a5a; --esp:#8b8bf0; }} }}
* {{ box-sizing:border-box }} body {{ margin:0; background:var(--bg); color:var(--fg);
  font:14px/1.45 system-ui,-apple-system,sans-serif }}
header {{ padding:20px 16px 8px; max-width:1400px; margin:auto }} h1 {{ margin:0 0 4px; font-size:22px }}
.sub {{ color:var(--muted) }} nav {{ display:flex; flex-wrap:wrap; gap:6px; margin:12px 0 }}
button {{ border:1px solid var(--line); background:var(--card); color:var(--fg); padding:6px 12px;
  border-radius:999px; cursor:pointer }} button.on {{ background:var(--fg); color:var(--bg) }}
main {{ display:grid; grid-template-columns:repeat(auto-fill,minmax(340px,1fr)); gap:14px;
  padding:0 16px 40px; max-width:1400px; margin:auto }}
.card {{ background:var(--card); border:1px solid var(--line); border-radius:12px; overflow:hidden;
  border-top:4px solid var(--usa) }} .card.select {{ border-top-color:var(--sel) }}
.card.descarte {{ border-top-color:var(--des); opacity:.85 }}
.card.especial {{ border-top-color:var(--esp) }} .card.copia, .card.duplicado {{ border-top-color:var(--muted); opacity:.75 }}
.orig {{ font-size:12px; color:var(--muted) }} .comment, .suggest {{ font-size:13px; margin-top:4px }}
.card img {{ width:100%; display:block; background:#000 }} .body {{ padding:10px 12px }}
.row {{ display:flex; justify-content:space-between; align-items:center; gap:8px }}
.score {{ font-weight:700; font-size:18px; font-variant-numeric:tabular-nums }}
.meta, .tech {{ color:var(--muted); font-size:13px; margin-top:2px }}
.pill {{ color:#fff; border-radius:4px; padding:1px 6px; font-size:12px; margin-right:4px }}
.pill.select {{ background:var(--sel) }} .pill.usavel {{ background:var(--usa) }} .pill.descarte {{ background:var(--des) }}
.pill.especial {{ background:var(--esp) }} .pill.copia, .pill.duplicado {{ background:var(--muted) }}
.tag {{ border:1px solid var(--line); border-radius:4px; padding:0 4px; font-size:11px; margin-right:4px }}
ul {{ margin:8px 0; padding-left:18px }} li.note {{ list-style:none; margin-left:-18px }}
code {{ font-size:11px; color:var(--muted); word-break:break-all }}
</style></head><body>
<header><h1>{html.escape(proj.meta['name'])}</h1>
<div class=sub>{len(videos)} takes · {' · '.join(f"{n} {LABELS[k].lower()}" for k, n in counts.items() if n)}
— notas são heurísticas, confira antes de apagar qualquer coisa.</div>
<nav id=r><button class=on data-rating="">Todos</button>{rating_buttons}</nav>
<nav id=c><button class=on data-cam="">Todas as câmeras</button>{cam_buttons}</nav></header>
<main>{''.join(cards) or '<p>Nenhum vídeo analisado ainda.</p>'}</main>
<script>
const f = {{rating:"", cam:""}};
function apply() {{ document.querySelectorAll(".card").forEach(c => {{
  c.style.display = (!f.rating || c.dataset.rating === f.rating) && (!f.cam || c.dataset.cam === f.cam) ? "" : "none"; }}); }}
for (const [nav, key] of [["r","rating"],["c","cam"]]) document.querySelectorAll("#"+nav+" button").forEach(b =>
  b.onclick = () => {{ document.querySelectorAll("#"+nav+" button").forEach(x => x.classList.remove("on"));
  b.classList.add("on"); f[key] = b.dataset[key]; apply(); }});
</script></body></html>"""
    out = out_dir / "relatorio.html"
    out.write_text(encoding="utf-8", data=page)
    (out_dir / "takes.json").write_text(encoding="utf-8", data=json.dumps(videos, indent=2, ensure_ascii=False))
    return out
