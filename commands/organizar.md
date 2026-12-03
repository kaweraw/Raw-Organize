---
description: Mostra o plano de pastas e, com sua confirmação, organiza os arquivos
argument-hint: "[--projeto nome] [--layout selecao|rating|camera|date] [--so-video]"
---

Organize as pastas do projeto (skill `organizar-takes`).

Argumentos: $ARGUMENTS

1. Pergunte o layout com AskUserQuestion (se não veio nos argumentos):
   `selecao` (só seleção, sem pasta de câmera; sugira quando houver uma câmera só),
   `rating` (seleção + pasta por câmera), `camera` (câmera como pasta principal) ou
   `date` (data como pasta principal, depois câmera).
   Se houver fotos, pergunte se elas também devem ser organizadas ou ficar onde estão (`--so-video`).
   Rode a simulação: `"${CLAUDE_PLUGIN_ROOT}/bin/raw-organize" organizar -p "<projeto>" --layout <x> [--so-video]`.
2. Mostre o resumo (quantos arquivos vão para cada pasta) e qualquer coisa estranha (muitos descartes, câmera DESCONHECIDA).
3. Peça confirmação explícita. Só então rode de novo com `--aplicar`.
4. Informe o id da operação e que dá para desfazer com `/raw-organize:voltar`.
