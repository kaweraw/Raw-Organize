"""Catálogo do projeto: registra os arquivos, analisa cada um e dá a nota.

Daqui sai o `analisar`: acha arquivos novos, mede (ffprobe/FFmpeg), detecta a câmera, acha duplicados e
cópias, e recalcula notas e categorias. Nada aqui move arquivo: isso é com o `ops`.
"""
from __future__ import annotations

import hashlib
import re
import statistics
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path
from typing import NamedTuple

from . import analyze, cameras, media, ops, probe
from .project import INBOX, REVIEW_DIR, Project, camera_label, new_op_id, now_iso


def _clip_id(rel: str, size: int) -> str:
    return hashlib.sha1(f"{rel}|{size}".encode()).hexdigest()[:10]


def discover(proj: Project) -> int:
    """Registra arquivos novos encontrados no projeto. Retorna quantos entraram."""
    files = media.walk(proj.root)
    inbox = proj.root / INBOX  # o que você importou é para organizar, inclusive documentos
    groups, _ = media.group_sidecars(files)
    known = {c["path"] for c in proj.clips.values()}
    known |= {s for c in proj.clips.values() for s in c.get("sidecars", [])}
    attached = {s for sc in groups.values() for s in sc}
    added = 0
    for f in files:
        rel = proj.rel(f)
        kind = media.classify(f)
        if rel in known or kind == "junk" or f in attached:
            continue
        if inbox not in f.parents and media.is_work_file(f, proj.root):
            continue
        size = f.stat().st_size
        cid = _clip_id(rel, size)
        proj.clips[cid] = {
            "id": cid, "path": rel, "original_name": f.name, "kind": kind, "size": size,
            "sidecars": [proj.rel(s) for s in groups.get(f, [])],
            "added_at": now_iso(),
        }
        added += 1
    return added


def _hint_for(proj: Project, clip: dict) -> dict | None:
    for src in (proj.meta.get("sources") or {}).values():
        if clip["path"].startswith(f"{INBOX}/{src['label']}/") and src.get("camera_hint"):
            return src["camera_hint"]
    return cameras.card_hint(proj.abs(clip["path"]).parent)


def _analyze_one(proj: Project, clip: dict, sheets: bool) -> dict:
    path = proj.abs(clip["path"])
    kind = clip["kind"]
    if kind not in ("video", "audio", "photo"):
        return clip
    info = probe.summarize(probe.ffprobe(path)) if kind != "photo" else {"tags": {}}
    exif = probe.exiftool(path) if kind in ("video", "photo") else None
    xml_rel = next((s for s in clip.get("sidecars", []) if s.lower().endswith(".xml")), None)
    sony = cameras.parse_sony_xml(proj.abs(xml_rel)) if xml_rel else None
    clip.update({k: info.get(k) for k in ("duration", "codec", "width", "height", "fps", "bit_depth",
                                          "pix_fmt", "color_transfer", "has_audio", "audio_channels")
                 if info.get(k) is not None})
    created = (sony or {}).get("creation_date") or info.get("creation_time")
    if not analyze.parse_time(created):
        created = datetime.fromtimestamp(path.stat().st_mtime).replace(microsecond=0).isoformat()
    clip["created_at"] = created
    if kind in ("video", "photo"):
        clip["camera"] = cameras.detect(path, info, exif, sony, _hint_for(proj, clip))
    metrics: dict = {}
    if kind == "video" and info.get("has_video"):
        metrics.update(analyze.measure_video(path, info.get("duration")))
        clip["frame_hashes"] = analyze.frame_hashes(path, info.get("duration"))
        if sheets:
            sheet = proj.root / REVIEW_DIR / "folhas" / f"{clip['id']}.jpg"
            if analyze.contact_sheet(path, info.get("duration"), sheet):
                clip["contact_sheet"] = proj.rel(sheet)
    if info.get("has_audio"):
        metrics.update(analyze.measure_audio(path, info.get("duration")))
    if metrics:
        clip["metrics"] = metrics
    clip["analyzed_at"] = now_iso()
    return clip


def _analyze_safe(proj: Project, clip: dict, sheets: bool) -> None:
    """Um arquivo com problema não derruba a análise dos outros; fica anotado e é tentado de novo."""
    try:
        _analyze_one(proj, clip, sheets)
        clip.pop("analysis_error", None)
    except Exception as e:  # noqa: BLE001 — qualquer falha num clipe vira anotação, não aborta o lote
        clip["analysis_error"] = f"{type(e).__name__}: {e}"[:300]


