"""Testes rápidos, sem FFmpeg."""
import zipfile
from pathlib import Path

import pytest

from raw_organize import analyze, cameras, catalog, media, ops
from raw_organize.project import MEMORY_FILE, Project, resolve


def test_classify():
    assert media.classify(Path("C0001.MP4")) == "video"
    assert media.classify(Path("C0001M01.XML")) == "sidecar"
    assert media.classify(Path("DSCF0001.RAF")) == "photo"
    assert media.classify(Path("ZOOM0001.WAV")) == "audio"
    assert media.classify(Path("._C0001.MP4")) == "junk"
    assert media.classify(Path(".DS_Store")) == "junk"


def test_sidecar_grouping(tmp_path):
    for n in ("C0001.MP4", "C0001M01.XML", "GX010001.MP4", "GL010001.LRV", "GX010001.THM",
              "DJI_0001.MP4", "DJI_0001.SRT", "MEDIAPRO.XML"):
        (tmp_path / n).write_text("x")
    groups, orphans = media.group_sidecars(sorted(tmp_path.iterdir()))
    names = {v.name: sorted(s.name for s in sc) for v, sc in groups.items()}
    assert names["C0001.MP4"] == ["C0001M01.XML"]
    assert names["GX010001.MP4"] == ["GL010001.LRV", "GX010001.THM"]
    assert names["DJI_0001.MP4"] == ["DJI_0001.SRT"]
    assert [o.name for o in orphans] == ["MEDIAPRO.XML"]


@pytest.mark.parametrize("code,label,family", [
    ("ILME-FX30", "FX30", "Sony Cinema Line"),
    ("ILCE-7M4", "A7IV", "Sony Alpha A7"),
    ("ILCE-7SM3", "A7SIII", "Sony Alpha A7"),
])
def test_sony_xml(tmp_path, code, label, family):
    from fixtures import SONY_XML
    xml = tmp_path / "C0001M01.XML"
    xml.write_text(SONY_XML.format(frames=240, created="2026-01-01T10:00:00-03:00", model=code, cap="120p"))
    cam = cameras.detect(tmp_path / "C0001.MP4", {"tags": {}}, None, cameras.parse_sony_xml(xml))
    assert (cam["label"], cam["family"], cam["confidence"]) == (label, family, "alta")
    assert cam["log_profile"] == "S-Log3"
    assert cam["slow_motion"].startswith("120p")


def test_detect_by_tags_and_path():
    iphone = cameras.detect(Path("IMG_0001.MOV"), {"tags": {
        "com.apple.quicktime.make": "Apple", "com.apple.quicktime.model": "iPhone 16 Pro"}})
    assert iphone["make"] == "Apple" and iphone["label"] == "IPHONE16PRO"
    fuji = cameras.detect(Path("/c/DCIM/100_FUJI/DSCF0001.MOV"), {"tags": {}})
    assert fuji["make"] == "Fujifilm" and fuji["label"] == "FUJIFILM" and fuji["confidence"] == "baixa"
    fuji_exif = cameras.detect(Path("DSCF0001.MOV"), {"tags": {}}, {"EXIF:Make": "FUJIFILM", "EXIF:Model": "X-T5"})
    assert fuji_exif["label"] == "XT5" and fuji_exif["name"] == "Fujifilm X-T5"
    assert cameras.detect(Path("GX010001.MP4"), {"tags": {}})["make"] == "GoPro"
    assert cameras.detect(Path("A001.braw"), {"tags": {}})["make"] == "Blackmagic"


def test_scoring_rules():
    base = {"kind": "video", "duration": 10, "metrics": {"black_ratio": 0, "luma_mean": 120, "blur": 4}}
    good, _ = analyze.score_clip(base, 4)
    black, why = analyze.score_clip({**base, "metrics": {**base["metrics"], "black_ratio": 1}}, 4)
    short, _ = analyze.score_clip({**base, "duration": 0.8}, 4)
    blurry, _ = analyze.score_clip({**base, "metrics": {**base["metrics"], "blur": 8}}, 4)
    assert good > blurry > black and good > short
    assert analyze.rating_for(black) == "descarte" and any("preta" in r for r in why)


