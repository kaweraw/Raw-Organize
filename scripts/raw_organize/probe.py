"""Wrappers finos para ffprobe / exiftool."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
from fractions import Fraction
from pathlib import Path


def tool_path(name: str) -> str | None:
    """Acha o executável: primeiro na pasta de RAW_ORGANIZE_FFMPEG_DIR, depois no PATH."""
    custom = os.environ.get("RAW_ORGANIZE_FFMPEG_DIR")
    if custom:
        found = shutil.which(name, path=custom)
        if found:
            return found
    return shutil.which(name)


INSTALL_HINT = ("Instale o FFmpeg (macOS: brew install ffmpeg · Windows: winget install ffmpeg) "
                "ou aponte a pasta dele em RAW_ORGANIZE_FFMPEG_DIR.")


def ffmpeg() -> str:
    found = tool_path("ffmpeg")
    if not found:
        raise RuntimeError("ffmpeg não encontrado. " + INSTALL_HINT)
    return found


def run(cmd: list[str], timeout: int = 600) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout,
                          encoding="utf-8", errors="replace")


def ffprobe(path: Path) -> dict:
    exe = tool_path("ffprobe")
    if not exe:
        raise RuntimeError("ffprobe não encontrado. " + INSTALL_HINT)
    res = run([
        exe, "-v", "error", "-print_format", "json",
        "-show_format", "-show_streams", str(path),
    ])
    if res.returncode != 0:
        return {"error": res.stderr.strip()[:500]}
    try:
        return json.loads(res.stdout or "{}")
    except json.JSONDecodeError:
        return {"error": "saída inválida do ffprobe"}


def exiftool(path: Path) -> dict | None:
    """Metadados ricos (make/model de Fuji, Canon etc.). Opcional."""
    exe = tool_path("exiftool")
    if not exe:
        return None
    res = run([exe, "-json", "-n", "-G0", "-api", "largefilesupport=1", str(path)], timeout=120)
    if res.returncode != 0:
        return None
    try:
        data = json.loads(res.stdout)
        return data[0] if data else None
    except (json.JSONDecodeError, IndexError):
        return None


def _fps(rate: str | None) -> float | None:
    if not rate or rate in ("0/0", "0"):
        return None
    try:
        return round(float(Fraction(rate)), 3)
    except (ValueError, ZeroDivisionError):
        return None


def _bit_depth(stream: dict) -> int | None:
    raw = stream.get("bits_per_raw_sample")
    if raw and str(raw).isdigit():
        return int(raw)
    pix = stream.get("pix_fmt") or ""
    for depth in (16, 12, 10):
        if f"{depth}le" in pix or f"{depth}be" in pix or pix.endswith(f"p{depth}"):
            return depth
    return 8 if pix else None


def summarize(probe: dict) -> dict:
    """Extrai o que importa do JSON do ffprobe."""
    fmt = probe.get("format", {})
    streams = probe.get("streams", [])
    video = next((s for s in streams if s.get("codec_type") == "video"
                  and not s.get("disposition", {}).get("attached_pic")), None)
    audio = [s for s in streams if s.get("codec_type") == "audio"]
    tags = {k.lower(): v for k, v in (fmt.get("tags") or {}).items()}
    if video:
        for k, v in (video.get("tags") or {}).items():
            tags.setdefault(f"video:{k.lower()}", v)
    duration = fmt.get("duration") or (video or {}).get("duration")
    info = {
        "duration": round(float(duration), 3) if duration else None,
        "size": int(fmt["size"]) if fmt.get("size") else None,
        "format": fmt.get("format_name"),
        "has_video": video is not None,
        "has_audio": bool(audio),
        "audio_channels": sum(int(a.get("channels") or 0) for a in audio),
        "tags": tags,
    }
    if video:
        info.update({
            "codec": video.get("codec_name"),
            "profile": video.get("profile"),
            "width": video.get("width"),
            "height": video.get("height"),
            "fps": _fps(video.get("avg_frame_rate")) or _fps(video.get("r_frame_rate")),
            "pix_fmt": video.get("pix_fmt"),
            "bit_depth": _bit_depth(video),
            "color_transfer": video.get("color_transfer"),
            "color_primaries": video.get("color_primaries"),
        })
    info["creation_time"] = tags.get("creation_time") or tags.get("com.apple.quicktime.creationdate") \
        or tags.get("video:creation_time")
    return info
