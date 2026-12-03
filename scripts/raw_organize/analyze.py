"""Métricas de qualidade com FFmpeg + nota heurística de cada take.

Tudo aqui é heurística da V1: serve para *ordenar* e sugerir, não para decidir sozinho.
Os pesos ficam em SCORING para poderem ser ajustados por projeto.
"""
from __future__ import annotations

import re
import subprocess
import statistics
from datetime import datetime, timedelta
from pathlib import Path

from .probe import ffmpeg, run
from .project import camera_label

SAMPLES = 24          # quadros-chave amostrados por clipe para métricas
SHEET_TILES = (4, 3)  # grade da folha de contato

SCORING = {
    "base": 60,
    "too_short_s": 1.5,      # abaixo disso: disparo acidental
    "short_s": 4.0,
    "good_s": 8.0,           # a partir disso: duração boa para corte
    "black_frame_yavg": 18,  # luma média (0-255) abaixo disso = quadro preto
    "dark_yavg": 35,
    "bright_yavg": 215,
    "clip_yhigh": 252,       # 90º percentil colado no branco = estourado
    "flat_contrast": 35,     # p90-p10 abaixo disso: quase sem conteúdo (lavado, chão, lente tampada)
    "log_flat_contrast": 20,
    "washed_luma": 170,      # imagem clara + contraste baixo = lavada/estourada
    "washed_contrast": 50,
    "low_contrast": 45,
    "good_contrast": 60,
    "log_good_contrast": 35, # log (S-Log3, F-Log) é chapado por natureza
    "slow_fps": 100,
    "audio_clip_db": -0.5,
    "silence_db": -45,
    "take_gap_s": 90,        # takes com menos que isso de intervalo = mesma tentativa
    "black_full_ratio": 0.9, # fração de quadros pretos = tela preta
    "black_some_ratio": 0.3,
    "clipped_ratio": 0.3,    # fração de quadros com altas luzes estouradas
    "blur_very_ratio": 1.6,  # blur / mediana da câmera: bem mais desfocado
    "blur_some_ratio": 1.25,
    "sharp_ratio": 0.8,      # abaixo disso: mais nítido que a média
    # pontos somados à base (negativo derruba, positivo sobe)
    "unreadable_pts": -50,
    "too_short_pts": -50,
    "short_pts": -15,
    "good_duration_pts": 5,
    "black_full_pts": -60,
    "black_some_pts": -20,
    "flat_pts": -45,
    "low_contrast_pts": -10,
    "good_contrast_pts": 5,
    "dark_pts": -15,
    "bright_pts": -15,
    "clipped_pts": -10,
    "no_detail_pts": -20,
    "blur_very_pts": -25,
    "blur_some_pts": -10,
    "sharp_pts": 8,
    "audio_clip_pts": -5,
    "last_attempt_pts": 8,
    "slow_pts": 5,
    "select": 75,
    "discard": 45,
}


def _sel(interval: float) -> str:
    return f"select='isnan(prev_selected_t)+gte(t-prev_selected_t,{interval:.3f})'"


def _skip(duration: float | None) -> list[str]:
    """Em clipes longos decodifica só quadros-chave (rápido); nos curtos, tudo (amostragem precisa)."""
    return ["-skip_frame", "nokey"] if (duration or 0) > 120 else []


