# 🎬 Skill `/gerar-video` para Claude Code

Transforme qualquer arquivo Markdown (planos de aula, roteiros, resumos ou estudos) em um vídeo MP4 dinâmico usando **Python**, **yt-dlp**, **FFmpeg** e **edge-tts** — **sem queimar tokens** durante o download ou a renderização.

A skill só escreve um script local. Quem baixa, recorta, narra e monta o vídeo é o Python no seu computador.

## Como funciona

1. A skill lê o seu arquivo `.md` e cria apenas `video-output/gerar_video.py` e `video-output/requirements.txt` ao lado do roteiro.
2. Você executa o script no seu próprio terminal (**custo zero de tokens** na renderização).
3. O script interpreta o roteiro, faz cache do YouTube quando houver links, gera slides com texto e narração, e monta o `video_final.mp4` (H.264 + AAC).

## Convenção do roteiro

O script entende uma sintaxe simples, sem precisar de YAML:

| Elemento no `.md` | O que vira no vídeo |
| --- | --- |
| Link do YouTube (`youtube.com` ou `youtu.be`) | Vídeo-fonte (baixado só uma vez, com cache em `fonte.mp4`) |
| Minutagem `00:01:20-00:01:45` (também vale `1:20-1:45`) | Corte desse trecho, com o áudio original |
| Títulos (`#`, `##`) e listas (`-` ou `1.`) | Texto sobreposto no corte ou em um slide |
| Parágrafos | Narração em português com edge-tts (nos slides; nos cortes, o áudio original é preservado) |

O título principal (`#`) vira um slide de abertura. Veja um roteiro completo em [`exemplo/roteiro-exemplo.md`](exemplo/roteiro-exemplo.md).

```markdown
# Fotossíntese em dois minutos

https://www.youtube.com/watch?v=SEU_VIDEO_A

## O que vamos ver
- O papel da luz do sol
- A produção de oxigênio

A fotossíntese é o processo pelo qual as plantas transformam luz, água e gás carbônico em energia.

## Trecho de apoio
00:01:20-00:01:45

- Observe o esquema da folha
```

## Pré-requisitos

- [Claude Code](https://docs.anthropic.com/en/docs/claude-code) instalado
- **Python 3.10+**
- **FFmpeg** (e o `ffprobe`) no `PATH` do sistema

## Instalar o FFmpeg

- **Windows (PowerShell):** `winget install Gyan.FFmpeg`
- **macOS:** `brew install ffmpeg`
- **Debian / Ubuntu:** `sudo apt update && sudo apt install ffmpeg`

Depois da instalação, feche e abra o terminal e confira com `ffmpeg -version`.

## Instalação da skill

### Global (funciona em qualquer pasta do seu computador)

Copie o arquivo `gerar-video.md` para a pasta de comandos do Claude Code:

**Windows (PowerShell):**

```powershell
New-Item -ItemType Directory -Force -Path "$env:USERPROFILE\.claude\commands"
Copy-Item ".claude\commands\gerar-video.md" "$env:USERPROFILE\.claude\commands\"
```

**Linux / macOS:**

```bash
mkdir -p ~/.claude/commands
cp .claude/commands/gerar-video.md ~/.claude/commands/
```

### Só neste projeto

No diretório do projeto, mantenha o arquivo em `.claude/commands/gerar-video.md` (como neste repositório). O Claude Code carrega comandos da pasta do projeto automaticamente. Assim, quem clonar o repositório já encontra o `/gerar-video` ao abrir o `claude` ali dentro.

## Como usar

Abra o `claude` no terminal, na pasta do seu roteiro, e execute:

```text
/gerar-video caminho/para/seu-roteiro.md
```

A skill cria a pasta `video-output/` ao lado do `.md` e responde só com os comandos de instalação e execução. Exemplo no Linux ou macOS:

```bash
cd caminho/para/video-output
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python gerar_video.py
```

No Windows (PowerShell):

```powershell
cd caminho\para\video-output
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python gerar_video.py
```

O resultado fica em `video-output/video_final.mp4`.

## Opções do script

| Opção | Padrão | Função |
| --- | --- | --- |
| `--roteiro` | o `.md` usado no `/gerar-video` | Caminho do roteiro |
| `--voz` | `pt-BR-AntonioNeural` | Voz da narração. Alternativa: `pt-BR-FranciscaNeural` |
| `--resolucao` | `1920x1080` | Use `1080x1920` para o formato vertical (Reels, Shorts, TikTok) |
| `--somente-trechos` | desligado | Em vez de baixar o vídeo inteiro, baixa só as minutagens com `yt-dlp --download-sections` |
| `--forcar` | desligado | Ignora o cache e refaz download, narração e renderização |

Exemplo:

```bash
python gerar_video.py --voz pt-BR-FranciscaNeural --resolucao 1080x1920
```

O script é idempotente: se `fonte.mp4` e os arquivos de narração já existem, eles são reaproveitados. Use `--forcar` para começar do zero.

## Solução de problemas

**`FFmpeg não encontrado no PATH`**  
Instale o FFmpeg (seção acima), feche o terminal e abra outro. Confirme com `ffmpeg -version` e `ffprobe -version`.

**O yt-dlp falha ou o YouTube bloqueia o download**  
Atualize o pacote no venv (`pip install -U yt-dlp`) e tente de novo. Downloads automáticos a partir de alguns IPs são bloqueados pelo YouTube; nesses casos, o caminho mais estável é usar um arquivo de vídeo que você já tenha baixado legalmente, ou aceitar a limitação do serviço. Respeite os termos de uso do YouTube.

**A narração não é gerada**  
O `edge-tts` precisa de internet, porque usa as vozes neurais da Microsoft. Confira a conexão e o nome da voz passado em `--voz`.

**O texto no vídeo aparece quebrado, sem acento ou com fonte estranha**  
O script procura automaticamente Arial (Windows/macOS), DejaVu, Liberation ou Noto (Linux). Instale uma dessas fontes se nenhuma for encontrada.

**`video_final.mp4` não atualiza depois que eu editei o roteiro**  
Os cortes e os slides são sempre refeitos. Se o vídeo-fonte ou a narração não mudaram, o cache é reutilizado. Se quiser refazer tudo, use `--forcar`.

## Direitos autorais

Esta skill e o script são software livre (licença MIT). Isso **não** autoriza o uso de músicas, vídeos ou imagens de terceiros. Baixe e recorte apenas conteúdo que você criou, que esteja em domínio público ou para o qual você tenha autorização. O uso comercial (aulas, eventos, redes sociais, campanhas) pode exigir licença e, no Brasil, o recolhimento de direitos via ECAD quando houver obra musical. Isto não é aconselhamento jurídico.

## Licença

MIT — sinta-se à vontade para usar, adaptar e contribuir. Veja o arquivo [LICENSE](LICENSE).

## Créditos

Copyright © 2026 Capitão Assumção ([assumcaonerd](https://github.com/assumcaonerd)).
