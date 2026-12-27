---
description: Importa material de cartão, SSD, pasta ou .zip para o projeto
argument-hint: "<origem...> [--projeto nome] [--so-video]"
---

Importe material para um projeto raw-organize (skill `organizar-takes`).

Argumentos: $ARGUMENTS

1. Descubra o projeto (argumento, pasta atual ou `"${CLAUDE_PLUGIN_ROOT}/bin/raw-organize" projetos`). Se não existir, rode o fluxo de `/raw-organize:novo` antes.
2. Identifique o tipo de origem:
   - cartão de memória (`/Volumes/...` com `DCIM` ou `PRIVATE/M4ROOT`) → copiar com `--verificar`, nunca mover;
   - pasta no mesmo SSD do projeto → pergunte se pode mover (`--mover`, mais rápido, desfazível);
   - pasta do próprio projeto → só extrai os .zip no lugar;
   - arquivos soltos também valem (os sidecars vizinhos vão junto).
   Se houver fotos e o usuário só quiser vídeo, acrescente `--so-video` (pergunte se não souber).
3. Rode `"${CLAUDE_PLUGIN_ROOT}/bin/raw-organize" importar <origens...> -p "<projeto>" [--verificar] [--mover]`.
4. Diga quantos arquivos entraram, o id da operação e siga para `/raw-organize:analisar` se o usuário quiser.
5. Se a importação for interrompida, nada se perde: rodar o mesmo comando de novo continua de onde parou,
   e `/raw-organize:voltar <op>` limpa o que veio. Importar o mesmo cartão outra vez, mesmo com o projeto
   já organizado, traz só o que é novo.
