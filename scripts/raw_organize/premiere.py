"""Exportação para o Adobe Premiere Pro.

Gera `_REVIEW/premiere/<projeto>.xml` no formato XML do Final Cut Pro 7 (xmeml), que o Premiere importa
sem plugin nem script: File → Import → o XML. Ele vira uma bin do projeto com:
- uma bin por categoria (01 SELECTS, 02 USÁVEIS...), com os clipes já com nome e rótulo de cor;
- descrição (comentário e motivos), log note (categoria e câmera) e "Good" nos selects;
- a sequência "<projeto> — SELECTS".
"""
from __future__ import annotations

import xml.etree.ElementTree as ET
from pathlib import Path, PurePath

from . import timeline
from .project import CATEGORIES, REVIEW_DIR, Project


def _rate(fps: float) -> tuple[int, bool]:
    """(timebase, ntsc) do XML: 23.976 é timebase 24 com NTSC."""
    if not fps:
        return 24, False
    base = round(fps)
    return base, abs(fps - base * 1000 / 1001) < 0.01


def _pathurl(path: PurePath) -> str:
    """O Premiere grava e lê `file://localhost/...` (no Windows, `file://localhost/D:/...`).
    Num NAS do Windows (`\\\\servidor\\pasta`) o endereço já traz o servidor e fica como está."""
    uri = path.as_uri()
    return "file://localhost/" + uri[len("file:///"):] if uri.startswith("file:///") else uri


def _frames(seconds: float, fps: float) -> int:
    return max(1, round(seconds / timeline.frame(fps)))


def _sub(parent: ET.Element, tag: str, text=None, **attrs) -> ET.Element:
    el = ET.SubElement(parent, tag, attrs)
    if text is not None:
        el.text = str(text)
    return el


def _put_rate(parent: ET.Element, fps: float) -> None:
    base, ntsc = _rate(fps)
    rate = _sub(parent, "rate")
    _sub(rate, "timebase", base)
    _sub(rate, "ntsc", "TRUE" if ntsc else "FALSE")


class _Writer:
    """Monta o xmeml. Cada arquivo é descrito por inteiro uma vez; depois só citado pelo id."""

    def __init__(self) -> None:
        self._described: set[str] = set()

    def file(self, parent: ET.Element, n: int, item: dict) -> None:
        fid = f"file-{n}"
        f = _sub(parent, "file", id=fid)
        if fid in self._described:
            return
        self._described.add(fid)
        _sub(f, "name", item["file"])
        _sub(f, "pathurl", _pathurl(Path(item["path"])))
        _put_rate(f, item["fps"])
        _sub(f, "duration", _frames(item["duration"], item["fps"]))
        media = _sub(f, "media")
        if item["category"] != "audio":
            chars = _sub(_sub(media, "video"), "samplecharacteristics")
            _sub(chars, "width", item["width"])
            _sub(chars, "height", item["height"])
        if item["has_audio"]:
            audio = _sub(media, "audio")
            chars = _sub(audio, "samplecharacteristics")
            _sub(chars, "depth", 16)
            _sub(chars, "samplerate", 48000)
            _sub(audio, "channelcount", 2)

    def master_clip(self, parent: ET.Element, n: int, item: dict) -> None:
        clip = _sub(parent, "clip", id=f"masterclip-{n}")
        _sub(clip, "masterclipid", f"masterclip-{n}")
        _sub(clip, "ismasterclip", "TRUE")
        _sub(clip, "name", item["name"])
        _sub(clip, "duration", _frames(item["duration"], item["fps"]))
        _put_rate(clip, item["fps"])
        media = _sub(clip, "media")
        kinds = (["video"] if item["category"] != "audio" else []) + (["audio"] if item["has_audio"] else [])
        for kind in kinds:
            ci = _sub(_sub(_sub(media, kind), "track"), "clipitem", id=f"clipitem-{n}-{kind}")
            _sub(ci, "masterclipid", f"masterclip-{n}")
            _sub(ci, "name", item["name"])
            _put_rate(ci, item["fps"])
            self.file(ci, n, item)
            if kind == "audio":
                src = _sub(ci, "sourcetrack")
                _sub(src, "mediatype", "audio")
                _sub(src, "trackindex", 1)
        _put_metadata(clip, item)


