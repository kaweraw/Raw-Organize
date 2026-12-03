import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tests"))

needs_ffmpeg = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="FFmpeg não instalado")


@pytest.fixture(autouse=True)
def isolated_home(tmp_path, monkeypatch):
    monkeypatch.setenv("RAW_ORGANIZE_HOME", str(tmp_path / "home"))


@pytest.fixture(scope="session")
def dump_template(tmp_path_factory):
    if not shutil.which("ffmpeg"):
        pytest.skip("FFmpeg não instalado")
    from fixtures import make_dump
    return make_dump(tmp_path_factory.mktemp("material"))


@pytest.fixture
def dump(dump_template, tmp_path):
    dst = tmp_path / "DUMP"
    shutil.copytree(dump_template, dst)
    return dst
