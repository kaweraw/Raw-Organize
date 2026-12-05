"""Exportação para o DaVinci Resolve: script, FCPXML e CSV."""
import ast
import csv
import json
import xml.etree.ElementTree as ET
from fractions import Fraction
from pathlib import Path

from conftest import needs_ffmpeg
from raw_organize import catalog, davinci, ops, timeline
from raw_organize.project import Project


def test_frame_duration_handles_ntsc_rates():
    assert timeline.frame(23.976) == Fraction(1001, 24000)
    assert timeline.frame(29.97) == Fraction(1001, 30000)
    assert timeline.frame(25) == Fraction(1, 25)
    assert timeline.frame(119.88) == Fraction(1001, 120000)


def test_duplicates_and_photos_stay_out():
    assert timeline.category({"kind": "video", "rating": "duplicado"}) is None
    assert timeline.category({"kind": "photo"}) is None
    assert timeline.category({"kind": "video", "rating": "descarte", "rating_override": "select"}) == "select"


def _script_data(script: Path) -> dict:
    tree = ast.parse(script.read_text(encoding="utf-8"))  # o script tem que ser Python válido
    call = next(n for n in ast.walk(tree) if isinstance(n, ast.Assign) and n.targets[0].id == "DATA")
    return json.loads(call.value.args[0].value)


@needs_ffmpeg
def test_export_for_resolve(dump, tmp_path):
    proj = Project.create(tmp_path / "P", "Zanca", "cliente", "Zanca")
    ops.ingest(proj, [dump / "CARTAO_FX30"])
    catalog.analyze_project(proj, sheets=False)
    c3 = next(c for c in proj.clips.values() if c["path"].endswith("C0003.MP4"))
    ops.name_clip(proj, c3["id"], "Snatch de calça jeans", "melhor ação")
    ops.rate(proj, c3["id"], "select", None)

    res = davinci.export(proj)
    data = _script_data(Path(res["script"]))
    assert data["project"] == "Zanca"
    snatch = next(i for i in data["items"] if i["file"] == "C0003.MP4")
    assert snatch["name"] == "Snatch de calça jeans" and snatch["good_take"]
    assert snatch["comment"].startswith("melhor ação") and "Select" in snatch["keywords"]
    assert Path(snatch["path"]).is_absolute() and Path(snatch["path"]).exists()
    assert not any(i["category"] == "descarte" for i in data["items"])     # só com --com-descarte
    assert any(i["category"] == "descarte" for i in _script_data(
        Path(davinci.export(proj, include_discard=True)["script"]))["items"])

    root = ET.parse(res["fcpxml"]).getroot()
    assert root.get("version") == "1.9"
    clips = root.findall(".//spine/asset-clip")
    assert len(clips) == res["selects"] >= 1
    assert "Snatch de calça jeans" in [c.get("name") for c in clips]
    assets = {a.get("id"): a for a in root.findall(".//asset")}
    src = assets[clips[0].get("ref")].find("media-rep").get("src")
    assert src.startswith("file://")

    with open(res["csv"], encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    row = next(r for r in rows if r["File Name"] == "C0003.MP4")
    assert row["Clip Name"] == "Snatch de calça jeans" and row["Good Take"] == "1"


class _FakeClip:
    def __init__(self, path):
        self.path, self.props, self.meta, self.color = path, {}, {}, None

    def GetClipProperty(self, key):
        return self.path if key == "File Path" else None

    def GetName(self):
        return Path(self.path).name

    def SetClipProperty(self, k, v):
        self.props[k] = v
        return True

    def SetMetadata(self, k, v):
        self.meta[k] = v
        return True

    def SetClipColor(self, c):
        self.color = c
        return True


class _FakePool:
    def __init__(self):
        self.folders, self.timelines, self.clips = [], [], []

    def GetRootFolder(self):
        return "raiz"

    def AddSubFolder(self, parent, name):
        self.folders.append((parent, name))
        return name

    def SetCurrentFolder(self, f):
        return True

    def ImportMedia(self, paths):
        new = [_FakeClip(p) for p in paths]
        self.clips += new
        return new

    def CreateTimelineFromClips(self, name, clips):
        self.timelines.append((name, clips))
        return True


class _FakeResolve:
    def __init__(self):
        self.pool = _FakePool()

    def GetProjectManager(self):
        return self

    def GetCurrentProject(self):
        return self

    def GetMediaPool(self):
        return self.pool


def test_resolve_script_runs_against_resolve_api(tmp_path):
    video = tmp_path / "C0003.MP4"
    video.write_bytes(b"x")
    data = {"project": "Zanca", "bins": davinci.BINS, "items": [
        {"path": str(video), "file": "C0003.MP4", "dir": str(tmp_path), "name": "Snatch",
         "category": "select", "comment": "melhor ação", "keywords": ["Select", "FX30"],
         "good_take": True, "duration": 4, "fps": 24, "has_audio": True, "width": 1920, "height": 1080}]}
    script = davinci._SCRIPT.replace("__DATA__", repr(json.dumps(data, ensure_ascii=False)))
    fake = _FakeResolve()
    exec(compile(script, "importar_no_resolve.py", "exec"), {"resolve": fake, "print": lambda *a: None})
    clip = fake.pool.clips[0]
    assert clip.props["Clip Name"] == "Snatch" and clip.meta["Good Take"] == "1"
    assert clip.meta["Keywords"] == "Select, FX30" and clip.color == "Green"
    assert ("Zanca", "01 SELECTS") in fake.pool.folders
    assert fake.pool.timelines[0][0] == "Zanca — SELECTS"
