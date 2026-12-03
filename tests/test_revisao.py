"""Regressões da revisão completa: cada teste reproduz um bug encontrado."""
import time
import zipfile
from pathlib import Path

import pytest

from raw_organize import analyze, catalog, davinci, ops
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

    monkeypatch.setattr(catalog, "_analyze_one", fake)
    entry = catalog.analyze_project(proj, jobs=2, sheets=False)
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

    monkeypatch.setattr(catalog, "_analyze_one", fake)
    with pytest.raises(KeyboardInterrupt):
        catalog.analyze_project(proj, jobs=1, sheets=False)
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
    catalog.analyze_project(proj, sheets=False)
    copy = next(c for c in proj.clips.values() if "(1)" in c["path"])
    assert copy["rating"] == "duplicado"
    (inbox / "IMG_0001.JPG").unlink()
    catalog.analyze_project(proj, sheets=False)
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


# ---- segunda rodada (revisão em dois eixos: padrões e spec)

def test_undo_keeps_the_copy_when_the_card_was_reformatted(tmp_path, capsys):
    # cartão formatado e regravado: mesmo nome na origem, outro take. Desfazer não pode apagar a cópia.
    card = tmp_path / "CARTAO" / "DCIM"
    card.mkdir(parents=True)
    (card / "C0001.MP4").write_bytes(b"take antigo")
    proj = _proj(tmp_path)
    ops.ingest(proj, [tmp_path / "CARTAO"])
    copy = next((proj.root / "00_ENTRADA").rglob("C0001.MP4"))
    (card / "C0001.MP4").write_bytes(b"take novo, outro conteudo")
    ops.undo(proj)
    assert copy.read_bytes() == b"take antigo"
    assert "não é mais o mesmo" in capsys.readouterr().err


def test_undo_keeps_extracted_files_when_the_zip_was_replaced(tmp_path, capsys):
    src = tmp_path / "Downloads"
    src.mkdir()
    z = _zip(src / "cartao.zip", {"DCIM/C0001.MP4": b"video"})
    proj = _proj(tmp_path)
    ops.ingest(proj, [z])
    extracted = next((proj.root / "00_ENTRADA").rglob("C0001.MP4"))
    _zip(z, {"DCIM/OUTRO.MP4": b"outro material, outro tamanho"})
    ops.undo(proj)
    assert extracted.read_bytes() == b"video"
    assert "não é mais o mesmo" in capsys.readouterr().err


def test_undo_of_pontuar_brings_back_the_old_thresholds(tmp_path):
    from raw_organize import cli
    proj = _proj(tmp_path)
    cli.main(["pontuar", "-p", str(proj.root), "--select", "90"])
    assert Project(proj.root).meta["scoring"]["select"] == 90
    ops.undo(Project(proj.root))
    assert "select" not in (Project(proj.root).meta.get("scoring") or {})


def test_undo_of_organizar_brings_back_the_old_layout(tmp_path):
    from raw_organize import cli
    proj = _proj(tmp_path)
    (proj.root / "00_ENTRADA").mkdir(exist_ok=True)
    (proj.root / "00_ENTRADA" / "C0001.MP4").write_bytes(b"video")
    catalog.discover(proj)
    proj.save()
    before = proj.meta["layout"]
    cli.main(["organizar", "-p", str(proj.root), "--layout", "camera", "--aplicar"])
    assert Project(proj.root).meta["layout"] == "camera"
    ops.undo(Project(proj.root))
    assert Project(proj.root).meta["layout"] == before


def test_layout_is_not_saved_when_there_is_nothing_to_move(tmp_path):
    from raw_organize import cli
    proj = _proj(tmp_path)
    before = proj.meta["layout"]
    cli.main(["organizar", "-p", str(proj.root), "--layout", "camera", "--aplicar"])
    assert Project(proj.root).meta["layout"] == before


def test_analysis_summary_says_how_each_camera_was_detected(tmp_path, capsys):
    from raw_organize import cli
    proj = _proj(tmp_path)
    proj.clips["a"] = {"id": "a", "path": "00_ENTRADA/C0001.MP4", "kind": "video", "rating": "usavel",
                       "score": 60, "camera": {"label": "FX30", "name": "Sony FX30",
                                               "source": "sony-xml", "confidence": "alta"}}
    cli._print_summary(proj)
    assert "Sony FX30 (XML da Sony, confiança alta)" in capsys.readouterr().out


