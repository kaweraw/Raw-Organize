"""CLI `raw-organize` — o plugin do Claude Code chama isso por baixo dos panos.

Também funciona sozinho no terminal: `raw-organize --help`.
"""
from __future__ import annotations

import argparse
import errno
import json
import sys
from pathlib import Path

from . import __version__, archives, catalog, davinci, ops, premiere, probe, report
from .project import (CATEGORIES, MEMORY_FILE, Project, camera_label, load_registry, rating_of,
                      register, resolve, slugify)

RATINGS = ("select", "usavel", "descarte", "especial")
KINDS = ("video", "audio", "photo")  # o que --tipos aceita


def _print_plan(moves: list[dict], limit: int = 60) -> None:
    main = [m for m in moves if "sidecar" not in m]
    side = len(moves) - len(main)
    by_dir: dict[str, int] = {}
    for m in main:
        d = str(Path(m["dst"]).parent)
        by_dir[d] = by_dir.get(d, 0) + 1
    print(f"Plano: {len(main)} arquivos (+{side} sidecars)")
    for d, n in sorted(by_dir.items()):
        print(f"  {d}/  ← {n}")
    print()
    for m in main[:limit]:
        print(f"  {m['src']}  →  {m['dst']}")
    if len(main) > limit:
        print(f"  … e mais {len(main) - limit}")


def cmd_novo(a):
    kind = a.tipo
    client = a.cliente or (a.nome if kind == "cliente" else None)
    root = Path(a.pasta).expanduser() if a.pasta else Path.cwd() / slugify(a.nome)
    proj = Project.create(root, a.nome, kind, client, a.layout, a.briefing)
    print(f"Projeto '{a.nome}' criado em {proj.root}")
    print(f"Memória: {proj.root / MEMORY_FILE}")


def cmd_projetos(a):
    reg = load_registry()["projects"]
    if a.json:
        print(json.dumps(reg, indent=2, ensure_ascii=False)); return
    if not reg:
        print("Nenhum projeto registrado ainda. Use `raw-organize novo`."); return
    for name, p in sorted(reg.items(), key=lambda kv: kv[1].get("last_used", ""), reverse=True):
        exists = "" if Path(p["path"]).exists() else "  (pasta não encontrada — SSD desconectado?)"
        who = f"cliente {p['client']}" if p.get("type") == "cliente" else "projeto"
        print(f"- {name} · {who} · {p['path']} · usado {p.get('last_used', '?')[:10]}{exists}")


def cmd_abrir(a):
    proj = resolve(a.nome)
    register(proj)
    print(f"# Projeto: {proj.meta['name']}\n# Pasta: {proj.root}\n")
    print(proj.read_memory())


def cmd_importar(a):
    proj = resolve(a.projeto)
    e = ops.ingest(proj, [Path(s) for s in a.fontes], "move" if a.mover else "copy", a.verificar,
                   _kinds(a))
    print(f"[{e['id']}] importar: {e['summary']}")


def _kinds(a) -> set[str] | None:
    if getattr(a, "so_video", False):
        return {"video"}
    if getattr(a, "tipos", None):
        kinds = {t.strip() for t in a.tipos.split(",") if t.strip()}
        if kinds - set(KINDS):
            raise SystemExit(f"--tipos não conhece: {', '.join(sorted(kinds - set(KINDS)))}. "
                             f"Use {', '.join(KINDS)}.")
        return kinds
    return None


def cmd_analisar(a):
    proj = resolve(a.projeto)

    def progress(i, n):
        print(f"\r  analisando {i}/{n}", end="", file=sys.stderr, flush=True)
    e = catalog.analyze_project(proj, a.forcar, a.jobs, not a.sem_folhas, progress)
    print(file=sys.stderr)
    out = report.build(proj)
    print(f"[{e['id']}] analisar: {e['summary']}")
    _print_summary(proj)
    _print_errors(proj)
    print(f"\nRelatório: {out}")


def _print_errors(proj: Project, limit: int = 10) -> None:
    failed = [c for c in proj.clips.values() if c.get("analysis_error")]
    if not failed:
        return
    print(f"\nCOM ERRO ({len(failed)})")
    for c in failed[:limit]:
        print(f"  {Path(c['path']).name:<28} {c['analysis_error']}")


