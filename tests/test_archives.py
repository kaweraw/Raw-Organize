""".rar e .7z: extraídos com a ferramenta do sistema, arquivo por arquivo, com desfazer."""
import shutil
from pathlib import Path

import pytest

from raw_organize import archives, catalog, ops
from raw_organize.project import Project

DATA = Path(__file__).parent / "data"
HAS_TOOL = bool(archives.tools())
needs_tool = pytest.mark.skipif(not HAS_TOOL, reason="sem bsdtar/7-Zip/unrar")


def _proj(tmp_path):
    return Project.create(tmp_path / "P", "teste", "projeto", None)


def _files(root: Path) -> list[str]:
    return sorted(p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file())


def test_volume_names():
    assert archives.is_later_volume(Path("x.part2.rar"))
    assert archives.is_later_volume(Path("x.part10.rar"))
    assert not archives.is_later_volume(Path("x.part1.rar"))
    assert not archives.is_later_volume(Path("x.part01.rar"))
    assert not archives.is_later_volume(Path("x.rar"))
    assert archives.stem(Path("video.part1.rar")) == "video"
    assert archives.stem(Path("cartao.rar")) == "cartao"


@needs_tool
@pytest.mark.parametrize("name", ["cartao.rar", "cartao.7z"])
def test_import_archive_from_outside_then_undo(name, tmp_path):
    src = tmp_path / "Downloads"
    src.mkdir()
    shutil.copy(DATA / name, src / name)
    proj = _proj(tmp_path)
    entry = ops.ingest(proj, [src / name])
    inbox = proj.root / "00_ENTRADA"
    got = _files(inbox)
    assert [g.split("/", 2)[-1] for g in got] == [
        "CARTAO/DCIM/C0001.MP4", "CARTAO/DCIM/C0001M01.XML", "CARTAO/DCIM/DSC0001.JPG"]  # sem ._lixo
    assert all(a["type"] == "extract" for a in entry["actions"]) and len(entry["actions"]) == 3
    assert not (proj.state / ops.TMP_DIR).exists() or not any((proj.state / ops.TMP_DIR).iterdir())
    assert (src / name).exists()                       # o original fica onde estava

    again = ops.ingest(proj, [src / name])             # reimportar não duplica
    assert again["actions"] == []

    ops.undo(proj)
    ops.undo(proj)
    assert _files(inbox) == [] and (src / name).exists()


@needs_tool
def test_archive_only_video_keeps_its_sidecar(tmp_path):
    proj = _proj(tmp_path)
    shutil.copy(DATA / "cartao.7z", tmp_path / "cartao.7z")
    ops.ingest(proj, [tmp_path / "cartao.7z"], kinds={"video"})
    names = [Path(f).name for f in _files(proj.root / "00_ENTRADA")]
    assert names == ["C0001.MP4", "C0001M01.XML"]


def test_rar_dropped_in_project_folder_is_extracted_in_place(tmp_path, monkeypatch):
    # como no ZANCA: cria a pasta, joga o .rar dentro e organiza
    root = tmp_path / "ZANCA"
    root.mkdir()
    (root / "material.part1.rar").write_bytes(b"rar-falso-1")
    (root / "material.part2.rar").write_bytes(b"rar-falso-2")
    calls = []

    def fake_extract(archive, out):
        calls.append(archive.name)
        (out / "DCIM").mkdir(parents=True)
        (out / "DCIM" / "C0001.MP4").write_bytes(b"video")
        return "fake"

    monkeypatch.setattr(archives, "extract_all", fake_extract)
    proj = Project.create(root, "ZANCA", "cliente", "Zanca")
    ops.ingest(proj, [root])
    assert calls == ["material.part1.rar"]               # a parte 2 é lida junto com a 1
    assert (root / "material" / "DCIM" / "C0001.MP4").exists()
    catalog.discover(proj)
    dsts = {Path(m["src"]).name: m["dst"] for m in ops.plan(proj, layout="selecao")}
    assert dsts["material.part1.rar"].startswith("99_OUTROS/ZIPS/")
    assert dsts["material.part2.rar"].startswith("99_OUTROS/ZIPS/")


def test_no_tool_gives_install_hint(tmp_path, monkeypatch):
    monkeypatch.setattr(archives, "tools", lambda: [])
    with pytest.raises(RuntimeError, match="brew install unar"):
        archives.extract_all(DATA / "cartao.rar", tmp_path / "out")


