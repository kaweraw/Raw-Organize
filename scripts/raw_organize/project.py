"""Estado do projeto, registro global de projetos e a memória MEMORIA.md."""
from __future__ import annotations

import functools
import json
import os
import re
import secrets
from datetime import datetime
from pathlib import Path
from typing import NamedTuple

STATE_DIR = ".raw-organize"
MEMORY_FILE = "MEMORIA.md"
AUTO_START = "<!-- RAW-ORGANIZE:AUTO:START (gerado automaticamente — não edite entre estas marcas) -->"
AUTO_END = "<!-- RAW-ORGANIZE:AUTO:END -->"

class Category(NamedTuple):
    label: str                # como aparece para você (relatório, resumo, palavra-chave)
    folder: str               # pasta no projeto
    bin: str | None           # bin no Resolve e no Premiere (None: não vai para o editor)
    resolve_color: str | None
    premiere_label: str | None  # rótulo de cor do Premiere (os nomes dele: Mango é o laranja)


CATEGORIES = {  # a única tabela de categorias: pastas, relatório, CLI, Resolve e Premiere leem daqui
    "select": Category("Select", "01_SELECTS", "01 SELECTS", "Green", "Green"),
    "usavel": Category("Usável", "02_USAVEIS", "02 USÁVEIS", "Yellow", "Yellow"),
    "descarte": Category("Descarte", "03_DESCARTE", "03 DESCARTE", "Orange", "Mango"),
    "audio": Category("Áudio", "04_AUDIO", "04 ÁUDIO", "Blue", "Blue"),
    "photo": Category("Foto", "05_FOTOS", None, None, None),
    "especial": Category("Especial", "06_ESPECIAIS", "06 ESPECIAIS", "Purple", "Purple"),  # modo especial da câmera
    "copia": Category("Cópia", "97_COPIAS", "97 CÓPIAS", "Brown", "Brown"),        # mesmo take em outra versão
    "duplicado": Category("Duplicado", "98_DUPLICADOS", None, None, None),      # idêntico byte a byte
    "other": Category("Outros", "99_OUTROS", None, None, None),
}
BUCKETS = {k: c.folder for k, c in CATEGORIES.items()}


def rating_of(clip: dict, default: str | None = None) -> str | None:
    """Categoria final do take: a sua escolha (rating_override) vale mais que a da heurística."""
    return clip.get("rating_override") or clip.get("rating") or default


def camera_label(clip: dict, default: str = "?") -> str:
    """Rótulo curto da câmera (FX30, A7IV...) ou `default` se não foi detectada."""
    return (clip.get("camera") or {}).get("label") or default


INBOX = "00_ENTRADA"
SNAPSHOT_SETTINGS = ("scoring", "layout")  # ajustes que o desfazer também volta
REVIEW_DIR = "_REVIEW"


def now_iso() -> str:
    return datetime.now().replace(microsecond=0).isoformat()


def new_op_id() -> str:
    return f"op-{datetime.now():%Y%m%d-%H%M%S}-{secrets.token_hex(2)}"


def slugify(text: str) -> str:
    text = re.sub(r"[^\w\s-]", "", text, flags=re.UNICODE).strip()
    return re.sub(r"[\s]+", "_", text) or "Projeto"


def _read_memory(path: Path) -> str:
    """A memória é editada à mão; editor antigo do Windows pode salvar em cp1252 em vez de UTF-8.

    Quebras de linha viram \\n (no Windows o arquivo tem \\r\\n), senão o desfazer não acha as linhas."""
    data = path.read_bytes()
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        text = data.decode("cp1252", errors="replace")
    return text.replace("\r\n", "\n")


def _atomic_write(path: Path, text: str) -> None:
    """Grava num temporário e troca: um corte de energia nunca deixa o estado pela metade."""
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


# ---------------------------------------------------------------- registro global

def home_dir() -> Path:
    return Path(os.environ.get("RAW_ORGANIZE_HOME", Path.home() / ".raw-organize"))


def _registry_path() -> Path:
    return home_dir() / "projects.json"


def load_registry() -> dict:
    p = _registry_path()
    if p.exists():
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            pass
    return {"projects": {}}


def save_registry(reg: dict) -> None:
    p = _registry_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    _atomic_write(p, json.dumps(reg, indent=2, ensure_ascii=False))


