---
description: Sugere um nome pelo conteúdo para cada take e aplica só o que você aprovar
argument-hint: "[--projeto nome] [clipe \"nome\"]"
---

Dê nomes pelo conteúdo aos takes, seguindo o passo 6 ("Nomes") da skill `organizar-takes`.

Argumentos: $ARGUMENTS

- Se vieram clipe e nome: confirme com o usuário e rode
  `"${CLAUDE_PLUGIN_ROOT}/bin/raw-organize" nomear <clipe> "<nome>" [--comentario "..."] -p "<projeto>"`.
- Senão: se os takes ainda não têm `nome_sugerido_ia` (veja `"${CLAUDE_PLUGIN_ROOT}/bin/raw-organize" lote -p "<projeto>"`), rode a revisão com subagentes
  (`/raw-organize:revisar`). Depois mostre a tabela **Arquivo | Pasta | Nome sugerido | Comentário** e pergunte
  quais aceitar ou mudar. Aplique só os aprovados.
- O nome fica no relatório e na exportação, **sem mudar o arquivo no disco**. Pergunte se o usuário também
  quer renomear os arquivos; se sim, use `--no-disco` (desfazível com `/raw-organize:voltar`).