def _put_metadata(parent: ET.Element, item: dict) -> None:
    log = _sub(parent, "logginginfo")
    _sub(log, "description", item["comment"])
    _sub(log, "lognote", ", ".join(item["keywords"]))
    _sub(log, "good", "TRUE" if item["good_take"] else "FALSE")
    _sub(_sub(parent, "labels"), "label2", CATEGORIES[item["category"]].premiere_label)


def _sequence(parent: ET.Element, writer: _Writer, project: str, selects: list[tuple[int, dict]]) -> None:
    seq_fps = selects[0][1]["fps"] if selects else 24
    first = selects[0][1] if selects else {"width": 1920, "height": 1080}
    seq = _sub(parent, "sequence", id="sequence-1")
    _sub(seq, "name", f"{project} — SELECTS")
    duration = _sub(seq, "duration")
    _put_rate(seq, seq_fps)
    media = _sub(seq, "media")
    video = _sub(media, "video")
    chars = _sub(_sub(video, "format"), "samplecharacteristics")
    _put_rate(chars, seq_fps)
    _sub(chars, "width", first["width"])
    _sub(chars, "height", first["height"])
    tracks = {"video": _sub(video, "track")}
    if any(i["has_audio"] for _, i in selects):
        tracks["audio"] = _sub(_sub(media, "audio"), "track")
    offset = 0
    for n, item in selects:
        length = max(1, round(item["duration"] / timeline.frame(seq_fps)))
        for kind, track in tracks.items():
            if kind == "audio" and not item["has_audio"]:
                continue
            ci = _sub(track, "clipitem", id=f"seq-{n}-{kind}")
            _sub(ci, "masterclipid", f"masterclip-{n}")
            _sub(ci, "name", item["name"])
            _sub(ci, "enabled", "TRUE")
            _sub(ci, "duration", length)
            _put_rate(ci, seq_fps)
            _sub(ci, "start", offset)
            _sub(ci, "end", offset + length)
            _sub(ci, "in", 0)
            _sub(ci, "out", length)
            writer.file(ci, n, item)
            if kind == "audio":
                src = _sub(ci, "sourcetrack")
                _sub(src, "mediatype", "audio")
                _sub(src, "trackindex", 1)
            else:
                _put_metadata(ci, item)
        offset += length
    duration.text = str(offset)


def export(proj: Project, include_discard: bool = False) -> dict:
    out = proj.root / REVIEW_DIR / "premiere"
    out.mkdir(parents=True, exist_ok=True)
    items = list(enumerate(timeline.items(proj, include_discard), 1))
    name = proj.meta.get("name") or proj.root.name

    root = ET.Element("xmeml", version="4")
    project = _sub(root, "project")
    _sub(project, "name", name)
    children = _sub(project, "children")
    writer = _Writer()
    for key, cat in CATEGORIES.items():
        in_bin = [(n, i) for n, i in items if i["category"] == key]
        if not in_bin or not cat.bin:
            continue
        b = _sub(children, "bin")
        _sub(b, "name", cat.bin)
        clips = _sub(b, "children")
        for n, item in in_bin:
            writer.master_clip(clips, n, item)
    selects = [(n, i) for n, i in items if i["category"] == "select"]
    _sequence(children, writer, name, selects)

    ET.indent(root)
    path = out / f"{timeline.safe_name(name)}.xml"  # o Premiere dá à bin importada o nome do arquivo
    path.write_text('<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE xmeml>\n'
                    + ET.tostring(root, encoding="unicode") + "\n", encoding="utf-8")
    return {"xml": str(path), "clipes": len(items), "selects": len(selects)}
