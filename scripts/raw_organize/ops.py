"""Operações que mexem em arquivos: importar, analisar, organizar, nomear, desfazer, avaliar.

Regras de ouro:
- nada é apagado (a única exceção é uma cópia *nossa* que ficou pela metade numa interrupção,
  e só quando o original ainda existe);
- toda movimentação é registrada arquivo por arquivo em `.raw-organize/pendente.jsonl` enquanto
  acontece, e vira uma entrada do journal no fim. Se o processo morrer, o próximo comando recupera.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import signal
import statistics
import subprocess
import sys
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from . import analyze, archives, cameras, media, probe
from .project import BUCKETS, INBOX, REVIEW_DIR, Project, new_op_id, now_iso

PENDING = "pendente.jsonl"
TMP_DIR = "tmp"  # dentro de .raw-organize: extração de .rar/.7z antes de entrar no projeto


# ------------------------------------------------------------------ utilidades

def _hash(path: Path) -> str:
    h = hashlib.blake2b(digest_size=16)
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(8 * 1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _unique(dst: Path, taken: set[Path]) -> Path:
    if dst not in taken and not dst.exists():
        return dst
    i = 2
    while True:
        cand = dst.with_name(f"{dst.stem}_{i}{dst.suffix}")
        if cand not in taken and not cand.exists():
            return cand
        i += 1


def _same_file(a: Path, b: Path) -> bool:
    """Mesmo tamanho e mesma data de modificação (copy2 preserva): cópia já feita, pode pular."""
    try:
        sa, sb = a.stat(), b.stat()
    except OSError:
        return False
    return sa.st_size == sb.st_size and int(sa.st_mtime) == int(sb.st_mtime)


def _stamp(path: Path) -> list[int] | None:
    """Tamanho e data do arquivo: o desfazer confere se o compactado de origem ainda é o mesmo."""
    try:
        st = path.stat()
    except OSError:
        return None
    return [st.st_size, int(st.st_mtime)]


def _zip_members(zf: zipfile.ZipFile, dest: Path):
    """Itera os membros válidos de um zip, bloqueando caminhos que escapam da pasta (zip slip)."""
    dest = dest.resolve()
    for info in zf.infolist():
        name = info.filename
        if name.startswith("__MACOSX/") or Path(name).name.startswith("._") or info.is_dir():
            continue
        target = (dest / name).resolve()
        if dest not in target.parents:
            raise ValueError(f"Caminho suspeito dentro do zip, abortado: {name}")
        yield info, target


def _write_member(zf: zipfile.ZipFile, info: zipfile.ZipInfo, target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    with zf.open(info) as src, target.open("wb") as dst:
        shutil.copyfileobj(src, dst, 8 * 1024 * 1024)
    try:  # a data de gravação vira a data do arquivo (grupos de take, pastas por data)
        ts = time.mktime(info.date_time + (0, 0, -1))
        os.utime(target, (ts, ts))
    except (OverflowError, ValueError, OSError):
        pass


def safe_extract(zip_path: Path, dest: Path) -> list[Path]:
    """Extrai um .zip inteiro com proteção contra zip slip (uso avulso)."""
    out = []
    with zipfile.ZipFile(zip_path) as zf:
        for info, target in list(_zip_members(zf, dest)):
            _write_member(zf, info, target)
            out.append(target)
    return out


def _remove_empty_dirs(root: Path, stop: Path) -> None:
    if not root.exists() or not root.is_dir():
        return
    dirs = [p for p in root.rglob("*") if p.is_dir()] + [root]
    for d in sorted(dirs, key=lambda p: len(p.parts), reverse=True):
        for junk in d.iterdir():
            if junk.is_file() and media.classify(junk) == "junk":
                junk.unlink()
        if d != stop and not any(d.iterdir()):
            d.rmdir()


def _prune_up(start: Path, stop: Path) -> None:
    """Remove pastas vazias de `start` para cima, sem passar de `stop`."""
    d = start
    while d != stop and stop in d.parents:
        if d.exists():
            _remove_empty_dirs(d, stop)
            if d.exists():
                break
        d = d.parent


def _finish_op(proj: Project, op_id: str, kind: str, actions: list[dict], summary: str,
               partial: bool = False) -> dict:
    entry = {"id": op_id, "ts": now_iso(), "kind": kind, "summary": summary,
             "actions": actions, "undone": False}
    if partial:
        entry["partial"] = True
    proj.append_journal(entry)
    proj.save()
    proj.write_memory()
    return entry


# ------------------------------------------------------------------ registro por arquivo

def _cleanup_incomplete(proj: Project, action: dict) -> bool:
    """Trata a ação que estava no meio quando o processo parou. Retorna True se ela terminou."""
    src, dst = proj.abs(action["src"]), proj.abs(action["dst"])
    if action["type"] == "move" and dst.exists() and not src.exists():
        return True  # renomeação atômica chegou a acontecer
    if dst.exists() and src.exists() and action["type"] in ("copy", "move", "extract"):
        dst.unlink()  # cópia nossa pela metade; o original continua no lugar
        _prune_up(dst.parent, proj.root)
    return False


class Recorder:
    """Grava cada ação antes e depois de executar. Base do desfazer e da recuperação de interrupções."""

    def __init__(self, proj: Project, kind: str):
        recover_pending(proj)
        self.proj, self.kind = proj, kind
        self.id = new_op_id()
        self.actions: list[dict] = []
        self.inflight: dict | None = None
        self.finished = False
        proj.snapshot(self.id)
        self.path = proj.state / PENDING
        self.f = self.path.open("a", encoding="utf-8")
        self._write({"op": self.id, "kind": kind, "ts": now_iso()})
        self._old_handlers: dict = {}

    def _write(self, obj: dict, sync: bool = True) -> None:
        self.f.write(json.dumps(obj, ensure_ascii=False) + "\n")
        self.f.flush()
        if sync:
            os.fsync(self.f.fileno())

    def begin(self, action: dict) -> None:
        self.inflight = action
        self._write({"action": action})

    def done(self) -> None:
        self.actions.append(self.inflight)
        self._write({"done": True}, sync=False)  # se perder, a recuperação confere o disco
        self.inflight = None

    def finish(self, summary: str, partial: bool = False) -> dict:
        if self.inflight and _cleanup_incomplete(self.proj, self.inflight):
            self.actions.append(self.inflight)
        self.inflight = None
        self.f.close()
        entry = _finish_op(self.proj, self.id, self.kind, self.actions, summary, partial)
        self.path.unlink()
        self.finished = True
        return entry

    def __enter__(self):
        def stop(signum, frame):
            raise KeyboardInterrupt
        for name in ("SIGTERM", "SIGHUP"):
            sig = getattr(signal, name, None)
            if sig is None:
                continue
            try:
                self._old_handlers[sig] = signal.signal(sig, stop)
            except (ValueError, OSError):  # fora da thread principal
                pass
        return self

    def __exit__(self, exc_type, exc, tb):
        for sig, old in self._old_handlers.items():
            signal.signal(sig, old)
        if exc_type and not self.finished:
            self.finish(f"interrompida — {len(self.actions)} arquivos registrados (parcial)", partial=True)
        return False


def recover_pending(proj: Project) -> Project:
    """Se um processo morreu no meio (sem chance de limpar), transforma o registro em operação parcial."""
    path = proj.state / PENDING
    if not path.exists():
        return proj
    header, actions, inflight = None, [], None
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            continue  # última linha cortada
        if "op" in obj:
            header = obj
        elif "action" in obj:
            inflight = obj["action"]
        elif obj.get("done") and inflight:
            actions.append(inflight)
            inflight = None
    if inflight and _cleanup_incomplete(proj, inflight):
        actions.append(inflight)
    header = header or {"op": new_op_id(), "kind": "?"}
    if any(e["id"] == header["op"] for e in proj.journal()):
        path.unlink()
        return proj
    summary = f"interrompida — recuperada com {len(actions)} arquivos registrados (parcial)"
    _finish_op(proj, header["op"], header.get("kind", "?"), actions, summary, partial=True)
    path.unlink()
    print(f"aviso: a operação {header['op']} ({header.get('kind')}) foi interrompida. "
          f"{len(actions)} arquivos ficaram registrados. Rode `importar` de novo para continuar "
          f"ou `voltar {header['op']}` para limpar.", file=sys.stderr)
    return proj


# ------------------------------------------------------------------ importar

def _wanted_filter(paths: list[Path], kinds: set[str] | None):
    """Predicado de importação. Sidecar só vem se o arquivo dono dele (mesma pasta) também vier."""
    owners = {(p.parent, media.sidecar_key(p)) for p in paths if kinds and media.classify(p) in kinds}

    def wanted(path: Path) -> bool:
        kind = media.classify(path)
        if kind == "junk":
            return False
        if not kinds or kind in kinds:
            return True
        return kind == "sidecar" and (path.parent, media.sidecar_key(path)) in owners
    return wanted


def _source_label(proj: Project, key: str, name: str) -> str:
    """Mesma origem → mesma pasta (permite retomar). Origem nova com nome repetido → nome_2."""
    sources = proj.meta.setdefault("sources", {})
    if key in sources:
        return sources[key]["label"]
    used = {s["label"] for s in sources.values()}
    label, i = name, 2
    while label in used or (proj.root / INBOX / label).exists():
        label, i = f"{name}_{i}", i + 1
    sources[key] = {"label": label}
    return label


def _expand_sources(sources: list[Path]) -> list[tuple[Path, list[Path] | None]]:
    """Normaliza: pasta → (pasta, None) · arquivos soltos → (pasta-mãe, [arquivos + sidecars vizinhos])."""
    dirs: list[tuple[Path, list[Path] | None]] = []
    loose: dict[Path, list[Path]] = {}
    for s in sources:
        s = Path(s).expanduser().resolve()
        if s.is_dir():
            dirs.append((s, None))
        else:
            loose.setdefault(s.parent, []).append(s)
    for parent, files in loose.items():
        keys = {media.sidecar_key(f) for f in files}
        extra = [p for p in parent.iterdir() if p.is_file() and p not in files
                 and media.classify(p) == "sidecar" and media.sidecar_key(p) in keys]
        dirs.append((parent, sorted(files + extra)))
    return dirs


def ingest(proj: Project, sources: list[Path], mode: str = "copy", verify: bool = False,
           kinds: set[str] | None = None) -> dict:
    """Traz material de cartão/SSD/zip/arquivos soltos para 00_ENTRADA.

    - cópia nunca sobrescreve: se o destino existe e é diferente, ganha sufixo _2;
    - se o destino existe e é o mesmo arquivo (tamanho + data), pula: dá para retomar uma importação;
    - zips dentro do projeto são extraídos no lugar; fora, vão para 00_ENTRADA.
    """
    missing = [str(s) for s in sources if not Path(s).expanduser().exists()]
    if missing:
        raise SystemExit("Fonte não encontrada: " + ", ".join(missing))
    counts = {"copiados": 0, "movidos": 0, "extraidos": 0, "ja_estavam": 0}
    inbox = proj.root / INBOX
    tracked = {c["path"] for c in proj.clips.values()}
    shutil.rmtree(proj.state / TMP_DIR, ignore_errors=True)  # sobra de extração interrompida
    with Recorder(proj, "importar") as rec:
        for root, only in _expand_sources(sources):
            inside = root == proj.root or proj.root in root.parents
            key = str(root) if only is None else f"{root}|soltos"
            base = None
            if not inside:
                label = _source_label(proj, key, root.name or "cartao")
                base = inbox / label
                hint = cameras.card_hint(root)
                if hint:
                    proj.meta["sources"][key]["camera_hint"] = hint
            files = only if only is not None else list(media.walk(root))
            wanted = _wanted_filter(files, kinds)
            for f in files:
                kind = media.classify(f)
                if kind == "archive":
                    if archives.is_later_volume(f):
                        continue  # .part2.rar em diante: lido junto com a parte 1
                    if inside and proj.rel(f) in tracked:
                        continue  # zip já registrado (ex.: em 99_OUTROS/ZIPS): já foi extraído
                    name = archives.stem(f)
                    dest = (f.parent / name) if inside else base / f.relative_to(root).parent / name
                    _extract(proj, rec, f, dest, kinds, counts)
                    continue
                if inside or not wanted(f):
                    continue
                dst = base / f.relative_to(root)
                if dst.exists():
                    if _same_file(f, dst):
                        counts["ja_estavam"] += 1
                        continue
                    dst = _unique(dst, set())
                dst.parent.mkdir(parents=True, exist_ok=True)
                rec.begin({"type": mode, "src": str(f), "dst": proj.rel(dst)})
                if mode == "move":
                    shutil.move(str(f), dst)
                    counts["movidos"] += 1
                else:
                    shutil.copy2(f, dst)
                    if dst.stat().st_size != f.stat().st_size or (verify and _hash(f) != _hash(dst)):
                        raise RuntimeError(f"Verificação falhou ao copiar {f}")
                    counts["copiados"] += 1
                rec.done()
        summary = ", ".join(f"{v} {k.replace('_', ' ')}" for k, v in counts.items() if v) or "nada novo"
        if verify and counts["copiados"]:
            summary += " (checksum verificado)"
        return rec.finish(summary)


def _extract(proj: Project, rec: Recorder, archive: Path, dest: Path, kinds, counts) -> None:
    if archive.suffix.lower() in archives.EXTERNAL_EXT:
        _extract_external(proj, rec, archive, dest, kinds, counts)
        return
    with zipfile.ZipFile(archive) as zf:
        members = list(_zip_members(zf, dest))
        wanted = _wanted_filter([t for _, t in members], kinds)
        for info, target in members:
            if wanted(target):
                _put_extracted(proj, rec, archive, target, info.file_size,
                               lambda t: _write_member(zf, info, t), counts)


def _put_extracted(proj: Project, rec: Recorder, archive: Path, target: Path, size: int, write,
                   counts) -> None:
    """Põe um arquivo do compactado no projeto, com registro. Mesmo nome e tamanho = já estava."""
    if target.exists():
        if target.stat().st_size == size:
            counts["ja_estavam"] += 1
            return
        target = _unique(target, set())
    target.parent.mkdir(parents=True, exist_ok=True)
    rec.begin({"type": "extract", "src": str(archive), "src_stamp": _stamp(archive),
               "dst": proj.rel(target)})
    write(target)
    rec.done()
    counts["extraidos"] += 1


def _extract_external(proj: Project, rec: Recorder, archive: Path, dest: Path, kinds, counts) -> None:
    """.rar/.7z: extrai numa pasta temporária do projeto e traz arquivo por arquivo (com registro)."""
    tmp = proj.state / TMP_DIR / new_op_id()
    try:
        try:
            names = [n for n in (archives.list_names(archive) or [])
                     if media.classify(Path(n)) != "junk" and "__MACOSX/" not in n]
            if names and all((dest / n).exists() for n in names):
                counts["ja_estavam"] += len(names)  # reimportação: não extrai tudo de novo para nada
                return
            archives.extract_all(archive, tmp)
        except (RuntimeError, ValueError, OSError, subprocess.SubprocessError) as e:
            counts["compactados_com_erro"] = counts.get("compactados_com_erro", 0) + 1
            print(f"aviso: {archive.name} ficou de fora: {e}", file=sys.stderr)
            return
        files = media.walk(tmp)
        wanted = _wanted_filter(files, kinds)
        for f in files:
            if wanted(f):
                _put_extracted(proj, rec, archive, dest / f.relative_to(tmp), f.stat().st_size,
                               lambda t: shutil.move(str(f), t), counts)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# ------------------------------------------------------------------ analisar

def _clip_id(rel: str, size: int) -> str:
    return hashlib.sha1(f"{rel}|{size}".encode()).hexdigest()[:10]


def discover(proj: Project) -> int:
    """Registra arquivos novos encontrados no projeto. Retorna quantos entraram."""
    files = [f for f in media.walk(proj.root) if f.name not in ("MEMORIA.md", "CLAUDE.md")]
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
        from datetime import datetime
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
                c["hash"], c["hash_size"] = _hash(proj.abs(c["path"])), c["size"]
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


def _dynamic_range(clip: dict) -> str:
    t = (clip.get("color_transfer") or "").lower()
    return "HDR (HLG)" if t == "arib-std-b67" else "HDR (PQ)" if t == "smpte2084" else "SDR"


_EXPORT_HINT = re.compile(r"(download|export|sdr|rec ?709|convert|whatsapp|copy|c[oó]pia|proxy)", re.I)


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
    for c in vids:
        dr = _dynamic_range(c)
        c["_dr"] = dr
        c["_spec"] = (c.get("width"), c.get("height"), round(c.get("fps") or 0), dr)
        c["_q"] = (c.get("width") or 0) * (c.get("height") or 0) * (c.get("fps") or 0)
        c["_export"] = bool(_EXPORT_HINT.search(Path(c["path"]).stem))
    found = 0
    for i, a in enumerate(vids):
        for b in vids[i + 1:]:
            if a.get("copy_of") or b.get("copy_of"):
                continue
            da, db = a["duration"], b["duration"]
            if abs(da - db) > max(0.5, 0.03 * max(da, db)):
                continue
            if a["_spec"] == b["_spec"]:
                continue
            cam_a, cam_b = a.get("camera") or {}, b.get("camera") or {}
            if cam_a.get("make") and cam_b.get("make") and \
                    (cam_a.get("make"), cam_a.get("model")) != (cam_b.get("make"), cam_b.get("model")):
                continue
            ta, tb = analyze.parse_time(a.get("created_at")), analyze.parse_time(b.get("created_at"))
            if ta and tb and abs((ta - tb).total_seconds()) <= 60 and not (a["_export"] or b["_export"]):
                continue  # gravados juntos = multicâmera, a não ser que o nome diga que é exportação
            dist = analyze.hash_distance(a["frame_hashes"], b["frame_hashes"])
            if dist is None or dist > max_distance:
                continue
            if a["_dr"] != b["_dr"]:
                main, copy = (a, b) if b["_dr"] == "SDR" else (b, a)
                why = (f"cópia SDR de {Path(main['path']).name} (mesmo take, original em "
                       f"{main['_dr']} {main.get('fps') or 0:.0f} fps)")
            else:
                if a["_q"] == b["_q"]:
                    continue
                main, copy = (a, b) if a["_q"] > b["_q"] else (b, a)
                why = f"versão reexportada de {Path(main['path']).name} (menor resolução/fps)"
            copy["copy_of"], copy["copy_reason"] = main["id"], why
            found += 1
    for c in vids:
        for k in ("_dr", "_spec", "_q", "_export"):
            del c[k]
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
            blur_by_cam.setdefault(c.get("camera", {}).get("label", "?"), []).append(m["blur"])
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
            c, medians.get(c.get("camera", {}).get("label", "?")), cfg)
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
    return _finish_op(proj, op_id, "analisar", [], summary)


# ------------------------------------------------------------------ organizar

LAYOUTS = ("selecao", "rating", "camera", "date")


def _date(clip: dict) -> str:
    dt = analyze.parse_time(clip.get("created_at"))
    return dt.strftime("%Y-%m-%d") if dt else "sem_data"


def destination(clip: dict, layout: str) -> Path:
    """Para onde vai cada arquivo.

    selecao → 01_SELECTS/arquivo          (projeto sem pasta de câmera)
    rating  → 01_SELECTS/FX30/arquivo     (seleção + câmera)
    camera  → FX30/2026-11-20/arquivo
    date    → 2026-11-20/FX30/arquivo
    Duplicados, cópias e especiais sempre vão para as pastas deles.
    """
    kind = clip["kind"]
    name = Path(clip["path"]).name
    cam = (clip.get("camera") or {}).get("label") or "DESCONHECIDA"
    rating = clip.get("rating_override") or clip.get("rating")
    if rating == "duplicado" or (kind == "video" and rating in ("copia", "especial")):
        return Path(BUCKETS[rating]) / name
    if kind == "video":
        rating = rating or "usavel"
        bucket = BUCKETS[rating]
        if layout == "camera":
            return Path(cam) / _date(clip) / name
        if layout == "date":
            return Path(_date(clip)) / cam / name
        if layout == "selecao":
            return Path(bucket) / name
        return Path(bucket) / cam / name
    if kind == "audio":
        return Path(BUCKETS["audio"]) / name
    if kind == "photo":
        return Path(BUCKETS["photo"]) / name if layout == "selecao" else Path(BUCKETS["photo"]) / cam / name
    sub = "ZIPS" if kind == "archive" else "SIDECARS_E_OUTROS"
    return Path(BUCKETS["other"]) / sub / name


def _rename_sidecar(sidecar: Path, old_stem: str, new_stem: str) -> str:
    name = sidecar.name
    if name.upper().startswith(old_stem.upper()):
        return new_stem + name[len(old_stem):]
    return f"{sidecar.stem}{new_stem[len(old_stem):]}{sidecar.suffix}"


def plan(proj: Project, layout: str | None = None, kinds: set[str] | None = None) -> list[dict]:
    layout = layout or proj.meta.get("layout", "rating")
    moves: list[dict] = []
    taken: set[Path] = set()
    for clip in sorted(proj.clips.values(), key=lambda c: c["path"]):
        src = proj.abs(clip["path"])
        if not src.exists() or (kinds and clip["kind"] not in kinds):
            continue
        dst = proj.root / destination(clip, layout)
        if dst.resolve() == src.resolve():
            taken.add(dst)
            continue
        dst = _unique(dst, taken)
        taken.add(dst)
        moves.append({"clip": clip["id"], "src": clip["path"], "dst": proj.rel(dst)})
        moves += _sidecar_moves(proj, clip, src, dst, taken)
    return moves


def _sidecar_moves(proj: Project, clip: dict, src: Path, dst: Path, taken: set[Path]) -> list[dict]:
    out = []
    for s in clip.get("sidecars", []):
        sdst = _unique(dst.parent / _rename_sidecar(proj.abs(s), src.stem, dst.stem), taken)
        taken.add(sdst)
        out.append({"clip": clip["id"], "sidecar": s, "src": s, "dst": proj.rel(sdst)})
    return out


def _apply_moves(proj: Project, rec: Recorder, moves: list[dict]) -> None:
    for m in moves:
        src, dst = proj.abs(m["src"]), proj.abs(m["dst"])
        if dst.exists():
            raise RuntimeError(f"Destino já existe, abortado para não sobrescrever: {m['dst']}")
        dst.parent.mkdir(parents=True, exist_ok=True)
        rec.begin({"type": "move", "src": m["src"], "dst": m["dst"]})
        shutil.move(str(src), dst)
        rec.done()
        clip = proj.clips[m["clip"]]
        if "sidecar" in m:
            clip["sidecars"] = [m["dst"] if s == m["sidecar"] else s for s in clip["sidecars"]]
        else:
            clip["path"] = m["dst"]


def apply_plan(proj: Project, moves: list[dict], kind: str = "organizar") -> dict:
    with Recorder(proj, kind) as rec:
        _apply_moves(proj, rec, moves)
        _remove_empty_dirs(proj.root / INBOX, proj.root)
        for a in rec.actions:  # limpa pastas de origem que ficaram vazias (cartão copiado, zip extraído)
            _prune_up(proj.abs(a["src"]).parent, proj.root)
        layout = proj.meta.get("layout", "rating")
        return rec.finish(f"{len(rec.actions)} arquivos movidos (layout {layout})")


# ------------------------------------------------------------------ desfazer

def undo(proj: Project, op_id: str | None = None) -> list[dict]:
    """Desfaz a última operação, ou a operação indicada *e todas as posteriores*."""
    entries = proj.journal()
    active = [e for e in entries if not e.get("undone")]
    if not active:
        raise SystemExit("Nada para desfazer.")
    if op_id:
        idx = next((i for i, e in enumerate(active) if e["id"] == op_id), None)
        if idx is None:
            raise SystemExit(f"Operação {op_id} não encontrada (ou já desfeita).")
        targets = active[idx:]
    else:
        targets = active[-1:]
    warnings: list[str] = []
    emptied: set[Path] = set()
    for entry in reversed(targets):
        for a in reversed(entry["actions"]):
            src, dst = proj.abs(a["src"]), proj.abs(a["dst"])
            if a["type"] == "move":
                if dst.exists() and not src.exists():
                    src.parent.mkdir(parents=True, exist_ok=True)
                    shutil.move(str(dst), src)
                    emptied.add(dst.parent)
                else:
                    warnings.append(f"não consegui voltar {a['dst']} -> {a['src']}")
            elif a["type"] == "copy":
                # só apaga a cópia se o original ainda é o mesmo arquivo (cartão pode ter sido regravado)
                if dst.exists() and _same_file(src, dst):
                    dst.unlink()
                    emptied.add(dst.parent)
                elif dst.exists() and src.exists():
                    warnings.append(f"mantive {a['dst']}: o original não é mais o mesmo arquivo")
                elif dst.exists():
                    warnings.append(f"mantive {a['dst']}: o original não existe mais")
            elif a["type"] == "extract":
                for f in a.get("files") or [a["dst"]]:  # "files": formato antigo (v0.1.0)
                    fp = proj.abs(f)
                    if fp.is_file() and not src.exists():
                        warnings.append(f"mantive {f}: o compactado original não existe mais")
                    elif fp.is_file() and a.get("src_stamp") and _stamp(src) != a["src_stamp"]:
                        warnings.append(f"mantive {f}: o compactado original não é mais o mesmo")
                    elif fp.is_file():
                        fp.unlink()
                        emptied.add(fp.parent)
        for d in sorted(emptied, key=lambda d: len(d.parts), reverse=True):
            _prune_up(d, proj.root)
        emptied.clear()
        _remove_empty_dirs(proj.root / INBOX, proj.root)
        for b in BUCKETS.values():
            _remove_empty_dirs(proj.root / b, proj.root)
        proj.restore_snapshot(entry["id"])
        entry["undone"] = True
        entry["undone_at"] = now_iso()
    proj.rewrite_journal(entries)
    proj.save()
    proj.write_memory()
    for w in warnings:
        print("aviso:", w, file=sys.stderr)
    return targets


# ------------------------------------------------------------------ avaliar e nomear

def find_clip(proj: Project, ref: str) -> dict:
    ref_low = ref.lower()
    if ref in proj.clips:
        return proj.clips[ref]
    hits = [c for c in proj.clips.values()
            if Path(c["path"]).name.lower() == ref_low or c["path"].lower() == ref_low
            or Path(c["path"]).stem.lower() == ref_low or c.get("original_name", "").lower() == ref_low]
    if len(hits) == 1:
        return hits[0]
    if len(hits) > 1:
        raise SystemExit(f"'{ref}' é ambíguo (use o id): " + ", ".join(f"{c['id']}={c['path']}" for c in hits))
    raise SystemExit(f"Clipe '{ref}' não encontrado.")


def _metadata_op(proj: Project, kind: str, summary: str, change) -> dict:
    """Operação sem arquivos (nota, nome): snapshot antes, journal depois — dá para desfazer."""
    op_id = new_op_id()
    proj.snapshot(op_id)
    change()
    return _finish_op(proj, op_id, kind, [], summary)


def rate(proj: Project, ref: str, rating: str | None, note: str | None, by: str = "voce") -> dict:
    clip = find_clip(proj, ref)
    who = "IA" if by == "ia" else "você"
    _metadata_op(proj, "avaliar", f"{Path(clip['path']).name} → {rating or 'nota'} ({who})",
                 lambda: _apply_rating(proj, clip, rating, note, by))
    return clip


def _apply_rating(proj: Project, clip: dict, rating: str | None, note: str | None, by: str) -> None:
    if rating:
        if by == "ia":
            clip["ai_suggestion"] = rating
        else:
            clip["rating_override"] = rating
    if note:
        clip.setdefault("notes", []).append({"by": by, "ts": now_iso(), "text": note})
        section = "Notas da revisão (IA)" if by == "ia" else "Preferências e decisões"
        tag = f" → sugere **{rating}**" if rating and by == "ia" else (f" → **{rating}**" if rating else "")
        proj.append_memory(section, f"`{Path(clip['path']).name}`{tag}: {note}")


_BAD_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def safe_filename(text: str) -> str:
    """Nome válido no Mac e no Windows."""
    clean = _BAD_CHARS.sub("", text).strip().rstrip(".")
    return re.sub(r"\s+", " ", clean)[:120] or "sem nome"


def name_clip(proj: Project, ref: str, name: str, comment: str | None = None, by: str = "voce",
              on_disk: bool = False) -> dict:
    """Nome pelo conteúdo. A IA só sugere (ai_name). Você aprova (display_name).

    Por padrão o arquivo no disco não muda (o nome vai para o relatório e para a exportação do
    editor). Com on_disk=True o arquivo vira "<nome> - <original>.ext", junto com os sidecars.
    """
    clip = find_clip(proj, ref)
    old_name = Path(clip["path"]).name
    name_key, comment_key = ("ai_name", "ai_comment") if by == "ia" else ("display_name", "comment")

    def set_fields() -> None:
        clip[name_key] = name
        if comment is not None:
            clip[comment_key] = comment
        if by == "ia":
            proj.append_memory("Notas da revisão (IA)", f"`{old_name}` → sugere nome **{name}**"
                               + (f": {comment}" if comment else ""))

    if by == "ia" or not on_disk:
        who = f"sugestão '{name}' (IA)" if by == "ia" else f"'{name}'"
        _metadata_op(proj, "nomear", f"{old_name} → {who}", set_fields)
        return clip
    src = proj.abs(clip["path"])
    original = Path(clip.get("original_name") or src.name).stem
    dst = _unique(src.with_name(f"{safe_filename(name)} - {original}{src.suffix}"), set())
    taken: set[Path] = {dst}
    moves = [{"clip": clip["id"], "src": clip["path"], "dst": proj.rel(dst)}]
    moves += _sidecar_moves(proj, clip, src, dst, taken)
    with Recorder(proj, "renomear") as rec:
        set_fields()
        _apply_moves(proj, rec, moves)
        rec.finish(f"{old_name} → {dst.name} (no disco)")
    return clip
