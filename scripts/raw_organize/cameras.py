"""Detecção de câmera: Sony (FX30, linha A7, FX3...), Fujifilm, Canon, Panasonic, DJI, GoPro, iPhone etc.

Ordem de confiança:
  1. XML sidecar da Sony (C0001M01.XML) -> modelo exato, gamma (S-Log3), slow motion
  2. exiftool (Make/Model)                -> exato quando disponível
  3. tags do ffprobe (com.apple.quicktime.model, encoder, handler) -> bom
  4. heurística de nome/pasta (PRIVATE/M4ROOT, DSCF*.MOV, GX01*.MP4) -> palpite
"""
from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from pathlib import Path

# Sony: código interno -> (rótulo curto, nome bonito, família)
SONY_MODELS = {
    "ILME-FX30": ("FX30", "Sony FX30", "Sony Cinema Line"),
    "ILME-FX3": ("FX3", "Sony FX3", "Sony Cinema Line"),
    "ILME-FX3A": ("FX3", "Sony FX3", "Sony Cinema Line"),
    "ILME-FX6": ("FX6", "Sony FX6", "Sony Cinema Line"),
    "ILME-FX6V": ("FX6", "Sony FX6", "Sony Cinema Line"),
    "ILME-FR7": ("FR7", "Sony FR7", "Sony Cinema Line"),
    "ILCE-7M3": ("A7III", "Sony A7 III", "Sony Alpha A7"),
    "ILCE-7M4": ("A7IV", "Sony A7 IV", "Sony Alpha A7"),
    "ILCE-7M5": ("A7V", "Sony A7 V", "Sony Alpha A7"),
    "ILCE-7SM2": ("A7SII", "Sony A7S II", "Sony Alpha A7"),
    "ILCE-7SM3": ("A7SIII", "Sony A7S III", "Sony Alpha A7"),
    "ILCE-7RM3": ("A7RIII", "Sony A7R III", "Sony Alpha A7"),
    "ILCE-7RM3A": ("A7RIII", "Sony A7R III", "Sony Alpha A7"),
    "ILCE-7RM4": ("A7RIV", "Sony A7R IV", "Sony Alpha A7"),
    "ILCE-7RM4A": ("A7RIV", "Sony A7R IV", "Sony Alpha A7"),
    "ILCE-7RM5": ("A7RV", "Sony A7R V", "Sony Alpha A7"),
    "ILCE-7C": ("A7C", "Sony A7C", "Sony Alpha A7"),
    "ILCE-7CM2": ("A7CII", "Sony A7C II", "Sony Alpha A7"),
    "ILCE-7CR": ("A7CR", "Sony A7CR", "Sony Alpha A7"),
    "ILCE-1": ("A1", "Sony A1", "Sony Alpha"),
    "ILCE-1M2": ("A1II", "Sony A1 II", "Sony Alpha"),
    "ILCE-9M3": ("A9III", "Sony A9 III", "Sony Alpha"),
    "ILCE-6400": ("A6400", "Sony A6400", "Sony Alpha APS-C"),
    "ILCE-6600": ("A6600", "Sony A6600", "Sony Alpha APS-C"),
    "ILCE-6700": ("A6700", "Sony A6700", "Sony Alpha APS-C"),
    "ZV-E1": ("ZVE1", "Sony ZV-E1", "Sony ZV"),
    "ZV-E10": ("ZVE10", "Sony ZV-E10", "Sony ZV"),
    "ZV-E10M2": ("ZVE10II", "Sony ZV-E10 II", "Sony ZV"),
    "ZV-1": ("ZV1", "Sony ZV-1", "Sony ZV"),
}

MAKE_ALIASES = {
    "sony": "Sony",
    "fujifilm": "Fujifilm", "fuji": "Fujifilm",
    "canon": "Canon",
    "panasonic": "Panasonic",
    "nikon": "Nikon",
    "dji": "DJI",
    "gopro": "GoPro",
    "apple": "Apple",
    "blackmagic": "Blackmagic", "blackmagic design": "Blackmagic",
    "samsung": "Samsung",
    "insta360": "Insta360",
}

LOG_HINTS = {
    "s-log3": "S-Log3", "slog3": "S-Log3", "s-log2": "S-Log2",
    "f-log2": "F-Log2", "f-log": "F-Log", "flog": "F-Log",
    "c-log3": "C-Log3", "c-log": "C-Log", "v-log": "V-Log", "d-log": "D-Log",
    "n-log": "N-Log", "hlg": "HLG", "arib-std-b67": "HLG",
}


