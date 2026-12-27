"""Situações do dia a dia que já deram (ou dariam) problema: reimportar, pasta com arquivos do
editor, SSD desconectado, memória salva em outro formato, estado cortado no meio."""
import errno
import shutil

import pytest

from raw_organize import catalog, cli, ops
from raw_organize.project import MEMORY_FILE, Project


def _proj(tmp_path, root=None, name="teste"):
    return Project.create(root or tmp_path / "P", name, "projeto", None)


def _card(path, *names):
    path.mkdir(parents=True, exist_ok=True)
    for n in names:
        (path / n).write_bytes(f"video {n}".encode())
    return path


def _files(root):
    return sorted(p.relative_to(root).as_posix() for p in root.rglob("*")
                  if p.is_file() and ".raw-organize" not in p.parts and "_REVIEW" not in p.parts)


def _media(root):
    return [f for f in _files(root) if f.upper().endswith((".MP4", ".MOV"))]


def test_reimporting_the_card_after_organizing_brings_only_what_is_new(tmp_path):
    card = _card(tmp_path / "CARTAO", "C0001.MP4", "C0002.MP4")
    proj = _proj(tmp_path)
    ops.ingest(proj, [card])
    catalog.discover(proj)
    ops.apply_plan(proj, ops.plan(proj, layout="selecao"))
    (card / "C0003.MP4").write_bytes(b"take novo")
    entry = ops.ingest(proj, [card])
    assert [a["src"].rsplit("/", 1)[-1].rsplit("\\", 1)[-1] for a in entry["actions"]] == ["C0003.MP4"]
    assert len(_media(proj.root)) == 3


def test_importing_a_folder_that_contains_the_project_does_not_copy_the_project_into_itself(tmp_path):
    dump = _card(tmp_path / "DUMP", "C0001.MP4")
    proj = _proj(tmp_path, root=dump / "PROJETO")
    ops.ingest(proj, [dump])
    again = ops.ingest(proj, [dump])
    assert again["actions"] == []
    assert _media(proj.root) == ["00_ENTRADA/DUMP/C0001.MP4"]


def test_organize_leaves_editor_files_and_root_documents_alone(tmp_path):
    root = tmp_path / "ZANCA"
    _card(root / "DCIM", "C0001.MP4")
    _card(root / "Adobe Premiere Pro Video Previews" / "x", "preview.mov")
    _card(root / "Adobe Premiere Pro Auto-Save", "zanca-1.prproj")
    _card(root / "CacheClip", "cache.mov")
    for n in ("zanca.prproj", "edicao.drp", "roteiro.pdf", "cor.cube"):
        (root / n).write_bytes(b"meu arquivo")
    proj = _proj(tmp_path, root=root)
    catalog.discover(proj)
    assert [m["src"] for m in ops.plan(proj, layout="selecao")] == ["DCIM/C0001.MP4"]


@pytest.mark.parametrize("cmd", [["abrir", "Zanca"], ["status", "-p", "Zanca"]])
def test_disconnected_drive_gives_a_message_not_a_traceback(tmp_path, cmd):
    proj = _proj(tmp_path, root=tmp_path / "SSD" / "ZANCA", name="Zanca")
    shutil.rmtree(proj.root)
    with pytest.raises(SystemExit, match="SSD"):
        cli.main(cmd)


def test_open_reads_a_memory_saved_by_an_old_windows_editor(tmp_path, capsys):
    proj = _proj(tmp_path, name="Zanca")
    mem = proj.root / MEMORY_FILE
    mem.write_bytes(mem.read_text(encoding="utf-8").encode("cp1252", errors="replace") + b"\ncora\xe7\xe3o\n")
    cli.main(["abrir", "Zanca"])
    assert "coração" in capsys.readouterr().out


@pytest.mark.parametrize("cmd", ["importar", "organizar"])
def test_unknown_type_is_an_error_instead_of_doing_nothing(tmp_path, cmd):
    proj = _proj(tmp_path)
    args = [cmd, str(tmp_path)] if cmd == "importar" else [cmd]
    with pytest.raises(SystemExit, match="foto"):
        cli.main([*args, "--tipos", "video,foto", "-p", str(proj.root)])


def test_analysis_tells_why_files_failed(tmp_path, capsys, monkeypatch):
    proj = _proj(tmp_path)
    _card(proj.root / "00_ENTRADA", "C0001.MP4")

    def boom(*a):
        raise RuntimeError("ffmpeg não encontrado. Instale o FFmpeg")

    monkeypatch.setattr(catalog, "_analyze_one", boom)
    cli.main(["analisar", "-p", str(proj.root)])
    assert "ffmpeg não encontrado" in capsys.readouterr().out


