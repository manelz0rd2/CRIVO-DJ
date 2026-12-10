# Paridade com o CRIVO DJ para Windows

A versão oficial para macOS usa o trabalho nativo já validado no Mac como base técnica, mas segue o CRIVO DJ 0.11.0-beta.2 como referência de produto.

## Base já aproveitada

- aplicativo nativo em Qt para Apple Silicon e Intel;
- Python, FFmpeg, Deno e dependências incluídos no `.app`;
- fila persistente, pausa, retomada e repetição de falhas;
- expansão de álbuns e playlists do Spotify;
- busca comparada no YouTube e no SoundCloud;
- revisão manual de fontes incertas;
- leitura e escrita protegida do `master.db` com backup e verificação.

## Paridade obrigatória antes de uma release oficial

### Baixar

- configurações de capa, metadados e concorrência;
- identificação de tracks já baixadas e preservação dos concluídos;
- capa, fonte, andamento e resultado por faixa;
- expansão e falha isolada por faixa em playlists.

### Organizar

- áreas separadas para arquivos do computador e biblioteca do Rekordbox;
- data, gênero, BPM e todas as combinações usadas no Windows;
- BPM apenas quando já existir nos arquivos ou tiver sido analisado pelo Rekordbox;
- perfis de organização, prévia, revisão de dados e histórico reversível;
- criação de playlists no Rekordbox sem mover arquivos da coleção.

### Auditoria

- biblioteca do Rekordbox e dispositivo exportado;
- problema, diagnóstico, playlists, formato, bitrate, prioridade, confiança e impacto;
- qualidade classificada como problema, revisão ou preferência;
- comparação com auditoria anterior, revisão de duplicatas e preparação do set.

### Kit de Ferramentas USB

- diagnóstico rápido e leitura completa opcional;
- cópia segura com verificação;
- recuperação sempre em outro local, com pastas por playlist e M3U8;
- compatibilidade baseada no catálogo de equipamentos do CRIVO;
- histórico das operações sem prometer saúde física que o dispositivo não informa.

## Regra de release

Enquanto os módulos acima não estiverem funcionais e testados em um Mac real, o aplicativo deve se identificar como **versão em desenvolvimento**. Uma tela ou botão sem lógica real não conta como paridade.
