# Novidades

Cada versão aqui vira um release no GitHub automaticamente quando entra na `main`
(`.github/workflows/release.yml`). Para lançar uma versão nova: suba o número em
`.claude-plugin/plugin.json` (e nos outros lugares que o teste de versão aponta) e escreva a seção
dela no topo deste arquivo.

## v0.4.1 — Reimportar o cartão sem duplicar e menos sustos

### Corrigido
- **Importar o mesmo cartão depois de organizar duplicava tudo.** Agora o que o projeto já tem (mesmo
  nome, tamanho e data) fica de fora e só o que é novo entra.
- Importar uma pasta que contém o próprio projeto copiava o projeto para dentro dele mesmo.
- Organizar "no lugar" não move mais arquivos de trabalho: projetos do Premiere/Resolve, LUTs,
  documentos, o que está solto na raiz do projeto e as pastas de cache, preview e auto-save dos editores.
- Cartão Sony: miniaturas (`THMBNL`) não viram mais "fotos" nem os proxies (`SUB`) viram takes
  repetidos. Vão junto para `99_OUTROS`.
- SSD desconectado, disco cheio e FFmpeg ausente mostram uma mensagem em vez de um erro do Python.
- O `analisar` lista os arquivos que falharam e o motivo.
- Uma linha cortada no histórico (queda de energia) não trava mais o projeto.
- `abrir` e `status` leem uma `MEMORIA.md` salva por editor antigo do Windows.
- O histórico do `organizar` mostrava o layout anterior, não o aplicado.
- `--tipos` com um nome errado (ex.: `foto`) e limiares sem sentido no `pontuar` agora dão erro.
- Dois projetos com o mesmo nome: o segundo não esconde mais o primeiro, é recusado na criação.

## v0.4.0 — Exporta para o Premiere Pro
<!-- commit: 12624f8 -->

### Novidade
- **`exportar` agora também gera um XML para o Adobe Premiere Pro** (`_REVIEW/premiere/<projeto>.xml`).
  File → Import e pronto, sem plugin nem script: uma bin por categoria com os nomes aprovados,
  rótulo de cor (selects verde, usáveis amarelo, descarte laranja), Description com o comentário,
  Log Note com categoria e câmera, Good nos selects e a sequência "<projeto> — SELECTS".
- `exportar --para davinci|premiere|todos`. Sem `--para`, gera os dois.

### Por dentro
- O que é comum aos editores (quais clipes, categoria, duração do quadro) saiu do `davinci.py` para o
  `timeline.py`. A bin e as cores de cada editor continuam em `project.CATEGORIES`.
- CI: ações no Node.js 24, teste no Python 3.9 (o que vem no Mac) e metade das execuções.
- O workflow de release não fica mais vermelho por causa de versão antiga (v0.2.0 vira aviso).

## v0.3.3 — Memória limpa no desfazer e código arrumado
<!-- commit: fa20e80 -->

O que ficou da segunda revisão.

### Correções
- **Desfazer tira do `MEMORIA.md` as anotações que a operação escreveu** (notas de `avaliar` e
  sugestões de nome do `nomear`). O que você escreveu à mão fica.
- **`MEMORIA.md` sem as marcas automáticas não é mais reescrito do zero**: se você apagou as marcas,
  o bloco automático volta no topo e suas notas ficam.
- **`.zip` corrompido ou malicioso não derruba mais a importação**: vira aviso e o resto entra,
  como já acontecia com `.rar`/`.7z`.
- O resumo do `analisar` mostra "USÁVEL" com acento.

### Por dentro
- Todos os pesos da nota têm nome em `analyze.SCORING` (ex.: `too_short_pts`, `sharp_pts`) e podem
  ser trocados por projeto. Nenhum valor mudou.
- Uma tabela só de categorias (pasta, rótulo, bin e cor no Resolve) em vez de quatro.
- A análise (registrar, medir, duplicados, cópias, nota) saiu do `ops.py` para o `catalog.py`;
  o `ops.py` ficou só com o que mexe em arquivo.
- Código sem uso removido.

## v0.3.2 — Desfazer mais seguro
<!-- commit: 85f462b -->

Segunda revisão do código inteiro, em dois eixos: padrões do projeto e o que a documentação promete.

### Correções
- **Desfazer uma importação não apaga mais o único take quando o cartão foi formatado e regravado**
  com os mesmos nomes: a cópia só sai se o original ainda for o mesmo arquivo (tamanho e data).
  O mesmo vale para um `.zip`/`.rar` trocado por outro com o mesmo nome.
- **Desfazer volta também os ajustes**: os limiares do `pontuar` e o layout do `organizar`
  (antes só os clipes voltavam, e a próxima análise reaplicava os limiares novos).
- `organizar --layout X --aplicar` sem nada para mover não troca mais o layout do projeto.
- O resumo do `analisar` mostra como cada câmera foi detectada e com que confiança
  (ex.: "Sony FX30 (XML da Sony, confiança alta): 12 takes").
