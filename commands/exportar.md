---
description: Exporta a seleção para o DaVinci Resolve e/ou o Premiere Pro (bins, nomes, comentários, timeline dos selects)
argument-hint: "[--projeto nome] [--para davinci|premiere|todos] [--com-descarte]"
---

Exporte o projeto para o editor do usuário: DaVinci Resolve, Premiere Pro ou os dois.

Argumentos: $ARGUMENTS

1. Se ainda não houve revisão nem nomes, pergunte se o usuário quer fazer antes (`/raw-organize:revisar`,
   `/raw-organize:nomear`): o nome e o comentário aprovados vão para o Resolve.
2. Pergunte qual editor ele usa (se a memória do projeto ainda não disser), se o descarte deve ir
   junto (padrão: não) e, no Resolve, se pode instalar o script no menu.
3. Rode `"${CLAUDE_PLUGIN_ROOT}/bin/raw-organize" exportar -p "<projeto>" --para <davinci|premiere|todos> [--com-descarte] [--instalar]`.
   Anote o editor na memória (`lembrar`) para não perguntar de novo.
4. Explique em linguagem simples. **DaVinci Resolve:**
   - **Com script (recomendado):** abra um projeto no Resolve → Workspace → Scripts → o script do projeto.
     Ele cria uma bin por categoria (01 SELECTS, 02 USÁVEIS…), põe nome, comentário, palavras-chave,
     cor e "Good Take", e monta a timeline "<projeto> — SELECTS". Funciona na versão gratuita.
   - **Sem script:** File → Import → Timeline → `_REVIEW/davinci/selects.fcpxml`.
   - **Clipes já importados:** Media Pool → botão direito → Import Metadata → `metadados.csv`.

   **Premiere Pro:** File → Import → `_REVIEW/premiere/<projeto>.xml`. Entra uma bin do projeto com
   as bins por categoria (nomes aprovados e rótulo de cor), Description com o comentário, Log Note com
   categoria e câmera, Good nos selects, e a sequência "<projeto> — SELECTS". Não precisa de plugin.
5. Os caminhos são absolutos: se o SSD mudar de nome ou de computador, exporte de novo.
