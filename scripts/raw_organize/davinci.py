"""Exportação para o DaVinci Resolve (funciona na versão gratuita).

Gera em `_REVIEW/davinci/`:
- `importar_no_resolve.py`: script que roda dentro do Resolve (Workspace → Scripts). Cria uma bin por
  categoria (Selects, Usáveis...), importa os takes, põe nome, comentário, palavras-chave, cor e
  "Good Take", e monta uma timeline só com os selects.
- `selects.fcpxml`: a mesma timeline em FCPXML, para File → Import → Timeline (sem script).
- `metadados.csv`: nomes e comentários para Media Pool → Import Metadata (se você já importou os clipes).
"""
from __future__ import annotations

import csv
import json
import os
import re
import shutil
import sys
from fractions import Fraction
from pathlib import Path
from xml.sax.saxutils import escape, quoteattr

from .project import REVIEW_DIR, Project

BINS = [  # (categoria, bin no Resolve, cor do clipe)
    ("select", "01 SELECTS", "Green"),
    ("usavel", "02 USÁVEIS", "Yellow"),
    ("descarte", "03 DESCARTE", "Orange"),
    ("especial", "06 ESPECIAIS", "Purple"),
    ("copia", "97 CÓPIAS", "Brown"),
    ("audio", "04 ÁUDIO", "Blue"),
]
LABELS = {"select": "Select", "usavel": "Usável", "descarte": "Descarte", "especial": "Especial",
          "copia": "Cópia", "audio": "Áudio"}


def category(clip: dict) -> str | None:
    """Categoria para o Resolve. Duplicados (cópia byte a byte) e fotos ficam de fora."""
    if clip.get("kind") == "audio":
        return "audio"
    if clip.get("kind") != "video":
        return None
    rating = clip.get("rating_override") or clip.get("rating") or "usavel"
    return None if rating == "duplicado" else rating


def _items(proj: Project, include_discard: bool) -> list[dict]:
    out = []
    for c in sorted(proj.clips.values(), key=lambda c: (c.get("created_at") or "", c["path"])):
        cat = category(c)
        path = proj.abs(c["path"])
        if not cat or (cat == "descarte" and not include_discard) or not path.exists():
            continue
        cam = (c.get("camera") or {}).get("label")
        reasons = "; ".join(c.get("reasons", [])[:3])
        comment = " — ".join(x for x in (c.get("comment"), reasons) if x)
        out.append({
            "path": str(path.resolve()), "file": path.name, "dir": str(path.resolve().parent),
            "name": c.get("display_name") or path.stem, "category": cat,
            "comment": comment, "keywords": [x for x in (LABELS[cat], cam) if x],
            "good_take": cat == "select", "duration": c.get("duration") or 0,
            "fps": c.get("fps") or 24, "has_audio": bool(c.get("has_audio")) or cat == "audio",
            "width": c.get("width") or 1920, "height": c.get("height") or 1080,
        })
    return out


# ------------------------------------------------------------------ script do Resolve

_SCRIPT = r'''# Gerado pelo raw-organize. Rode no DaVinci Resolve: Workspace → Scripts → importar_no_resolve
# (ou cole no Workspace → Console, aba Py3). Funciona na versão gratuita.
import json

DATA = json.loads(__DATA__)


def get_resolve():
    try:
        return resolve  # noqa: F821 — já existe quando roda pelo menu do Resolve
    except NameError:
        pass
    try:
        return app.GetResolve()  # noqa: F821
    except NameError:
        import DaVinciResolveScript as dvr
        return dvr.scriptapp("Resolve")


def folder_named(pool, parent, name):
    """Reaproveita a bin se o script rodar de novo (não duplica)."""
    try:
        for sub in parent.GetSubFolderList() or []:
            if sub.GetName() == name:
                return sub
    except AttributeError:
        pass
    return pool.AddSubFolder(parent, name)


def main():
    r = get_resolve()
    project = r.GetProjectManager().GetCurrentProject()
    pool = project.GetMediaPool()
    root = folder_named(pool, pool.GetRootFolder(), DATA["project"]) or pool.GetRootFolder()
    selects = []
    for category, bin_name, color in DATA["bins"]:
        items = [i for i in DATA["items"] if i["category"] == category]
        if not items:
            continue
        folder = folder_named(pool, root, bin_name)
        pool.SetCurrentFolder(folder)
        existing = list(folder.GetClipList() or []) if hasattr(folder, "GetClipList") else []
        have = {c.GetClipProperty("File Path") for c in existing}
        new = [i["path"] for i in items if i["path"] not in have]
        imported = (pool.ImportMedia(new) or []) if new else []
        clips = existing + list(imported)
        by_file = {c.GetClipProperty("File Path"): c for c in clips}
        for info in items:
            clip = by_file.get(info["path"]) or next(
                (c for c in clips if c.GetName() == info["file"]), None)
            if clip is None:
                print("não importou:", info["path"])
                continue
            clip.SetClipProperty("Clip Name", info["name"])
            clip.SetMetadata("Comments", info["comment"])
            clip.SetMetadata("Keywords", ", ".join(info["keywords"]))
            if info["good_take"]:
                clip.SetMetadata("Good Take", "1")
            clip.SetClipColor(color)
            if category == "select":
                selects.append(clip)
        print(f"{bin_name}: {len(imported)} clipes")
    if selects:
        pool.SetCurrentFolder(root)
        pool.CreateTimelineFromClips(DATA["project"] + " — SELECTS", selects)
        print("timeline criada:", DATA["project"] + " — SELECTS")
    print("pronto.")


main()
'''


