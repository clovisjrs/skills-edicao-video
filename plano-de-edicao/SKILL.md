---
name: plano-de-edicao
description: Elabora plano de edição de vídeo a partir da transcrição (Whisper) e da análise técnica com FFmpeg, com mapa de conteúdo, cortes de silêncios, repetições e vícios de linguagem, trechos para cortes verticais (Reels, Shorts, TikTok), títulos, legendas e comandos FFmpeg prontos. Use SEMPRE que o usuário pedir para planejar, roteirizar, decupar, enxugar, cortar ou editar um vídeo, aula, pregação, palestra, live ou entrevista, ou pedir cortes para redes sociais.
---

# Plano de edição de vídeo

## Pré-requisitos

- Transcrição em JSON do Whisper. Se não existir, execute antes a skill `transcricao`.
- FFmpeg e ffprobe no PATH.

## Regras

- Peça permissão antes de executar cada comando, se o usuário assim tiver pedido na conversa.
- O plano é proposta: nenhum corte ou renderização é executado sem aprovação expressa do usuário.
- Nunca altere o arquivo original; renders vão para `edicao/<nome>/`.
- Tempos sempre no formato `HH:MM:SS.mmm`.
- Linguagem formal e clara, sem metadiscurso no documento final.

## Passos

1. **Dados técnicos**
   ```bash
   ffprobe -v error -show_entries format=duration:stream=codec_type,codec_name,width,height,r_frame_rate,sample_rate -of json "ARQUIVO"
   ```

2. **Silêncios**
   ```bash
   ffmpeg -hide_banner -i "ARQUIVO" -af silencedetect=noise=-35dB:d=0.8 -f null - 2>&1 | grep -E "silence_(start|end)"
   ```
   Ajuste `noise` (-30 a -45 dB) conforme o ruído de fundo.

3. **Volume** (para indicar normalização)
   ```bash
   ffmpeg -hide_banner -i "ARQUIVO" -af loudnorm=I=-16:TP=-1.5:LRA=11:print_format=summary -f null - 2>&1 | tail -12
   ```

4. **Análise do conteúdo** a partir do JSON da transcrição (segmentos e palavras com tempo):
   - blocos temáticos (introdução, partes, conclusão);
   - falsos começos, frases repetidas, vícios ("né", "tipo", "então", "é...", "ahn");
   - trechos de baixa confiança que exigem conferência;
   - momentos de maior força (frase de efeito, síntese, história, pergunta) para cortes de 30 a 90 segundos.

## Estrutura do plano (Markdown em `edicao/<nome>/plano-de-edicao.md`)

1. **Ficha técnica**: duração, resolução, fps, áudio, loudness medido.
2. **Objetivo e público** (pergunte ao usuário se não estiver claro: aula, pregação, redes sociais etc.).
3. **Mapa do conteúdo**: tabela `início | fim | bloco | resumo`.
4. **Cortes propostos**: tabela `nº | início | fim | duração | tipo (silêncio, repetição, vício, falso começo, fora do tema) | trecho | decisão sugerida`.
5. **Duração estimada** após os cortes.
6. **Cortes verticais (9:16)**: para cada um, tempo, título, gancho dos 3 primeiros segundos, legenda/descrição e hashtags.
7. **Elementos visuais**: títulos de abertura, letreiros (nome, citação bíblica, artigo de lei), trilha, transições.
8. **Legendas**: uso do `.srt` gerado, estilo sugerido.
9. **Comandos FFmpeg** para executar o plano:
   - manter trechos aprovados (filtro `select`/`aselect` ou `trim` + `concat`);
   - normalizar áudio: `-af loudnorm=I=-16:TP=-1.5:LRA=11`;
   - queimar legenda: `-vf subtitles=ARQUIVO.srt:force_style='FontName=Arial,FontSize=18,Outline=2'`;
   - vertical 9:16: `-vf "crop=ih*9/16:ih,scale=1080:1920"`;
   - exportação: `-c:v libx264 -crf 20 -preset medium -c:a aac -b:a 192k -movflags +faststart`.
10. **Pendências para o usuário decidir**.

## Entrega

Apresente o resumo do plano na conversa (mapa, cortes e duração final), informe o caminho completo do arquivo e pergunte quais cortes aprovar antes de renderizar. Para composições animadas (letreiros, vinhetas, motion graphics), sugira a skill `hyperframes`, se instalada.
