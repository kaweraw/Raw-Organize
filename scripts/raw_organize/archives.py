"""Extração de .rar e .7z com uma ferramenta do sistema (o Python só lê .zip sozinho).

Ordem: bsdtar (é o `tar` que já vem no Mac e no Windows 10/11), 7-Zip, unrar, unar.
RAR em partes: o bsdtar não abre; no Mac use o unar (o 7-Zip do Homebrew vem sem RAR).
Se uma falhar (ex.: tar sem suporte a RAR5), tenta a próxima.
"""
from __future__ import annotations

import functools
import os
import re
import shutil
import subprocess
from pathlib import Path

ZIP_EXT = {".zip"}
EXTERNAL_EXT = {".rar", ".7z"}
_LATER_PART = re.compile(r"\.part0*(?:[2-9]|[1-9]\d+)\.rar$", re.IGNORECASE)

INSTALL_HINT = ("Para abrir .rar/.7z (e RAR em partes) instale: Mac → brew install unar · "
                "Windows → winget install 7zip.7zip · Linux → sudo apt install unrar libarchive-tools.")


def stem(path: Path) -> str:
    """Nome da pasta de extração: `video.part1.rar` → `video`."""
    return re.sub(r"\.part0*1$", "", path.stem, flags=re.IGNORECASE)


def is_later_volume(path: Path) -> bool:
    """`video.part2.rar` em diante: a ferramenta lê sozinha a partir da parte 1."""
    return bool(_LATER_PART.search(path.name))


def _is_bsdtar(exe: str) -> bool:
    try:
        out = subprocess.run([exe, "--version"], capture_output=True, text=True, timeout=10,
                             encoding="utf-8", errors="replace").stdout
    except (OSError, subprocess.SubprocessError):
        return False
    return "bsdtar" in out


def _windows_7z() -> str | None:
    for base in (os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)")):
        if base and (Path(base) / "7-Zip" / "7z.exe").is_file():
            return str(Path(base) / "7-Zip" / "7z.exe")
    return None


@functools.cache  # cada compactado consulta duas vezes; `tar --version` não muda
def tools() -> list[tuple[str, str]]:
    """Ferramentas disponíveis, em ordem de preferência: [(tipo, executável)]."""
    found: list[tuple[str, str]] = []
    for name in ("bsdtar", "tar"):
        exe = shutil.which(name)
        if exe and _is_bsdtar(exe):
            found.append(("bsdtar", exe))
            break
    for name in ("7zz", "7z", "7za"):
        exe = shutil.which(name)
        if exe:
            found.append(("7z", exe))
            break
    else:
        exe = _windows_7z()
        if exe:
            found.append(("7z", exe))
    for kind in ("unrar", "unar"):
        exe = shutil.which(kind)
        if exe:
            found.append((kind, exe))
    return found


def _command(kind: str, exe: str, archive: Path, out: Path) -> list[str]:
    if kind == "bsdtar":
        return [exe, "-xf", str(archive), "-C", str(out)]
    if kind == "7z":
        return [exe, "x", "-y", f"-o{out}", str(archive)]
    if kind == "unrar":
        return [exe, "x", "-o-", "-y", "-p-", str(archive), str(out) + os.sep]
    return [exe, "-q", "-f", "-D", "-o", str(out), str(archive)]  # unar; -D: sem pasta extra


def list_names(archive: Path) -> list[str] | None:
    """Arquivos dentro do compactado (sem extrair), ou None se nenhuma ferramenta souber listar."""
    for kind, exe in tools():
        cmd = {"bsdtar": [exe, "-tf", str(archive)], "7z": [exe, "l", "-ba", "-slt", str(archive)],
               "unrar": [exe, "lb", "-p-", str(archive)]}.get(kind)
        if not cmd:
            continue
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=600, stdin=subprocess.DEVNULL,
                             encoding="utf-8", errors="replace")
        if res.returncode != 0:
            continue
        lines = res.stdout.splitlines()
        if kind == "7z":
            lines = [l[7:] for l in lines if l.startswith("Path = ")]
        names = [l.strip().replace("\\", "/").removeprefix("./") for l in lines]
        names = [n for n in names if n and not n.endswith("/")]
        if names:
            return names
    return None


def extract_all(archive: Path, out: Path) -> str:
    """Extrai tudo em `out` (pasta temporária vazia). Retorna o nome da ferramenta usada."""
    available = tools()
    if not available:
        raise RuntimeError(f"Nenhuma ferramenta para abrir {archive.name}. {INSTALL_HINT}")
    errors = []
    for kind, exe in available:
        if out.exists():
            shutil.rmtree(out)
        out.mkdir(parents=True)
        res = subprocess.run(_command(kind, exe, archive, out), capture_output=True, text=True,
                             stdin=subprocess.DEVNULL,  # rar com senha falha em vez de travar
                             timeout=6 * 3600, encoding="utf-8", errors="replace")
        if res.returncode == 0 and any(out.rglob("*")):
            _check_inside(out)
            return kind
        errors.append(f"{kind}: {(res.stderr or res.stdout).strip()[-200:]}")
    shutil.rmtree(out, ignore_errors=True)
    raise RuntimeError(f"Não consegui abrir {archive.name} (senha? arquivo corrompido?). "
                       + " | ".join(errors) + f" {INSTALL_HINT}")


def _check_inside(out: Path) -> None:
    """Nada pode ter saído da pasta temporária, nem por link simbólico."""
    root = out.resolve()
    for p in out.rglob("*"):
        if p.is_symlink():
            p.unlink()
        elif root not in p.resolve().parents:
            raise ValueError(f"Caminho suspeito dentro do arquivo compactado: {p}")
