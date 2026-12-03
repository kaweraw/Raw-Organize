"""Casos que vieram do teste real com a Fuji X-H2S (docs/testes/TESTE_1.md) e do projeto ZANCA."""
import json
import shutil
from pathlib import Path

import pytest

from conftest import needs_ffmpeg
from raw_organize import cameras, catalog, ops
from raw_organize.project import Project

pytestmark = needs_ffmpeg


@pytest.fixture(scope="session")
def fuji_template(tmp_path_factory):
    from fixtures import make_fuji_card, make_hdr_sdr_pair
    root = tmp_path_factory.mktemp("fuji")
    make_fuji_card(root)
    make_hdr_sdr_pair(root)
    return root


@pytest.fixture
def media(fuji_template, tmp_path):
    dst = tmp_path / "MEDIA"
    shutil.copytree(fuji_template, dst)
    return dst


def _proj(tmp_path):
    return Project.create(tmp_path / "P", "teste", "projeto", None)


def _clip(proj, name):
    return next(c for c in proj.clips.values() if Path(c["path"]).name == name)


# --- tarefa 3: câmera pelo cartão -------------------------------------------------------------

def test_ffdb_file_name_identifies_fuji_model(tmp_path):
    (tmp_path / "FFDB").mkdir()
    (tmp_path / "FFDB" / "FFDB_X_H2S_0001.db").write_text("x")
    hint = cameras.card_hint(tmp_path / "DCIM" / "100_FUJI")
    assert hint == {"make": "Fujifilm", "model": "X-H2S", "source": "cartão (FFDB)"}


def test_fuji_card_with_custom_prefix_is_detected_as_xh2s(media, tmp_path):
    proj = _proj(tmp_path)
    ops.ingest(proj, [media / "FUJI_CARD"])
    catalog.analyze_project(proj, sheets=False)
    cam = _clip(proj, "KAWE0010.MOV")["camera"]
    assert (cam["name"], cam["label"]) == ("Fujifilm X-H2S", "XH2S")


# --- tarefa 4: arquivo solto e só vídeo ---------------------------------------------------------

def test_import_loose_files_keeps_card_camera(media, tmp_path):
    proj = _proj(tmp_path)
    dcim = media / "FUJI_CARD" / "DCIM" / "100_FUJI"
    ops.ingest(proj, [dcim / "KAWE0010.MOV", dcim / "KAWE0066.MOV"])
    catalog.analyze_project(proj, sheets=False)
    names = sorted(Path(c["path"]).name for c in proj.clips.values())
    assert names == ["KAWE0010.MOV", "KAWE0066.MOV"]
    assert _clip(proj, "KAWE0010.MOV")["camera"]["model"] == "X-H2S"  # FFDB achado acima do arquivo


def test_import_only_video_skips_photos(media, tmp_path):
    proj = _proj(tmp_path)
    ops.ingest(proj, [media / "FUJI_CARD"], kinds={"video"})
    catalog.analyze_project(proj, sheets=False)
    assert not any(c["kind"] == "photo" for c in proj.clips.values())
    assert any(c["kind"] == "video" for c in proj.clips.values())


# --- tarefas 2, 6, 7: especiais, duplicados, cópias ---------------------------------------------

def test_card_sorting_specials_duplicates_and_copies(media, tmp_path):
    proj = _proj(tmp_path)
    ops.ingest(proj, [media / "FUJI_CARD", media / "ZANCA_ZIP"])
    catalog.analyze_project(proj, sheets=False)

    special = _clip(proj, "KAWE0066.MOV")
    assert special["rating"] == "especial"

    dup = _clip(proj, "KAWE0010 (1).MOV")
    assert dup["rating"] == "duplicado" and dup["duplicate_of"] == _clip(proj, "KAWE0010.MOV")["id"]

    sdr = _clip(proj, "0ebbce82_download.mp4")
    assert sdr["rating"] == "copia" and sdr["copy_of"] == _clip(proj, "IMG_1639.MOV")["id"]
    assert any("SDR" in r for r in sdr["reasons"])
    assert _clip(proj, "IMG_1639.MOV")["rating"] != "copia"

    dsts = {Path(m["dst"]).name: m["dst"] for m in ops.plan(proj)}
    assert dsts["KAWE0066.MOV"].startswith("06_ESPECIAIS/")
    assert dsts["KAWE0010 (1).MOV"].startswith("98_DUPLICADOS/")
    assert dsts["0ebbce82_download.mp4"].startswith("97_COPIAS/")


def test_different_takes_from_same_camera_are_not_copies(dump, tmp_path):
    # o cartão FX30 falso tem takes com o mesmo conteúdo de teste e specs idênticas
    proj = _proj(tmp_path)
    ops.ingest(proj, [dump / "CARTAO_FX30"])
    catalog.analyze_project(proj, sheets=False)
    assert not any(c.get("copy_of") for c in proj.clips.values())


# --- tarefa 5: importação interrompida ----------------------------------------------------------

def test_interrupted_import_is_recorded_and_resumable(media, tmp_path, monkeypatch):
    proj = _proj(tmp_path)
    real_copy = shutil.copy2
    calls = {"n": 0}

    def flaky_copy(src, dst, *a, **k):
        calls["n"] += 1
        if calls["n"] == 3:
            Path(dst).write_bytes(b"pela metade")  # simula cópia cortada no meio
            raise KeyboardInterrupt
        return real_copy(src, dst, *a, **k)

    monkeypatch.setattr(ops.shutil, "copy2", flaky_copy)
    with pytest.raises(KeyboardInterrupt):
        ops.ingest(proj, [media / "FUJI_CARD"])
    monkeypatch.setattr(ops.shutil, "copy2", real_copy)

    partial = proj.journal()[-1]
    assert partial.get("partial") and len(partial["actions"]) == 2
    inbox_files = [p for p in (proj.root / "00_ENTRADA").rglob("*") if p.is_file()]
    assert len(inbox_files) == 2                      # o arquivo cortado foi removido

    second = ops.ingest(proj, [media / "FUJI_CARD"])  # retomar: só traz o que faltou
    total = sum(1 for p in (media / "FUJI_CARD").rglob("*") if p.is_file())
    assert len(second["actions"]) == total - 2
    assert len({str(p.relative_to(proj.root / "00_ENTRADA")) for p in
                (proj.root / "00_ENTRADA").rglob("*") if p.is_file()}) == total