def _strip_ns(tag: str) -> str:
    return tag.split("}", 1)[-1]


def parse_sony_xml(path: Path) -> dict:
    """Lê o XML NonRealTimeMeta gravado pelas câmeras Sony ao lado de cada clipe."""
    out: dict = {}
    try:
        root = ET.parse(path).getroot()
    except (ET.ParseError, OSError):
        return out
    for el in root.iter():
        tag = _strip_ns(el.tag)
        a = el.attrib
        if tag == "Device":
            out["make"] = a.get("manufacturer")
            out["model_code"] = a.get("modelName")
            out["serial"] = a.get("serialNo")
        elif tag == "VideoFrame":
            out["capture_fps"] = a.get("captureFps")
            out["format_fps"] = a.get("formatFps")
            out["video_codec"] = a.get("videoCodec")
        elif tag == "CreationDate":
            out["creation_date"] = a.get("value")
        elif tag == "Item" and a.get("name") == "CaptureGammaEquation":
            out["gamma"] = a.get("value")
        elif tag == "Item" and a.get("name") == "CaptureColorPrimaries":
            out["gamut"] = a.get("value")
    return out


def _fps_num(v: str | None) -> float | None:
    if not v:
        return None
    m = re.match(r"([\d.]+)", v)
    return float(m.group(1)) if m else None


def _log_from_text(*texts: str | None) -> str | None:
    blob = " ".join(t for t in texts if t).lower()
    for key, label in LOG_HINTS.items():
        if key in blob:
            return label
    return None


def _norm_make(make: str | None) -> str | None:
    if not make:
        return None
    low = make.strip().lower()
    for k, v in MAKE_ALIASES.items():
        if low.startswith(k):
            return v
    return make.strip()


def _label(make: str | None, model: str | None) -> str:
    """Rótulo curto e seguro para nome de pasta (ex.: FX30, A7IV, XT5, GH6)."""
    if make == "Sony" and model and model.upper() in SONY_MODELS:
        return SONY_MODELS[model.upper()][0]
    base = model or make or "DESCONHECIDA"
    if model:
        base = re.sub(r"^(Canon EOS|EOS|DC-|DMC-|FUJIFILM|Fujifilm)\s*", "", base, flags=re.I)
    return re.sub(r"[^A-Za-z0-9]+", "", base).upper() or "DESCONHECIDA"


def _result(make, model, source, confidence, log=None, extra=None) -> dict:
    make = _norm_make(make)
    model = (model or "").strip() or None
    pretty = model
    family = make
    if make == "Sony" and model and model.upper() in SONY_MODELS:
        _, pretty, family = SONY_MODELS[model.upper()]
    elif make == "Fujifilm":
        family = "Fujifilm X/GFX"
        pretty = f"Fujifilm {model}" if model and not model.lower().startswith("fuji") else model
    elif make and model and not model.lower().startswith(make.lower()):
        pretty = f"{make} {model}"
    res = {
        "make": make,
        "model": model,
        "name": pretty or make or "Desconhecida",
        "family": family,
        "label": _label(make, model),
        "source": source,
        "confidence": confidence,
        "log_profile": log,
    }
    if extra:
        res.update(extra)
    return res


def _from_path(path: Path) -> tuple[str | None, str | None]:
    parts = [p.upper() for p in path.parts]
    name = path.name.upper()
    joined = "/".join(parts)
    if "M4ROOT" in parts or "XDROOT" in parts or re.match(r"^C\d{4}\.MP4$", name):
        return "Sony", None
    if re.match(r"^DSCF\d{4}\.(MOV|MP4|RAF|JPG)$", name) or "_FUJI" in joined:
        return "Fujifilm", None
    if re.match(r"^(MVI|IMG)_\d{4}\.(MP4|MOV|CR3)$", name) and "CANON" in joined:
        return "Canon", None
    if re.match(r"^MVI_\d{4}\.MP4$", name) or re.match(r"^[A-Z]\d{3}C\d{3}", name):
        return "Canon", None
    if re.match(r"^P\d{7}\.(MOV|MP4|RW2)$", name) or "_PANA" in joined:
        return "Panasonic", None
    if re.match(r"^G[XHLO](\d{6}|PR\d{4})\.(MP4|LRV|THM)$", name) or name.startswith("GOPR"):
        return "GoPro", None
    if name.startswith("DJI_"):
        return "DJI", None
    if path.suffix.upper() == ".BRAW":
        return "Blackmagic", None
    if path.suffix.upper() == ".R3D":
        return "RED", None
    if path.suffix.upper() in (".INSV", ".INSP"):
        return "Insta360", None
    return None, None