SECTIONS = (  # ordem do resumo e uma explicação para as categorias que não vêm da nota
    ("select", ""), ("usavel", ""), ("descarte", ""),
    ("especial", " (modo da câmera — revisar à parte)"),
    ("copia", " (mesmo take em outra versão)"), ("duplicado", " (idênticos)"),
)


def _print_summary(proj: Project):
    clips = list(proj.clips.values())
    for r, note in SECTIONS:
        title = CATEGORIES[r].label.upper() + note
        group = [c for c in clips if rating_of(c) == r
                 and (c.get("kind") == "video" or r == "duplicado")]
        if not group and r in ("especial", "copia", "duplicado"):
            continue
        print(f"\n{title} ({len(group)})")
        for c in sorted(group, key=lambda c: -(c.get("score") or 0))[:25]:
            cam = camera_label(c, "-")
            why = "; ".join(c.get("reasons", [])[:3])
            score = c.get("score", "")
            print(f"  {score:>3}  {Path(c['path']).name:<28} {cam:<10} {why}")
    cams = _cameras(c for c in clips if c.get("kind") == "video" and not c.get("duplicate_of"))
    if cams:
        print("\nCÂMERAS: " + " · ".join(cams))
    photos = [c for c in clips if c.get("kind") == "photo" and not c.get("duplicate_of")]
    audio = [c for c in clips if c.get("kind") == "audio" and not c.get("duplicate_of")]
    if photos:
        exts: dict[str, int] = {}
        for c in photos:
            ext = Path(c["path"]).suffix.upper().lstrip(".")
            exts[ext] = exts.get(ext, 0) + 1
        cams = sorted({(c.get("camera") or {}).get("name") or "?" for c in photos})
        print(f"\nFOTOS ({len(photos)}): " + ", ".join(f"{n} {e}" for e, n in sorted(exts.items()))
              + f" · {', '.join(cams)}")
    if audio:
        print(f"\nÁUDIO ({len(audio)}): " + ", ".join(Path(c["path"]).name for c in audio[:10]))


SOURCES = {"sony-xml": "XML da Sony", "exiftool": "exiftool", "ffprobe": "metadados do arquivo",
           "nome/pasta": "nome do arquivo/pasta", "nenhuma": "não detectada"}


def _cameras(clips) -> list[str]:
    """'Sony FX30 (XML da Sony, confiança alta): 12 takes', uma por câmera."""
    by_name: dict[str, list[dict]] = {}
    for c in clips:
        cam = c.get("camera") or {}
        if cam:
            by_name.setdefault(cam.get("name") or "?", []).append(cam)
    out = []
    for name, cams in sorted(by_name.items()):
        cam = max(cams, key=lambda x: sum(y.get("source") == x.get("source") for y in cams))
        how = SOURCES.get(cam.get("source"), cam.get("source") or "?")
        out.append(f"{name} ({how}, confiança {cam.get('confidence') or '?'}): {len(cams)} takes")
    return out


def cmd_organizar(a):
    proj = resolve(a.projeto)
    kinds = _kinds(a)
    moves = ops.plan(proj, layout=a.layout, kinds=kinds)
    if not moves:
        print("Tudo já está no lugar."); return
    _print_plan(moves)
    if not a.aplicar:
        print("\n(simulação — nada foi movido. Rode com --aplicar para executar.)"); return
    e = ops.apply_plan(proj, moves, a.layout)
    report.build(proj)
    print(f"\n[{e['id']}] organizar: {e['summary']}  ·  desfazer: raw-organize voltar {e['id']}")


def cmd_voltar(a):
    proj = resolve(a.projeto)
    for e in ops.undo(proj, a.op):
        print(f"desfeito: [{e['id']}] {e['kind']} — {e['summary']}")
    report.build(proj)


def cmd_historico(a):
    proj = resolve(a.projeto)
    entries = proj.journal()
    if a.json:
        print(json.dumps([{k: v for k, v in e.items() if k != "actions"} | {"n_actions": len(e["actions"])}
                          for e in entries], indent=2, ensure_ascii=False)); return
    for e in entries:
        flag = " (desfeita)" if e.get("undone") else ""
        print(f"{e['id']}  {e['ts'][:16]}  {e['kind']:<10} {e['summary']}{flag}")


