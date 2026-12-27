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
import subprocess
import sys
import time
import zipfile
from pathlib import Path

from . import analyze, archives, cameras, media
from .project import BUCKETS, INBOX, Project, camera_label, new_op_id, now_iso, rating_of

PENDING = "pendente.jsonl"
TMP_DIR = "tmp"  # dentro de .raw-organize: extração de .rar/.7z antes de entrar no projeto


# ------------------------------------------------------------------ utilidades

def file_hash(path: Path) -> str:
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


def _identity(name: str, size: int, mtime: float) -> tuple[str, int, int]:
    """O que faz dois arquivos serem o mesmo sem ler o conteúdo: nome, tamanho e data de gravação."""
    return name, size, int(mtime)


def _already_here(proj: Project) -> set[tuple[str, int, int]]:
    """Arquivos que o projeto já tem, onde quer que o `organizar` os tenha posto."""
    here = set()
    for clip in proj.clips.values():
        for rel, name in [(clip["path"], clip.get("original_name"))] + [(s, None) for s in clip.get("sidecars", [])]:
            path = proj.abs(rel)
            try:
                st = path.stat()
            except OSError:
                continue  # apagado por você: pode vir de novo
            here.add(_identity(name or path.name, st.st_size, st.st_mtime))
    return here


def _already_imported(rec: "Recorder", files: dict[Path, tuple[int, float | None]]) -> set[Path]:
    """Quais de {arquivo: (tamanho, data)} o projeto já tem. O sidecar acompanha o vídeo dono dele,
    mesmo que o organizar o tenha renomeado por causa de um nome repetido."""
    have = {p for p, (size, mtime) in files.items()
            if mtime is not None and _identity(p.name, size, mtime) in rec.here}
    owners = {(p.parent, media.sidecar_key(p)) for p in have if media.classify(p) == "video"}
    return have | {p for p in files
                   if media.classify(p) == "sidecar" and (p.parent, media.sidecar_key(p)) in owners}


def _stats(paths: list[Path]) -> dict[Path, tuple[int, float]]:
    return {p: (st.st_size, st.st_mtime) for p, st in ((p, p.stat()) for p in paths)}


def _zip_mtime(info: zipfile.ZipInfo) -> float | None:
    try:
        return time.mktime(info.date_time + (0, 0, -1))
    except (OverflowError, ValueError):
        return None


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
    ts = _zip_mtime(info)  # a data de gravação vira a data do arquivo (grupos de take, pastas por data)
    if ts is not None:
        try:
            os.utime(target, (ts, ts))
        except (OverflowError, ValueError, OSError):
            pass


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


def finish_op(proj: Project, op_id: str, kind: str, actions: list[dict], summary: str,
               partial: bool = False) -> dict:
    entry = {"id": op_id, "ts": now_iso(), "kind": kind, "summary": summary,
             "actions": actions, "undone": False}
    memory = proj.take_memory_lines()
    if memory:
        entry["memory"] = memory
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
        self.here: set[tuple[str, int, int]] = set()  # o que o projeto já tem (importar não repete)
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
        entry = finish_op(self.proj, self.id, self.kind, self.actions, summary, partial)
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
    finish_op(proj, header["op"], header.get("kind", "?"), actions, summary, partial=True)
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


COUNT_LABELS = {"copiados": "copiados", "movidos": "movidos", "extraidos": "extraídos",
                "ja_estavam": "já estavam", "compactados_com_erro": "compactados com erro"}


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
    - o mesmo vale para o que já foi organizado: reimportar o cartão traz só o que é novo;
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
        rec.here = _already_here(proj)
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
            if not inside:  # a origem pode conter a própria pasta do projeto
                files = [f for f in files if proj.root not in f.parents]
            wanted = _wanted_filter(files, kinds)
            have = set() if inside else _already_imported(rec, _stats([f for f in files if wanted(f)]))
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
                if f in have:
                    counts["ja_estavam"] += 1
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
                    if dst.stat().st_size != f.stat().st_size or (verify and file_hash(f) != file_hash(dst)):
                        raise RuntimeError(f"Verificação falhou ao copiar {f}")
                    counts["copiados"] += 1
                rec.done()
        summary = ", ".join(f"{v} {COUNT_LABELS[k]}" for k, v in counts.items() if v) or "nada novo"
        if verify and counts["copiados"]:
            summary += " (checksum verificado)"
        return rec.finish(summary)