def test_crash_without_cleanup_is_recovered_on_next_command(media, tmp_path):
    proj = _proj(tmp_path)
    dst = proj.root / "00_ENTRADA" / "FUJI_CARD" / "x.MOV"
    dst.parent.mkdir(parents=True)
    dst.write_bytes(b"cortado")
    src = media / "FUJI_CARD" / "DCIM" / "100_FUJI" / "KAWE0010.MOV"
    pending = proj.state / "pendente.jsonl"
    pending.write_text("\n".join(json.dumps(x) for x in [
        {"op": "op-teste", "kind": "importar", "ts": "2026-12-02T10:00:00"},
        {"action": {"type": "copy", "src": str(src), "dst": "00_ENTRADA/FUJI_CARD/x.MOV"}},
    ]) + "\n")
    proj2 = ops.recover_pending(Project(proj.root))
    entry = proj2.journal()[-1]
    assert entry["id"] == "op-teste" and entry["partial"] and entry["actions"] == []
    assert not dst.exists() and not pending.exists()


def test_two_cards_with_same_name_never_overwrite(media, tmp_path):
    proj = _proj(tmp_path)
    ops.ingest(proj, [media / "FUJI_CARD"])
    other = tmp_path / "outro" / "FUJI_CARD" / "DCIM" / "100_FUJI"
    other.mkdir(parents=True)
    (other / "KAWE0010.MOV").write_bytes(b"outro cartao, outro arquivo")
    ops.ingest(proj, [tmp_path / "outro" / "FUJI_CARD"])
    first = proj.root / "00_ENTRADA" / "FUJI_CARD" / "DCIM" / "100_FUJI" / "KAWE0010.MOV"
    assert first.read_bytes() == (media / "FUJI_CARD/DCIM/100_FUJI/KAWE0010.MOV").read_bytes()
    copies = [p for p in (proj.root / "00_ENTRADA").rglob("KAWE0010*.MOV") if "(1)" not in p.name]
    assert len(copies) == 2


# --- tarefas 8 e 9: layout e nomes --------------------------------------------------------------

def test_selection_layout_has_no_camera_folder_and_can_skip_photos(media, tmp_path):
    proj = _proj(tmp_path)
    ops.ingest(proj, [media / "FUJI_CARD"])
    catalog.analyze_project(proj, sheets=False)
    moves = ops.plan(proj, layout="selecao", kinds={"video"})
    assert {Path(m["dst"]).parts[0] for m in moves} <= {
        "01_SELECTS", "02_USAVEIS", "03_DESCARTE", "06_ESPECIAIS", "97_COPIAS", "98_DUPLICADOS"}
    assert all(len(Path(m["dst"]).parts) == 2 for m in moves)


def test_name_suggestion_then_rename_on_disk_and_undo(dump, tmp_path):
    proj = _proj(tmp_path)
    ops.ingest(proj, [dump / "CARTAO_FX30"])
    catalog.analyze_project(proj, sheets=False)
    clip = next(c for c in proj.clips.values() if c["path"].endswith("C0003.MP4"))
    ops.name_clip(proj, clip["id"], "Snatch de calça jeans", "melhor ação", by="ia")
    assert proj.clips[clip["id"]]["ai_name"] == "Snatch de calça jeans"
    assert proj.clips[clip["id"]].get("display_name") is None   # IA só sugere

    ops.name_clip(proj, clip["id"], "Snatch de calça jeans", "melhor ação")
    assert proj.clips[clip["id"]]["display_name"] == "Snatch de calça jeans"
    assert proj.abs(proj.clips[clip["id"]]["path"]).name == "C0003.MP4"  # disco intacto

    ops.name_clip(proj, clip["id"], "Snatch de calça jeans", on_disk=True)
    new = proj.abs(proj.clips[clip["id"]]["path"])
    assert new.name == "Snatch de calça jeans - C0003.MP4"
    assert (new.parent / "Snatch de calça jeans - C0003M01.XML").exists()
    ops.undo(proj)
    assert proj.abs(proj.clips[clip["id"]]["path"]).name == "C0003.MP4"
    assert proj.abs(proj.clips[clip["id"]]["path"]).exists()


def test_in_place_reimport_does_not_extract_zips_again(dump):
    proj = Project.create(dump, "inplace", "projeto", None)
    ops.ingest(proj, [dump])
    catalog.analyze_project(proj, sheets=False)
    ops.apply_plan(proj, ops.plan(proj))
    again = ops.ingest(proj, [dump])
    assert again["actions"] == []


def test_only_video_skips_photo_sidecars(tmp_path):
    src = tmp_path / "card"
    src.mkdir()
    for n in ("KAWE0013.RAF", "KAWE0013.XMP", "C0001.MP4", "C0001M01.XML"):
        (src / n).write_bytes(b"x")
    proj = _proj(tmp_path)
    ops.ingest(proj, [src], kinds={"video"})
    got = sorted(p.name for p in (proj.root / "00_ENTRADA").rglob("*") if p.is_file())
    assert got == ["C0001.MP4", "C0001M01.XML"]
