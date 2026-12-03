---
description: Detecta câmeras, mede foco/exposição/áudio e sugere selects e descarte
argument-hint: "[--projeto nome] [--forcar]"
---

Analise o material do projeto (skill `organizar-takes`).

Argumentos: $ARGUMENTS

1. Rode `"${CLAUDE_PLUGIN_ROOT}/bin/raw-organize" analisar -p "<projeto>"` (acrescente `--forcar` se o usuário pedir para reanalisar tudo).
2. Resuma para o usuário, em linguagem de editor:
   - câmeras detectadas e confiança (ex.: "FX30 pelo XML da Sony"), perfis log (S-Log3 → precisa de LUT), slow motion;
   - quantos selects / usáveis / descarte e os motivos mais comuns;
   - os 5 melhores takes e os descartes com o motivo.
3. Ofereça: abrir `_REVIEW/relatorio.html`, revisão visual com subagentes (`/raw-organize:revisar`) ou organizar as pastas (`/raw-organize:organizar`).
