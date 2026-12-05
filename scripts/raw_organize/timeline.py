"""O que vai para o editor (DaVinci Resolve, Premiere Pro): quais clipes, em que categoria, e a
duração de um quadro. Cada editor (davinci.py, premiere.py) só escreve no formato dele."""
from __future__ import annotations

import re
from fractions import Fraction

from .project import CATEGORIES, Project, camera_label, rating_of


def category(clip: dict) -> str | None:
    """Categoria no editor. Duplicados (cópia byte a byte) e fotos ficam de fora."""
    if clip.get("kind") == "audio":
        return "audio"
    if clip.get("kind") != "video":
        return None
    rating = rating_of(clip, "usavel")
    return None if rating == "duplicado" else rating


def items(proj: Project, include_discard: bool) -> list[dict]:
    """Clipes que existem no disco, em ordem de gravação, com nome, comentário e palavras-chave."""
    out = []
    for c in sorted(proj.clips.values(), key=lambda c: (c.get("created_at") or "", c["path"])):
        cat = category(c)
        path = proj.abs(c["path"])
        if not cat or (cat == "descarte" and not include_discard) or not path.exists():
            continue
        cam = camera_label(c, "")
        reasons = "; ".join(c.get("reasons", [])[:3])
        comment = " — ".join(x for x in (c.get("comment"), reasons) if x)
        out.append({
            "path": str(path.resolve()), "file": path.name, "dir": str(path.resolve().parent),
            "name": c.get("display_name") or path.stem, "category": cat,
            "comment": comment, "keywords": [x for x in (CATEGORIES[cat].label, cam) if x],
            "good_take": cat == "select", "duration": c.get("duration") or 0,
            "fps": c.get("fps") or 24, "has_audio": bool(c.get("has_audio")) or cat == "audio",
            "width": c.get("width") or 1920, "height": c.get("height") or 1080,
        })
    return out


def frame(fps: float) -> Fraction:
    """Duração de um quadro. 23.976 → 1001/24000."""
    for nominal in (24, 25, 30, 48, 50, 60, 100, 120, 240):
        if abs(fps - nominal * 1000 / 1001) < 0.01:
            return Fraction(1001, nominal * 1000)
    return Fraction(1, round(fps) or 24)


def safe_name(name: str) -> str:
    """Nome de projeto como nome de arquivo (o Windows recusa \\ / : * ? " < > |)."""
    return re.sub(r'[\\/:*?"<>|]+', "-", name).strip(" .-") or "projeto"