def test_falls_back_to_next_tool_when_one_fails(tmp_path, monkeypatch):
    monkeypatch.setattr(archives, "tools", lambda: [("bsdtar", "ferramenta-que-falha"), ("7z", "outra")])
    used = []

    class Res:
        def __init__(self, ok):
            self.returncode, self.stderr, self.stdout = (0 if ok else 1), "", ""

    def fake_run(cmd, **kw):
        used.append(cmd[0])
        if cmd[0] == "outra":
            out = Path(next(c[2:] for c in cmd if c.startswith("-o")))
            (out / "a.MP4").write_bytes(b"x")
            return Res(True)
        return Res(False)

    monkeypatch.setattr(archives.subprocess, "run", fake_run)
    assert archives.extract_all(DATA / "cartao.rar", tmp_path / "out") == "7z"
    assert used == ["ferramenta-que-falha", "outra"]


@pytest.mark.skipif(not any(k in ("7z", "unrar", "unar") for k, _ in archives.tools()),
                    reason="RAR em partes precisa de 7-Zip ou unrar")
def test_multi_volume_rar(tmp_path):
    src = tmp_path / "Downloads"
    src.mkdir()
    for n in ("grande.part1.rar", "grande.part2.rar"):
        shutil.copy(DATA / n, src / n)
    proj = _proj(tmp_path)
    ops.ingest(proj, [src])
    names = sorted(Path(f).name for f in _files(proj.root / "00_ENTRADA"))
    assert names == ["C0001.MP4", "C0001M01.XML", "DSC0001.JPG"]


@pytest.mark.skipif(not any(k == "bsdtar" for k, _ in archives.tools()), reason="sem bsdtar")
@pytest.mark.parametrize("name", ["cartao.rar", "cartao.7z"])
def test_system_tar_opens_rar_and_7z(name, tmp_path, monkeypatch):
    # o `tar` que já vem no Mac e no Windows 10/11 basta: ninguém precisa instalar nada
    only_tar = [t for t in archives.tools() if t[0] == "bsdtar"]
    monkeypatch.setattr(archives, "tools", lambda: only_tar)
    assert archives.extract_all(DATA / name, tmp_path / "out") == "bsdtar"
    assert (tmp_path / "out" / "CARTAO" / "DCIM" / "C0001.MP4").is_file()


def test_broken_archive_is_skipped_and_the_rest_is_imported(tmp_path, monkeypatch):
    src = tmp_path / "Downloads"
    src.mkdir()
    (src / "com_senha.rar").write_bytes(b"x")
    (src / "IMG_0001.MOV").write_bytes(b"video")

    def fail(archive, out):
        raise RuntimeError("senha?")

    monkeypatch.setattr(archives, "extract_all", fail)
    proj = _proj(tmp_path)
    entry = ops.ingest(proj, [src])
    assert "1 compactados com erro" in entry["summary"] and not entry.get("partial")
    assert [Path(f).name for f in _files(proj.root / "00_ENTRADA")] == ["IMG_0001.MOV"]


def test_archive_that_hangs_while_listing_does_not_abort_the_import(tmp_path, monkeypatch):
    import subprocess
    src = tmp_path / "Downloads"
    src.mkdir()
    (src / "travado.7z").write_bytes(b"x")
    (src / "IMG_0001.MOV").write_bytes(b"video")

    def hang(archive):
        raise subprocess.TimeoutExpired("7z", 600)

    monkeypatch.setattr(archives, "list_names", hang)
    entry = ops.ingest(_proj(tmp_path), [src])
    assert "1 compactados com erro" in entry["summary"]


@pytest.mark.skipif(not any(k == "unar" for k, _ in archives.tools()), reason="sem unar")
def test_unar_opens_multi_volume_rar(tmp_path, monkeypatch):
    # no Mac, RAR em partes depende do unar (brew install unar)
    only = [t for t in archives.tools() if t[0] == "unar"]
    monkeypatch.setattr(archives, "tools", lambda: only)
    assert archives.extract_all(DATA / "grande.part1.rar", tmp_path / "out") == "unar"
    assert (tmp_path / "out" / "CARTAO" / "DCIM" / "C0001.MP4").is_file()