def resolve_scripts_dir() -> Path | None:
    """Pasta de scripts do Resolve (menu Workspace → Scripts), se o Resolve estiver instalado."""
    if sys.platform == "darwin":
        base = Path.home() / "Library/Application Support/Blackmagic Design/DaVinci Resolve/Fusion"
    elif os.name == "nt":
        base = Path(os.environ.get("APPDATA", "")) / "Blackmagic Design/DaVinci Resolve/Support/Fusion"
    else:
        base = Path.home() / ".local/share/DaVinciResolve/Fusion"
    return base / "Scripts" / "Utility" if base.is_dir() else None


# ------------------------------------------------------------------ FCPXML

def _frame(fps: float) -> Fraction:
    """Duração de um quadro. 23.976 → 1001/24000."""
    for nominal in (24, 25, 30, 48, 50, 60, 100, 120, 240):
        if abs(fps - nominal * 1000 / 1001) < 0.01:
            return Fraction(1001, nominal * 1000)
    return Fraction(1, round(fps) or 24)


def _t(frames: int, frame: Fraction) -> str:
    v = frame * frames
    return f"{v.numerator}/{v.denominator}s" if v.denominator != 1 else f"{v.numerator}s"


def _fcpxml(project: str, items: list[dict]) -> str:
    sel = [i for i in items if i["category"] == "select"]
    seq_frame = _frame(sel[0]["fps"]) if sel else Fraction(1, 24)
    formats, assets, clips = {}, [], []
    offset = 0
    for n, i in enumerate(sel, 1):
        frame = _frame(i["fps"])
        key = (i["width"], i["height"], frame)
        if key not in formats:
            formats[key] = f"r{len(formats) + 1}"
        frames = max(1, round(i["duration"] / frame))
        seq_frames = max(1, round(frames * frame / seq_frame))
        assets.append(
            f'    <asset id="a{n}" name={quoteattr(i["name"])} start="0s" duration="{_t(frames, frame)}" '
            f'hasVideo="1" hasAudio="{int(i["has_audio"])}" format="{formats[key]}">\n'
            f'      <media-rep kind="original-media" src={quoteattr(Path(i["path"]).as_uri())}/>\n'
            f'    </asset>')
        clips.append(
            f'          <asset-clip ref="a{n}" name={quoteattr(i["name"])} offset="{_t(offset, seq_frame)}" '
            f'duration="{_t(seq_frames, seq_frame)}" start="0s">\n'
            + "".join(f'            <keyword start="0s" duration="{_t(seq_frames, seq_frame)}" '
                      f'value={quoteattr(k)}/>\n' for k in i["keywords"])
            + (f'            <note>{escape(i["comment"])}</note>\n' if i["comment"] else "")
            + '          </asset-clip>')
        offset += seq_frames
    fmt = "\n".join(f'    <format id="{fid}" frameDuration="{_t(1, fr)}" width="{w}" height="{h}"/>'
                    for (w, h, fr), fid in formats.items())
    seq_fmt = next((fid for (w, h, fr), fid in formats.items() if fr == seq_frame), "r1")
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE fcpxml>
<fcpxml version="1.9">
  <resources>
{fmt}
{chr(10).join(assets)}
  </resources>
  <library>
    <event name={quoteattr(project)}>
      <project name={quoteattr(project + " — SELECTS")}>
        <sequence format="{seq_fmt}" duration="{_t(offset, seq_frame)}" tcStart="0s" tcFormat="NDF">
          <spine>
{chr(10).join(clips)}
          </spine>
        </sequence>
      </project>
    </event>
  </library>
</fcpxml>
"""


# ------------------------------------------------------------------ exportar

def export(proj: Project, include_discard: bool = False, install: bool = False) -> dict:
    out = proj.root / REVIEW_DIR / "davinci"
    out.mkdir(parents=True, exist_ok=True)
    items = _items(proj, include_discard)
    name = proj.meta.get("name") or proj.root.name
    data = {"project": name, "bins": BINS, "items": items}
    script = _SCRIPT.replace("__DATA__", repr(json.dumps(data, ensure_ascii=False)))
    paths = {"script": out / "importar_no_resolve.py", "fcpxml": out / "selects.fcpxml",
             "csv": out / "metadados.csv"}
    paths["script"].write_text(script, encoding="utf-8")
    paths["fcpxml"].write_text(_fcpxml(name, items), encoding="utf-8")
    with paths["csv"].open("w", encoding="utf-8-sig", newline="") as f:  # BOM: o Resolve lê acento
        w = csv.writer(f)
        w.writerow(["File Name", "Clip Directory", "Clip Name", "Comments", "Keywords", "Good Take"])
        for i in items:
            w.writerow([i["file"], i["dir"], i["name"], i["comment"], ", ".join(i["keywords"]),
                        "1" if i["good_take"] else ""])
    result = {k: str(v) for k, v in paths.items()}
    result["clipes"] = len(items)
    result["selects"] = sum(i["category"] == "select" for i in items)
    if install:
        dest = resolve_scripts_dir()
        if dest is None:
            result["instalado"] = None
        else:
            dest.mkdir(parents=True, exist_ok=True)
            safe = re.sub(r'[\\/:*?"<>|]+', "-", name).strip(" .-") or "projeto"  # Windows recusa esses
            target = dest / f"raw-organize {safe}.py"
            shutil.copy2(paths["script"], target)
            result["instalado"] = str(target)
    return result
