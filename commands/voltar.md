---
description: Desfaz operações (importar, analisar, organizar, avaliar) ou refaz a seleção
argument-hint: "[op-id] | reroll [--select N --descarte M]"
---

Volte o projeto para um estado anterior (seção "Voltar / reroll" da skill `organizar-takes`).

Argumentos: $ARGUMENTS

- Sem argumento: rode `"${CLAUDE_PLUGIN_ROOT}/bin/raw-organize" historico -p "<projeto>"`, mostre as últimas operações
  e confirme com o usuário qual desfazer. Avise que `voltar <op>` desfaz aquela **e todas as posteriores**.
- Com op-id: confirme e rode `raw-organize voltar <op-id> -p "<projeto>"`.
- `reroll`: rode `raw-organize pontuar --select N --descarte M`, mostre o novo resultado e ofereça `/raw-organize:organizar`.

Depois de desfazer, mostre o estado atual (`raw-organize status`).