def test_journal_cut_by_a_power_failure_does_not_lock_the_project(tmp_path):
    proj = _proj(tmp_path)
    ops.ingest(proj, [_card(tmp_path / "A", "C0001.MP4")])
    with (proj.state / "journal.jsonl").open("a", encoding="utf-8") as f:
        f.write('{"id": "op-cortada", "kind": "impor')
    fresh = Project(proj.root)
    assert [e["kind"] for e in fresh.journal()] == ["importar"]
    ops.ingest(fresh, [_card(tmp_path / "B", "C0002.MP4")])
    assert [e["kind"] for e in Project(proj.root).journal()] == ["importar", "importar"]


def test_second_project_with_the_same_name_does_not_hide_the_first(tmp_path):
    _proj(tmp_path, root=tmp_path / "A", name="Zanca")
    with pytest.raises(SystemExit, match="Zanca"):
        _proj(tmp_path, root=tmp_path / "B", name="zanca")


@pytest.mark.parametrize("args", [["--select", "40", "--descarte", "60"], ["--select", "140"]])
def test_thresholds_that_make_no_sense_are_refused(tmp_path, args):
    proj = _proj(tmp_path)
    with pytest.raises(SystemExit, match="limiar"):
        cli.main(["pontuar", *args, "-p", str(proj.root)])


def test_full_disk_gives_a_message_and_says_how_to_resume(tmp_path, monkeypatch):
    proj = _proj(tmp_path)
    card = _card(tmp_path / "CARTAO", "C0001.MP4")

    def full(*a, **kw):
        raise OSError(errno.ENOSPC, "No space left on device")

    monkeypatch.setattr(ops.shutil, "copy2", full)
    with pytest.raises(SystemExit, match="disco cheio"):
        cli.main(["importar", str(card), "-p", str(proj.root)])


def test_sidecars_follow_their_clip_on_reimport_even_after_a_name_collision(tmp_path):
    a = _card(tmp_path / "CAM_A", "C0001.MP4", "C0001M01.XML")
    b = tmp_path / "CAM_B"
    b.mkdir()
    (b / "C0001.MP4").write_bytes(b"outra camera, outro tamanho")
    (b / "C0001M01.XML").write_bytes(b"<xml/> da outra camera")
    proj = _proj(tmp_path)
    ops.ingest(proj, [a, b])
    catalog.discover(proj)
    ops.apply_plan(proj, ops.plan(proj, layout="selecao"))  # um dos dois vira C0001_2
    assert ops.ingest(proj, [a, b])["actions"] == []


def test_documents_that_came_with_an_import_are_still_organized(tmp_path):
    proj = _proj(tmp_path)
    ops.ingest(proj, [_card(tmp_path / "CARTAO", "C0001.MP4", "roteiro.pdf")])
    catalog.discover(proj)
    ops.apply_plan(proj, ops.plan(proj, layout="selecao"))
    assert "99_OUTROS/SIDECARS_E_OUTROS/roteiro.pdf" in _files(proj.root)


def test_sony_thumbnails_and_proxies_are_not_takes_or_photos(tmp_path):
    card = tmp_path / "CARTAO"
    _card(card / "PRIVATE" / "M4ROOT" / "CLIP", "C0001.MP4")
    _card(card / "PRIVATE" / "M4ROOT" / "SUB", "C0001S03.MP4")
    _card(card / "PRIVATE" / "M4ROOT" / "THMBNL", "C0001T01.JPG")
    proj = _proj(tmp_path)
    ops.ingest(proj, [card])
    catalog.discover(proj)
    kinds = {c["original_name"]: c["kind"] for c in proj.clips.values()}
    assert kinds == {"C0001.MP4": "video", "C0001S03.MP4": "other", "C0001T01.JPG": "other"}


def test_history_names_the_layout_that_was_applied_and_undo_restores_the_old_one(tmp_path):
    proj = _proj(tmp_path)
    ops.ingest(proj, [_card(tmp_path / "CARTAO", "C0001.MP4")])
    catalog.discover(proj)
    proj.save()
    cli.main(["organizar", "--layout", "selecao", "--aplicar", "-p", str(proj.root)])
    after = Project(proj.root)
    assert "layout selecao" in after.journal()[-1]["summary"]
    assert after.meta["layout"] == "selecao"
    cli.main(["voltar", "-p", str(proj.root)])
    assert Project(proj.root).meta["layout"] == "rating"