def looks_like_camera_name(path: str) -> bool:
    """Nome no padrão de câmera (C0001, DSCF0001, DJI_0001, IMG_1234, GX010001...)."""
    return _from_path(Path(path))[0] is not None or bool(
        re.match(r"^(IMG|VID|MVI|PXL)_\d{3,}", Path(path).name, re.I))


def _ffdb_model(name: str) -> str | None:
    """FFDB_X_H2S_0001.db -> X-H2S · FFDB_X_T5_0001.db -> X-T5 · FFDB_GFX100S_0001.db -> GFX100S."""
    tokens = Path(name).stem.split("_")[1:]
    if not tokens:
        return None
    if tokens[0] in ("X", "GFX") and len(tokens) >= 2:
        return f"{tokens[0]}-{tokens[1]}" if tokens[0] == "X" else f"GFX{tokens[1]}"
    return tokens[0]


def card_hint(start: Path, max_up: int = 6) -> dict | None:
    """Procura pistas do cartão acima de um arquivo/pasta (ex.: Fuji grava FFDB/FFDB_<MODELO>_*.db)."""
    d = Path(start)
    for _ in range(max_up):
        ffdb = d / "FFDB"
        if ffdb.is_dir():
            for db in sorted(ffdb.glob("FFDB_*.db")):
                model = _ffdb_model(db.name)
                if model:
                    return {"make": "Fujifilm", "model": model, "source": "cartão (FFDB)"}
        if d.parent == d:
            break
        d = d.parent
    return None


def detect(path: Path, info: dict, exif: dict | None = None, sony_xml: dict | None = None,
           hint: dict | None = None) -> dict:
    tags = info.get("tags") or {}
    transfer = info.get("color_transfer")

    # 1. Sony XML
    if sony_xml and sony_xml.get("model_code"):
        cap, fmt = _fps_num(sony_xml.get("capture_fps")), _fps_num(sony_xml.get("format_fps"))
        extra = {"gamut": sony_xml.get("gamut")}
        if cap and fmt and cap > fmt * 1.5:
            extra["slow_motion"] = f"{sony_xml['capture_fps']} -> {sony_xml['format_fps']}"
        log = _log_from_text(sony_xml.get("gamma"), transfer)
        return _result(sony_xml.get("make") or "Sony", sony_xml["model_code"], "sony-xml", "alta", log, extra)

    # 2. exiftool
    if exif:
        def g(*keys):
            for k in keys:
                for ek, ev in exif.items():
                    if ek.split(":")[-1] == k and ev not in (None, ""):
                        return str(ev)
            return None
        make = g("Make", "DeviceManufacturer", "Manufacturer")
        model = g("Model", "DeviceModelName", "CameraModelName")
        if make or model:
            log = _log_from_text(g("PictureProfile", "GammaCurve", "FilmMode", "VideoGamma"), transfer)
            return _result(make or "", model, "exiftool", "alta", log)

    # 3. tags do ffprobe
    make = tags.get("com.apple.quicktime.make") or tags.get("make") or tags.get("video:make")
    model = tags.get("com.apple.quicktime.model") or tags.get("model") or tags.get("video:model")
    handler = " ".join(str(v) for k, v in tags.items() if "handler" in k or "encoder" in k)
    if not make and "gopro" in handler.lower():
        make = "GoPro"
    if not make and "dji" in handler.lower():
        make = "DJI"
    if make or model:
        log = _log_from_text(handler, transfer)
        return _result(make or "", model, "ffprobe", "média", log)

    # 4. pista do cartão (FFDB da Fuji), guardada na importação ou achada acima do arquivo
    if hint and hint.get("make"):
        return _result(hint["make"], hint.get("model"), hint.get("source", "cartão"), "média",
                       _log_from_text(transfer))

    # 5. heurística de nome / estrutura do cartão
    make, model = _from_path(path)
    if make:
        return _result(make, model, "nome/pasta", "baixa", _log_from_text(transfer))
    return _result(None, None, "nenhuma", "nenhuma", _log_from_text(transfer))