def cmd_status(a):
    proj = resolve(a.projeto)
    if a.json:
        print(json.dumps({"meta": proj.meta, "root": str(proj.root), "clips": proj.clips},
                         indent=2, ensure_ascii=False)); return
    proj.write_memory()
    print(proj.read_memory())


def cmd_avaliar(a):
    proj = resolve(a.projeto)
    c = ops.rate(proj, a.clipe, a.rating, a.nota, a.por)
    report.build(proj)
    final = rating_of(c)
    print(f"{Path(c['path']).name}: {final}" + (f" (IA sugere {c['ai_suggestion']})" if c.get("ai_suggestion") else ""))


def cmd_nomear(a):
    proj = resolve(a.projeto)
    c = ops.name_clip(proj, a.clipe, a.nome, a.comentario, a.por, a.no_disco)
    report.build(proj)
    if a.por == "ia":
        print(f"{Path(c['path']).name}: sugestão '{a.nome}' guardada (aguardando aprovação)")
    else:
        where = f"arquivo agora é {Path(c['path']).name}" if a.no_disco else "nome no disco não mudou"
        print(f"{c.get('original_name')}: '{a.nome}' ({where})")


def cmd_pontuar(a):
    proj = resolve(a.projeto)
    catalog.set_thresholds(proj, a.select, a.descarte)
    report.build(proj)
    _print_summary(proj)
    print("\nRode `raw-organize organizar` para ver o novo plano de pastas.")


def cmd_lote(a):
    """Lotes de takes para subagentes revisores (cada um 'assiste' pelas folhas de contato)."""
    proj = resolve(a.projeto)
    vids = [c for c in proj.clips.values() if c.get("kind") == "video" and "score" in c
            and c.get("rating") not in ("duplicado", "copia")]
    if a.pendentes:
        vids = [c for c in vids if not c.get("ai_suggestion")]
    if a.rating:
        vids = [c for c in vids if rating_of(c) == a.rating]
    vids.sort(key=lambda c: c["path"])
    items = [{
        "clipe": Path(c["path"]).name, "id": c["id"], "caminho": str(proj.abs(c["path"])),
        "folha_de_contato": str(proj.abs(c["contact_sheet"])) if c.get("contact_sheet") else None,
        "camera": (c.get("camera") or {}).get("name"), "duracao_s": c.get("duration"),
        "nota": c.get("score"), "rating": rating_of(c),
        "motivos": c.get("reasons"), "grupo_take": c.get("take_group"),
        "fps": c.get("fps"), "faixa_dinamica": catalog.dynamic_range(c), "tem_audio": c.get("has_audio"),
        "nome_aprovado": c.get("display_name"), "nome_sugerido_ia": c.get("ai_name"),
    } for c in vids]
    batches = [items[i:i + a.tamanho] for i in range(0, len(items), a.tamanho)]
    print(json.dumps({"projeto": str(proj.root), "lotes": batches}, indent=2, ensure_ascii=False))


def cmd_lembrar(a):
    proj = resolve(a.projeto)
    proj.meta.setdefault("preferences", []).append(a.texto)
    proj.save()
    proj.append_memory("Preferências e decisões", a.texto)
    print("Anotado na memória do projeto.")


def cmd_relatorio(a):
    print(report.build(resolve(a.projeto)))


def cmd_exportar(a):
    proj = resolve(a.projeto)
    if a.para in ("davinci", "todos"):
        _export_davinci(proj, a)
    if a.para in ("premiere", "todos"):
        _export_premiere(proj, a)