def measure_video(path: Path, duration: float | None) -> dict:
    """Amostra quadros-chave e mede nitidez (blurdetect) e exposição (signalstats)."""
    interval = max((duration or 0) / SAMPLES, 0.04)
    vf = f"{_sel(interval)},scale=320:-2,format=yuv420p,blurdetect,signalstats,metadata=mode=print"
    res = run([ffmpeg(), "-hide_banner", "-nostats", "-loglevel", "info", *_skip(duration),
               "-i", str(path), "-an", "-vf", vf, "-f", "null", "-"])
    frames: list[dict] = []
    cur: dict | None = None
    for line in res.stderr.splitlines():
        if "pts_time:" in line and "frame:" in line:
            cur = {}
            frames.append(cur)
            continue
        m = re.search(r"lavfi\.([\w.]+)=(-?[\d.]+)", line)
        if m and cur is not None:
            cur[m.group(1)] = float(m.group(2))
    if not frames:
        return {"frames_sampled": 0, "error": res.stderr.strip().splitlines()[-1:] or ["sem quadros"]}

    yavg = [f.get("signalstats.YAVG", 0.0) for f in frames]
    yhigh = [f.get("signalstats.YHIGH", 0.0) for f in frames]
    ylow = [f.get("signalstats.YLOW", 0.0) for f in frames]
    blur = [f["blur"] for f in frames if "blur" in f]
    black = sum(1 for y in yavg if y < SCORING["black_frame_yavg"])
    lit = [b for b, y in zip(blur, yavg) if y >= SCORING["black_frame_yavg"]] or blur
    return {
        "frames_sampled": len(frames),
        "black_ratio": round(black / len(frames), 3),
        "luma_mean": round(statistics.fmean(yavg), 1),
        "luma_p90_mean": round(statistics.fmean(yhigh), 1),
        "luma_p10_mean": round(statistics.fmean(ylow), 1),
        "clipped_ratio": round(sum(1 for y in yhigh if y >= SCORING["clip_yhigh"]) / len(frames), 3),
        "blur": round(statistics.median(lit), 3) if lit else None,
    }


def measure_audio(path: Path, duration: float | None) -> dict:
    af = f"volumedetect,silencedetect=n={SCORING['silence_db']}dB:d=1"
    res = run([ffmpeg(), "-hide_banner", "-nostats", "-i", str(path), "-vn", "-af", af, "-f", "null", "-"])
    err = res.stderr
    peak = re.search(r"max_volume:\s*(-?[\d.]+|-inf) dB", err)
    mean = re.search(r"mean_volume:\s*(-?[\d.]+|-inf) dB", err)
    silence = sum(float(x) for x in re.findall(r"silence_duration:\s*([\d.]+)", err))
    starts = re.findall(r"silence_start:\s*(-?[\d.]+)", err)
    ends = re.findall(r"silence_end:\s*(-?[\d.]+)", err)
    if duration and len(starts) > len(ends):  # silêncio até o fim do arquivo
        silence += max(duration - float(starts[-1]), 0)

    def _db(m):
        if not m:
            return None
        return -120.0 if m.group(1) == "-inf" else float(m.group(1))
    return {
        "audio_peak_db": _db(peak),
        "audio_mean_db": _db(mean),
        "silence_ratio": round(min(silence / duration, 1.0), 3) if duration else None,
    }


def contact_sheet(path: Path, duration: float | None, out: Path) -> bool:
    """Gera uma folha de contato 4x3 em JPG (o subagente revisor "assiste" o take por ela)."""
    cols, rows = SHEET_TILES
    interval = max((duration or 0) / (cols * rows), 0.04)
    out.parent.mkdir(parents=True, exist_ok=True)
    vf = f"{_sel(interval)},scale=320:-2,tile={cols}x{rows}:padding=4:margin=4"
    res = run([ffmpeg(), "-hide_banner", "-loglevel", "error", "-y", *_skip(duration),
               "-i", str(path), "-an", "-vf", vf, "-frames:v", "1", "-q:v", "4", str(out)])
    return res.returncode == 0 and out.exists()


