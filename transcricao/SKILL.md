---
name: transcricao
description: Transcreve vídeos e áudios em português com Whisper e FFmpeg, gerando TXT, SRT, VTT e JSON com marcação de tempo. Use SEMPRE que o usuário pedir para transcrever, degravar, legendar, gerar legenda, extrair o texto falado ou preparar a transcrição de um vídeo, áudio, aula, pregação, palestra, live ou entrevista, inclusive como primeiro passo de uma edição de vídeo.
---

# Transcrição de vídeo e áudio

## Ferramentas

- FFmpeg e ffprobe: no PATH (`ffmpeg`, `ffprobe`).
- Whisper: `/home/user/.venvs/whisper/bin/whisper` (ambiente isolado em `/home/user/.venvs/whisper`).
- Se o Whisper não existir (contêiner novo), avise o usuário e peça permissão para reinstalar:
  `python3 -m venv /home/user/.venvs/whisper && /home/user/.venvs/whisper/bin/pip install -U openai-whisper`
- Modelos são baixados de `openaipublic.azureedge.net` (host já liberado no ambiente).

## Regras

- Peça permissão ao usuário antes de executar cada comando, se ele assim tiver pedido na conversa.
- Nunca sobrescreva arquivos originais. Todo resultado vai para `transcricoes/<nome-do-arquivo>/` ao lado do arquivo de origem (ou em `/home/user/transcricoes/` se a origem for somente leitura).
- Idioma padrão: português (`--language pt`). Modelo padrão: `small`. Use `medium` se o usuário pedir mais precisão (é mais lento); `base` se pedir rapidez.

## Passos

1. **Conferir o arquivo**
   ```bash
   ffprobe -v error -show_entries format=duration,size:stream=codec_type,codec_name,width,height,r_frame_rate -of default=nw=1 "ARQUIVO"
   ```
   Informe duração, resolução e se há trilha de áudio. Sem áudio, pare e avise.

2. **Extrair o áudio** (mono, 16 kHz, WAV)
   ```bash
   mkdir -p "SAIDA" && ffmpeg -hide_banner -loglevel error -y -i "ARQUIVO" -vn -ac 1 -ar 16000 "SAIDA/audio.wav"
   ```

3. **Transcrever**
   ```bash
   /home/user/.venvs/whisper/bin/whisper "SAIDA/audio.wav" --model small --language pt --task transcribe --output_dir "SAIDA" --output_format all --word_timestamps True --verbose False
   ```
   Para arquivos longos (mais de 30 min), rode em segundo plano e acompanhe.
   Se houver vocabulário específico (nomes próprios, termos jurídicos ou religiosos), passe-o em `--initial_prompt "..."`.

4. **Revisar a qualidade** lendo `SAIDA/audio.json`:
   - liste segmentos com `avg_logprob < -1.0` ou `no_speech_prob > 0.6` como trechos de baixa confiança, com minuto e segundo;
   - aponte nomes próprios e termos técnicos possivelmente errados.

5. **Renomear** os arquivos de saída para `<nome>.txt`, `.srt`, `.vtt`, `.json`, `.tsv` e apagar `audio.wav` se o usuário não quiser mantê-lo.

## Entrega

Responda com:
- duração e modelo usado;
- caminho completo de cada arquivo gerado;
- tabela de trechos de baixa confiança (tempo, texto, motivo);
- sugestão de próximo passo: a skill `plano-de-edicao`.
