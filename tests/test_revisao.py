"""Regressões da revisão completa: cada teste reproduz um bug encontrado."""
import os
import time
import zipfile
from pathlib import Path

import pytest

from raw_organize import analyze, davinci, ops
from raw_organize.project import Project


def _proj(tmp_path, name="P"):
    return Project.create(tmp_path / name, "teste", "projeto", None)


def _zip(path: Path, members: dict[str, bytes], date=(2021, 5, 6, 7, 8, 10)) -> Path:
    with zipfile.ZipFile(path, "w") as zf:
        for name, data in members.items():
            zf.writestr(zipfile.ZipInfo(name, date_time=date), data)
    return path


def test_undo_keeps_extracted_files_when_the_zip_is_gone(tmp_path, capsys):
    # o usuário apagou o .zip dos Downloads: desfazer não pode apagar a única cópia que sobrou
    src = tmp_path / "Downloads"
    src.mkdir()
    z = _zip(src / "cartao.zip", {"DCIM/C0001.MP4": b"video"})
    proj = _proj(tmp_path)
    ops.ingest(proj, [z])
    extracted = next((proj.root / "00_ENTRADA").rglob("C0001.MP4"))
    z.unlink()
    ops.undo(proj)
    assert extracted.read_bytes() == b"video"
    assert "o compactado original não existe mais" in capsys.readouterr().err


def test_zip_extraction_keeps_the_recording_date(tmp_path):
    # sem a data original, created_at vira a hora da importação (quebra grupos de take e pastas por data)
    z = _zip(tmp_path / "cartao.zip", {"DCIM/C0001.MP4": b"video"})
    proj = _proj(tmp_path)
    ops.ingest(proj, [z])
    extracted = next((proj.root / "00_ENTRADA").rglob("C0001.MP4"))
    expected = time.mktime((2021, 5, 6, 7, 8, 10, 0, 0, -1))
    assert abs(extracted.stat().st_mtime - expected) < 2


def _two_videos(proj):
    inbox = proj.root / "00_ENTRADA"
    inbox.mkdir(exist_ok=True)
    (inbox / "BOM.MP4").write_bytes(b"bom")
    (inbox / "RUIM.MP4").write_bytes(b"ruim-diferente")


def test_one_broken_clip_does_not_abort_the_analysis(tmp_path, monkeypatch):
    proj = _proj(tmp_path)
    _two_videos(proj)

    def fake(proj, clip, sheets):
        if clip["path"].endswith("RUIM.MP4"):
            raise OSError("arquivo travado no SSD")
        clip.update(duration=10.0, analyzed_at="agora")
        return clip

    monkeypatch.setattr(ops, "_analyze_one", fake)
    entry = ops.analyze_project(proj, jobs=2, sheets=False)
    by_name = {Path(c["path"]).name: c for c in proj.clips.values()}
    assert "analyzed_at" in by_name["BOM.MP4"] and "score" in by_name["BOM.MP4"]
    assert "arquivo travado" in by_name["RUIM.MP4"]["analysis_error"]
    assert "1 com erro" in entry["summary"]


def test_ctrl_c_keeps_what_was_already_analyzed(tmp_path, monkeypatch):
    proj = _proj(tmp_path)
    _two_videos(proj)

    def fake(proj, clip, sheets):
        if clip["path"].endswith("RUIM.MP4"):
            raise KeyboardInterrupt
        clip.update(duration=10.0, analyzed_at="agora")
        return clip

    monkeypatch.setattr(ops, "_analyze_one", fake)
    with pytest.raises(KeyboardInterrupt):
        ops.analyze_project(proj, jobs=1, sheets=False)
    saved = Project(proj.root).clips.values()
    assert any(Path(c["path"]).name == "BOM.MP4" and "analyzed_at" in c for c in saved)


def test_unreadable_video_is_not_called_an_accidental_trigger():
    score, reasons = analyze.score_clip({"kind": "video", "metrics": {}}, None)
    assert any("não consegui ler o vídeo" in r for r in reasons)
    assert not any("disparo acidental" in r for r in reasons)


def test_photo_stops_being_duplicate_when_the_original_is_gone(tmp_path):
    proj = _proj(tmp_path)
    inbox = proj.root / "00_ENTRADA"
    inbox.mkdir(exist_ok=True)
    (inbox / "IMG_0001.JPG").write_bytes(b"foto")
    (inbox / "IMG_0001 (1).JPG").write_bytes(b"foto")
    ops.analyze_project(proj, sheets=False)
    copy = next(c for c in proj.clips.values() if "(1)" in c["path"])
    assert copy["rating"] == "duplicado"
    (inbox / "IMG_0001.JPG").unlink()
    ops.analyze_project(proj, sheets=False)
    assert copy.get("rating") != "duplicado"
    dst = next(m["dst"] for m in ops.plan(proj) if "(1)" in m["src"])
    assert not dst.startswith("98_DUPLICADOS")


def test_interrupted_move_is_checked_inside_the_project(tmp_path, monkeypatch):
    # src relativo ao projeto, não à pasta de onde o comando foi chamado
    proj = _proj(tmp_path)
    (proj.root / "00_ENTRADA").mkdir(exist_ok=True)
    (proj.root / "00_ENTRADA" / "A.MP4").write_bytes(b"original")
    (proj.root / "01_SELECTS").mkdir()
    (proj.root / "01_SELECTS" / "A.MP4").write_bytes(b"meia-co")
    monkeypatch.chdir(tmp_path)
    finished = ops._cleanup_incomplete(
        proj, {"type": "move", "src": "00_ENTRADA/A.MP4", "dst": "01_SELECTS/A.MP4"})
    assert finished is False
    assert not (proj.root / "01_SELECTS" / "A.MP4").exists()
    assert (proj.root / "00_ENTRADA" / "A.MP4").read_bytes() == b"original"


def test_resolve_install_name_is_safe_on_windows(tmp_path, monkeypatch):
    proj = Project.create(tmp_path / "P", "Cliente: Zanca/2026?", "projeto", None)
    monkeypatch.setattr(davinci, "resolve_scripts_dir", lambda: tmp_path / "Scripts")
    res = davinci.export(proj, install=True)
    name = Path(res["instalado"]).name
    assert Path(res["instalado"]).parent == tmp_path / "Scripts"
    assert not set(name) & set(':/\\?*"<>|')
