**Idiomas:** Português (Brasil) · [English](README.en.md) · [Español](README.es.md)

# 🎬 Skill `/gerar-video` para Claude Code

Transforme qualquer arquivo Markdown (planos de aula, roteiros, resumos ou estudos) em um vídeo MP4 dinâmico usando **Python**, **yt-dlp**, **FFmpeg** e **edge-tts**, **sem queimar tokens** durante o download ou a renderização. A narração sai em português do Brasil por padrão e funciona em dezenas de idiomas.

A skill só escreve um script local. Quem baixa, recorta, narra e monta o vídeo é o Python no seu computador. Publicar nas redes é **opcional**, feito por você com um script separado e APIs oficiais.

## Como funciona

1. A skill lê o seu `.md` e cria `video-output/gerar_video.py` e `video-output/requirements.txt` ao lado do roteiro.
2. Você executa o script no seu terminal (**custo zero de tokens** na renderização).
3. O script interpreta o roteiro, faz cache do YouTube quando houver links, gera slides com texto e narração, e monta o `video_final.mp4` (H.264 + AAC).
4. Se quiser, você publica com `publicar.py` (YouTube, Instagram, Facebook, Threads, TikTok, X, LinkedIn, Pinterest).

## Convenção do roteiro

| Elemento no `.md` | O que vira no vídeo |
| --- | --- |
| Link do YouTube (`youtube.com`, `youtu.be`, `/shorts/`) | Vídeo-fonte (baixado uma vez, com cache em `fonte.mp4`) |
| Minutagem `00:01:20-00:01:45` (também vale `1:20-1:45`) | Corte desse trecho, com o áudio original |
| Títulos (`#`, `##`) e listas (`-` ou `1.`) | Texto na tela (centralizado no slide, embaixo no corte) |
| Parágrafos | Narração com edge-tts (nos slides) |

Veja um roteiro completo em [`exemplo/roteiro-exemplo.md`](exemplo/roteiro-exemplo.md).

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
- **FFmpeg** (com `ffprobe`) no `PATH`:
  - Windows (PowerShell): `winget install Gyan.FFmpeg`
  - macOS: `brew install ffmpeg`
  - Debian/Ubuntu: `sudo apt update && sudo apt install ffmpeg`

Depois de instalar, abra um terminal novo e confira com `ffmpeg -version`.

## Instalação da skill

**Global (qualquer pasta):**

```powershell
# Windows (PowerShell)
New-Item -ItemType Directory -Force -Path "$env:USERPROFILE\.claude\commands"
Copy-Item ".claude\commands\gerar-video.md" "$env:USERPROFILE\.claude\commands\"
```

```bash
# Linux / macOS
mkdir -p ~/.claude/commands
cp .claude/commands/gerar-video.md ~/.claude/commands/
```

**Só em um projeto:** mantenha o arquivo em `.claude/commands/gerar-video.md` dentro do projeto. Quem clonar o repositório já encontra o `/gerar-video` ao abrir o `claude` ali.

## Como usar

```text
/gerar-video caminho/para/seu-roteiro.md
/gerar-video caminho/para/script.md en
```

A skill responde só com os comandos. Exemplo (Linux/macOS):

```bash
cd caminho/para/video-output
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python gerar_video.py
```

Windows (PowerShell):

```powershell
cd caminho\para\video-output
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python gerar_video.py
```

Os scripts também estão em [`scripts/`](scripts/) para quem quiser usar sem o Claude Code.

## Opções do `gerar_video.py`

| Opção | Padrão | Função |
| --- | --- | --- |
| `--roteiro` | o `.md` do `/gerar-video` | Caminho do roteiro |
| `--idioma` | `pt` | Idioma da narração: `pt`, `en`, `es`, `fr`, `it`, `de`, `ja`, `zh`, `ko`, `ar`, `hi`… ou BCP-47 (`pt-PT`, `en-GB`, `es-ES`). `auto` detecta com langdetect (volta para pt-BR) |
| `--voz` | conforme o idioma | Voz específica, ex.: `pt-BR-FranciscaNeural` |
| `--listar-vozes [FILTRO]` | — | Lista as vozes (ex.: `--listar-vozes es`) |
| `--fonte` | automática | Fonte `.ttf/.otf/.ttc` para os textos na tela |
| `--resolucao` | `1920x1080` | `1080x1920` para Reels, Shorts e TikTok |
| `--video-fonte` | — | Usa um vídeo local em vez de baixar do YouTube |
| `--somente-trechos` | desligado | Baixa só as minutagens (`yt-dlp --download-sections`) |
| `--forcar` | desligado | Ignora o cache e refaz download e narração |

Vozes padrão: `pt` → `pt-BR-AntonioNeural`, `en` → `en-US-AndrewNeural`, `es` → `es-MX-JorgeNeural`, `fr` → `fr-FR-HenriNeural`, `it` → `it-IT-DiegoNeural`, `de` → `de-DE-ChristophNeural`, `ja` → `ja-JP-KeitaNeural`. Para outras línguas, o script consulta a lista do edge-tts.

**Escritas não latinas:** o script detecta a escrita do texto (japonês, chinês, coreano, árabe, hebraico, hindi, tailandês…) e procura uma fonte compatível no Windows, macOS e Linux (Noto, Yu Gothic, Malgun, Nirmala…). Se não achar, use `--fonte`. Árabe, hebraico e escritas indianas dependem de um FFmpeg com `libharfbuzz`/`libfribidi`.

## Publicação opcional (`publicar.py`)

