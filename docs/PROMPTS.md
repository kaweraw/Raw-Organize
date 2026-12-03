# Prompts prontos

Copie, troque o que está entre `[colchetes]` e cole no Claude Code (app do Mac/Windows ou terminal)
com o plugin `raw-organize` instalado.

## Organizar arquivos baixados (WeTransfer, Drive, WhatsApp)

```text
Use o plugin raw-organize para organizar material de vídeo que eu baixei.

Origem: [~/Downloads]  (Windows: [C:\Users\SEU_USUARIO\Downloads])
Só os arquivos de: [hoje / esta semana / os que começam com wetransfer_ e IMG_]
Projeto: [nome do projeto]
Tipo: [cliente: NOME DO CLIENTE | projeto pessoal]
Destino: [/Volumes/SSD/NOME_DO_PROJETO]  (Windows: [D:\Projetos\NOME_DO_PROJETO])
Layout: [selecao (sem pasta de câmera) | rating (seleção + câmera) | camera | date]
Tipos: [só vídeo | vídeo e áudio | tudo, inclusive fotos]

Como fazer:
1. Antes de importar, me liste o que achou na origem (zips, vídeos, fotos, áudio, .rar) e confirme comigo.
2. Copie, não mova: a pasta de origem tem que ficar intacta. Extraia os zips dentro do projeto.
   .rar e .7z também entram (inclusive RAR em partes); se algum tiver senha ou estiver corrompido, me avise.
3. Analise tudo e me mostre o resumo: câmeras, selects, usáveis, descarte, duplicados, cópias e especiais.
4. Rode a revisão visual com os subagentes e me mostre os melhores takes com o motivo de cada um.
5. Me mostre o plano de pastas e só aplique depois que eu disser "pode".
6. Sugira nomes pelo conteúdo numa tabela (Arquivo | Pasta | Nome sugerido | Comentário).
   Não renomeie nada no disco sem eu aprovar.
7. No fim, abra o relatório HTML e anote na memória do projeto o que eu decidir.

Nunca apague nada. Se algo der errado, use o "voltar" do plugin.
```

### Versão curta

```text
Organiza o que eu baixei hoje em Downloads com o raw-organize. É do cliente [NOME], projeto [NOME],
joga em [DESTINO], sem pasta de câmera, só vídeo. Me mostra o plano antes de mover.
```

## Descarregar um cartão

```text
Use o raw-organize para descarregar o cartão em [/Volumes/Untitled | E:\]. Projeto [NOME],
[cliente NOME | projeto pessoal], destino [DESTINO]. Copie com verificação de checksum, analise,
faça a revisão visual e me mostre o plano antes de organizar.
```

## Voltar a um projeto

```text
Volta pro projeto [NOME] do raw-organize: lê a memória, me diz onde parei e o que falta.
```
