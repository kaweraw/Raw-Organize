"""Cria no GitHub os releases que ainda não existem, a partir do CHANGELOG.md.

Roda no GitHub Actions (release.yml) a cada push na main. Cada seção `## vX.Y.Z — título` do
CHANGELOG vira um release com a tag vX.Y.Z. A seção do topo é a versão atual (tem que bater com
.claude-plugin/plugin.json) e aponta para o commit que acabou de entrar; versões antigas dizem o
commit numa linha `<!-- commit: abc1234 -->`. Releases que já existem não são tocados.
Se uma versão antiga não puder ser criada, sai só um aviso; erro (vermelho) é só na versão atual.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
_HEAD = re.compile(r"^## (v\d+\.\d+\.\d+)(?: — (.+))?$", re.MULTILINE)
_COMMIT = re.compile(r"<!-- commit: ([0-9a-f]{7,40}) -->\n?")


def sections(text: str) -> list[dict]:
    """Seções do CHANGELOG, da mais nova para a mais antiga."""
    marks = list(_HEAD.finditer(text))
    out = []
    for i, m in enumerate(marks):
        end = marks[i + 1].start() if i + 1 < len(marks) else len(text)
        body = text[m.end():end]
        commit = _COMMIT.search(body)
        out.append({"tag": m.group(1), "title": (m.group(2) or "").strip(),
                    "commit": commit.group(1) if commit else None,
                    "notes": _COMMIT.sub("", body).strip()})
    return out


def current_version() -> str:
    return json.loads((ROOT / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))["version"]


def _run(*cmd: str) -> str:
    res = subprocess.run(cmd, capture_output=True, text=True, cwd=ROOT)
    if res.returncode != 0:  # mostra o motivo no log do Actions em vez de só "exit status 1"
        raise RuntimeError(f"{' '.join(cmd[:3])}: {(res.stderr or res.stdout).strip()}")
    return res.stdout


def main() -> None:
    secs = sections((ROOT / "CHANGELOG.md").read_text(encoding="utf-8"))
    version = current_version()
    if not secs or secs[0]["tag"] != f"v{version}":
        sys.exit(f"O topo do CHANGELOG.md tem que ser a versão atual (v{version}).")
    repo = os.environ["GITHUB_REPOSITORY"]
    existing = set(_run("gh", "api", f"repos/{repo}/releases?per_page=100",
                        "--jq", ".[].tag_name").split())
    for s in reversed(secs):  # da mais antiga para a mais nova: a última criada fica como "latest"
        if s["tag"] in existing:
            continue
        is_current = s is secs[0]
        ref = os.environ["GITHUB_SHA"] if is_current else s["commit"]
        if not ref:
            print(f"pulei {s['tag']}: falta a linha <!-- commit: ... --> no CHANGELOG")
            continue
        sha = _run("git", "rev-parse", "--verify", f"{ref}^{{commit}}").strip()
        title = f"{s['tag']} — {s['title']}" if s["title"] else s["tag"]
        with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False, encoding="utf-8") as f:
            f.write(s["notes"] + "\n")
        try:
            _run("gh", "api", f"repos/{repo}/releases", "-f", f"tag_name={s['tag']}",
                 "-f", f"target_commitish={sha}", "-f", f"name={title}", "-F", f"body=@{f.name}",
                 "-f", f"make_latest={'true' if is_current else 'false'}")
        except RuntimeError as e:
            if not is_current:  # versão antiga: avisa, mas não deixa todo release seguinte vermelho
                print(f"::warning::não consegui criar {s['tag']} (versão antiga): {e}. Se o commit mexe "
                      f"em workflow, crie a tag à mão (git tag {s['tag']} {s['commit']} && git push "
                      f"origin {s['tag']}) e rode o workflow release de novo.")
                continue
            print(f"::error::não consegui criar {s['tag']}: {e}")
            sys.exit(f"Release com erro: {s['tag']}")
        print(f"release criado: {title} ({sha[:7]})")


if __name__ == "__main__":
    main()
