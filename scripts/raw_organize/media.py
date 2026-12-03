"""Classificação de arquivos de mídia e associação de sidecars."""
from __future__ import annotations

import re
from pathlib import Path

VIDEO_EXT = {
    ".mp4", ".mov", ".mxf", ".mts", ".m2ts", ".avi", ".mkv", ".m4v",
    ".braw", ".r3d", ".insv", ".360", ".crm",
}
AUDIO_EXT = {".wav", ".bwf", ".mp3", ".aac", ".m4a", ".flac", ".aif", ".aiff"}
PHOTO_EXT = {
    ".jpg", ".jpeg", ".heic", ".heif", ".png", ".tif", ".tiff",
    ".arw", ".raf", ".cr2", ".cr3", ".nef", ".dng", ".rw2", ".orf",
}
SIDECAR_EXT = {".xml", ".thm", ".lrv", ".srt", ".xmp", ".lrf", ".bim", ".cpi"}
ARCHIVE_EXT = {".zip", ".rar", ".7z"}
JUNK_NAMES = {".ds_store", "thumbs.db", "desktop.ini", ".spotlight-v100", ".trashes", ".fseventsd"}

# Pastas que o próprio plugin gerencia e que nunca devem ser varridas como mídia nova.
MANAGED_DIRS = {".raw-organize", "_REVIEW", ".git"}


def classify(path: Path) -> str:
    """Retorna: video | audio | photo | sidecar | archive | junk | other."""
    name = path.name
    low = name.lower()
    if low in JUNK_NAMES or name.startswith("._"):
        return "junk"
    ext = path.suffix.lower()
    if ext in VIDEO_EXT:
        return "video"
    if ext in AUDIO_EXT:
        return "audio"
    if ext in PHOTO_EXT:
        return "photo"
    if ext in SIDECAR_EXT:
        return "sidecar"
    if ext in ARCHIVE_EXT:
        return "archive"
    return "other"


def walk(root: Path, skip_dirs: set[str] | None = None) -> list[Path]:
    """Lista arquivos recursivamente, pulando pastas gerenciadas e lixo do sistema."""
    skip = MANAGED_DIRS | (skip_dirs or set())
    out: list[Path] = []
    for p in sorted(root.rglob("*")):
        rel_parts = p.relative_to(root).parts
        if any(part in skip for part in rel_parts[:-1]) or (p.is_dir() and p.name in skip):
            continue
        if any(part.lower() in JUNK_NAMES for part in rel_parts[:-1]):
            continue
        if p.is_file() and not p.is_symlink():
            out.append(p)
    return out


_SONY_XML = re.compile(r"^(?P<stem>.+)M\d{2}$", re.IGNORECASE)
_GOPRO = re.compile(r"^G[XHL](?P<rest>\d{6})$", re.IGNORECASE)


def sidecar_key(path: Path) -> str:
    """Chave que liga um sidecar ao seu clipe (ex.: C0001M01.XML -> C0001)."""
    stem = path.stem
    if path.suffix.lower() == ".xml":
        m = _SONY_XML.match(stem)
        if m:
            return m.group("stem").upper()
    m = _GOPRO.match(stem)
    if m:  # GX010001.MP4 / GL010001.LRV / GX010001.THM
        return "GOPRO" + m.group("rest")
    return stem.upper()


def group_sidecars(files: list[Path]) -> tuple[dict[Path, list[Path]], list[Path]]:
    """Associa sidecars aos clipes de vídeo na mesma pasta.

    Retorna ({video: [sidecars]}, sidecars_orfaos).
    """
    by_dir_key: dict[tuple[Path, str], Path] = {}
    for f in files:
        if classify(f) == "video":
            by_dir_key[(f.parent, sidecar_key(f))] = f
    groups: dict[Path, list[Path]] = {v: [] for v in by_dir_key.values()}
    orphans: list[Path] = []
    for f in files:
        if classify(f) != "sidecar":
            continue
        video = by_dir_key.get((f.parent, sidecar_key(f)))
        if video is None:
            orphans.append(f)
        else:
            groups[video].append(f)
    return groups, orphans


def sony_xml_for(video: Path, sidecars: list[Path]) -> Path | None:
    for s in sidecars:
        if s.suffix.lower() == ".xml":
            return s
    return None