def _export_davinci(proj, a):
    res = davinci.export(proj, include_discard=a.com_descarte, install=a.instalar)
    print(f"DaVinci Resolve: {res['clipes']} clipes ({res['selects']} selects)\n")
    print(f"  script    {res['script']}")
    print(f"  timeline  {res['fcpxml']}")
    print(f"  metadados {res['csv']}\n")
    if a.instalar:
        if res.get("instalado"):
            print(f"Instalado no Resolve: Workspace → Scripts → {Path(res['instalado']).stem}")
        else:
            print("Não achei a pasta de scripts do Resolve (ele está instalado?). Use o arquivo acima.")
    print("Como usar: abra um projeto no Resolve e rode Workspace → Scripts → o script acima\n"
          "(bins por categoria, nomes, comentários, cores e timeline dos selects).\n"
          "Sem script: File → Import → Timeline → selects.fcpxml.\n")


def _export_premiere(proj, a):
    res = premiere.export(proj, include_discard=a.com_descarte)
    print(f"Premiere Pro: {res['clipes']} clipes ({res['selects']} selects)\n")
    print(f"  xml       {res['xml']}\n")
    print("Como usar: no Premiere, File → Import → o XML acima. Entra uma bin com as bins por\n"
          "categoria (nomes, rótulos de cor, descrição, Good) e a sequência dos selects.\n")


