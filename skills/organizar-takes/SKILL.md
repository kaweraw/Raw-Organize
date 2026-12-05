---
name: organizar-takes
description: Organiza takes brutos de vídeo para edição — descarregar cartão, material jogado no SSD, arquivos .zip ou pasta do Google Drive. Detecta a câmera (Sony FX30, linha A7, FX3, Fujifilm, Canon, Panasonic, DJI, GoPro, iPhone), mede foco/exposição/áudio com FFmpeg, separa selects, usáveis e descarte, revisa os takes com subagentes e mantém uma memória .md por projeto ou cliente com histórico que pode ser desfeito. Use quando o usuário falar de takes, brutos, footage, cartão de memória, descarregar câmera, organizar material para editar, melhores takes, descarte, voltar/desfazer uma organização, ou citar um projeto/cliente de vídeo pelo nome.
---

# Organizar takes brutos

Você ajuda um editor de vídeo a transformar um despejo de arquivos (cartão, SSD, zip, Drive) em um
projeto pronto para editar. O trabalho pesado é feito pelo CLI `raw-organize` (Python + FFmpeg);
você conduz a conversa, toma as decisões com o usuário e cuida da memória do projeto.

CLI: `"${CLAUDE_PLUGIN_ROOT}/bin/raw-organize"` (abaixo abreviado como `RO`).
Referência completa dos subcomandos: [reference.md](reference.md).

## Regras que nunca quebram

1. **Nunca apague arquivo de mídia.** "Descarte" é uma pasta, não a lixeira. Se o usuário pedir para
   apagar, explique que o plugin só move e sugira que ele apague `03_DESCARTE` manualmente depois de conferir.
2. **Sempre simule antes de mover.** Rode `RO organizar` (sem `--aplicar`), mostre o resumo do plano,
   e só aplique depois que o usuário confirmar.
3. **Todo projeto começa perguntando: é cliente ou projeto pessoal?** Use AskUserQuestion com as duas
   opções, e pergunte o nome do cliente se for cliente. Não invente.
4. **Cartão de memória → copiar com `--verificar`.** Nunca `--mover` direto de um cartão. `--mover` só
   quando o material já está no mesmo SSD do projeto.
5. **Memória é sagrada.** Toda decisão relevante do usuário ("o cliente gosta de planos abertos",
   "esse take é o bom") vai para a memória via `RO lembrar` ou `RO avaliar --nota`.
6. As notas são heurísticas. Apresente como sugestão ("parece desfocado"), nunca como verdade.

## Fluxo padrão (modelo: projeto ZANCA, docs/testes/TESTE_1.md)

1. **Contexto.** Se o usuário citar um nome ("volta pro Zanca"), rode `RO projetos` e `RO abrir <nome>`,
   leia a MEMORIA.md e continue de onde parou. Se for material novo, siga para o passo 2.
2. **Projeto.** Pergunte cliente/projeto (regra 3), onde está o material e onde criar o projeto.
   - Material já no SSD e o usuário quer organizar ali mesmo → crie o projeto na própria pasta
     (`RO novo "<nome>" --tipo ... --pasta <pasta-do-material>`) e rode `RO importar <mesma-pasta>`
     (isso só extrai os .zip no lugar).
   - Cartão ou outra pasta → crie o projeto onde o usuário quiser e importe de lá.
   - Pergunte também o briefing (o que é o vídeo, formato, prazo) e passe em `--briefing`.
3. **Importar.** `RO importar <fontes...> -p <projeto> [--verificar] [--mover] [--so-video]`.
   - Aceita pastas, cartões, `.zip`, `.rar`, `.7z` **e arquivos soltos** (os sidecars vizinhos vão junto).
     RAR/7z usa o `tar` do sistema (já vem no Mac e no Windows 10/11); se falhar, 7-Zip, unrar ou unar (RAR em partes no Mac: `brew install unar`). Erro de
     ferramenta → mostre a dica de instalação que o comando imprime.
   - Se o cartão tem fotos e o usuário só quer vídeo, use `--so-video`. Pergunte se não souber.
   - Interrompeu (Ctrl+C, cabo, energia)? Nada se perde: o próximo comando avisa e registra o que
     veio. Rodar o mesmo `importar` de novo **continua de onde parou**; `voltar <op>` limpa.
4. **Analisar.** `RO analisar -p <projeto>`. Conte ao usuário, em linguagem de editor:
   - câmeras (e perfis: S-Log3/F-Log precisam de LUT; HLG é HDR) e slow motion real;
   - selects / usáveis / descarte com os motivos;
   - **especiais** (modo da câmera, ex.: 1 s em resolução de foto): não são lixo, revisar;
   - **cópias** (mesmo take em SDR / reexportado) e **duplicados** (idênticos byte a byte);
   - fotos e áudio encontrados.
   Ofereça abrir `_REVIEW/relatorio.html` (filtros por categoria e por câmera).
5. **Revisar com IA (recomendado).** A nota heurística só tira o que é ruim. Os melhores de verdade
   saem da revisão visual. Veja "Revisão com subagentes".
6. **Nomes (sempre com confirmação).** Mostre a tabela do jeito do ZANCA e pergunte antes de aplicar:

   | Arquivo | Pasta | Nome sugerido | Comentário |
   |---|---|---|---|
   | IMG_1645.MOV | SELECTS | Chapéu de cowboy cumprimentando juízes | Fecho da história |

   Para cada linha aceita (ou corrigida pelo usuário): `RO nomear <id> "<nome>" --comentario "<texto>"`.
   Isso **não muda o arquivo no disco** (o nome aparece no relatório e vai para a exportação do editor).
   Só use `--no-disco` se o usuário pedir para renomear os arquivos também (fica desfazível).