- Comandos `/raw-organize:voltar`, `projetos`, `revisar`, `importar` e `nomear` chamavam o CLI sem o
  caminho do plugin e falhavam numa instalação normal.

### Documentação
- O layout `date` agora é oferecido na pergunta do `organizar`.
- O prompt de material baixado não diz mais que `.rar` não é extraído.
- `doctor` e a skill mostram o comando certo para o Windows (`winget install Gyan.FFmpeg`).
- `reference.md`: `organizar --tipos`, o limiar de contraste do material log e `RAW_ORGANIZE_HOME`.

## v0.3.1 — Revisão completa
<!-- commit: ade4570 -->

Revisão do código inteiro, com um teste para cada bug encontrado.

### Correções
- **Desfazer não apaga mais a única cópia**: se o `.zip`/`.rar` original já foi apagado, desfazer a
  importação mantém os arquivos extraídos e avisa.
- **Um arquivo com problema não para a análise**: ele fica anotado e é tentado de novo na próxima
  vez; os outros seguem normalmente.
- **Ctrl+C no meio da análise não perde o progresso**: o que já foi analisado fica salvo.
- **Arquivos extraídos de `.zip` mantêm a data de gravação** (antes viravam a hora da importação,
  o que bagunçava os grupos de take e as pastas por data).
- **Um `.rar`/`.7z` que travava ao ser listado não derruba mais a importação inteira.**
- Vídeo corrompido agora aparece como "não consegui ler o vídeo", não como "disparo acidental".
- Foto que deixou de ser duplicada (o original sumiu) não vai mais para `98_DUPLICADOS`.
- A recuperação de uma interrupção procura o arquivo dentro do projeto, não na pasta atual.
- `exportar --instalar` funciona no Windows mesmo com `:` ou `/` no nome do projeto.
- O script do Resolve não tenta importar uma lista vazia quando roda de novo.

## v0.3.0 — RAR/7z e DaVinci Resolve
<!-- commit: 4653508 -->

### RAR e 7z
- `importar` aceita `.rar` e `.7z`, inclusive RAR em partes (`.part1.rar`, `.part2.rar`...).
- Usa o `tar` que já vem no Mac e no Windows 10/11; se não der, tenta 7-Zip, unrar e unar.
- Cada arquivo extraído entra registrado: desfazer, retomar e "nunca sobrescreve" funcionam igual
  ao zip.
- Rar com senha ou corrompido vira aviso e o resto importa normal. Reimportar não extrai de novo.
- Rar jogado direto na pasta do projeto é extraído no lugar, e o original vai para `99_OUTROS/ZIPS`.
- RAR em partes no Mac: `brew install unar`.

### Exportar para o DaVinci Resolve
- Novo `raw-organize exportar` / `/raw-organize:exportar` (funciona no Resolve gratuito):
  - script do Resolve: uma bin por categoria, nome aprovado, comentário, palavras-chave, cor do
    clipe, Good Take e timeline só com os selects;
  - `selects.fcpxml` para File → Import → Timeline;
  - `metadados.csv` para Media Pool → Import Metadata.
- `--instalar` coloca o script no menu Workspace → Scripts.

### Documentação
- README com visual novo (diagrama do fluxo, tabelas, seções que abrem e fecham).
- Exemplo completo organizando material baixado (zip do WeTransfer + vídeos soltos) e a estrutura
  de pastas final.
- `docs/PROMPTS.md`: prompts prontos para usar no app do Claude (Mac/Windows).

## v0.2.0 — Primeira versão pública
<!-- commit: 5a7d5d6 -->

Plugin do Claude Code + CLI para organizar takes brutos de vídeo.

- **Importa** de cartão, SSD, pasta ou `.zip` (cópia com checksum, ou mover no mesmo disco). Nunca
  sobrescreve nem apaga.
- **Detecta a câmera**: XML da Sony (FX30, linha A7, FX3...), exiftool, tags do arquivo e
  nome/pasta (Fuji, Canon, Panasonic, DJI, GoPro, iPhone).
- **Dá nota** a cada take (foco, exposição, contraste, tela preta, áudio, duração) e separa em
  select / usável / descarte, com grupos de take e "última tentativa".
- **Acha duplicados** (byte a byte) e **cópias** (mesmo take em HDR→SDR ou reexportado).
- **Organiza** em pastas por seleção, câmera ou data. Tudo pode ser desfeito com `voltar`.
- **Folhas de contato** e relatório HTML para revisar no navegador.
- **Memória por projeto/cliente** (`MEMORIA.md`) e registro global de projetos.
- No Claude Code: skill `organizar-takes`, comandos `/raw-organize:*` e o subagente
  `revisor-de-takes`, que "assiste" os takes pelas folhas de contato e sugere pasta, nome e
  comentário.

Requisitos: Python 3.9+ e FFmpeg 5.1+. exiftool é opcional.
