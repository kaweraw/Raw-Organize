# Novidades

Cada versão aqui vira um release no GitHub automaticamente quando entra na `main`
(`.github/workflows/release.yml`). Para lançar uma versão nova: suba o número em
`.claude-plugin/plugin.json` (e nos outros lugares que o teste de versão aponta) e escreva a seção
dela no topo deste arquivo.

## v0.3.1 — Revisão completa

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
