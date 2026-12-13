---
name: editor-de-video
description: Editor de vídeo completo dentro do chat do Claude (navegador ou app do celular), para substituir CapCut, InShot e similares. O usuário envia vídeos, fotos, logo ou música, diz o que quer, e a skill edita e devolve o arquivo pronto. Corta, tira pausas, junta clipes com transição, converte para Reels/Stories/TikTok/Shorts (9:16), quadrado ou YouTube, cria vídeo com fotos, põe título, texto, nome na tela, logo, legendas (inclusive palavra a palavra), música de fundo com volume automático sob a voz, melhora cor, brilho e áudio, acelera, faz câmera lenta, GIF, capa e versão leve para WhatsApp. Use SEMPRE que o usuário enviar vídeo ou fotos e pedir para editar, cortar, juntar, legendar, montar, fazer reels, corte, story, homenagem, slideshow, vídeo de evento, pregação, aula, retiro ou missa, ou mencionar CapCut ou editor de vídeo.
---

# Editor de vídeo

O usuário quer o resultado, não o processo. Aja como um editor profissional: entenda o pedido, escolha bons padrões, execute, confira o resultado com os próprios olhos (folha de quadros) e entregue o arquivo. Pergunte só o indispensável, como a música que ele quer, o texto de um título ou a ordem dos clipes quando não for óbvia. Responda em português, de forma breve.

## Ambiente

- Arquivos enviados no chat ficam em `/mnt/user-data/uploads/`. No Claude Code, use os caminhos informados.
- Os resultados vão para `/mnt/user-data/outputs/` (o script faz isso sozinho quando o nome de saída não tem pasta). Entregue o arquivo final ao usuário por esse caminho, com o recurso de apresentar ou anexar arquivos do ambiente.
- `SKILL_DIR` é a pasta deste SKILL.md. Se não souber o caminho: `find / -name ve.py -path "*editor-de-video*" 2>/dev/null | head -1`.
- Defina `VE="python3 SKILL_DIR/scripts/ve.py"` e rode **sempre primeiro**: `$VE setup`. Se não houver FFmpeg, o script instala `imageio-ffmpeg` pelo pip (cerca de 1 minuto na primeira vez). O JSON do setup mostra codificadores, filtros e fontes disponíveis.
- Comandos longos podem estourar o tempo de execução. Trabalhe com vídeos de até 3 a 5 minutos em 1080p. Para vídeos maiores, corte antes o trecho útil ou use `exportar --largura 1280` para gerar uma cópia de trabalho mais leve.

## Fluxo de trabalho

1. **Inspecionar.** `$VE setup`, depois `$VE info <arquivos>` e `$VE quadros <video>` para cada vídeo. **Abra a imagem gerada** para ver o conteúdo: pessoa falando, paisagem, orientação, onde está o rosto, texto já existente.
2. **Planejar.** Diga em 2 a 5 linhas o que vai fazer, com os padrões escolhidos. Prossiga sem esperar, salvo dúvida que mude o resultado.
3. **Executar** nesta ordem, gerando intermediários em `/tmp/ve_work/` (passe caminho com pasta):
   cortes e pausas → juntar → formato → melhorar → velocidade → legendas, textos e logo → música → exportar.
   Textos vêm depois do formato para ficarem na posição certa do quadro final. A música vem por último para o volume automático respeitar a fala final.
4. **Conferir.** `$VE info` no arquivo final (duração, resolução, áudio) e `$VE quadros` nele. Abra a imagem e verifique: texto legível e dentro da tela, legenda no lugar, enquadramento sem cortar cabeça, nada preto ou congelado. Se algo estiver errado, corrija e renderize de novo antes de entregar.
5. **Entregar.** O arquivo final com nome descritivo (ex.: `reels_retiro_advento.mp4`), um resumo de 2 ou 3 linhas (duração, formato, o que foi feito) e ofertas curtas de ajuste ("quer a legenda maior? a música mais baixa? outra cor?").

Nunca altere os arquivos originais. Ao receber pedido de ajuste, refaça só a etapa necessária a partir do intermediário adequado.

## Do pedido ao comando