_DUP_MARK = re.compile(r"(\(\d+\)|\bcopy\b|\bc[oó]pia\b)", re.IGNORECASE)
_COLLISION = re.compile(r"_\d+$")  # sufixo que nós mesmos pomos numa colisão de nome


def find_duplicates(proj: Project) -> int:
    """Mesmo conteúdo byte a byte (hash), não importa o nome. O 'original' é o nome sem (1)/copy."""
    clips = [c for c in proj.clips.values() if c["kind"] != "sidecar" and proj.abs(c["path"]).exists()]
    for c in clips:
        c.pop("duplicate_of", None)
    by_size: dict[int, list[dict]] = {}
    for c in clips:
        if c.get("size"):
            by_size.setdefault(c["size"], []).append(c)
    found = 0
    for group in by_size.values():
        if len(group) < 2:
            continue
        by_hash: dict[str, list[dict]] = {}
        for c in group:
            if c.get("hash_size") != c["size"] or not c.get("hash"):
                c["hash"], c["hash_size"] = ops.file_hash(proj.abs(c["path"])), c["size"]
            by_hash.setdefault(c["hash"], []).append(c)
        for same in by_hash.values():
            if len(same) < 2:
                continue
            stems = {Path(c["path"]).stem.lower() for c in same}

            def marked(c: dict) -> bool:
                stem = Path(c["path"]).stem
                base = _COLLISION.sub("", stem)
                return bool(_DUP_MARK.search(stem)) or (base != stem and base.lower() in stems)

            keeper = min(same, key=lambda c: (marked(c), not cameras.looks_like_camera_name(c["path"]),
                                              len(Path(c["path"]).name), c["path"]))
            for c in same:
                if c is not keeper:
                    c["duplicate_of"] = keeper["id"]
                    found += 1
    return found


def dynamic_range(clip: dict) -> str:
    t = (clip.get("color_transfer") or "").lower()
    return "HDR (HLG)" if t == "arib-std-b67" else "HDR (PQ)" if t == "smpte2084" else "SDR"


_EXPORT_HINT = re.compile(r"(download|export|sdr|rec ?709|convert|whatsapp|copy|c[oó]pia|proxy)", re.I)


class _VersionFacts(NamedTuple):
    """O que distingue duas versões do mesmo take (calculado uma vez por clipe)."""
    dynamic_range: str
    spec: tuple
    quality: float       # pixels por segundo: a versão maior é a original
    export_name: bool    # nome com cara de exportação (download, sdr, whatsapp...)

    @classmethod
    def of(cls, c: dict) -> "_VersionFacts":
        dr = dynamic_range(c)
        return cls(dr, (c.get("width"), c.get("height"), round(c.get("fps") or 0), dr),
                   (c.get("width") or 0) * (c.get("height") or 0) * (c.get("fps") or 0),
                   bool(_EXPORT_HINT.search(Path(c["path"]).stem)))


def find_copies(proj: Project, max_distance: float = 6) -> int:
    """Mesmo take em outra versão: HDR→SDR, reexportado em outro fps/resolução.

    Exige imagem igual (dHash) + duração quase igual + especificação diferente. Nunca marca dois
    arquivos de câmeras conhecidas e diferentes (isso é multicâmera, não cópia).
    """
    vids = [c for c in proj.clips.values() if c["kind"] == "video" and c.get("frame_hashes")
            and c.get("duration") and not c.get("duplicate_of")]
    for c in vids:
        c.pop("copy_of", None)
        c.pop("copy_reason", None)
    facts = {c["id"]: _VersionFacts.of(c) for c in vids}
    found = 0
    for i, a in enumerate(vids):
        for b in vids[i + 1:]:
            if a.get("copy_of") or b.get("copy_of"):
                continue
            da, db = a["duration"], b["duration"]
            if abs(da - db) > max(0.5, 0.03 * max(da, db)):
                continue
            fa, fb = facts[a["id"]], facts[b["id"]]
            if fa.spec == fb.spec:
                continue
            cam_a, cam_b = a.get("camera") or {}, b.get("camera") or {}
            if cam_a.get("make") and cam_b.get("make") and \
                    (cam_a.get("make"), cam_a.get("model")) != (cam_b.get("make"), cam_b.get("model")):
                continue
            ta, tb = analyze.parse_time(a.get("created_at")), analyze.parse_time(b.get("created_at"))
            if ta and tb and abs((ta - tb).total_seconds()) <= 60 and not (fa.export_name or fb.export_name):
                continue  # gravados juntos = multicâmera, a não ser que o nome diga que é exportação
            dist = analyze.hash_distance(a["frame_hashes"], b["frame_hashes"])
            if dist is None or dist > max_distance:
                continue
            if fa.dynamic_range != fb.dynamic_range:
                main, copy = (a, b) if fb.dynamic_range == "SDR" else (b, a)
                why = (f"cópia SDR de {Path(main['path']).name} (mesmo take, original em "
                       f"{facts[main['id']].dynamic_range} {main.get('fps') or 0:.0f} fps)")
            else:
                if fa.quality == fb.quality:
                    continue
                main, copy = (a, b) if fa.quality > fb.quality else (b, a)
                why = f"versão reexportada de {Path(main['path']).name} (menor resolução/fps)"
            copy["copy_of"], copy["copy_reason"] = main["id"], why
            found += 1
    return found