GOOD = {"black_ratio": 0, "luma_mean": 120, "luma_p90_mean": 200, "luma_p10_mean": 40, "blur": 4}


def test_washed_noisy_take_is_discarded():
    # KAWE0065 do teste 1: quase todo branco com ruído; o ruído ainda faz parecer "nítido"
    washed = {"kind": "video", "duration": 10, "metrics": {
        "black_ratio": 0, "luma_mean": 191.2, "luma_p90_mean": 207.4, "luma_p10_mean": 178,
        "clipped_ratio": 0, "blur": 1.5}}
    score, why = analyze.score_clip(washed, 4)
    assert analyze.rating_for(score) == "descarte"
    assert any("contraste" in r for r in why)
    assert not any("nítido" in r for r in why)


def test_no_detail_is_penalized():
    flat = {"kind": "video", "duration": 10, "metrics": {**GOOD, "blur": None, "frames_sampled": 24}}
    good = {"kind": "video", "duration": 10, "metrics": GOOD}
    assert analyze.score_clip(flat, 4)[0] < analyze.score_clip(good, 4)[0]


def test_duration_alone_does_not_make_a_select():
    plain = {"kind": "video", "duration": 12, "metrics": GOOD}
    assert analyze.rating_for(analyze.score_clip(plain, 4)[0]) == "usavel"
    sharp_last = {**plain, "last_attempt": True, "metrics": {**GOOD, "blur": 3}}
    assert analyze.rating_for(analyze.score_clip(sharp_last, 4)[0]) == "select"


def test_log_footage_is_not_called_washed():
    slog = {"kind": "video", "duration": 10, "camera": {"log_profile": "S-Log3"},
            "metrics": {**GOOD, "luma_mean": 110, "luma_p90_mean": 140, "luma_p10_mean": 95}}
    _, why = analyze.score_clip(slog, 4)
    assert not any("sem contraste" in r or "pouco contraste" in r for r in why)


def test_real_slow_motion_gets_a_bonus():
    base = {"kind": "video", "duration": 10, "metrics": GOOD, "fps": 29.97}
    assert analyze.score_clip({**base, "fps": 119.88}, 4)[0] > analyze.score_clip(base, 4)[0]


def test_take_groups_mark_last_attempt():
    clips = [{"kind": "video", "camera": {"label": "FX30"}, "duration": d, "created_at": t}
             for d, t in [(6, "2026-01-01T10:00:00"), (9, "2026-01-01T10:00:30"),
                          (10, "2026-01-01T10:01:10"), (8, "2026-01-01T12:00:00")]]
    analyze.mark_take_groups(clips)
    assert [c["last_attempt"] for c in clips] == [False, False, True, False]
    assert clips[0]["take_group"] == clips[2]["take_group"] != clips[3]["take_group"]


def test_zip_slip_blocked(tmp_path):
    # zip malicioso não escreve fora do projeto; vira aviso e o resto da importação segue
    src = tmp_path / "Downloads"
    src.mkdir()
    with zipfile.ZipFile(src / "mal.zip", "w") as zf:
        zf.writestr("../../../../fora.txt", "x")
    (src / "IMG_0001.MOV").write_bytes(b"video")
    proj = Project.create(tmp_path / "P", "P", "projeto", None)
    entry = ops.ingest(proj, [src])
    assert not any(p.name == "fora.txt" for p in tmp_path.rglob("fora.txt"))
    assert "1 compactados com erro" in entry["summary"]
    assert any(p.name == "IMG_0001.MOV" for p in (proj.root / "00_ENTRADA").rglob("*"))


def test_corrupt_zip_does_not_abort_the_import(tmp_path):
    src = tmp_path / "Downloads"
    src.mkdir()
    (src / "baixado_pela_metade.zip").write_bytes(b"PK\x03\x04 nao e um zip de verdade")
    (src / "IMG_0001.MOV").write_bytes(b"video")
    proj = Project.create(tmp_path / "P", "P", "projeto", None)
    entry = ops.ingest(proj, [src])
    assert "1 compactados com erro" in entry["summary"]


