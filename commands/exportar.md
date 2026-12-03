---
description: Exporta a seleção para o DaVinci Resolve (bins, nomes, comentários, timeline dos selects)
argument-hint: "[--projeto nome] [--com-descarte]"
---

Exporte o projeto para o DaVinci Resolve.

Argumentos: $ARGUMENTS

1. Se ainda não houve revisão nem nomes, pergunte se o usuário quer fazer antes (`/raw-organize:revisar`,
   `/raw-organize:nomear`): o nome e o comentário aprovados vão para o Resolve.
2. Pergunte se o descarte deve ir junto (padrão: não) e se pode instalar o script no menu do Resolve.
3. Rode `"${CLAUDE_PLUGIN_ROOT}/bin/raw-organize" exportar -p "<projeto>" [--com-descarte] [--instalar]`.
4. Explique em linguagem simples:
   - **Com script (recomendado):** abra um projeto no Resolve → Workspace → Scripts → o script do projeto.
     Ele cria uma bin por categoria (01 SELECTS, 02 USÁVEIS…), põe nome, comentário, palavras-chave,
     cor e "Good Take", e monta a timeline "<projeto> — SELECTS". Funciona na versão gratuita.
   - **Sem script:** File → Import → Timeline → `_REVIEW/davinci/selects.fcpxml`.
   - **Clipes já importados:** Media Pool → botão direito → Import Metadata → `metadados.csv`.
5. Os caminhos são absolutos: se o SSD mudar de nome ou de computador, exporte de novo.
