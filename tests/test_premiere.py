"""Exportação para o Adobe Premiere Pro: XML (FCP 7) com bins, rótulos, metadados e timeline."""
import xml.etree.ElementTree as ET
from pathlib import Path, PurePosixPath, PureWindowsPath

from conftest import needs_ffmpeg
from raw_organize import catalog, ops, premiere
from raw_organize.project import CATEGORIES, Project


def test_rate_marks_ntsc():
    assert premiere._rate(23.976) == (24, True)
    assert premiere._rate(29.97) == (30, True)
    assert premiere._rate(59.94) == (60, True)
    assert premiere._rate(25) == (25, False)
    assert premiere._rate(0) == (24, False)


def test_pathurl_is_what_premiere_expects_on_mac_and_windows():
    assert premiere._pathurl(PurePosixPath("/Volumes/SSD/Cartão A/C0001.MP4")) == \
        "file://localhost/Volumes/SSD/Cart%C3%A3o%20A/C0001.MP4"
    assert premiere._pathurl(PureWindowsPath(r"D:\Takes\C0001.MP4")) == "file://localhost/D:/Takes/C0001.MP4"
    # NAS no Windows (\\servidor\pasta): o endereço já tem o servidor, não leva localhost
    assert premiere._pathurl(PureWindowsPath(r"\\nas\takes\C0001.MP4")) == "file://nas/takes/C0001.MP4"


def test_every_category_that_goes_to_an_editor_has_a_premiere_label():
    for key, cat in CATEGORIES.items():
        assert bool(cat.bin) == bool(cat.premiere_label), key


def _bins(root) -> dict:
    return {b.findtext("name"): b for b in root.findall("./project/children/bin")}


@needs_ffmpeg
def test_export_for_premiere(dump, tmp_path):
    proj = Project.create(tmp_path / "P", "Zanca", "cliente", "Zanca")
    ops.ingest(proj, [dump / "CARTAO_FX30"])
    catalog.analyze_project(proj, sheets=False)
    c3 = next(c for c in proj.clips.values() if c["path"].endswith("C0003.MP4"))
    ops.name_clip(proj, c3["id"], "Snatch de calça jeans", "melhor ação")
    ops.rate(proj, c3["id"], "select", None)

    res = premiere.export(proj)
    root = ET.parse(res["xml"]).getroot()
    assert root.tag == "xmeml" and root.get("version") == "4"
    assert root.findtext("./project/name") == "Zanca"
    bins = _bins(root)
    assert "01 SELECTS" in bins and "03 DESCARTE" not in bins            # descarte só com --com-descarte

    snatch = next(c for c in bins["01 SELECTS"].findall("./children/clip")
                  if c.findtext("name") == "Snatch de calça jeans")
    assert snatch.findtext("labels/label2") == "Green"
    assert snatch.findtext("logginginfo/description").startswith("melhor ação")
    assert snatch.findtext("logginginfo/good") == "TRUE"
    assert "Select" in snatch.findtext("logginginfo/lognote")

    # cada arquivo é descrito uma vez (com o caminho); as outras vezes só citam o id
    files = root.findall(".//file")
    full = [f for f in files if f.find("pathurl") is not None]
    assert len({f.get("id") for f in full}) == len(full)
    assert {f.get("id") for f in files} == {f.get("id") for f in full}
    for f in full:
        assert f.findtext("pathurl").startswith("file://localhost/")
        assert Path(f.findtext("name")).suffix

    seq = root.find("./project/children/sequence")
    assert seq.findtext("name") == "Zanca — SELECTS"
    items = seq.findall("./media/video/track/clipitem")
    assert len(items) == res["selects"] >= 1
    ends = [(int(i.findtext("start")), int(i.findtext("end"))) for i in items]
    assert ends[0][0] == 0 and all(a[1] == b[0] for a, b in zip(ends, ends[1:]))   # sem buraco
    assert int(seq.findtext("duration")) == ends[-1][1]

    with_discard = ET.parse(premiere.export(proj, include_discard=True)["xml"]).getroot()
    assert "03 DESCARTE" in _bins(with_discard)
