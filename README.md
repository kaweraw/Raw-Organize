<div align="center">

<img src=".claude-plugin/icon.png" width="96" alt="Raw-Organize">

# Raw-Organize

**Do cartão à timeline sem perder um take.**<br>
Plugin para o Claude Code que importa, analisa e organiza takes brutos de vídeo.

[![testes](https://github.com/kaweraw/Raw-Organize/actions/workflows/tests.yml/badge.svg)](https://github.com/kaweraw/Raw-Organize/actions/workflows/tests.yml)
[![versão](https://img.shields.io/badge/versão-0.4.1-6E56CF)](https://github.com/kaweraw/Raw-Organize/releases)
![Mac e Windows](https://img.shields.io/badge/Mac%20·%20Windows%20·%20Linux-111111)
![DaVinci Resolve](https://img.shields.io/badge/exporta-DaVinci%20Resolve-E84A27)
![Premiere Pro](https://img.shields.io/badge/exporta-Premiere%20Pro-9999FF)
![licença](https://img.shields.io/badge/licença-MIT-2EA043)

[Instalar](#instalar) · [Como usar](#como-usar) · [Pastas](#como-fica-a-pasta) · [DaVinci](#davinci-resolve) · [Premiere](#premiere-pro) · [Prompts prontos](docs/PROMPTS.md) · [Terminal](#sem-o-claude-terminal) · [Novidades](CHANGELOG.md)

</div>

<br>

<table>
<tr>
<td width="50%" valign="top">

### Você fala

> *"Organiza o material do Zanca que tá em /Volumes/T7. É cliente, sem pasta de câmera, só vídeo."*

Também funciona com o que você baixou: zip do WeTransfer, `.rar`, vídeos soltos do WhatsApp ou do
Drive.

</td>
<td width="50%" valign="top">

### O plugin faz

✔ importa e descompacta (zip, rar, 7z), conferindo cada cópia<br>
✔ descobre a câmera de cada arquivo<br>
✔ mede foco, contraste, exposição e áudio com FFmpeg<br>
✔ separa **selects**, **usáveis** e **descarte**<br>
✔ sugere nome e comentário pelo conteúdo<br>
✔ exporta para o **DaVinci Resolve** e o **Premiere Pro**

</td>
</tr>
</table>

> [!IMPORTANT]
> **Nunca apaga nada.** Tudo vai para uma pasta, e qualquer passo pode ser desfeito com `voltar`.
> Antes de mover, o plugin mostra o plano e espera você confirmar.

## Como funciona

```mermaid
flowchart LR
    A["💾 Cartão · SSD<br>zip · rar · Downloads"] --> B["📥 Importar<br>copia e confere"]
    B --> C["🔍 Analisar<br>câmera · foco · contraste · áudio"]
    C --> D["👀 Revisar com IA<br>melhores takes · nomes"]
    D --> E["📁 Organizar<br>depois do seu ok"]
    E --> F["🎬 DaVinci · Premiere<br>bins · timeline de selects"]
```

Toda conversa começa com uma pergunta: **é cliente ou projeto pessoal?** A resposta vira a memória
do projeto (`MEMORIA.md`). Semanas depois, *"volta pro Zanca"* retoma de onde você parou.

---

## Instalar

<table>
<tr>
<th width="50%">🍎 Mac</th>
<th width="50%">🪟 Windows (PowerShell)</th>
</tr>
<tr>
<td>

```bash
brew install ffmpeg python exiftool
```

</td>
<td>

```powershell
winget install Gyan.FFmpeg Python.Python.3.12 OliverBetz.ExifTool
```

</td>
</tr>
</table>

Depois, dentro do Claude Code (no terminal ou no app Claude):

```text
/plugin marketplace add kaweraw/Raw-Organize
/plugin install raw-organize@raw-organize
```

Para conferir, diga *"roda o doctor do raw-organize"*.

<details>
<summary><b>Detalhes da instalação</b></summary>
<br>

- O FFmpeg precisa ser 5.1 ou mais novo. Se ele estiver numa pasta fora do PATH, defina
  `RAW_ORGANIZE_FFMPEG_DIR` com o caminho dessa pasta.
- O `exiftool` é opcional. Ele melhora a detecção de Canon, Panasonic e das fotos.
- **RAR e 7z** usam o `tar` que já vem no Mac e no Windows 10/11. RAR dividido em partes
  (`.part1.rar`, `.part2.rar`) precisa de mais uma ferramenta: no Mac `brew install unar`, no
  Windows `winget install 7zip.7zip`.
- No app Claude (Mac e Windows), a parte de código usa os mesmos plugins do terminal.

</details>

---

## Como usar

Fale normalmente. Alguns exemplos:

| Você diz | O plugin faz |
|---|---|
| *"descarreguei o cartão da FX30 em /Volumes/Untitled"* | Cria ou abre o projeto, copia com checksum, analisa e sugere a seleção |
| *"joguei tudo na pasta Editor de Vídeos, organiza"* | Usa a própria pasta como projeto e extrai os zips e rars ali mesmo |
| *"organiza o que eu baixei hoje em Downloads"* | Copia sem mexer na pasta Downloads e organiza no destino |
| *"só quero os vídeos"* | Deixa as fotos de fora |
| *"não quero pasta de câmera"* | Layout `selecao` |
| *"quais os melhores takes?"* | Lista os selects com o motivo de cada um |
| *"dá um nome pra cada take"* | Mostra a tabela Arquivo · Pasta · Nome sugerido · Comentário e aplica o que você aprovar |
| *"esse C0012 é o bom, o cliente gostou"* | Marca como select e anota na memória |
| *"manda pro DaVinci"* / *"manda pro Premiere"* | Gera as bins e a timeline dos selects |
| *"desfaz isso"* | Mostra o histórico e desfaz |
| *"deixa a seleção mais rigorosa"* | Refaz as notas com um limiar maior |

> [!TIP]
> Em [docs/PROMPTS.md](docs/PROMPTS.md) há prompts completos para copiar e colar: arquivos baixados,
> descarregar cartão e voltar a um projeto. Todos têm os caminhos de Mac e de Windows.

<details>
<summary><b>Todos os comandos <code>/raw-organize:*</code></b></summary>
<br>

| Comando | Para quê |
|---|---|
| `/raw-organize:auto <origem>` | Fluxo completo guiado, do cartão às pastas |
| `/raw-organize:novo [nome]` | Novo projeto. Sempre pergunta se é cliente ou projeto pessoal |
| `/raw-organize:importar <origem>` | Cartão, pasta, SSD, `.zip`, `.rar`, `.7z` ou arquivos soltos |
| `/raw-organize:analisar` | Câmeras, foco, contraste, áudio, duplicados, cópias e nota de 0 a 100 |
| `/raw-organize:revisar` | Subagentes "assistem" os takes e sugerem pasta, nome e comentário |
| `/raw-organize:nomear` | Nome pelo conteúdo, só com sua aprovação. O arquivo no disco não muda |
| `/raw-organize:organizar` | Pergunta o layout, mostra o plano e aplica quando você confirmar |
| `/raw-organize:exportar` | Exporta para o DaVinci Resolve e o Premiere Pro |
| `/raw-organize:voltar [op]` | Desfaz operações ou refaz a seleção |
| `/raw-organize:projetos [nome]` | Lista os projetos e retoma um pela memória |
| `/raw-organize:status` | Resumo do projeto |
| `/raw-organize:lembrar <texto>` | Anota uma preferência na memória |

</details>

---

## Como fica a pasta

```text
LOJA_VITTA/
├── 01_SELECTS/        os melhores takes
├── 02_USAVEIS/        bons, dá para usar
├── 03_DESCARTE/       preto, desfocado, sem contraste, disparo acidental
├── 04_AUDIO/          gravadores externos (Zoom, Tascam)
├── 05_FOTOS/          JPG e RAW que vieram junto
├── 06_ESPECIAIS/      modos especiais da câmera, para olhar à parte
├── 97_COPIAS/         mesmo take em outra versão (cópia SDR, reexportado)
├── 98_DUPLICADOS/     idênticos byte a byte ("IMG_2042 (1).MOV")
├── 99_OUTROS/         zips e rars originais, XMLs do cartão
├── _REVIEW/           relatório HTML, folhas de contato, arquivos do DaVinci e do Premiere
├── MEMORIA.md         memória do projeto: cliente, briefing, decisões
└── CLAUDE.md          faz o Claude ler a memória quando você abre a pasta
```

Você escolhe o jeito de organizar:

| Layout | Exemplo | Quando usar |
|---|---|---|
| `selecao` | `01_SELECTS/IMG_2041.MOV` | Uma câmera só, projeto simples |
| `rating` | `01_SELECTS/FX30/C0001.MP4` | Várias câmeras: qualidade, depois câmera |
| `camera` | `FX30/2026-12-03/C0001.MP4` | Por câmera e por dia |
| `date` | `2026-12-03/FX30/C0001.MP4` | Gravação de vários dias |

Duplicados, cópias e especiais sempre vão para as pastas próprias. Os sidecars acompanham o clipe
(`C0001M01.XML` da Sony, `.LRV` da GoPro, `.SRT` da DJI). Dois cartões com o mesmo nome de arquivo
nunca se sobrescrevem: o segundo vira `C0001_2.MP4`.

### Relatório

`_REVIEW/relatorio.html` abre no navegador, sem internet. Mostra cada take com a folha de contato
(12 quadros), a nota, os motivos, a câmera e o nome. Tem filtros por categoria e por câmera, e
segue o tema claro ou escuro do sistema.

---

## DaVinci Resolve

```text
/raw-organize:exportar        ou        raw-organize exportar --instalar
```

<table>
<tr>
<td width="33%" valign="top">

**🎛️ Com script**<br>
<sub>recomendado · funciona na versão gratuita</sub>

Workspace → Scripts → o script do projeto. Ele:

- cria uma bin por categoria
- põe o nome e o comentário aprovados
- aplica cor e *Good Take*
- monta a timeline dos selects

</td>
<td width="33%" valign="top">

**🎞️ Sem script**<br>
<sub>FCPXML</sub>

File → Import → Timeline →
`_REVIEW/davinci/selects.fcpxml`

A timeline dos selects entra com nomes, palavras-chave e notas.

</td>
<td width="33%" valign="top">

**🏷️ Já importou?**<br>
<sub>CSV de metadados</sub>

Media Pool → botão direito → Import Metadata → `_REVIEW/davinci/metadados.csv`

Atualiza nome, comentário e palavras-chave dos clipes.

</td>
</tr>
</table>

O `--instalar` coloca o script direto no menu do Resolve. Os caminhos dos arquivos são absolutos: se
o SSD mudar de nome, exporte de novo.

---

## Premiere Pro

```text
/raw-organize:exportar        ou        raw-organize exportar --para premiere
```

File → Import → `_REVIEW/premiere/<projeto>.xml`. Não precisa de plugin nem de script. Entra uma bin
com o nome do projeto e, dentro dela:

- uma bin por categoria (01 SELECTS, 02 USÁVEIS…), com os clipes já com o nome aprovado
- rótulo de cor por categoria (selects em verde, usáveis em amarelo, descarte em laranja)
- **Description** com o comentário e os motivos, **Log Note** com a categoria e a câmera e
  **Good** marcado nos selects (colunas do painel Project)
- a sequência *"<projeto> — SELECTS"*

Sem `--para`, o `exportar` gera os arquivos dos dois editores. Os caminhos também são absolutos: se o
SSD mudar de nome, exporte de novo.

---

## Por dentro

<details>
<summary><b>📷 Câmeras reconhecidas</b></summary>
<br>

| Câmera | Como detecta | Confiança |
|---|---|---|
| Sony FX30, FX3, FX6, A7 III/IV/V, A7S II/III, A7R III–V, A7C/C II/CR, A1, A9 III, A6400–A6700, ZV-E1/E10 | XML do cartão (`C0001M01.XML`): modelo exato, S-Log3/S-Gamut, slow motion (S&Q) | alta |
| Qualquer câmera com `exiftool` (Canon, Panasonic, Nikon, Fuji…) | Make/Model do arquivo | alta |
| Fujifilm (X-H2S, X-T5, X-S20…), mesmo com prefixo próprio (`KAWE0001.MOV`) | Arquivo `FFDB/FFDB_<MODELO>_*.db` do cartão | média |
| iPhone, DJI, GoPro | Tags do arquivo | média |
| Sem metadados, Blackmagic (`.braw`), RED (`.R3D`), Insta360 | Padrão de nome e pasta | baixa |

O plugin detecta também os perfis log (S-Log3, F-Log/F-Log2, C-Log, V-Log, D-Log) e HDR (HLG/PQ), e
avisa quando precisa de LUT.

</details>

<details>
<summary><b>⭐ Como a nota funciona</b></summary>
<br>

A nota serve para **tirar o que é ruim**. Para virar select, o take precisa de mais de um mérito:
só duração não basta.

| Derruba | Sobe |
|---|---|
| Disparo acidental (menos de 1,5 s) ou vídeo que não abre | Duração boa (8 s ou mais) |
| Tela preta | Contraste ok |
| Imagem sem contraste ou lavada | Mais nítido que a média da câmera |
| Desfocado em comparação com a mesma câmera | Última tentativa de uma sequência de takes |
| Sub ou superexposição, áudio clipando | Slow motion real (100 fps ou mais) |

Ruído não conta como nitidez, e material log não é punido por ser chapado. Depois, o subagente
revisor olha as folhas de contato com olho de editor (ação, personalidade, enquadramento, áudio) e
sugere pasta, nome e comentário.

Os limiares mudam por projeto: *"deixa mais rigoroso"* ou `raw-organize pontuar --select 80`.
A tabela completa está em [`reference.md`](skills/organizar-takes/reference.md).

</details>

<details>
<summary><b>🧠 Memória, desfazer e interrupções</b></summary>
<br>

- Todo projeto tem uma `MEMORIA.md`. A parte entre as marcas `RAW-ORGANIZE:AUTO` se atualiza
  sozinha (câmeras, contagens, histórico). O resto é seu e do Claude: briefing, preferências,
  decisões.
- Os projetos ficam registrados em `~/.raw-organize/projects.json`, então *"volta pro Zanca"*
  funciona de qualquer pasta.
- Toda operação ganha um id. `voltar <id>` desfaz essa operação e todas as que vieram depois.
- Cada arquivo é registrado enquanto é copiado. Se a energia cair ou você der <kbd>Ctrl</kbd>+<kbd>C</kbd>
  no meio de um cartão de 64 GB, o próximo comando avisa e registra o que veio. Rodar o mesmo
  `importar` de novo continua de onde parou.
- Importar o mesmo cartão depois, mesmo com o projeto já organizado, traz só o que é novo.
- O `organizar` não mexe nos seus arquivos de trabalho (projetos do Premiere/Resolve, LUTs,
  documentos, o que está solto na raiz) nem no cache e auto-save dos editores.

</details>

<details>
<summary><b>☁️ Google Drive</b></summary>
<br>

Use a pasta do **Google Drive para Desktop** como origem do `importar`. No Mac ela fica em
`~/Library/CloudStorage/GoogleDrive-<conta>/`; no Windows, no drive `G:`. Prefira copiar para o SSD
antes de analisar, porque arquivos "somente online" são baixados na hora.

</details>

---

## Sem o Claude (terminal)

O motor também funciona sozinho. Para ter o comando `raw-organize` no Mac:

```bash
git clone https://github.com/kaweraw/Raw-Organize.git ~/Raw-Organize
echo 'alias raw-organize="$HOME/Raw-Organize/bin/raw-organize"' >> ~/.zshrc && source ~/.zshrc
```

Exemplo com material baixado:

```bash
raw-organize novo "Loja Vitta" --tipo cliente --cliente Vitta --pasta /Volumes/SSD/LOJA_VITTA --layout selecao
cd /Volumes/SSD/LOJA_VITTA
raw-organize importar ~/Downloads/wetransfer_vitta.zip ~/Downloads/material.rar ~/Downloads/IMG_*.MOV
raw-organize analisar
raw-organize organizar             # só mostra o plano
raw-organize organizar --aplicar   # move de verdade
raw-organize exportar --instalar   # DaVinci Resolve e Premiere Pro
raw-organize voltar                # desfaz a última operação
```

<sub>Para atualizar: `git -C ~/Raw-Organize pull`. No Windows, use `bin\raw-organize.cmd` no Prompt de
Comando/PowerShell ou `bin/raw-organize` no Git Bash. Sem o Claude, você não tem a revisão visual e os
nomes pelo conteúdo; o resto funciona igual.</sub>

---

<details>
<summary><b>🛠️ Desenvolvimento</b></summary>
<br>

```text
.claude-plugin/          plugin.json, marketplace.json, icon.png
commands/                comandos /raw-organize:*
skills/organizar-takes/  skill de linguagem natural + referência do CLI
agents/                  subagente revisor-de-takes
bin/                     raw-organize (sh) e raw-organize.cmd (Windows)
scripts/raw_organize/    motor em Python (só stdlib + FFmpeg)
  media.py     tipos de arquivo e sidecars
  probe.py     ffprobe, exiftool e onde está o FFmpeg
  cameras.py   detecção de câmera
  analyze.py   métricas, nota, especiais, impressão digital (dHash)
  archives.py  .rar e .7z pelo tar do sistema, 7-Zip, unrar ou unar
  ops.py       tudo que mexe em arquivo: importar, organizar, nomear, avaliar, desfazer
  catalog.py   analisar: registra arquivos, mede, acha duplicados e cópias, dá a nota
  timeline.py  o que vai para o editor: clipes, categoria, quadros
  davinci.py   script do Resolve, FCPXML e CSV
  premiere.py  XML (FCP 7) do Premiere: bins, rótulos e sequência
  project.py   estado, categorias, registro, MEMORIA.md, trava
  report.py    relatório HTML
  cli.py       subcomandos
tests/                   pytest + material falso (cartão FX30, zip A7 IV, cartão Fuji, rar, 7z)
docs/                    prompts, ideias e relatórios de teste
```

```bash
python3 -m pytest -q                   # testes (precisa do FFmpeg)
python3 tests/fixtures.py /tmp/teste   # gera um cartão falso para testar
claude --plugin-dir .                  # testa o plugin local no Claude Code
```

O CI roda os testes no Linux, no Mac e no Windows a cada push.
Mais: [ideias e roadmap](docs/IDEIAS.md) · [testes reais](docs/testes/).

</details>

<div align="center">
<br>
<sub>MIT · feito para quem edita vídeo</sub>
</div>
