# Skills de edição de vídeo para o Claude

| Skill | Uso |
|---|---|
| `editor-de-video` | Editor de vídeo completo no chat do Claude (navegador ou app do celular) e no Claude Code: cortes, pausas, junção, Reels/Stories, textos, logo, legendas, música, melhorias e exportação. Motor em `scripts/ve.py` (FFmpeg + Pillow). |
| `transcricao` | Transcrição com Whisper e FFmpeg (TXT, SRT, VTT, JSON). Claude Code. |
| `plano-de-edicao` | Plano de edição a partir da transcrição e da análise técnica. Claude Code. |

## Instalação

- **Chat do Claude (claude.ai e app):** compacte a pasta `editor-de-video` em .zip e envie em Configurações > Capacidades > Skills.
- **Claude Code:** copie as pastas para `~/.claude/skills/` ou `.claude/skills/` do projeto.

Fontes incluídas: Poppins e Anton, sob a SIL Open Font License (arquivos `fonts/OFL-*.txt`).