Copie `scripts/publicar.py`, `scripts/requirements-publicar.txt` e `scripts/.env.example` para a pasta `video-output/` (a skill dá os comandos de download). O padrão é **não publicar**. Nada sai do seu computador sem `--publicar`, e o script mostra um resumo e pede confirmação (`s/N`) antes de enviar (`--sim` pula a pergunta).

```bash
pip install -r requirements-publicar.txt
cp .env.example .env        # preencha só as redes que vai usar
python publicar.py video_final.mp4 --publicar youtube,tiktok --titulo "Aula 1" --descricao "Resumo da aula" --tags "educacao,ciencias" --verificar
python publicar.py video_final.mp4 --publicar youtube --titulo "Aula 1" --agendar 2026-12-01T10:00:00-03:00
```

Opções: `--privacidade private|unlisted|public` (padrão `private`), `--agendar` (YouTube e Facebook), `--url-publica` (Threads; Instagram opcional), `--link` (Pinterest), `--ia` (marca conteúdo sintético no YouTube e no TikTok), `--descricao-arquivo`, `--env`, `--verificar` (não envia nada).

Redes sem modo privado na API (Instagram, Threads, X, LinkedIn, Pinterest) só recebem o vídeo com `--privacidade public`. Guarde o `.env`, os `token*.json` e o `client_secret*.json` fora de qualquer repositório (o `.gitignore` já os bloqueia).

### O que cada rede exige

| Rede | Conta e app | Credenciais no `.env` | Custo e aprovação |
| --- | --- | --- | --- |
| YouTube | Projeto no Google Cloud com a YouTube Data API v3 e cliente OAuth "App para computador" | `client_secret.json` (o login abre no navegador na primeira vez) | Grátis dentro da cota diária. O Google mudou as regras de visibilidade para projetos não verificados em 2026; se o vídeo ficar travado em privado, peça a auditoria de conformidade |
| Instagram (Reels) | Conta profissional (Empresa ou Criador) ligada a uma Página e app na Meta com `instagram_content_publish` | `INSTAGRAM_USER_ID`, `INSTAGRAM_ACCESS_TOKEN` | Grátis. Uso por terceiros exige App Review. Upload direto (resumível) só com Facebook Login; com Instagram Login é preciso `--url-publica` |
| Facebook (Página) | Página e app na Meta com `pages_manage_posts`, `pages_read_engagement` e `publish_video` | `FACEBOOK_PAGE_ID`, `FACEBOOK_PAGE_ACCESS_TOKEN` | Grátis. App Review para uso por terceiros. Vertical vira Reel; horizontal vira vídeo da Página |
| Threads | App na Meta com `threads_basic` e `threads_content_publish` | `THREADS_USER_ID`, `THREADS_ACCESS_TOKEN` | Grátis. Exige o vídeo numa URL pública (`--url-publica`) |
| TikTok | App no TikTok for Developers com Content Posting API | `TIKTOK_ACCESS_TOKEN`, `TIKTOK_MODO` (`inbox` ou `direct`) | Grátis. Sem auditoria, só `SELF_ONLY` e até 5 usuários por dia; para publicar em público o app precisa passar pela auditoria. O modo `inbox` manda para o app como rascunho |
| X | App no X Developer Console com OAuth 2.0 (escopos `tweet.write`, `media.write`) | `X_USER_ACCESS_TOKEN` | **Pago** (créditos pay-per-use). O token de usuário expira; renove antes de publicar |
| LinkedIn | App no LinkedIn Developers com "Share on LinkedIn" (perfil) ou Community Management API (Página) | `LINKEDIN_ACCESS_TOKEN`, `LINKEDIN_AUTHOR_URN` | Grátis. A API de Páginas exige aprovação. Token dura cerca de 60 dias |
| Pinterest | Conta Business e app com `pins:write` e `boards:read` | `PINTEREST_ACCESS_TOKEN`, `PINTEREST_BOARD_ID` | Grátis. Acesso de produção exige aprovação (use o sandbox para testar) |
| Kwai | — | — | Não tem API pública de publicação. Publique pelo app |

O `publicar.py` não faz o login OAuth dessas redes (exceto YouTube): você gera o token no painel de desenvolvedor de cada uma e cola no `.env`. As APIs mudam com frequência; se um envio falhar, o erro mostra a resposta da rede.

## Solução de problemas

- **FFmpeg não encontrado:** instale (acima), abra um terminal novo e confira `ffmpeg -version`.
- **yt-dlp falha ou o YouTube bloqueia:** `pip install -U yt-dlp`. Se continuar, baixe o vídeo legalmente e use `--video-fonte arquivo.mp4`.
- **Narração não é gerada:** o edge-tts precisa de internet. Confira a voz com `--listar-vozes`.
- **Letras quadradas ou faltando:** a fonte não tem a escrita. Use `--fonte` com uma fonte Noto do idioma.
- **Publicação recusada:** rode com `--verificar`, confira as permissões do app e se o token não expirou.

## Direitos autorais e termos de uso

Esta skill e os scripts são software livre (licença MIT). Isso **não** autoriza o uso de músicas, vídeos ou imagens de terceiros. Baixe, recorte e publique apenas conteúdo que você criou, que esteja em domínio público ou para o qual você tenha autorização, e respeite os termos do YouTube e de cada rede social (inclusive limites de automação e rótulos de conteúdo gerado por IA). O uso comercial pode exigir licença e, no Brasil, o recolhimento via ECAD quando houver obra musical. Isto não é aconselhamento jurídico.

## Licença

MIT — sinta-se à vontade para usar, adaptar e contribuir. Veja [LICENSE](LICENSE).

Copyright © 2026 Capitão Assumção ([assumcaonerd](https://github.com/assumcaonerd)).