def rescore(proj: Project) -> None:
    cfg = proj.meta.get("scoring") or {}
    clips = list(proj.clips.values())
    analyze.mark_take_groups([c for c in clips if not c.get("duplicate_of")], cfg.get("take_gap_s"))
    blur_by_cam: dict[str, list[float]] = {}
    for c in clips:
        m = c.get("metrics") or {}
        if c.get("kind") == "video" and m.get("blur") and analyze.has_usable_image(c, cfg) \
                and not c.get("duplicate_of") and not c.get("copy_of"):
            blur_by_cam.setdefault(camera_label(c), []).append(m["blur"])
    medians = {k: statistics.median(v) for k, v in blur_by_cam.items()}
    for c in clips:
        if c.get("duplicate_of"):
            keeper = proj.clips.get(c["duplicate_of"], {})
            c["rating"] = "duplicado"
            c["reasons"] = [f"idêntico (byte a byte) a {Path(keeper.get('path', '?')).name}"]
            continue
        if c.get("kind") != "video" or "analyzed_at" not in c:
            if c.get("rating") == "duplicado":  # o original sumiu: deixou de ser duplicado
                c.pop("rating")
                c.pop("reasons", None)
            continue
        c["score"], c["reasons"] = analyze.score_clip(
            c, medians.get(camera_label(c)), cfg)
        if c.get("copy_of"):
            c["rating"] = "copia"
            c["reasons"] = [c["copy_reason"]] + c["reasons"]
        elif analyze.is_special(c):
            c["rating"] = "especial"
        else:
            c["rating"] = analyze.rating_for(c["score"], cfg)


def analyze_project(proj: Project, force: bool = False, jobs: int = 4, sheets: bool = True,
                    progress=None) -> dict:
    op_id = new_op_id()
    proj.snapshot(op_id)
    added = discover(proj)
    todo = [c for c in proj.clips.values()
            if c["kind"] in ("video", "audio", "photo") and (force or "analyzed_at" not in c)
            and proj.abs(c["path"]).exists()]
    pool = ThreadPoolExecutor(max_workers=max(1, jobs))
    try:
        futures = [pool.submit(_analyze_safe, proj, c, sheets) for c in todo]
        for done, fut in enumerate(as_completed(futures), 1):
            fut.result()
            if progress:
                progress(done, len(todo))
    except KeyboardInterrupt:  # Ctrl+C: o que já foi analisado fica salvo
        pool.shutdown(wait=False, cancel_futures=True)
        proj.save()
        raise
    pool.shutdown()
    failed = sum(1 for c in todo if c.get("analysis_error"))
    dups = find_duplicates(proj)
    copies = find_copies(proj)
    rescore(proj)
    summary = f"{added} arquivos novos, {len(todo) - failed} analisados"
    if failed:
        summary += f", {failed} com erro (rode de novo para tentar outra vez)"
    if dups:
        summary += f", {dups} duplicados"
    if copies:
        summary += f", {copies} cópias"
    return ops.finish_op(proj, op_id, "analisar", [], summary)


def set_thresholds(proj: Project, select: int | None = None, discard: int | None = None) -> dict:
    """`pontuar`: novos limiares de select/descarte e notas recalculadas. Dá para desfazer."""
    current = {**analyze.SCORING, **(proj.meta.get("scoring") or {})}
    sel = current["select"] if select is None else select
    dis = current["discard"] if discard is None else discard
    if not 0 <= dis <= sel <= 100:
        raise SystemExit(f"limiar sem sentido (select≥{sel}, descarte<{dis}): "
                         "use 0 ≤ descarte ≤ select ≤ 100.")

    def change() -> None:
        sc = proj.meta.setdefault("scoring", {})
        if select is not None:
            sc["select"] = select
        if discard is not None:
            sc["discard"] = discard
        rescore(proj)

    return ops.metadata_op(proj, "pontuar", f"limiares select≥{sel} descarte<{dis}", change)
