# Raw-Organize

Plugin para o **Claude Code** que organiza takes brutos de vídeo para edição. Funciona no **Mac e no
Windows**.

Você descarrega o cartão, joga tudo no SSD (ou recebe um monte de `.zip`), e pede:

> "organiza o material do Zanca que tá em /Volumes/T7/Zanca"

O plugin:

1. pergunta se é **cliente ou projeto pessoal** e cria a memória do projeto (`MEMORIA.md`);
2. importa e descompacta, conferindo cada cópia, e continua de onde parou se for interrompido;
3. descobre a câmera de cada arquivo (FX30, A7 IV, Fuji X-H2S, iPhone...);
4. mede foco, contraste, exposição e áudio com FFmpeg e dá uma nota a cada take;
5. separa **selects, usáveis e descarte**, mais os **especiais**, as **cópias** (mesmo take em SDR ou
   reexportado) e os **duplicados** (idênticos byte a byte);
6. põe subagentes para "assistir" os takes e sugerir **nome e comentário pelo conteúdo**, que só
   entram depois que você aprova;
7. mostra o plano de pastas e só organiza depois que você confirma.

Tudo pode ser desfeito, e o plugin **nunca apaga arquivos**.

> **Status:** 0.2.0, ajustada depois do primeiro teste real ([relatório](docs/testes/TESTE_1.md)).
> As notas são heurísticas: servem para tirar o que é ruim e ordenar. Os melhores saem da revisão
> visual e de você.

---

## Instalação

### 1. FFmpeg (e Python)

**Mac**

```bash
brew install ffmpeg python exiftool
```

**Windows** (PowerShell)

```powershell
winget install Gyan.FFmpeg Python.Python.3.12 OliverBetz.ExifTool
```

`exiftool` é opcional: melhora a detecção de Canon/Panasonic e das fotos. O FFmpeg precisa ser 5.1 ou
mais novo. Se ele estiver numa pasta própria, fora do PATH, defina `RAW_ORGANIZE_FFMPEG_DIR` com o
caminho dessa pasta.

### 2. O plugin

No Claude Code:

```
/plugin marketplace add kaweraw/Raw-Organize
/plugin install raw-organize@raw-organize
```

Peça ao Claude *"roda o doctor do raw-organize"* para conferir se o FFmpeg foi encontrado.

Funciona igual no Claude Code do terminal e na parte de código do app Claude (Mac e Windows): os
mesmos comandos de instalação, os mesmos `/raw-organize:*` e a mesma conversa em português.

---

## Como usar

### Falando normalmente

| Você diz | O plugin faz |
|---|---|
| "descarreguei o cartão da FX30 em /Volumes/Untitled" | cria/abre o projeto, **copia com checksum**, analisa, sugere seleção |
| "joguei tudo no SSD na pasta Editor de Vídeos, organiza" | cria o projeto na própria pasta, extrai os zips, analisa, organiza |
| "só quero os vídeos" | ignora as fotos (`--so-video`) |
| "não quero pasta de câmera, é um projeto só" | layout `selecao` |
| "quais os melhores takes?" | lista os selects com o motivo de cada um |
| "dá um nome pra cada take" | tabela Arquivo · Pasta · Nome sugerido · Comentário; aplica o que você aprovar |
| "esse C0012 é o bom, o cliente gostou" | marca como select e anota na memória |
| "volta pro projeto do Zanca" | abre a memória e resume onde você parou |
| "o import parou no meio" | roda de novo e continua de onde parou, ou limpa |
| "desfaz isso" | mostra o histórico e desfaz |
| "deixa a seleção mais rigorosa" | refaz as notas com limiar maior (reroll) |

### Comandos

| Comando | Para quê |
|---|---|
| `/raw-organize:auto <origem>` | Fluxo completo guiado, do cartão às pastas |
| `/raw-organize:novo [nome]` | Novo projeto. Sempre pergunta: **cliente ou projeto pessoal?** |
| `/raw-organize:importar <origem>` | Cartão, pasta, SSD, `.zip` ou arquivos soltos → projeto |
| `/raw-organize:analisar` | Câmeras, foco, contraste, áudio, duplicados, cópias, nota de 0 a 100 |
| `/raw-organize:revisar` | Subagentes "assistem" os takes em paralelo e sugerem pasta, nome e comentário |
| `/raw-organize:nomear` | Nome pelo conteúdo, só com sua aprovação. O arquivo no disco não muda |
| `/raw-organize:organizar` | Pergunta o layout, mostra o plano e aplica depois que você confirma |
| `/raw-organize:voltar [op]` | Desfaz operações ou refaz a seleção (reroll) |
| `/raw-organize:projetos [nome]` | Lista projetos e retoma um pela memória |
| `/raw-organize:status` | Resumo do projeto |
| `/raw-organize:lembrar <texto>` | Anota uma preferência na memória |

### Como fica a pasta

O plugin pergunta o layout antes de organizar:

