"""A versão bate em todo lugar e o CHANGELOG está pronto para virar release."""
import importlib.util
import json
import subprocess
from pathlib import Path

import pytest

from raw_organize import __version__

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("release", ROOT / ".github" / "scripts" / "release.py")
release = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(release)


def test_version_is_the_same_everywhere():
    plugin = release.current_version()
    market = json.loads((ROOT / ".claude-plugin" / "marketplace.json").read_text(encoding="utf-8"))
    assert {p["version"] for p in market["plugins"]} == {plugin}
    assert __version__ == plugin
    assert f"versão-{plugin}-" in (ROOT / "README.md").read_text(encoding="utf-8")
    top = release.sections((ROOT / "CHANGELOG.md").read_text(encoding="utf-8"))[0]
    assert top["tag"] == f"v{plugin}", "escreva a seção da versão nova no topo do CHANGELOG.md"


def test_old_versions_point_to_a_real_commit():
    secs = release.sections((ROOT / "CHANGELOG.md").read_text(encoding="utf-8"))
    assert len({s["tag"] for s in secs}) == len(secs)
    for s in secs[1:]:
        assert s["commit"], f"{s['tag']} precisa da linha <!-- commit: ... -->"
        assert "<!-- commit" not in s["notes"] and s["notes"]
        ok = subprocess.run(["git", "cat-file", "-e", f"{s['commit']}^{{commit}}"], cwd=ROOT,
                            capture_output=True).returncode == 0
        shallow = subprocess.run(["git", "rev-parse", "--is-shallow-repository"], cwd=ROOT,
                                 capture_output=True, text=True).stdout.strip() == "true"
        assert ok or shallow, f"commit {s['commit']} de {s['tag']} não existe"


def test_section_parsing():
    text = "# x\n\n## v1.1.0 — Nova\n\ntexto novo\n\n## v1.0.0\n<!-- commit: abc1234 -->\n\nvelho\n"
    new, old = release.sections(text)
    assert (new["tag"], new["title"], new["commit"], new["notes"]) == ("v1.1.0", "Nova", None, "texto novo")
    assert (old["tag"], old["title"], old["commit"], old["notes"]) == ("v1.0.0", "", "abc1234", "velho")


def _fake_github(monkeypatch, refuse: set[str]):
    """Finge o GitHub: nenhum release existe e criar as tags de `refuse` dá 403."""
    created = []

    def run(*cmd):
        if cmd[:2] == ("git", "rev-parse"):
            return "a" * 40 + "\n"
        if "--jq" in cmd:
            return ""
        tag = next(c.split("=", 1)[1] for c in cmd if c.startswith("tag_name="))
        if tag in refuse:
            raise RuntimeError("gh: Resource not accessible by integration (HTTP 403)")
        created.append(tag)
        return "{}"

    monkeypatch.setattr(release, "_run", run)
    monkeypatch.setenv("GITHUB_REPOSITORY", "dono/repo")
    monkeypatch.setenv("GITHUB_SHA", "b" * 40)
    return created


def test_old_version_that_cannot_be_released_is_only_a_warning(monkeypatch, capsys):
    # v0.2.0 precisa de tag criada à mão; não pode deixar todo release seguinte vermelho
    old = release.sections((ROOT / "CHANGELOG.md").read_text(encoding="utf-8"))[-1]["tag"]
    created = _fake_github(monkeypatch, refuse={old})
    release.main()
    out = capsys.readouterr().out
    assert "::warning::" in out and old in out and "::error::" not in out
    assert created[-1] == f"v{release.current_version()}"


def test_current_version_that_fails_turns_the_workflow_red(monkeypatch, capsys):
    current = f"v{release.current_version()}"
    _fake_github(monkeypatch, refuse={current})
    with pytest.raises(SystemExit, match=current):
        release.main()
    assert "::error::" in capsys.readouterr().out