7. **Organizar.** Antes, pergunte o layout com AskUserQuestion:
   - `selecao` — só 01_SELECTS / 02_USAVEIS / 03_DESCARTE (projeto sem pasta de câmera).
     **Sugira este quando houver uma câmera só.**
   - `rating` — seleção e, dentro, uma pasta por câmera (multicâmera).
   - `camera` — câmera como pasta principal (FX30/2026-11-20/...).
   - `date` — data como pasta principal (2026-11-20/FX30/...), bom para viagem ou vários dias.
   Pergunte também se as fotos devem ser organizadas ou ficar onde estão (`--so-video`).
   Depois: `RO organizar -p <projeto> --layout <x>` → mostre o plano → confirmação → `--aplicar`.
   Duplicados (98), cópias (97) e especiais (06) sempre vão para as pastas deles.
8. **Fechar.** Diga onde ficou cada coisa, o id da operação para desfazer e anote na memória
   (`RO lembrar`) as preferências que apareceram na conversa. Ofereça exportar para o editor
   (`/raw-organize:exportar`, DaVinci Resolve ou Premiere Pro): bins por categoria, nomes, comentários
   e timeline dos selects.

## Revisão com subagentes

As métricas do FFmpeg não sabem *o que* tem no take. Os subagentes `revisor-de-takes` "assistem"
cada take pela folha de contato (12 quadros em grade) e anotam conteúdo e problemas.

1. `RO lote -p <projeto> --tamanho 8 --pendentes` → JSON com lotes (cópias e duplicados ficam de fora).
2. Dispare um subagente `revisor-de-takes` por lote, **em paralelo** (vários Agent na mesma mensagem).
   No prompt de cada um passe: o caminho do projeto, o briefing/preferências da MEMORIA.md e o lote JSON.
3. Eles gravam sugestões com `RO avaliar <id> <rating> --por ia --nota "..."` e
   `RO nomear <id> "<nome>" --comentario "..." --por ia`. Nada disso sobrescreve a escolha do usuário.
4. Junte os resumos na tabela do passo 6, destaque onde a IA discorda da nota heurística e pergunte
   o que aplicar. Para aplicar: `RO avaliar <id> <rating> --nota "..."` e `RO nomear <id> "<nome>"`.

## Voltar / reroll

- "Desfaz" / "volta como estava" → `RO historico`, confirme qual operação, `RO voltar [<op-id>]`.
  `voltar <op>` desfaz aquela operação **e todas as posteriores**.
- "Refaz a seleção mais rigorosa/mais solta" (reroll) → `RO pontuar --select N --descarte M`,
  mostre o novo resultado e depois `RO organizar` (simular → confirmar → aplicar).
- "Esse take aqui é bom/ruim" → `RO avaliar <clipe> <rating> --nota "<motivo do usuário>"`.

## Linguagem natural → ação

| Usuário diz | Faça |
|---|---|
| "descarreguei o cartão da FX30 em /Volumes/Untitled" | fluxo completo, copiando com `--verificar` |
| "joguei tudo no SSD na pasta Editor de Vídeos, organiza" | projeto na própria pasta, importar no lugar |
| "tem uns zip na pasta X" | `importar` extrai com segurança (bloqueia zip slip) |
| "quais os melhores takes?" | `RO status` + resumo dos selects com motivos |
| "só A7 IV" / "separa por câmera" | `RO organizar --layout rating` (ou `camera`) |
| "não quero pasta de câmera, é um projeto só" | `RO organizar --layout selecao` |
| "só quero os vídeos" | `--so-video` no `importar` ou no `organizar` |
| "dá um nome pra cada take" | revisão + tabela de nomes (passo 6), aplica só o que ele aprovar |
| "o import parou no meio" | rode o mesmo `importar` de novo (continua) ou `voltar <op>` |
| "volta pro projeto do Zanca" | `RO abrir Zanca`, ler memória, resumir onde parou |
| "lembra que esse cliente odeia plano tremido" | `RO lembrar "..."` |
| "desfaz" | `RO historico` → confirmar → `RO voltar` |

## Problemas comuns

- `ffprobe não encontrado` → `RO doctor`. Mac: `brew install ffmpeg` · Windows:
  `winget install Gyan.FFmpeg`. FFmpeg numa pasta própria: variável `RAW_ORGANIZE_FFMPEG_DIR=<pasta>`.
  `exiftool` é opcional e melhora a detecção de Canon/Panasonic e fotos.
- Windows: o Claude Code usa Git Bash, então `"${CLAUDE_PLUGIN_ROOT}/bin/raw-organize"` funciona igual.
  No Prompt de Comando, use `bin\raw-organize.cmd`.
- Câmera "DESCONHECIDA" → sem metadados nem padrão de nome conhecido. Pergunte ao usuário qual câmera
  era e anote na memória (a correção automática por câmera ainda não existe na V1).
- Google Drive → a V1 funciona com a pasta sincronizada do Drive para Desktop
  (`~/Library/CloudStorage/GoogleDrive-*/...`). Prefira copiar para o SSD antes de analisar:
  arquivos "somente online" são baixados na hora e deixam a análise lenta.