| Layout | Exemplo | Quando |
|---|---|---|
| `selecao` | `01_SELECTS/KAWE0065.MOV` | projeto, uma câmera só |
| `rating` | `01_SELECTS/FX30/C0001.MP4` | seleção + câmera (multicâmera) |
| `camera` | `FX30/2026-11-20/C0001.MP4` | a câmera manda |
| `date` | `2026-11-20/FX30/C0001.MP4` | gravação de vários dias |

Duplicados, cópias e especiais vão sempre para as pastas deles, em qualquer layout.

```
Zanca/
├── MEMORIA.md          ← memória do projeto (status automático + briefing + suas decisões)
├── CLAUDE.md           ← faz o Claude Code carregar a memória quando você abre esta pasta
├── 01_SELECTS/         ← melhores takes
├── 02_USAVEIS/
├── 03_DESCARTE/        ← nada é apagado, só separado
├── 04_AUDIO/           ← gravadores externos (Zoom, Tascam)
├── 05_FOTOS/
├── 06_ESPECIAIS/       ← modo especial da câmera (ex.: 1 s em resolução de foto)
├── 97_COPIAS/          ← mesmo take em outra versão (SDR, reexportado)
├── 98_DUPLICADOS/      ← idênticos byte a byte ("arquivo (1).MOV")
├── 99_OUTROS/          ← zips originais, XMLs do cartão
├── _REVIEW/relatorio.html   ← todos os takes, com folha de contato, nota, motivo e nome
├── _REVIEW/folhas/     ← 12 quadros de cada take (o que o subagente revisor olha)
└── .raw-organize/      ← estado e histórico (é o que permite desfazer)
```

Durante a importação os arquivos ficam em `00_ENTRADA/`; ao organizar, essa pasta esvazia e some.
Os sidecars acompanham o clipe (`C0001M01.XML` da Sony, `.LRV/.THM` da GoPro, `.SRT` da DJI). Dois
cartões com o mesmo nome de arquivo nunca se sobrescrevem: o segundo vira `C0001_2.MP4`.

### Relatório

`_REVIEW/relatorio.html` abre no navegador, sem internet. Mostra um cartão por take, com a folha de
contato (12 quadros), a nota, os motivos, a câmera e o nome aprovado ou sugerido. Tem filtros por
categoria (Select, Usável, Descarte, Especial, Cópia, Duplicado) e por câmera, e segue o tema claro ou
escuro do sistema.

---

## Câmeras

| Câmera | Como detecta | Confiança |
|---|---|---|
| Sony FX30, FX3, FX6, A7 III/IV/V, A7S II/III, A7R III–V, A7C/C II/CR, A1, A9 III, A6400–A6700, ZV-E1/E10 | XML do cartão (`C0001M01.XML`): modelo exato, S-Log3/S-Gamut, slow motion (S&Q) | alta |
| Qualquer câmera com `exiftool` instalado (Canon, Panasonic, Nikon, Fuji...) | Make/Model do arquivo | alta |
| Fujifilm (X-H2S, X-T5, X-S20...) sem exiftool, mesmo com prefixo personalizado (`KAWE0001.MOV`) | arquivo `FFDB/FFDB_<MODELO>_*.db` do cartão | média |
| iPhone, DJI, GoPro | tags do arquivo | média |
| Sem metadados, Blackmagic (`.braw`), RED (`.R3D`), Insta360 | padrão de nome/pasta | baixa |

Detecta também perfis log (S-Log3, F-Log/F-Log2, C-Log, V-Log, D-Log) e HDR (HLG/PQ), e avisa sobre a
LUT.

## Como a nota funciona

A nota **tira o que é ruim**. Para virar select, o take precisa de mais de um mérito. Só duração não
basta.

- **Derruba:** disparo acidental (< 1,5 s), tela preta, **imagem sem contraste ou lavada** (quase toda
  branca ou cinza), sem detalhe, desfocado em comparação com a mesma câmera, sub ou superexposição,
  áudio clipando.
- **Sobe:** duração boa (≥ 8 s), contraste ok, mais nítido que a média da câmera, última tentativa de
  uma sequência de takes, slow motion real (≥ 100 fps).
- Ruído na imagem não conta como nitidez.
- Material log (S-Log3, F-Log) é chapado por natureza e não é punido por isso.

A tabela completa está em [`skills/organizar-takes/reference.md`](skills/organizar-takes/reference.md).
Os limiares mudam por projeto com "deixa mais rigoroso" ou `raw-organize pontuar --select 80`.

Depois, o subagente `revisor-de-takes` olha a folha de contato de cada take com os critérios de um
editor: ação forte, personalidade, enquadramento, se o assunto aparece, áudio. Ele sugere pasta,
nome e comentário, e você aprova.

## Memória e desfazer

- Todo projeto tem uma `MEMORIA.md`. A parte entre as marcas `RAW-ORGANIZE:AUTO` é regenerada sozinha
  (câmeras, contagens, histórico). O resto é seu e do Claude: briefing, preferências, decisões.
- Os projetos ficam registrados em `~/.raw-organize/projects.json`, então "volta pro Zanca" funciona
  de qualquer pasta.
