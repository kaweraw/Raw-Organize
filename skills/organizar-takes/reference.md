# Referência do CLI `raw-organize`

Todos os comandos que mexem num projeto aceitam `-p/--projeto <nome-ou-caminho>`. Sem ele, o CLI
procura o projeto na pasta atual (ou nas pastas acima). Nomes registrados aceitam busca parcial
(`-p zan` acha "Zanca").

| Comando | O que faz |
|---|---|
| `novo NOME --tipo cliente\|projeto [--cliente X] [--pasta P] [--layout L] [--briefing T]` | Cria o projeto, a `MEMORIA.md`, um `CLAUDE.md` que importa a memória e registra em `~/.raw-organize/projects.json` |
| `projetos [--json]` | Lista projetos registrados (avisa se a pasta sumiu, ex.: SSD desconectado) |
| `abrir NOME` | Mostra a pasta e a memória do projeto |
| `importar FONTES... [--mover] [--verificar] [--so-video] [--tipos video,audio,photo]` | Copia (ou move) pastas, cartões, `.zip`, `.rar`, `.7z` (inclusive RAR em partes) ou arquivos soltos para `00_ENTRADA/`. Nunca sobrescreve; rodar de novo continua uma importação interrompida. O que o projeto já tem (mesmo nome, tamanho e data) não vem de novo, mesmo depois de organizado |
| `analisar [--forcar] [--jobs N] [--sem-folhas]` | Detecta câmera, mede qualidade, acha duplicados/cópias/especiais, gera folhas de contato e `_REVIEW/relatorio.html` |
| `organizar [--layout L] [--so-video] [--tipos video,audio,photo] [--aplicar]` | Mostra o plano de pastas; com `--aplicar`, move tudo (sidecars juntos) |
| `nomear CLIPE "NOME" [--comentario T] [--por voce\|ia] [--no-disco]` | Nome pelo conteúdo. IA só sugere; o seu fica no relatório sem mexer no disco, a não ser com `--no-disco` |
| `avaliar CLIPE [select\|usavel\|descarte\|especial] [--nota T] [--por voce\|ia]` | Força a classificação (você) ou registra sugestão (IA). CLIPE = id, nome ou caminho |
| `pontuar [--select N] [--descarte M]` | Recalcula as notas com novos limiares (reroll da seleção) |
| `lote [--tamanho N] [--pendentes] [--rating R]` | JSON com lotes de takes para os subagentes revisores |
| `lembrar TEXTO` | Anota uma preferência/decisão na memória |
| `historico [--json]` | Lista operações com id |
| `voltar [OP_ID]` | Desfaz a última operação, ou OP_ID e todas as posteriores |
| `status [--json]` | Atualiza e imprime a memória (ou o estado completo em JSON) |
| `relatorio` | Regera o relatório HTML |
| `exportar [--para davinci\|premiere\|todos] [--com-descarte] [--instalar]` | Padrão `todos`. **davinci:** gera em `_REVIEW/davinci/` o script do Resolve (bins por categoria, nomes, comentários, cores, Good Take, timeline dos selects), `selects.fcpxml` e `metadados.csv`; `--instalar` põe o script no menu Workspace → Scripts. **premiere:** gera `_REVIEW/premiere/<projeto>.xml` (XML do FCP 7) para File → Import: bins por categoria, rótulos de cor, Description/Log Note/Good e a sequência dos selects |
| `doctor` | Confere FFmpeg, ffprobe, blurdetect, exiftool e a ferramenta de `.rar/.7z` |

FFmpeg fora do PATH: `RAW_ORGANIZE_FFMPEG_DIR=/pasta/do/ffmpeg`. Registro de projetos em outro lugar (padrão `~/.raw-organize`): `RAW_ORGANIZE_HOME=/pasta`. Windows sem Git Bash: `bin\raw-organize.cmd`.

## Layouts

