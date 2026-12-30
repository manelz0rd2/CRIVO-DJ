# Histórico de versões

Todas as mudanças relevantes do CRIVO DJ serão registradas neste arquivo.

## [0.11.0-beta.3] — 2026-12-17

### Downloads

- motor `yt-dlp` atualizado para 2026.12.12;
- Deno 2.9.9 incluído e configurado no pacote para os desafios JavaScript atuais do YouTube;
- links do YouTube voltam a resolver áudio, capa e metadados sem depender de componentes instalados pelo usuário;
- tracks protegidas por DRM no SoundCloud recebem uma explicação clara e não são substituídas automaticamente por músicas diferentes;
- uma track indisponível continua sem interromper as demais faixas da fila.

## [0.11.0-beta.2] — 2026-12-03

### Organização e segurança

- organização de arquivos ou da biblioteca do Rekordbox com combinações de data, gênero e BPM já analisado;
- histórico apresentado somente no contexto de organização, com explicação clara do que pode ser desfeito;
- tela inicial de carregamento com etapas reais e tempo mínimo para leitura.

### Auditoria

- qualidade dividida entre problema, revisão e preferência, com padrões tolerante, equilibrado e exigente;
- prioridade, confiança e impacto nas playlists exibidos diretamente na lista;
- dados essenciais separados dos opcionais, sem tratar BPM e tonalidade como tags obrigatórias;
- avisos intencionais podem ser ocultados e recuperados por filtro, sem alterar arquivos;
- comparação automática com a auditoria anterior e comparação lado a lado de possíveis duplicatas.

### Kit de Ferramentas USB

- identificação mais clara do dispositivo selecionado;
- teste opcional de leitura completa de todos os arquivos, estritamente somente leitura;
- diagnóstico rápido, cópia integral validada, recuperação em outro local e compatibilidade continuam separados por finalidade;
- recuperação cria pastas por playlist, arquivos M3U8 e informa explicitamente tudo que não pôde ser confirmado.
- histórico USB registra diagnósticos, leituras completas, compatibilidade, cópias seguras e recuperações validadas;
- auditorias de USB são comparadas com a leitura anterior para destacar novas pendências e itens resolvidos.

### Estado das tracks e preparação do set

- histórico transversal identifica tracks já baixadas, organizadas, enviadas ao Rekordbox ou encontradas em um USB exportado;
- as listas de download, organização e auditoria mostram o estado conhecido da track no CRIVO;
- o registro usa URL, caminho confirmado e combinação exata de artista e título, evitando presumir que remixes ou versões diferentes são iguais;
- novo fluxo Preparar set verifica uma playlist e separa bloqueios confirmados, pontos para revisar e informações que não impedem o uso;
- a conferência pré-set alerta sobre arquivos ausentes ou ilegíveis, análise faltante, qualidade para revisar e duplicatas, sem prometer que substitui a escuta ou o teste no equipamento.
- a fila de downloads é restaurada depois de fechar o aplicativo; operações interrompidas voltam como prontas para nova confirmação, nunca como concluídas;
- perfis de organização permitem reutilizar critérios, modelo de pasta e proteções sem guardar os caminhos pessoais das pastas.

## [0.9.9] — 2026-10-18

### Fluxo principal

- fila de downloads revisada para só marcar uma track como concluída depois de confirmar o arquivo no destino;
- suporte a tracks e playlists com capas e dados próprios de cada música;
- organizador simplificado, com lista pesquisável, filtros de dados faltantes e revisão manual mais clara;
- nome da playlist do Rekordbox ligado ao resultado da organização ou definido pelo usuário;
- textos e mensagens revisados para linguagem acessível ao usuário final.

### Auditoria e Kit USB

- auditoria do Rekordbox e de pendrives com playlist, diagnóstico, formato e qualidade na lista;
- tratamento de bibliotecas incompletas e bancos ausentes sem interromper toda a análise;
- novo Kit de Ferramentas USB com diagnóstico, cópia segura, recuperação em outro local e comparação de compatibilidade;
- recuperação conservadora, sem reconstruir ou sobrescrever diretamente o dispositivo original;
- novas verificações automatizadas de interface, downloads, organização e auditoria.

### Plataforma

- pacote v0.9.9 completo para Windows;
- versão para macOS retirada das releases enquanto o fluxo completo permanece em desenvolvimento.

## [0.9.0-beta.1] — 2026-10-08

### Adicionado

- download e expansão de tracks e playlists do YouTube, SoundCloud e Spotify;
- capas, título, artista, duração e progresso individual na fila;
- organização por data, gênero e BPM com pré-visualização e desfazer;
- edição manual e enriquecimento de metadados com MusicBrainz e AcoustID opcional;
- integração transacional com o banco do Rekordbox, com backup e verificação;
- auditoria da coleção e de mídias exportadas, incluindo arquivos ausentes, duplicatas, análise e qualidade;
- exibição das playlists do Rekordbox na lista da auditoria;
- verificação de ambiente e diagnóstico sanitizado para suporte;
- armazenamento portátil com dados mutáveis isolados em `%LOCALAPPDATA%\CRIVO DJ`.

### Segurança e estabilidade

- execução destrutiva bloqueada até a validação completa do plano;
- modo copiar como padrão;
- escrita no Rekordbox protegida por transação, backup e restauração automática;
- testes de regressão, stress, runtime da auditoria e sandbox do Rekordbox.

[0.9.0-beta.1]: https://github.com/manelz0rd2/CRIVO-DJ/releases/tag/v0.9.0-beta.1
[0.9.9]: https://github.com/manelz0rd2/CRIVO-DJ/releases/tag/v0.9.9
