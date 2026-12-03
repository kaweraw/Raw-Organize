"""Fluxo completo com FFmpeg: importar → analisar → organizar → avaliar → voltar."""
from pathlib import Path

from conftest import needs_ffmpeg
from raw_organize import catalog, ops, report
from raw_organize.project import Project

pytestmark = needs_ffmpeg


def _files(root: Path) -> set[str]:
    return {str(p.relative_to(root)) for p in root.rglob("*")
            if p.is_file() and ".raw-organize" not in p.parts and "_REVIEW" not in p.parts
            and p.name not in ("MEMORIA.md", "CLAUDE.md")}


def _by_name(proj, name, cam):
    return next(c for c in proj.clips.values()
                if Path(c["path"]).name.startswith(name) and c.get("camera", {}).get("label") == cam)


def test_full_flow_and_undo(dump, tmp_path):
    proj = Project.create(tmp_path / "Zanca", "Zanca", "cliente", "Zanca")
    ops.ingest(proj, [dump / "CARTAO_FX30", dump / "A7IV_cartao.zip", dump / "fuji", dump / "audio"])
    ingested = _files(proj.root)
    assert not any(".DS_Store" in f or "__MACOSX" in f for f in ingested)

    catalog.analyze_project(proj, jobs=2)
    assert _by_name(proj, "C0005", "FX30")["rating"] == "descarte"     # 1s acidental
    assert _by_name(proj, "C0002", "A7IV")["rating"] == "descarte"     # tela preta
    assert _by_name(proj, "C0003", "FX30")["last_attempt"] is True     # última tentativa
    assert _by_name(proj, "C0003", "FX30")["rating"] == "select"
    blurry, sharp = _by_name(proj, "C0004", "FX30"), _by_name(proj, "C0003", "FX30")
    assert blurry["score"] < sharp["score"]
    assert "slow_motion" in _by_name(proj, "C0006", "FX30")["camera"]
    assert all(proj.abs(c["contact_sheet"]).exists() for c in proj.clips.values() if c.get("contact_sheet"))

    moves = ops.plan(proj)
    dsts = [m["dst"] for m in moves]
    assert len(dsts) == len(set(dsts))                       # C0001 da FX30 e da A7IV não colidem
    assert "01_SELECTS/FX30/C0003.MP4" in dsts
    assert "01_SELECTS/FX30/C0003M01.XML" in dsts              # sidecar acompanha o clipe
    assert "04_AUDIO/ZOOM0001.WAV" in dsts
    e = ops.apply_plan(proj, moves)
    assert not (proj.root / "00_ENTRADA").exists()            # entrada esvaziada
    assert (proj.root / "03_DESCARTE/A7IV/C0002.MP4").exists()

    ops.rate(proj, "C0004", "select", "cliente quer esse plano", by="voce")
    ops.apply_plan(proj, ops.plan(proj))
    assert (proj.root / "01_SELECTS/FX30/C0004.MP4").exists()
    assert "cliente quer esse plano" in (proj.root / "MEMORIA.md").read_text(encoding="utf-8")

    html = report.build(proj).read_text(encoding="utf-8")
    assert "C0004.MP4" in html and "manual" in html

    ops.undo(proj, e["id"])                                    # volta para antes de organizar
    assert _files(proj.root) == ingested
    assert proj.clips[blurry["id"]].get("rating_override") is None
    ops.undo(proj)                                             # desfaz a análise
    ops.undo(proj)                                             # desfaz a importação
    assert _files(proj.root) == set()
    assert (dump / "CARTAO_FX30/PRIVATE/M4ROOT/CLIP/C0001.MP4").exists()  # original intacto


def test_in_place_project_extracts_zip(dump, tmp_path):
    """Material já jogado no SSD: o projeto é criado na própria pasta."""
    proj = Project.create(dump, "Editor de Videos", "projeto", None)
    ops.ingest(proj, [dump])
    assert (dump / "A7IV_cartao/PRIVATE/M4ROOT/CLIP/C0001.MP4").exists()
    catalog.analyze_project(proj, jobs=2, sheets=False)
    ops.apply_plan(proj, ops.plan(proj))
    assert (dump / "99_OUTROS/ZIPS/A7IV_cartao.zip").exists()
    assert (dump / "02_USAVEIS/A7IV/C0001.MP4").exists()  # bom, mas sem mérito extra
    assert not (dump / "CARTAO_FX30").exists()


def test_move_mode_and_undo(dump, tmp_path):
    proj = Project.create(tmp_path / "P", "P", "projeto", None)
    src = dump / "fuji/DCIM/100_FUJI/DSCF0001.MOV"
    ops.ingest(proj, [dump / "fuji"], mode="move")
    assert not src.exists()
    ops.undo(proj)
    assert src.exists()