| Layout | Vídeo vai para | Quando usar |
|---|---|---|
| `selecao` | `01_SELECTS/arquivo` | projeto sem pasta de câmera (uma câmera só) |
| `rating` (padrão) | `01_SELECTS/FX30/arquivo` | seleção + câmera (multicâmera) |
| `camera` | `FX30/2026-11-20/arquivo` | a câmera é o que importa |
| `date` | `2026-11-20/FX30/arquivo` | várias diárias |

Em todos os layouts: `04_AUDIO/`, `05_FOTOS/`, `06_ESPECIAIS/`, `97_COPIAS/`, `98_DUPLICADOS/`,
`99_OUTROS/` (zips originais, XMLs de cartão, miniaturas `THMBNL` e proxies `SUB` da Sony).

O `organizar` não mexe nos seus arquivos de trabalho (projetos do Premiere/Resolve, LUTs, documentos,
arquivos soltos na raiz do projeto) nem nas pastas de cache, preview e auto-save dos editores.

## Estrutura criada (layout `rating`)

```
<Projeto>/
├── MEMORIA.md            memória do projeto (parte automática + suas notas)
├── CLAUDE.md             faz o Claude Code carregar a memória ao abrir a pasta
├── 00_ENTRADA/           material importado ainda não organizado
├── 01_SELECTS/<CAMERA>/  melhores takes
├── 02_USAVEIS/<CAMERA>/
├── 03_DESCARTE/<CAMERA>/ nada é apagado
├── 04_AUDIO/             gravadores externos (Zoom, Tascam, wav)
├── 05_FOTOS/<CAMERA>/
├── 06_ESPECIAIS/         modo especial da câmera (ex.: 1 s em resolução de foto)
├── 97_COPIAS/            mesmo take em outra versão (SDR, reexportado)
├── 98_DUPLICADOS/        idênticos byte a byte a outro arquivo
├── 99_OUTROS/            zips originais, XMLs do cartão, outros
├── _REVIEW/              relatorio.html, takes.json, folhas/<id>.jpg
└── .raw-organize/        estado, journal (desfazer), snapshots, pendente.jsonl (durante operações)
```

## Como a nota funciona (V1.1)

Filosofia: a nota **tira o que é ruim**; os melhores saem da revisão visual + você. Base 60.

| Sinal | Efeito |
|---|---|
| duração < 1,5 s (disparo acidental) / < 4 s / ≥ 8 s | −50 / −15 / +5 |
| vídeo sem duração legível (corrompido ou incompleto) | −50 |
| tela preta ≥ 90% / ≥ 30% dos quadros | −60 / −20 |
| quase sem contraste (p90−p10 < 35, ou < 20 em log; ou clara e chapada: luma > 170 e contraste < 50) | −45 |
| pouco contraste (< 45, não vale para log) / contraste ok (≥ 60, log ≥ 35) | −10 / +5 |
| sem detalhe (nenhuma borda nítida) | −20 |
| sub/superexposto · altas luzes estouradas | −15 · −10 |
| nitidez vs mediana da mesma câmera: muito pior / pior / melhor | −25 / −10 / +8 |
| áudio clipando | −5 |
| última tentativa de uma sequência de takes (intervalo < 90 s) | +8 |
| slow motion real (Sony S&Q ou ≥ 100 fps) | +5 |

≥ 75 = select, ≥ 45 = usável, abaixo = descarte. Ruído não conta como nitidez: em imagem sem
contraste a nitidez é ignorada. Limiares por projeto via `pontuar`.
Cada número da tabela tem nome em `analyze.SCORING` (ex.: `too_short_pts`, `sharp_pts`) e pode ser
trocado por projeto em `meta.scoring` (`.raw-organize/project.json`).

Categorias que não dependem da nota:
- **especial**: resolução de foto (3:2 ou 4:3, ≥ 3000 px) + duração exata ≤ 3 s.
- **duplicado**: mesmo conteúdo byte a byte (hash). O original é o nome sem "(1)", "copy", "_2".
- **cópia**: mesma imagem (dHash em 25/50/75%) + duração quase igual + especificação diferente
  (fps, resolução, HDR/SDR). Nunca entre câmeras conhecidas e diferentes (isso é multicâmera).