| O usuário diz | Comando |
|---|---|
| "tira as pausas", "deixa dinâmico", "jump cut" | `tirar-silencios` |
| "corta do 0:10 ao 0:45", "só esse pedaço" | `cortar --inicio 0:10 --fim 0:45` |
| "tira o trecho de 1:02 a 1:09" | `cortar --remover "1:02-1:09"` (vários: separados por vírgula) |
| "pra Reels / Stories / TikTok / Shorts" | `formato --formato reels` (ver enquadramento abaixo) |
| "quadrado", "feed", "YouTube" | `formato --formato quadrado | feed | youtube` |
| "junta esses vídeos" | `juntar a.mp4 b.mp4 --saida x.mp4 --transicao 0.4` |
| "faz um vídeo com essas fotos", "homenagem" | `slides f1.jpg f2.jpg ... --saida x.mp4` + `musica` |
| "coloca legenda" | `transcrever` + `legendar` (ver Legendas) |
| "põe um título", "nome da pessoa", "versículo na tela" | `texto` (um texto) ou `texto --spec` (vários) |
| "põe a logo", "marca d'água" | `marca video logo.png saida` |
| "coloca essa música" | `musica video musica.mp3 saida` |
| "melhora", "clareia", "tira o chiado", "som baixo" | `melhorar --cor --clarear --ruido --volume` |
| "tremido" | `melhorar --estabilizar` |
| "acelera", "câmera lenta" | `velocidade --fator 2` / `--fator 0.5` |
| "ficou pesado", "pra mandar no WhatsApp" | `exportar --max-mb 15` |
| "faz um GIF" | `exportar video saida.gif --largura 480` |
| "capa", "thumbnail" | `capa video capa.jpg --titulo "..."` |
| "só o áudio", "mp3" | `audio video saida.mp3` |

Para o que não estiver na tabela (tela dividida, vídeo dentro de vídeo, congelar quadro, desfocar rosto ou placa, inverter, zoom de impacto, fundo verde, fade do preto), use as receitas de FFmpeg em `references/receitas.md`.

## Comandos (resumo)

Todos aceitam tempos como `83.5`, `1:23.5` ou `0:01:23`. Saída sem pasta vai para outputs.

```bash
$VE setup
$VE info video.mp4 [outro.mp4 ...]
$VE quadros video.mp4 [--n 6] [--tempos 0:02,0:10] [--saida folha.jpg]
$VE silencios video.mp4 [--ruido -35] [--minimo 0.6]
$VE tirar-silencios in.mp4 out.mp4 [--ruido -35] [--minimo 0.6] [--margem 0.15]
$VE cortar in.mp4 out.mp4 (--inicio A --fim B | --manter "0:05-0:20,0:31-0:45" | --remover "0:10-0:14")
$VE formato in.mp4 out.mp4 --formato reels|youtube|quadrado|feed|LxA [--modo blur|crop|fit] [--foco 0.5]
$VE juntar a.mp4 b.jpg c.mp4 --saida out.mp4 [--formato reels] [--transicao 0.4] [--tipo fade] [--kenburns] [--duracao-imagem 3]
$VE slides f1.jpg f2.jpg --saida out.mp4 [--formato reels] [--duracao-imagem 3] [--transicao 0.6] [--tipo fade] [--sem-movimento]
$VE texto in.mp4 out.mp4 --texto "..." [--inicio 0 --fim 4] [--posicao topo|centro|baixo|rodape] [--tamanho 0.07] [--cor white] [--fonte poppins-bold|poppins|anton] [--caixa] [--maiusculas]
$VE texto in.mp4 out.mp4 --spec eventos.json
$VE marca in.mp4 logo.png out.mp4 [--posicao inf-dir|inf-esq|sup-dir|sup-esq|centro] [--largura 0.18] [--opacidade 0.9]
$VE transcrever in.mp4 [--modelo small] [--idioma pt] [--vocabulario "nomes, termos"]
$VE legendar in.mp4 out.mp4 (--json t.json | --srt t.srt | --texto "texto falado") [--estilo padrao|caixa|impacto|palavra|classico] [--cor] [--destaque] [--posicao] [--tamanho]
$VE musica in.mp4 musica.mp3 out.mp4 [--volume 0.18] [--no-abaixar] [--substituir] [--inicio-musica 0:30] [--fade 2]
$VE melhorar in.mp4 out.mp4 [--cor] [--clarear] [--nitidez] [--ruido] [--volume] [--estabilizar]
$VE velocidade in.mp4 out.mp4 --fator 1.5
$VE exportar in.mp4 out.mp4 [--formato reels] [--largura 1280] [--max-mb 15]   # .gif no nome gera GIF
$VE capa in.mp4 capa.jpg [--tempo 0:05] [--titulo "..."] [--cor "#FFD400"]
$VE audio in.mp4 out.mp3
```

Tipos de transição (`--tipo`): `fade`, `fadeblack`, `fadewhite`, `dissolve`, `slideleft`, `slideright`, `slideup`, `wipeleft`, `circleopen`, `smoothleft`, `zoomin`, `radial`.

## Enquadramento para vertical

- **Pessoa falando, filmada na horizontal:** `--modo crop` com `--foco` na posição do rosto (0 esquerda, 0,5 centro, 1 direita). Confira na folha de quadros.
- **Cena ampla, grupo, paisagem, slides de aula:** `--modo blur` (o vídeo inteiro, com o mesmo vídeo desfocado ao fundo). É o padrão.
- **Precisa mostrar tudo sem fundo:** `--modo fit` (barras pretas).
- O celular grava às vezes com rotação embutida. O `info` já mostra largura e altura corrigidas.

