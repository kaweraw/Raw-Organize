---
description: Revisa os takes visualmente com subagentes em paralelo (folhas de contato)
argument-hint: "[--projeto nome] [--rating select|usavel|descarte]"
---

Faça a revisão visual dos takes com subagentes, seguindo a seção "Revisão com subagentes" da skill `organizar-takes`.

Argumentos: $ARGUMENTS

1. Leia a `MEMORIA.md` do projeto (briefing e preferências).
2. Rode `"${CLAUDE_PLUGIN_ROOT}/bin/raw-organize" lote -p "<projeto>" --tamanho 8 --pendentes` (repasse `--rating` se veio nos argumentos).
3. Para cada lote, dispare um subagente `revisor-de-takes`, todos na mesma mensagem para rodarem em paralelo.
   No prompt de cada um: caminho do projeto, briefing/preferências e o JSON do lote.
4. Junte os resultados numa tabela **Arquivo | Pasta sugerida | Nome sugerido | Comentário** e mostre onde a IA
   discorda da nota heurística.
5. Pergunte quais sugestões aplicar (pasta e nome) e aplique só as aprovadas:
   `"${CLAUDE_PLUGIN_ROOT}/bin/raw-organize" avaliar <id> <rating> -p "<projeto>" --nota "..."` e `"${CLAUDE_PLUGIN_ROOT}/bin/raw-organize" nomear <id> "<nome>" -p "<projeto>" --comentario "..."`
   (sem `--por ia`). Depois ofereça `/raw-organize:organizar`.
