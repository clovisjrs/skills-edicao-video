# Receitas de FFmpeg para pedidos fora do ve.py

Use o FFmpeg indicado pelo `ve.py setup` (campo `ffmpeg`); depois do setup, `/tmp/ve_bin` contém um atalho `ffmpeg` quando ele veio do pip. Adicione sempre a codificação padrão:

```bash
FF=$(python3 SKILL_DIR/scripts/ve.py setup | python3 -c "import json,sys;print(json.load(sys.stdin)['ffmpeg'])")
ENC="-c:v libx264 -preset veryfast -crf 21 -pix_fmt yuv420p -c:a aac -b:a 160k -movflags +faststart"
```

Em vídeos sem áudio, retire `-map 0:a?` ou use `-an`. Depois de cada receita, confira com `ve.py info` e `ve.py quadros`.

## Vídeo dentro de vídeo (picture-in-picture)

Vídeo B pequeno no canto inferior direito de A, com 30% da largura:

```bash
$FF -i A.mp4 -i B.mp4 -filter_complex "[1:v]scale=576:-2[pip];[0:v][pip]overlay=W-w-40:H-h-40:shortest=1[v]" -map "[v]" -map 0:a? $ENC out.mp4
```

`576` é 30% de 1920. Calcule 30% da largura de A com `ve.py info`.

## Tela dividida (lado a lado ou em cima e embaixo)

```bash
# lado a lado, 1920x1080
$FF -i A.mp4 -i B.mp4 -filter_complex "[0:v]scale=960:1080:force_original_aspect_ratio=increase,crop=960:1080[a];[1:v]scale=960:1080:force_original_aspect_ratio=increase,crop=960:1080[b];[a][b]hstack=shortest=1[v]" -map "[v]" -map 0:a? $ENC out.mp4
# em cima e embaixo, 1080x1920 (reação, antes e depois)
$FF -i A.mp4 -i B.mp4 -filter_complex "[0:v]scale=1080:960:force_original_aspect_ratio=increase,crop=1080:960[a];[1:v]scale=1080:960:force_original_aspect_ratio=increase,crop=1080:960[b];[a][b]vstack=shortest=1[v]" -map "[v]" -map 0:a? $ENC out.mp4
```

## Congelar um quadro (freeze frame) por 2 s no tempo 5 s

```bash
$FF -i in.mp4 -filter_complex "[0:v]trim=0:5,setpts=PTS-STARTPTS,tpad=stop_mode=clone:stop_duration=2[v1];[0:v]trim=start=5,setpts=PTS-STARTPTS[v2];[0:a]atrim=0:5,asetpts=PTS-STARTPTS,apad=pad_dur=2[a1];[0:a]atrim=start=5,asetpts=PTS-STARTPTS[a2];[v1][a1][v2][a2]concat=n=2:v=1:a=1[v][a]" -map "[v]" -map "[a]" $ENC out.mp4
```

O som pausa junto com a imagem. Troque `5` pelo tempo desejado e `2` pela duração da pausa.

## Desfocar uma região (rosto, placa, documento)

Região x=100, y=200, largura 300, altura 300, do segundo 2 ao 6:

```bash
$FF -i in.mp4 -filter_complex "[0:v]crop=300:300:100:200,boxblur=20:3[blur];[0:v][blur]overlay=100:200:enable='between(t,2,6)'[v]" -map "[v]" -map 0:a? $ENC out.mp4
```

Ache as coordenadas olhando um quadro em tamanho real: `ve.py quadros in.mp4 --tempos 3 --n 1` gera a miniatura; extraia o quadro inteiro com `$FF -ss 3 -i in.mp4 -frames:v 1 q.png` para medir.

## Zoom de impacto (punch-in) entre 4 s e 6 s

```bash
$FF -i in.mp4 -filter_complex "[0:v]split[a][b];[b]scale=iw*1.25:ih*1.25,crop=iw/1.25:ih/1.25[z];[a][z]overlay=0:0:enable='between(t,4,6)'[v]" -map "[v]" -map 0:a? $ENC out.mp4
```

## Entrar e sair do preto (fade)

```bash
D=$(python3 SKILL_DIR/scripts/ve.py info in.mp4 | python3 -c "import json,sys;print(json.load(sys.stdin)['duracao'])")
$FF -i in.mp4 -vf "fade=t=in:st=0:d=0.8,fade=t=out:st=$(python3 -c "print($D-0.8)"):d=0.8" -af "afade=t=in:d=0.8,afade=t=out:st=$(python3 -c "print($D-0.8)"):d=0.8" $ENC out.mp4
```

## Inverter (tocar de trás para frente), para trechos curtos

```bash
$FF -i in.mp4 -vf reverse -af areverse $ENC out.mp4
```

Consome muita memória: use em trechos de até 20 s.

## Girar e espelhar

```bash
$FF -i in.mp4 -vf "transpose=1" $ENC out.mp4      # 90° horário (transpose=2: anti-horário)
$FF -i in.mp4 -vf "hflip" $ENC out.mp4            # espelhar
```

## Silenciar um trecho e trocar o áudio

```bash
$FF -i in.mp4 -af "volume=0:enable='between(t,10,14)'" -c:v copy -c:a aac -b:a 160k out.mp4
$FF -i in.mp4 -i narracao.m4a -map 0:v -map 1:a -c:v copy -c:a aac -b:a 160k -shortest out.mp4
```

## Fundo verde (chroma key) sobre outro fundo

```bash
$FF -i fundo.mp4 -i pessoa_verde.mp4 -filter_complex "[1:v]chromakey=0x00FF00:0.15:0.08[fg];[0:v][fg]overlay=(W-w)/2:(H-h)/2:shortest=1[v]" -map "[v]" -map 1:a? $ENC out.mp4
```

## Filtro de cor pronto (aparência)

```bash
$FF -i in.mp4 -vf "colorbalance=rs=0.05:bs=-0.05,eq=saturation=1.1" $ENC quente.mp4    # tom quente
$FF -i in.mp4 -vf "hue=s=0" $ENC pb.mp4                                              # preto e branco
$FF -i in.mp4 -vf "curves=preset=vintage" $ENC vintage.mp4
$FF -i in.mp4 -vf "vignette=PI/5" $ENC vinheta.mp4
```

## Contagem regressiva ou cronômetro na tela

Gere textos com `ve.py texto --spec`, um evento por segundo (`{"texto":"3","inicio":0,"fim":1}`, `{"texto":"2","inicio":1,"fim":2}` ...).

## Vídeo a partir de áudio (podcast, homilia gravada) com foto de fundo

```bash
$FF -loop 1 -i foto.jpg -i audio.mp3 -vf "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,format=yuv420p" -c:v libx264 -preset veryfast -tune stillimage -c:a aac -b:a 160k -shortest -movflags +faststart out.mp4
```

Depois aplique `ve.py legendar` com o texto ou a transcrição.