def cmd_doctor(a):
    ok = True
    for tool, need in (("ffmpeg", True), ("ffprobe", True), ("exiftool", False)):
        path = probe.tool_path(tool)
        status = path or ("FALTANDO" if need else "opcional, não instalado (melhora detecção de Fuji/Canon)")
        print(f"{tool:<9} {status}")
        ok &= bool(path) or not need
    if probe.tool_path("ffmpeg"):
        filters = probe.run(["ffmpeg", "-hide_banner", "-filters"]).stdout
        has = "blurdetect" in filters
        print(f"blurdetect {'ok' if has else 'FALTANDO (precisa FFmpeg 5.1+)'}")
        ok &= has
    found = archives.tools()
    print(f"rar/7z    {found[0][1] if found else 'opcional, não instalado — ' + archives.INSTALL_HINT}")
    print(f"python    {sys.version.split()[0]}")
    print("\nTudo certo." if ok else "\nInstale o que falta: Mac → brew install ffmpeg exiftool · "
          "Windows → winget install Gyan.FFmpeg OliverBetz.ExifTool")
    sys.exit(0 if ok else 1)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="raw-organize", description="Organiza takes brutos de vídeo.")
    p.add_argument("--version", action="version", version=__version__)
    sub = p.add_subparsers(dest="cmd", required=True)
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--projeto", "-p", help="nome registrado ou caminho do projeto (padrão: pasta atual)")

    s = sub.add_parser("novo", help="cria um projeto (cliente ou pessoal) com memória")
    s.add_argument("nome")
    s.add_argument("--tipo", choices=("cliente", "projeto"), default="projeto")
    s.add_argument("--cliente")
    s.add_argument("--pasta", help="onde criar (padrão: ./<nome>)")
    s.add_argument("--layout", choices=ops.LAYOUTS, default="rating")
    s.add_argument("--briefing", help="contexto inicial para a memória")
    s.set_defaults(fn=cmd_novo)

    s = sub.add_parser("projetos", help="lista projetos registrados")
    s.add_argument("--json", action="store_true")
    s.set_defaults(fn=cmd_projetos)

    s = sub.add_parser("abrir", help="mostra pasta e memória de um projeto")
    s.add_argument("nome")
    s.set_defaults(fn=cmd_abrir)

    s = sub.add_parser("importar", parents=[common], help="traz material de cartão/SSD/zip")
    s.add_argument("fontes", nargs="+")
    s.add_argument("--mover", action="store_true", help="move em vez de copiar (mesmo disco)")
    s.add_argument("--verificar", action="store_true", help="confere checksum de cada cópia")
    s.add_argument("--so-video", action="store_true", help="traz só vídeos (e seus sidecars)")
    s.add_argument("--tipos", help="tipos separados por vírgula: video,audio,photo")
    s.set_defaults(fn=cmd_importar)

    s = sub.add_parser("analisar", parents=[common], help="detecta câmeras, mede qualidade, dá nota")
    s.add_argument("--forcar", action="store_true", help="reanalisa tudo")
    s.add_argument("--jobs", type=int, default=4)
    s.add_argument("--sem-folhas", action="store_true", help="não gera folhas de contato")
    s.set_defaults(fn=cmd_analisar)

    s = sub.add_parser("organizar", parents=[common], help="mostra/aplica o plano de pastas")
    s.add_argument("--layout", choices=ops.LAYOUTS,
                   help="selecao: só seleção · rating: seleção/câmera · camera: câmera/data · date: data/câmera")
    s.add_argument("--aplicar", action="store_true")
    s.add_argument("--so-video", action="store_true", help="organiza só os vídeos (fotos ficam onde estão)")
    s.add_argument("--tipos", help="tipos separados por vírgula: video,audio,photo")
    s.set_defaults(fn=cmd_organizar)

    s = sub.add_parser("voltar", parents=[common], help="desfaz a última operação (ou até OP)")
    s.add_argument("op", nargs="?")
    s.set_defaults(fn=cmd_voltar)

    s = sub.add_parser("historico", parents=[common], help="lista operações")
    s.add_argument("--json", action="store_true")
    s.set_defaults(fn=cmd_historico)

    s = sub.add_parser("status", parents=[common], help="resumo + memória do projeto")
    s.add_argument("--json", action="store_true")
    s.set_defaults(fn=cmd_status)

    s = sub.add_parser("avaliar", parents=[common], help="marca um take como select/usavel/descarte")
    s.add_argument("clipe")
    s.add_argument("rating", nargs="?", choices=RATINGS)
    s.add_argument("--nota")
    s.add_argument("--por", choices=("voce", "ia"), default="voce")
    s.set_defaults(fn=cmd_avaliar)

    s = sub.add_parser("nomear", parents=[common], help="nome pelo conteúdo (IA sugere, você aprova)")
    s.add_argument("clipe")
    s.add_argument("nome")
    s.add_argument("--comentario")
    s.add_argument("--por", choices=("voce", "ia"), default="voce")
    s.add_argument("--no-disco", action="store_true", help="renomeia o arquivo também (desfazível)")
    s.set_defaults(fn=cmd_nomear)

    s = sub.add_parser("pontuar", parents=[common], help="recalcula notas com novos limiares (reroll)")
    s.add_argument("--select", type=int)
    s.add_argument("--descarte", type=int)
    s.set_defaults(fn=cmd_pontuar)

    s = sub.add_parser("lote", parents=[common], help="lotes JSON para subagentes revisores")
    s.add_argument("--tamanho", type=int, default=8)
    s.add_argument("--pendentes", action="store_true")
    s.add_argument("--rating", choices=RATINGS)
    s.set_defaults(fn=cmd_lote)

    s = sub.add_parser("lembrar", parents=[common], help="anota preferência/decisão na memória")
    s.add_argument("texto")
    s.set_defaults(fn=cmd_lembrar)

    s = sub.add_parser("relatorio", parents=[common], help="regera _REVIEW/relatorio.html")
    s.set_defaults(fn=cmd_relatorio)

    s = sub.add_parser("exportar", parents=[common], help="exporta para o DaVinci Resolve e o Premiere Pro")
    s.add_argument("--para", choices=("davinci", "premiere", "todos"), default="todos",
                   help="editor de destino (padrão: os dois)")
    s.add_argument("--com-descarte", action="store_true", help="inclui a bin de descarte")
    s.add_argument("--instalar", action="store_true",
                   help="copia o script para o menu Workspace → Scripts do Resolve")
    s.set_defaults(fn=cmd_exportar)

    s = sub.add_parser("doctor", help="checa FFmpeg/exiftool")
    s.set_defaults(fn=cmd_doctor)
    return p


def main(argv: list[str] | None = None) -> None:
    for stream in (sys.stdout, sys.stderr):  # console do Windows (cp1252) não quebra com acento/seta
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    args = build_parser().parse_args(argv)
    try:
        args.fn(args)
    except OSError as e:
        if e.errno != errno.ENOSPC:
            raise SystemExit(f"erro: {e}") from e
        raise SystemExit("erro: disco cheio. O que já veio está registrado: libere espaço e rode "
                         "o mesmo comando de novo.") from e
    except RuntimeError as e:
        raise SystemExit(f"erro: {e}") from e


if __name__ == "__main__":
    main()