def test_project_memory_and_registry(tmp_path):
    proj = Project.create(tmp_path / "Zanca", "Zanca", "cliente", "Zanca", briefing := None)
    mem = proj.root / MEMORY_FILE
    assert "Cliente: **Zanca**" in mem.read_text(encoding="utf-8")
    assert "@MEMORIA.md" in (proj.root / "CLAUDE.md").read_text(encoding="utf-8")
    proj.append_memory("Preferências e decisões", "cliente prefere planos abertos")
    text = mem.read_text(encoding="utf-8")
    mem.write_text(text.replace("## Briefing e contexto", "## Briefing e contexto\n\nNota manual minha."), encoding="utf-8")
    proj.write_memory()  # regenera a parte automática sem apagar o que é manual
    final = mem.read_text(encoding="utf-8")
    assert "Nota manual minha." in final and "cliente prefere planos abertos" in final
    assert resolve("zan").root == proj.root  # acha por nome parcial no registro


def test_memory_edited_in_cp1252_is_kept(tmp_path):
    proj = Project.create(tmp_path / "Zanca", "Zanca", "cliente", "Zanca", None)
    mem = proj.root / MEMORY_FILE
    text = mem.read_text(encoding="utf-8") + "\nObservação à mão.\n"
    mem.write_bytes(text.encode("cp1252"))  # Bloco de Notas antigo salva o arquivo todo em cp1252
    proj.write_memory()
    assert "Observação à mão." in mem.read_text(encoding="utf-8")


def test_saving_settings_never_wipes_clips(tmp_path):
    # bug achado no teste ponta a ponta: `organizar --layout` / `lembrar` gravavam clips.json vazio
    proj = Project.create(tmp_path / "P", "P", "projeto", None)
    proj.clips["abc"] = {"id": "abc", "path": "x.MOV", "kind": "video"}
    proj.save()
    fresh = Project(proj.root)
    fresh.meta["layout"] = "selecao"
    fresh.save()
    fresh.snapshot("op-x")
    assert "abc" in Project(proj.root).clips
    snap = __import__("json").loads((proj.state / "snapshots" / "op-x.json").read_text(encoding="utf-8"))
    assert "abc" in snap["clips"]["clips"] and snap["settings"]["layout"] == "selecao"


def test_missing_metrics_are_not_called_no_detail():
    _, why = analyze.score_clip({"kind": "video", "duration": 10}, 4)
    assert not any("sem detalhe" in r for r in why)


def test_multicam_with_unknown_camera_is_not_a_copy(tmp_path):
    proj = Project.create(tmp_path / "P", "P", "projeto", None)
    h = ["00ff00ff00ff00ff"] * 3
    proj.clips.update({
        "a": {"id": "a", "path": "a.MP4", "kind": "video", "duration": 30, "width": 3840, "height": 2160,
              "fps": 23.98, "frame_hashes": h, "camera": {"make": "Sony", "model": "ILME-FX30"},
              "created_at": "2026-11-20T10:00:00"},
        "b": {"id": "b", "path": "KAWE0001.MOV", "kind": "video", "duration": 30.2, "width": 6240,
              "height": 3510, "fps": 29.97, "frame_hashes": h, "camera": {"make": None},
              "created_at": "2026-11-20T10:00:05"},
    })
    assert catalog.find_copies(proj) == 0


def test_duplicate_keeps_camera_name_over_generic(tmp_path):
    proj = Project.create(tmp_path / "P", "P", "projeto", None)
    for name in ("DJI_0001.MP4", "voo.mp4", "DJI_0001 (1).MP4"):
        (proj.root / name).write_bytes(b"mesmo conteudo")
    catalog.discover(proj)
    catalog.find_duplicates(proj)
    kept = [c["path"] for c in proj.clips.values() if not c.get("duplicate_of")]
    assert kept == ["DJI_0001.MP4"]
