---
description: Lista seus projetos e retoma um deles pela memória
argument-hint: "[nome do projeto/cliente]"
---

Argumentos: $ARGUMENTS

- Sem argumento: rode `"${CLAUDE_PLUGIN_ROOT}/bin/raw-organize" projetos` e mostre a lista (avise se algum SSD parece desconectado).
- Com nome: rode `"${CLAUDE_PLUGIN_ROOT}/bin/raw-organize" abrir "<nome>"`, leia a memória e resuma em poucas linhas: cliente, briefing,
  câmeras, quantos selects, últimas decisões e a última operação. Pergunte o que fazer em seguida.