def register(project: "Project") -> None:
    reg = load_registry()
    meta = project.meta
    reg["projects"][meta["name"]] = {
        "path": str(project.root),
        "type": meta.get("type"),
        "client": meta.get("client"),
        "last_used": now_iso(),
    }
    save_registry(reg)


def resolve(name_or_path: str | None) -> "Project":
    """Acha o projeto e trava o estado dele até o fim do processo.

    A trava evita que dois subagentes rodando `avaliar` ao mesmo tempo sobrescrevam um ao outro.
    """
    proj = _find(name_or_path)
    proj.lock()
    from .ops import recover_pending  # import tardio: ops depende deste módulo
    return recover_pending(proj)


def _find(name_or_path: str | None) -> "Project":
    """Acha um projeto por caminho, nome registrado (aceita parcial) ou pasta atual."""
    if name_or_path:
        p = Path(name_or_path).expanduser()
        if (p / STATE_DIR).is_dir():
            return Project(p.resolve())
        reg = load_registry()["projects"]
        low = name_or_path.lower()
        exact = [n for n in reg if n.lower() == low]
        partial = [n for n in reg if low in n.lower()]
        hit = exact or partial
        if len(hit) == 1:
            path = Path(reg[hit[0]]["path"])
            if not (path / STATE_DIR).is_dir():
                raise SystemExit(f"Não achei o projeto '{hit[0]}' em {path}. O SSD está conectado? "
                                 "Se a pasta mudou de lugar, passe o caminho novo em --projeto.")
            return Project(path)
        if len(hit) > 1:
            raise SystemExit(f"Mais de um projeto bate com '{name_or_path}': {', '.join(hit)}")
        raise SystemExit(f"Projeto '{name_or_path}' não encontrado. Use `raw-organize projetos`.")
    cur = Path.cwd().resolve()
    for d in (cur, *cur.parents):
        if (d / STATE_DIR).is_dir():
            return Project(d)
    raise SystemExit("Nenhum projeto aqui. Rode `raw-organize novo` ou passe --projeto.")


# ---------------------------------------------------------------- projeto

