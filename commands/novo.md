---
description: Cria um projeto de vídeo (cliente ou pessoal) com memória própria
argument-hint: "[nome do projeto ou cliente]"
---

Crie um novo projeto raw-organize seguindo a skill `organizar-takes`.

Argumentos do usuário: $ARGUMENTS

1. Pergunte com AskUserQuestion: **é para um cliente ou é um projeto pessoal?** (sempre pergunte).
   Se for cliente, confirme o nome do cliente.
2. Pergunte onde criar a pasta do projeto (ou se é para organizar no lugar, na pasta onde o material já está)
   e um briefing curto (o que é o vídeo, formato final, prazo). Briefing é opcional.
3. Rode:
   `"${CLAUDE_PLUGIN_ROOT}/bin/raw-organize" novo "<nome>" --tipo <cliente|projeto> [--cliente "<cliente>"] --pasta "<pasta>" [--briefing "<texto>"]`
4. Mostre onde ficou a `MEMORIA.md` e pergunte se já quer importar material (`/raw-organize:importar`).