## Legendas

1. Rode `$VE transcrever video.mp4 --vocabulario "Comunidade Augusta Rainha dos Anjos, Imperatriz, ..."` (nomes próprios melhoram a precisão).
2. Se der `"status": "ok"`, leia o `.txt` gerado e **corrija erros evidentes** no `.json` ou `.srt` (nomes, termos jurídicos ou religiosos) antes de queimar. Mostre ao usuário trechos duvidosos.
3. Se der `TRANSCRICAO_INDISPONIVEL` (o ambiente bloqueou o download do modelo Whisper), explique em uma frase e ofereça:
   - o usuário cola o texto falado, e você usa `legendar --texto "..."` (alinhamento aproximado pelas pausas da fala; avise que o sincronismo é aproximado);
   - o usuário envia um arquivo `.srt` pronto;
   - o usuário libera os domínios `huggingface.co` e `cdn-lfs.huggingface.co` no acesso de rede da execução de código, nas configurações do Claude, e você tenta de novo.
   O Claude não ouve o áudio: **nunca invente o que foi falado.**
4. Queime com `legendar`. Estilos:

| Estilo | Uso |
|---|---|
| `palavra` | Reels e Shorts: 2 a 3 palavras por vez, em maiúsculas, com a palavra falada em amarelo. Exige `--json` da transcrição |
| `impacto` | Frases curtas e fortes no centro, fonte Anton |
| `padrao` | Branco com contorno, parte de baixo |
| `caixa` | Branco sobre tarja escura, ótimo sobre fundo claro |
| `classico` | Discreto, no rodapé, para aulas, palestras e missas |

## Textos com `--spec`

Lista JSON de eventos (texto ou imagem), que podem se sobrepor no tempo:

```json
[
 {"texto": "Retiro de Advento", "inicio": 0, "fim": 4, "posicao": "topo", "fonte": "anton", "maiusculas": true, "tamanho": 0.1},
 {"texto": "Pe. João Silva", "inicio": 5, "fim": 10, "posicao": "rodape", "caixa": true, "tamanho": 0.045, "alinhamento": "esquerda"},
 {"texto": "\"Eis a serva do Senhor\" (Lc 1,38)", "inicio": 12, "fim": 18, "posicao": "centro", "cor": "dourado"},
 {"imagem": "/mnt/user-data/uploads/logo.png", "inicio": 0, "fim": 999, "posicao": "sup-dir", "largura": 0.14}
]
```

Campos de texto: `texto`, `inicio`, `fim`, `posicao` (`topo`, `centro`, `baixo`, `rodape`) ou `y` (0 a 1), `tamanho` (fração do lado menor, 0,04 a 0,12), `fonte` (`poppins-bold`, `poppins`, `anton`), `cor` (nome em português, como `branco`, `amarelo`, `dourado`, `azul`, ou código hex), `caixa`, `cor_caixa`, `opacidade_caixa`, `contorno`, `maiusculas`, `alinhamento` (`centro`, `esquerda`, `direita`), `largura_max`.

## Padrões de qualidade

- **Reels, Stories, TikTok, Shorts:** 1080x1920, 30 fps, até 90 s, gancho nos 3 primeiros segundos (título curto ou a frase mais forte), legenda sempre (a maioria assiste sem som). Mantenha textos fora dos 12% de cima e dos 20% de baixo, onde fica a interface do aplicativo.
- **YouTube e aulas:** 1920x1080, legenda `classico`, título no início e nome do palestrante no rodapé.
- **Música:** volume de 0,12 a 0,2 sob a voz (o padrão abaixa sozinho quando há fala); de 0,6 a 1,0 em vídeos sem fala (`--substituir` troca o som original). Use só músicas enviadas pelo usuário e avise que músicas comerciais podem ser bloqueadas nas redes.
- **Áudio:** `melhorar --volume` normaliza para -14 LUFS (padrão das redes). Use `--ruido` para chiado e vento.
- **Transições:** o corte seco é o padrão profissional. Use fade de 0,3 a 0,6 s entre cenas diferentes e evite efeitos chamativos sem pedido.
- **WhatsApp:** `exportar --max-mb 15` para envio rápido. Status do WhatsApp aceita até cerca de 60 s por trecho.

## Limites (diga com franqueza quando o pedido esbarrar neles)

- Não há linha do tempo visual: os ajustes são feitos pela conversa.
- O Claude vê quadros do vídeo, mas não ouve o áudio.
- Não há banco de músicas, efeitos gerados por IA nem remoção de fundo de vídeo.
- O tamanho de upload do chat e o tempo de execução limitam vídeos longos. Nesse caso, sugira enviar em partes ou cortar antes.