def _extract(proj: Project, rec: Recorder, archive: Path, dest: Path, kinds, counts) -> None:
    if archive.suffix.lower() in archives.EXTERNAL_EXT:
        _extract_external(proj, rec, archive, dest, kinds, counts)
        return
    try:  # zip baixado pela metade ou com caminho suspeito: aviso, como no .rar, e o resto segue
        zf = zipfile.ZipFile(archive)
    except (zipfile.BadZipFile, OSError) as e:
        _archive_failed(archive, e, counts)
        return
    with zf:
        try:
            members = list(_zip_members(zf, dest))
        except ValueError as e:
            _archive_failed(archive, e, counts)
            return
        wanted = _wanted_filter([t for _, t in members], kinds)
        members = [(i, t) for i, t in members if wanted(t)]
        have = _already_imported(rec, {t: (i.file_size, _zip_mtime(i)) for i, t in members})
        for info, target in members:
            if target in have:
                counts["ja_estavam"] += 1
                continue
            _put_extracted(proj, rec, archive, target, info.file_size,
                           lambda t: _write_member(zf, info, t), counts)


def _archive_failed(archive: Path, error: Exception, counts: dict) -> None:
    counts["compactados_com_erro"] = counts.get("compactados_com_erro", 0) + 1
    print(f"aviso: {archive.name} ficou de fora: {error}", file=sys.stderr)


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
            _archive_failed(archive, e, counts)
            return
        files = media.walk(tmp)
        wanted = _wanted_filter(files, kinds)
        found = {dest / f.relative_to(tmp): f for f in files if wanted(f)}
        stats = _stats(list(found.values()))
        have = _already_imported(rec, {target: stats[f] for target, f in found.items()})
        for target, f in found.items():
            if target in have:
                counts["ja_estavam"] += 1
                continue
            _put_extracted(proj, rec, archive, target, stats[f][0],
                           lambda t: shutil.move(str(f), t), counts)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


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
    cam = camera_label(clip, "DESCONHECIDA")
    rating = rating_of(clip)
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


def apply_plan(proj: Project, moves: list[dict], layout: str | None = None) -> dict:
    with Recorder(proj, "organizar") as rec:
        _apply_moves(proj, rec, moves)
        _remove_empty_dirs(proj.root / INBOX, proj.root)
        for a in rec.actions:  # limpa pastas de origem que ficaram vazias (cartão copiado, zip extraído)
            _prune_up(proj.abs(a["src"]).parent, proj.root)
        if layout:  # só fica gravado depois de mover; o snapshot da operação guarda o anterior
            proj.meta["layout"] = layout
        return rec.finish(f"{len(rec.actions)} arquivos movidos (layout {proj.meta.get('layout', 'rating')})")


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
        proj.remove_memory_lines(entry.get("memory", []))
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


def metadata_op(proj: Project, kind: str, summary: str, change) -> dict:
    """Operação sem arquivos (nota, nome): snapshot antes, journal depois — dá para desfazer."""
    op_id = new_op_id()
    proj.snapshot(op_id)
    change()
    return finish_op(proj, op_id, kind, [], summary)


def rate(proj: Project, ref: str, rating: str | None, note: str | None, by: str = "voce") -> dict:
    clip = find_clip(proj, ref)
    who = "IA" if by == "ia" else "você"
    metadata_op(proj, "avaliar", f"{Path(clip['path']).name} → {rating or 'nota'} ({who})",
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
        metadata_op(proj, "nomear", f"{old_name} → {who}", set_fields)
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