def parse_time(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
        return dt.replace(tzinfo=None) if dt.tzinfo is None else dt.astimezone().replace(tzinfo=None)
    except ValueError:
        return None


def contrast(metrics: dict) -> float | None:
    hi, lo = metrics.get("luma_p90_mean"), metrics.get("luma_p10_mean")
    return None if hi is None or lo is None else hi - lo


def is_special(clip: dict) -> bool:
    """Resolução de foto (3:2 ou 4:3, grande) + duração exata e curta = modo da câmera, não acidente.

    Ex.: Fuji X-H2S gravando 6240x4160 por exatamente 1,0 s (teste 1).
    """
    w, h, dur = clip.get("width") or 0, clip.get("height") or 0, clip.get("duration") or 0
    if not (w and h and dur) or max(w, h) < 3000:
        return False
    ratio = max(w, h) / min(w, h)
    photo_ratio = 1.45 <= ratio <= 1.55 or 1.30 <= ratio <= 1.37
    return photo_ratio and dur <= 3.05 and abs(dur - round(dur)) < 0.05


def _is_log(clip: dict) -> bool:
    """Perfil log (S-Log3, F-Log...) é chapado por natureza; HLG não conta como log."""
    profile = (clip.get("camera") or {}).get("log_profile")
    return bool(profile) and profile != "HLG"


def _image_state(clip: dict, c: dict) -> tuple[bool, bool, bool]:
    """(lit, flat, washed): a mesma regra para a nota e para a mediana de nitidez."""
    m = clip.get("metrics") or {}
    lit = (m.get("black_ratio") or 0) < c["black_full_ratio"]
    con = contrast(m)
    is_log = _is_log(clip)
    washed = con is not None and (m.get("luma_mean") or 0) > c["washed_luma"] and con < c["washed_contrast"]
    flat = con is not None and lit and (
        con < (c["log_flat_contrast"] if is_log else c["flat_contrast"]) or washed)
    return lit, flat, washed


def has_usable_image(clip: dict, cfg: dict | None = None) -> bool:
    """Tem imagem iluminada e com contraste (entra na comparação de nitidez)."""
    lit, flat, _ = _image_state(clip, {**SCORING, **(cfg or {})})
    return lit and not flat


def score_clip(clip: dict, blur_median: float | None, cfg: dict | None = None) -> tuple[int, list[str]]:
    """Nota 0-100 + motivos legíveis. Só para vídeo.

    Filosofia: a heurística serve para tirar o que é ruim. Para chegar a select, o take precisa de mais
    de um mérito (duração boa, bom contraste, mais nítido, última tentativa, slow real). Quem escolhe os
    melhores de verdade é a revisão visual (subagentes) + você.
    """
    c = {**SCORING, **(cfg or {})}
    m = clip.get("metrics") or {}
    cam = clip.get("camera") or {}
    reasons: list[str] = []
    s = c["base"]
    dur = clip.get("duration") or 0

    if is_special(clip):
        reasons.append(f"resolução de foto ({clip['width']}x{clip['height']}) e duração exata "
                       f"({dur:.1f}s) — parece um modo especial da câmera, revisar à parte")
    elif not dur:
        s += c["unreadable_pts"]; reasons.append("não consegui ler o vídeo (arquivo corrompido ou incompleto?)")
    elif dur < c["too_short_s"]:
        s += c["too_short_pts"]; reasons.append(f"muito curto ({dur:.1f}s) — provável disparo acidental")
    elif dur < c["short_s"]:
        s += c["short_pts"]; reasons.append(f"curto ({dur:.1f}s)")
    elif dur >= c["good_s"]:
        s += c["good_duration_pts"]; reasons.append("duração boa para corte")

    br = m.get("black_ratio") or 0
    if br >= c["black_full_ratio"]:
        s += c["black_full_pts"]; reasons.append("tela preta (tampa da lente / câmera no bolso?)")
    elif br >= c["black_some_ratio"]:
        s += c["black_some_pts"]; reasons.append(f"{int(br * 100)}% de quadros pretos")
    lit, flat, washed = _image_state(clip, c)
    luma = m.get("luma_mean")
    con = contrast(m)
    is_log = _is_log(clip)
    if flat:
        washed = " (imagem lavada/estourada)" if washed else ""
        s += c["flat_pts"]; reasons.append(f"quase sem contraste{washed} — provavelmente sem conteúdo útil")
    elif con is not None and lit:
        if con < c["low_contrast"] and not is_log:
            s += c["low_contrast_pts"]; reasons.append("pouco contraste")
        elif con >= (c["log_good_contrast"] if is_log else c["good_contrast"]):
            s += c["good_contrast_pts"]; reasons.append("exposição e contraste ok")

    if luma is not None and lit and not flat:
        if luma < c["dark_yavg"]:
            s += c["dark_pts"]; reasons.append("subexposto")
        elif luma > c["bright_yavg"]:
            s += c["bright_pts"]; reasons.append("superexposto")
    if (m.get("clipped_ratio") or 0) >= c["clipped_ratio"]:
        s += c["clipped_pts"]; reasons.append("altas luzes estouradas em boa parte do take")

    blur = m.get("blur")
    if lit and not flat:
        if blur is None:
            if m.get("frames_sampled"):  # mediu quadros e não achou borda nenhuma
                s += c["no_detail_pts"]; reasons.append("sem detalhe (nenhuma borda nítida na imagem)")
        elif blur_median:
            rel = blur / blur_median
            if rel >= c["blur_very_ratio"]:
                s += c["blur_very_pts"]; reasons.append("bem mais desfocado que o resto do material")
            elif rel >= c["blur_some_ratio"]:
                s += c["blur_some_pts"]; reasons.append("um pouco mais suave/desfocado que a média")
            elif rel <= c["sharp_ratio"]:
                s += c["sharp_pts"]; reasons.append("mais nítido que a média")

    peak = m.get("audio_peak_db")
    if peak is not None and peak >= c["audio_clip_db"]:
        s += c["audio_clip_pts"]; reasons.append("áudio pode estar clipando")

    if clip.get("last_attempt"):
        s += c["last_attempt_pts"]; reasons.append("última tentativa de uma sequência de takes")
    fps = clip.get("fps") or 0
    if cam.get("slow_motion"):
        s += c["slow_pts"]; reasons.append(f"slow motion ({cam['slow_motion']})")
    elif fps >= c["slow_fps"]:
        s += c["slow_pts"]; reasons.append(f"slow motion real ({fps:.0f} fps)")
    return max(0, min(100, round(s))), reasons


def rating_for(score: int, cfg: dict | None = None) -> str:
    c = {**SCORING, **(cfg or {})}
    if score >= c["select"]:
        return "select"
    if score >= c["discard"]:
        return "usavel"
    return "descarte"


def mark_take_groups(clips: list[dict], gap_s: float | None = None) -> None:
    """Agrupa takes seguidos da mesma câmera (repetições do mesmo plano).

    Editor costuma usar a última tentativa: marcamos ela com last_attempt=True.
    """
    gap = timedelta(seconds=gap_s or SCORING["take_gap_s"])
    by_cam: dict[str, list[dict]] = {}
    for c in clips:
        if c.get("kind") == "video" and parse_time(c.get("created_at")):
            by_cam.setdefault(camera_label(c), []).append(c)
    for cam_clips in by_cam.values():
        cam_clips.sort(key=lambda c: parse_time(c["created_at"]))
        groups: list[list[dict]] = [[cam_clips[0]]] if cam_clips else []
        for prev, cur in zip(cam_clips, cam_clips[1:]):
            end_prev = parse_time(prev["created_at"]) + timedelta(seconds=prev.get("duration") or 0)
            if parse_time(cur["created_at"]) - end_prev <= gap:
                groups[-1].append(cur)
            else:
                groups.append([cur])
        for gi, g in enumerate(groups, 1):
            longest = max((c.get("duration") or 0) for c in g)
            for c in g:
                c["take_group"] = f"{c.get('camera', {}).get('label', '?')}-G{gi:03d}"
                c["last_attempt"] = False
            if len(g) >= 2 and (g[-1].get("duration") or 0) >= 0.5 * longest:
                g[-1]["last_attempt"] = True


def frame_hashes(path: Path, duration: float | None, points=(0.25, 0.5, 0.75)) -> list[str]:
    """dHash de 64 bits em alguns pontos do clipe. Sobrevive a mudança de fps, cor (HDR→SDR) e bitrate.

    Usado para achar o mesmo take reexportado (ex.: IMG_1639.MOV HLG 120 fps e _download.mp4 SDR 30 fps).
    """
    if not duration:
        return []
    out: list[str] = []
    for p in points:
        res = subprocess.run(
            [ffmpeg(), "-hide_banner", "-loglevel", "error", "-ss", f"{duration * p:.3f}", "-i", str(path),
             "-frames:v", "1", "-vf", "scale=9:8:flags=area,format=gray", "-f", "rawvideo", "-"],
            capture_output=True, timeout=120)
        px = res.stdout
        if len(px) < 72:
            continue
        bits = 0
        for row in range(8):
            for col in range(8):
                bits = (bits << 1) | (px[row * 9 + col] > px[row * 9 + col + 1])
        out.append(f"{bits:016x}")
    return out


def hash_distance(a: list[str], b: list[str]) -> float | None:
    """Distância média de Hamming (0 = idêntico, 64 = oposto) entre os dHash de dois clipes."""
    pairs = list(zip(a, b))
    if not pairs:
        return None
    return sum(bin(int(x, 16) ^ int(y, 16)).count("1") for x, y in pairs) / len(pairs)
