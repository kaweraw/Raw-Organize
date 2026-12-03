# Ideias e roadmap

Ordenadas por impacto para quem edita. Cada uma diz onde encaixa na arquitetura atual.

## V1.1: polir com material real

- **Corrigir câmera manualmente**: `raw-organize camera <clipe|pasta> "Sony FX30"` quando não há
  metadados. Hoje o Claude só anota na memória.
- **Renomear no padrão do estúdio**: `2026-11-20_ZANCA_FX30_C0001.MP4` (opcional e reversível,
  como tudo).
- **Detectar duplicados** (mesmo arquivo importado duas vezes de cartões/zips diferentes), por tamanho e hash.
- **Offload 3-2-1**: copiar o cartão para dois destinos ao mesmo tempo com checksum, como
  ShotPut/Hedge, e gerar um relatório de offload em PDF/MD para o cliente.

## V2: entender o conteúdo

- **Transcrição com Whisper** (whisper.cpp local): achar takes pelo que foi dito ("o take em que ele
  fala do produto"), detectar "corta", "de novo", "valendo" e claquete, e marcar o início útil.
- **Detecção de tremido** com `vidstabdetect`: penalizar takes de mão muito instáveis.
- **Rosto em foco**: detectar rostos e medir a nitidez *na região do rosto*, não no quadro todo.
- **Preview com LUT**: folhas de contato de S-Log3/F-Log com LUT de conversão aplicada (`lut3d`), para
  a revisão visual ver as cores de verdade.
- **Busca semântica** nos takes ("planos de drone da praia"), usando as notas da revisão + transcrição.

## V2: integrar com o editor

- ✅ **DaVinci Resolve** (0.3.0): script com bins, nomes, cores e timeline dos selects, FCPXML e CSV.
- **Premiere e Final Cut**: XML do Premiere e marcadores nos melhores trechos (o FCPXML já abre no
  Final Cut, mas sem as bins).
- **Painel web local** (`raw-organize painel`): projetos, takes, nomes e organizar pelo navegador.
- **Gerar proxies** (ProRes Proxy / H.264 leve) em `_PROXIES/` com a mesma estrutura.
- **Sincronizar multicâmera pelo áudio** (FX30 + A7 IV + gravador Zoom), por correlação de forma de onda.
- **Timecode**: ler e usar o TC da Sony para alinhar câmeras.

## Nuvem e equipe

- **Google Drive via API/conector**: listar e baixar pastas compartilhadas pelo cliente direto, e subir
  os selects de volta numa pasta "Para aprovação".
- **Página de aprovação para o cliente**: o relatório HTML publicado, onde o cliente marca 👍/👎 e
  os votos voltam para o projeto.
- **Modelos de pasta por cliente**: cada cliente com sua estrutura e convenção de nomes, guardada na
  memória.

## Plugin / Claude Code

- **Hook SessionStart**: ao abrir o Claude Code dentro de um projeto, mostrar o status em uma linha.
- **Hook pós-importação**: quando um cartão é montado (`/Volumes/*` com `DCIM`/`PRIVATE`), sugerir
  o offload.
- **Servidor MCP** em vez de CLI: as ferramentas viram tools nativas (`raw_analisar`, `raw_avaliar`) e
  a saída sai estruturada, sem parsear texto.
- **Mais subagentes especializados**:
  - `ingest-runner`: cuida de vários cartões em paralelo
  - `auditor-de-audio`: escuta trechos (via transcrição) e marca ruído/vento
  - `montador-de-selects`: monta uma sequência inicial (string-out) com os melhores takes, na ordem do roteiro
- **Evals**: casos com pedidos reais ("organiza o cartão do Zanca") e verificadores, rodando com
  `claude plugin eval` a cada mudança de skill.
- **Aprendizado de preferências**: comparar as correções manuais do editor com a nota heurística e
  ajustar os pesos por cliente automaticamente.
