# Teste 1 (02/12/2026)

Branch `claude/stoic-pascal-cqgqte` (commit `30723aa`), rodado num Mac com cartão Fuji (X-H2S) em
`/Volumes/Untitled`. Teste pequeno de propósito: 10 arquivos escolhidos ao acaso (6 MOV + 2 pares
RAF/JPG, 560 MB). O próximo teste vai ser com o cartão inteiro.

## Como rodou

| Passo | Resultado |
|---|---|
| `doctor` | OK. ffmpeg/ffprobe vieram de uma pasta local via PATH. exiftool não instalado |
| `novo "teste" --tipo projeto --pasta /Volumes/SSD/teste` | OK (pasta já existia, vazia) |
| `importar` | Funcionou com 10 arquivos, checksum verificado. Ver problemas 2 e 3 |
| `analisar` | OK, 28 s. 1 SELECT, 2 USAVEL, 3 DESCARTE. Câmera = FUJIFILM em todos |
| `organizar` / `--aplicar` | OK. Plano mostrado, aplicado, id para voltar oferecido |

Resultado:

```
01_SELECTS/FUJIFILM/   KAWE0065.MOV
02_USAVEIS/FUJIFILM/   KAWE0010.MOV, KAWE0063.MOV
03_DESCARTE/FUJIFILM/  KAWE0064.MOV, KAWE0066.MOV, KAWE0067.MOV
05_FOTOS/FUJIFILM/     KAWE0013 e KAWE0014 (RAF + JPG)
```

## Problemas encontrados

1. **Take ruim virou SELECT (o mais grave).** KAWE0065.MOV é uma imagem quase toda branca com ruído.
   Nota 75 só por "duração boa para corte". `luma_mean 191.2`, `luma_p90_mean 207.4`,
   `clipped_ratio 0.0`, `blur null`. O blur nulo (imagem sem bordas) foi tratado como "sem penalidade".
2. **`importar` não aceita arquivo solto**, só pasta: "Fonte não encontrada" com o arquivo existindo.
3. **Import interrompido deixa lixo sem registro.** Cartão de 64 GB parado no meio: ~42 GB em
   `00_ENTRADA` sem registro. Precisa registrar por arquivo ou ter como retomar/limpar.
4. **Nota depende quase só da duração.** 8 s → SELECT, 4–7 s → USAVEL, 1 s → DESCARTE.
5. **Clipes de 1 s em resolução cheia** (KAWE0066/0067: 6240×4160, 24 fps, exatamente 1,0 s) foram
   descartados como acidentais. A duração exata sugere um modo da câmera; tratar à parte.
6. **Detecção de câmera fraca sem exiftool.** Prefixo personalizado (`KAWE0001.MOV`), sem `DSCF`. O
   cartão tem `FFDB/FFDB_X_H2S_*.db`, que identifica o modelo.
7. **Fotos não aparecem na saída do `analisar`**, só no plano do `organizar`.

## Pedidos

- Escolher o layout: por projeto, por câmera ou os dois.
- Filtro por tipo: só vídeo (`--so-video`).
- Sempre perguntar antes de renomear: sugerir nome pelo conteúdo e deixar aceitar ou mudar.
- Vai ser liberado para amigos testarem (cartão de câmera e zips). Precisa funcionar em Mac e Windows.

## Referência: projeto ZANCA (organizado à mão com o Claude)

Competição de CrossFit, iPhone 4K 120 fps HLG + downloads.

1. **Conferir antes de tudo:** 29 arquivos depois dos zips; 3 terminando em "(1)" comparados byte a
   byte (`cmp`), idênticos, foram para DUPLICADOS. Nada apagado.
2. **"Assistir" por imagem:** 8 frames em linha (`tile=8x1`), duração, áudio (`volumedetect`),
   resolução, fps, rotação e cor. 4 `_download.mp4` eram o mesmo take reexportado em SDR 709/30 fps →
   CÓPIAS SDR.
3. **Tabela por arquivo:** Pasta · Nome novo · Comentário. Critérios: MELHORES (ação forte,
   personalidade, close bonito, slow real em 120 fps), TALVEZ (bom com problema: repetitivo, sem
   áudio, parte boa só no fim), CÓPIAS SDR, DESCARTE.
4. **DaVinci via API Python (MCP):** bins numerados, Clip Name, Comments, cores (verde MELHORES,
   amarelo TALVEZ, bege CÓPIAS, laranja DESCARTE), flag verde, MoveClips, conferência lendo o Media
   Pool de volta. No disco, o nome original ficou.
5. **Timeline de seleção** com MELHORES + TALVEZ + CÓPIAS em ordem de nome.