- Toda operação ganha um id. `voltar <id>` desfaz essa operação **e todas as depois dela**.
- Cada arquivo é registrado **enquanto** é copiado. Se a energia cair ou você der Ctrl+C no meio de um
  cartão de 64 GB, o próximo comando avisa e registra o que veio. A cópia que ficou pela metade é
  removida, porque o original continua no cartão. Rodar o mesmo `importar` de novo continua de onde
  parou.

## Exemplo: material baixado (WeTransfer, Drive, WhatsApp)

O cliente mandou um zip e uns vídeos soltos, e está tudo na pasta Downloads:

```
~/Downloads/
├── wetransfer_vitta_2026-12-03.zip
├── IMG_2041.MOV
├── IMG_2042.MOV
└── IMG_2042 (1).MOV      ← baixado duas vezes
```

Pelo Claude, basta dizer: *"organiza o que eu baixei hoje em Downloads, é do cliente Vitta, joga no
SSD"*. Prompts completos para copiar e colar (Mac e Windows) estão em
[docs/PROMPTS.md](docs/PROMPTS.md). No terminal:

```bash
raw-organize novo "Loja Vitta" --tipo cliente --cliente Vitta --pasta /Volumes/SSD/LOJA_VITTA --layout selecao
cd /Volumes/SSD/LOJA_VITTA
raw-organize importar ~/Downloads/wetransfer_vitta_2026-12-03.zip ~/Downloads/IMG_*.MOV
raw-organize analisar
raw-organize organizar            # só mostra o plano
raw-organize organizar --aplicar  # move de verdade
open _REVIEW/relatorio.html       # Windows: start _REVIEW\relatorio.html
```

O `importar` **copia**: a pasta Downloads fica intacta. O zip é extraído no projeto e o original vai
para `99_OUTROS/ZIPS/`. O `IMG_2042 (1).MOV` cai em `98_DUPLICADOS/`. Não gostou? `raw-organize
voltar`. Arquivos `.rar` ainda não são extraídos (vão para `99_OUTROS/`); por enquanto, extraia antes.

## Google Drive

Use a pasta sincronizada do **Google Drive para Desktop** como origem do `importar`. No Mac ela fica em
`~/Library/CloudStorage/GoogleDrive-<conta>/`; no Windows, no drive `G:`. Prefira copiar para o SSD
antes de analisar, porque arquivos "somente online" são baixados na hora.

## Usando sem o Claude (terminal)

```bash
raw-organize novo "Zanca" --tipo cliente --pasta /Volumes/T7/Zanca
raw-organize importar /Volumes/Untitled --verificar --so-video -p Zanca
raw-organize analisar -p Zanca
raw-organize organizar -p Zanca --layout selecao            # simula
raw-organize organizar -p Zanca --layout selecao --aplicar  # aplica
raw-organize nomear C0003 "Snatch de calça jeans" --comentario "melhor ação" -p Zanca
raw-organize voltar -p Zanca                                # desfaz a última operação
raw-organize --help
```

Para ter o comando `raw-organize` no terminal do Mac:

```bash
git clone https://github.com/kaweraw/Raw-Organize.git ~/Raw-Organize
echo 'alias raw-organize="$HOME/Raw-Organize/bin/raw-organize"' >> ~/.zshrc && source ~/.zshrc
```

Para atualizar depois: `git -C ~/Raw-Organize pull`.
No Windows, use `bin\raw-organize.cmd` (Prompt de Comando/PowerShell) ou `bin/raw-organize` (Git Bash).

---

## Desenvolvimento

```
.claude-plugin/        plugin.json, marketplace.json, icon.png
commands/              comandos /raw-organize:* (markdown)
skills/organizar-takes/   skill para linguagem natural + referência do CLI
agents/                subagente revisor-de-takes
bin/                   raw-organize (sh) e raw-organize.cmd (Windows)
scripts/raw_organize/  motor em Python (só stdlib + FFmpeg)
  media.py      tipos de arquivo e sidecars
  probe.py      ffprobe / exiftool / onde está o FFmpeg
  cameras.py    detecção de câmera (XML Sony, exiftool, tags, FFDB da Fuji, nome)
  analyze.py    métricas, nota, especiais, impressão digital (dHash)
  ops.py        importar, analisar, duplicados, cópias, organizar, nomear, desfazer
  project.py    estado, registro global, MEMORIA.md, trava
  report.py     relatório HTML
  cli.py        subcomandos
tests/                 pytest + geradores de material falso (cartão FX30, zip A7 IV, cartão Fuji, par HDR/SDR)
docs/                  plano, ideias e relatórios de teste
```

```bash
python3 -m pytest -q                     # testes (precisa do FFmpeg)
python3 tests/fixtures.py /tmp/teste     # gera um "cartão" falso para brincar
claude --plugin-dir .                    # testa o plugin local no Claude Code
```

O CI roda os testes em Linux, Mac e Windows a cada push.

Prompts prontos: [docs/PROMPTS.md](docs/PROMPTS.md) · Ideias e roadmap: [docs/IDEIAS.md](docs/IDEIAS.md) ·
Testes reais: [docs/testes/](docs/testes/)

## Licença

MIT