class Project:
    def __init__(self, root: Path):
        self.root = Path(root)
        self.state = self.root / STATE_DIR
        self._meta: dict | None = None
        self._memory_lines: list[str] = []
        self._clips: dict | None = None
        self._lockfile = None

    def lock(self) -> None:
        """Trava exclusiva do estado até o processo terminar (Mac/Linux: flock · Windows: msvcrt)."""
        self._lockfile = (self.state / ".lock").open("a+")
        try:
            import fcntl
            fcntl.flock(self._lockfile, fcntl.LOCK_EX)
        except ImportError:
            import msvcrt
            import time
            while True:
                try:
                    self._lockfile.seek(0)
                    msvcrt.locking(self._lockfile.fileno(), msvcrt.LK_NBLCK, 1)
                    return
                except OSError:
                    time.sleep(0.2)

    # ---- criação
    @classmethod
    def create(cls, root: Path, name: str, kind: str, client: str | None,
               layout: str = "rating", notes: str | None = None) -> "Project":
        root = Path(root).expanduser().resolve()
        proj = cls(root)
        if proj.state.exists():
            raise SystemExit(f"Já existe um projeto em {root}.")
        for other, data in load_registry()["projects"].items():
            if other.lower() == name.lower() and (Path(data["path"]) / STATE_DIR).is_dir():
                raise SystemExit(f"Já existe um projeto chamado '{other}' em {data['path']}. "
                                 f"Use outro nome (ex.: '{name} 2').")
        (proj.state / "snapshots").mkdir(parents=True)
        proj._meta = {
            "version": 1,
            "name": name,
            "type": kind,              # "cliente" | "projeto"
            "client": client,
            "layout": layout,          # rating | camera | date
            "created_at": now_iso(),
            "scoring": {},             # sobrescreve analyze.SCORING por projeto
            "preferences": [],         # preferências aprendidas ("cliente prefere planos abertos")
        }
        proj._clips = {"clips": {}}
        proj.save()
        proj.write_memory(intro_notes=notes)
        claude_md = root / "CLAUDE.md"
        if not claude_md.exists():
            claude_md.write_text(encoding="utf-8", data=
                f"# {name}\n\nProjeto de vídeo gerenciado pelo plugin raw-organize.\n"
                f"A memória do projeto fica em @{MEMORY_FILE} — leia antes de mexer nos arquivos.\n"
            )
        register(proj)
        return proj

    # ---- persistência
    @property
    def meta(self) -> dict:
        if self._meta is None:
            self._meta = json.loads((self.state / "project.json").read_text(encoding="utf-8"))
        return self._meta

    @property
    def clips(self) -> dict:
        if self._clips is None:
            p = self.state / "clips.json"
            self._clips = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {"clips": {}}
        return self._clips["clips"]

    def save(self) -> None:
        self.state.mkdir(parents=True, exist_ok=True)
        _atomic_write(self.state / "project.json", json.dumps(self.meta, indent=2, ensure_ascii=False))
        if self._clips is not None:  # nunca grava uma lista que não foi carregada (apagaria a análise)
            _atomic_write(self.state / "clips.json", json.dumps(self._clips, indent=2, ensure_ascii=False))

    def rel(self, p: Path) -> str:
        """Caminho relativo ao projeto, sempre com "/" (o estado funciona igual no Mac e no Windows)."""
        try:
            return Path(p).resolve().relative_to(self._real_root).as_posix()
        except ValueError:
            return Path(p).resolve().as_posix()

    @functools.cached_property
    def _real_root(self) -> Path:
        return self.root.resolve()

    def abs(self, rel: str) -> Path:
        p = Path(rel)
        return p if p.is_absolute() else self.root / p

    # ---- journal (base do "voltar"/reroll)
    def journal(self) -> list[dict]:
        p = self.state / "journal.jsonl"
        if not p.exists():
            return []
        entries = []
        for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
            try:
                entries.append(json.loads(line))
            except json.JSONDecodeError:
                continue  # linha cortada (queda de energia): o resto do histórico continua valendo
        return entries

    def append_journal(self, entry: dict) -> None:
        p = self.state / "journal.jsonl"
        lead = ""
        if p.exists() and p.stat().st_size:
            with p.open("rb") as f:
                f.seek(-1, os.SEEK_END)
                lead = "" if f.read(1) == b"\n" else "\n"  # não cola na linha que ficou cortada
        with p.open("a", encoding="utf-8") as f:
            f.write(lead + json.dumps(entry, ensure_ascii=False) + "\n")

    def rewrite_journal(self, entries: list[dict]) -> None:
        _atomic_write(self.state / "journal.jsonl", "".join(json.dumps(e, ensure_ascii=False) + "\n" for e in entries))

    def snapshot(self, op_id: str) -> None:
        """Fotografa os clipes e os ajustes que uma operação pode mudar (limiares, layout)."""
        self.clips  # garante que a lista atual foi carregada antes de fotografar
        self._memory_lines = []  # linhas que esta operação escrever no MEMORIA.md (o desfazer tira)
        settings = {k: self.meta[k] for k in SNAPSHOT_SETTINGS if k in self.meta}
        _atomic_write(self.state / "snapshots" / f"{op_id}.json",
                      json.dumps({"clips": self._clips, "settings": settings}, ensure_ascii=False))

    def restore_snapshot(self, op_id: str) -> bool:
        p = self.state / "snapshots" / f"{op_id}.json"
        if not p.exists():
            return False
        data = json.loads(p.read_text(encoding="utf-8"))
        if "settings" not in data:  # formato antigo: só os clipes
            data = {"clips": data, "settings": None}
        self._clips = data["clips"]
        if data["settings"] is not None:
            for k in SNAPSHOT_SETTINGS:
                if k in data["settings"]:
                    self.meta[k] = data["settings"][k]
                else:
                    self.meta.pop(k, None)
        return True

    # ---- memória
    def read_memory(self) -> str:
        path = self.root / MEMORY_FILE
        return _read_memory(path) if path.exists() else "(sem memória)"

    def write_memory(self, intro_notes: str | None = None) -> Path:
        path = self.root / MEMORY_FILE
        auto = self._render_auto()
        if path.exists():
            text = _read_memory(path)
            block = f"{AUTO_START}\n{auto}\n{AUTO_END}"
            if AUTO_START in text and AUTO_END in text:
                pre, rest = text.split(AUTO_START, 1)
                _, post = rest.split(AUTO_END, 1)
                path.write_text(encoding="utf-8", data=f"{pre}{block}{post}")
            else:  # marcadores apagados à mão: põe o bloco de volta no topo, sem perder o resto
                title, sep, rest = text.partition("\n") if text.startswith("# ") else ("", "", text)
                path.write_text(encoding="utf-8", data=f"{title}{sep}\n{block}\n\n{rest.lstrip()}")
            return path
        m = self.meta
        who = f"Cliente: **{m['client']}**" if m.get("type") == "cliente" else "Projeto pessoal"
        path.write_text(encoding="utf-8", data=
            f"# Memória — {m['name']}\n\n"
            f"{who} · criado em {m['created_at'][:10]}\n\n"
            f"{AUTO_START}\n{auto}\n{AUTO_END}\n\n"
            "## Briefing e contexto\n\n"
            f"{intro_notes or '_(o que é o vídeo, pra quem, formato final, prazo)_'}\n\n"
            "## Preferências e decisões\n\n"
            "_(o Claude anota aqui o que você pedir: \"cliente gosta de planos abertos\", "
            "\"descartar tudo com logo antigo\" etc.)_\n\n"
            "## Notas da revisão (IA)\n\n"
        )
        return path

    def append_memory(self, section: str, text: str) -> None:
        """Adiciona uma linha datada numa seção manual da memória."""
        path = self.root / MEMORY_FILE
        if not path.exists():
            self.write_memory()
        content = _read_memory(path)
        header = f"## {section}"
        line = f"- {now_iso()[:16].replace('T', ' ')} — {text}\n"
        if header in content:
            idx = content.index(header) + len(header)
            nxt = content.find("\n## ", idx)
            insert_at = len(content) if nxt == -1 else nxt + 1
            body = content[idx:insert_at]
            body = re.sub(r"\n*_\(.*?\)_\n*", "\n\n", body, flags=re.S)  # remove placeholder
            body = body.rstrip("\n") + "\n" if body.strip() else "\n\n"
            content = content[:idx] + body + line + ("\n" if nxt != -1 else "") + content[insert_at:]
        else:
            content = content.rstrip("\n") + f"\n\n{header}\n\n{line}"
        path.write_text(encoding="utf-8", data=content)
        self._memory_lines.append(line)

    def take_memory_lines(self) -> list[str]:
        """Linhas escritas na memória desde o último snapshot (vão para o journal da operação)."""
        lines, self._memory_lines = self._memory_lines, []
        return lines

    def remove_memory_lines(self, lines: list[str]) -> None:
        """Desfazer: tira da memória exatamente as linhas que a operação escreveu."""
        path = self.root / MEMORY_FILE
        if not lines or not path.exists():
            return
        content = _read_memory(path)
        for line in lines:
            content = content.replace(line, "", 1)
        path.write_text(encoding="utf-8", data=content)

    def _render_auto(self) -> str:
        clips = list(self.clips.values())
        videos = [c for c in clips if c.get("kind") == "video"]
        lines = ["## Status (automático)", ""]
        lines.append(f"- Pasta: `{self.root}`")
        lines.append(f"- Layout: `{self.meta.get('layout')}`")
        total_s = sum(c.get("duration") or 0 for c in videos)
        lines.append(f"- Arquivos rastreados: {len(clips)} ({len(videos)} vídeos, "
                     f"{total_s / 60:.1f} min de material)")
        cams: dict[str, int] = {}
        logs: set[str] = set()
        for c in videos:
            cam = c.get("camera") or {}
            cams[cam.get("name") or "Desconhecida"] = cams.get(cam.get("name") or "Desconhecida", 0) + 1
            if cam.get("log_profile"):
                logs.add(cam["log_profile"])
        if cams:
            lines.append("- Câmeras: " + ", ".join(f"{k} ({v})" for k, v in sorted(cams.items())))
        if logs:
            lines.append(f"- Perfis de cor: {', '.join(sorted(logs))} (precisa de LUT/conversão)")
        ratings: dict[str, int] = {}
        for c in videos:
            r = rating_of(c)
            if r:
                ratings[r] = ratings.get(r, 0) + 1
        if ratings:
            lines.append("- Seleção: " + ", ".join(
                f"{k}: {ratings.get(k, 0)}" for k in ("select", "usavel", "descarte")))
        ops = self.journal()
        if ops:
            lines += ["", "### Histórico de operações (use `/raw-organize:voltar <id>` para desfazer)", ""]
            for op in ops[-15:]:
                status = " ~~desfeita~~" if op.get("undone") else ""
                lines.append(f"- `{op['id']}` · {op['ts'][:16].replace('T', ' ')} · {op['kind']} · "
                             f"{op.get('summary', '')}{status}")
        return "\n".join(lines)
