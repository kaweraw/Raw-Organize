# Raw-Organize: guia para desenvolver este repositório

Plugin do Claude Code + CLI Python para organizar takes brutos de vídeo. Leia o README para o uso.

## Regras do código

- O motor (`scripts/raw_organize/`) usa **só a stdlib do Python** + FFmpeg/ffprobe (exiftool opcional).
  Não adicione dependências pip sem discutir antes.
- **Nenhuma operação pode apagar mídia.** Tudo que move arquivo passa por `ops.py`, grava no journal
  (`finish_op`) e tira snapshot antes. Toda operação nova precisa de caminho de volta em `ops.undo`.
  A análise (registrar, medir, dar nota) fica em `catalog.py` e não move nada.
- Categorias (pasta, rótulo, bin e cores no Resolve e no Premiere) ficam só em `project.CATEGORIES`. Para ler a
  categoria final de um clipe use `rating_of`; para a câmera, `camera_label`.
- Textos para o usuário em **português do Brasil**. Identificadores de código em inglês.
- Heurísticas de nota ficam em `analyze.SCORING`. Mudou um peso? Atualize o teste em `tests/test_units.py`
  e a seção "Como a nota funciona" do README e do `skills/organizar-takes/reference.md`.
- Novo subcomando no CLI → documente em `skills/organizar-takes/reference.md`.
- Versão nova → suba o número (`tests/test_release.py` diz onde) e escreva a seção no topo do
  `CHANGELOG.md`. Ao entrar na `main`, `.github/workflows/release.yml` cria o release sozinho.

## Testes

```bash
python3 -m pytest -q
```

`tests/fixtures.py` gera um cartão FX30 falso (com XML Sony), um zip de A7 IV com nomes colidindo,
um take preto, um desfocado, um acidental de 1 s, uma Fuji e um WAV. Use-o para reproduzir bugs.

## Plugin

- `claude plugin validate .` antes de commitar mudanças em `.claude-plugin/`, `commands/`, `skills/`, `agents/`.
- `claude --plugin-dir .` para testar localmente.
- Comandos e skill chamam o CLI por `"${CLAUDE_PLUGIN_ROOT}/bin/raw-organize"`.