def test_old_snapshots_still_restore(tmp_path):
    # projetos criados antes desta versão têm snapshots só com os clipes
    import json
    proj = _proj(tmp_path)
    (proj.state / "snapshots").mkdir(exist_ok=True)
    (proj.state / "snapshots" / "op-velha.json").write_text(
        json.dumps({"clips": {"abc": {"id": "abc", "path": "x.MOV", "kind": "video"}}}), encoding="utf-8")
    layout = proj.meta["layout"]
    assert proj.restore_snapshot("op-velha")
    assert "abc" in proj.clips and proj.meta["layout"] == layout


# ---- terceira rodada (o que ficou da revisão em dois eixos)

def _memory(proj) -> str:
    return (proj.root / "MEMORIA.md").read_text(encoding="utf-8")


def test_undo_removes_the_review_notes_it_wrote_in_memory(tmp_path):
    proj = _proj(tmp_path)
    (proj.root / "00_ENTRADA").mkdir(exist_ok=True)
    (proj.root / "00_ENTRADA" / "C0001.MP4").write_bytes(b"video")
    catalog.discover(proj)
    proj.save()
    ops.rate(proj, "C0001.MP4", "descarte", "foco errado", by="ia")
    ops.name_clip(proj, "C0001.MP4", "Agachamento", "bom ângulo", by="ia")
    assert "foco errado" in _memory(proj) and "sugere nome **Agachamento**" in _memory(proj)
    ops.undo(proj)  # o histórico automático ainda cita a operação (riscada); a anotação sai
    assert "sugere nome **Agachamento**" not in _memory(proj) and "foco errado" in _memory(proj)
    ops.undo(proj)
    assert "foco errado" not in _memory(proj)


def test_undo_keeps_memory_lines_written_by_hand(tmp_path):
    proj = _proj(tmp_path)
    (proj.root / "00_ENTRADA").mkdir(exist_ok=True)
    (proj.root / "00_ENTRADA" / "C0001.MP4").write_bytes(b"video")
    catalog.discover(proj)
    proj.save()
    ops.rate(proj, "C0001.MP4", None, "cliente adorou", by="voce")
    mem = proj.root / "MEMORIA.md"
    mem.write_text(_memory(proj) + "\n- anotação minha: cliente adorou\n", encoding="utf-8")
    ops.undo(proj)
    assert "anotação minha: cliente adorou" in _memory(proj)


def test_memory_without_auto_markers_keeps_handwritten_notes(tmp_path):
    proj = _proj(tmp_path)
    mem = proj.root / "MEMORIA.md"
    mem.write_text("# Memória\n\nMinhas notas que eu escrevi à mão.\n", encoding="utf-8")
    proj.write_memory()
    text = _memory(proj)
    assert "Minhas notas que eu escrevi à mão." in text
    assert "Status (automático)" in text


def test_every_scoring_weight_can_be_tuned_per_project():
    # CLAUDE.md: as heurísticas ficam em analyze.SCORING (nada de número solto dentro da função)
    short = {"kind": "video", "duration": 1.0, "metrics": {}}
    assert analyze.score_clip(short, None)[0] == analyze.SCORING["base"] + analyze.SCORING["too_short_pts"]
    assert analyze.score_clip(short, None, {"too_short_pts": -10})[0] == analyze.SCORING["base"] - 10
    sharp = {"kind": "video", "duration": 5.0, "metrics": {"blur": 2.0, "black_ratio": 0}}
    assert analyze.score_clip(sharp, 4.0, {"sharp_pts": 20})[0] - analyze.score_clip(sharp, 4.0)[0] == 12
    last = {"kind": "video", "duration": 5.0, "metrics": {}, "last_attempt": True}
    assert analyze.score_clip(last, None, {"last_attempt_pts": 0})[0] == analyze.SCORING["base"]


def test_undo_removes_memory_lines_from_a_windows_file(tmp_path):
    # no Windows o MEMORIA.md fica com \r\n (write_text ou editor); o desfazer precisa achar a linha mesmo assim
    proj = _proj(tmp_path)
    (proj.root / "00_ENTRADA").mkdir(exist_ok=True)
    (proj.root / "00_ENTRADA" / "C0001.MP4").write_bytes(b"video")
    catalog.discover(proj)
    proj.save()
    ops.name_clip(proj, "C0001.MP4", "Agachamento", "bom ângulo", by="ia")
    mem = proj.root / "MEMORIA.md"
    mem.write_bytes(mem.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
    ops.undo(proj)
    assert "sugere nome **Agachamento**" not in _memory(proj)
