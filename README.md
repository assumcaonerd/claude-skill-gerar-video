**Idiomas:** Português (Brasil) · [English](README.en.md) · [Español](README.es.md)

# 🎬 Skill `/gerar-video` para Claude Code

Transforme qualquer arquivo Markdown (planos de aula, roteiros, resumos, estudos) em um vídeo MP4 dinâmico usando **Python**, **yt-dlp**, **FFmpeg** e **edge-tts**, **sem gastar tokens** na hora de baixar ou renderizar. A narração sai em português do Brasil por padrão e funciona em dezenas de idiomas.

**Novidades da v2:**
- ✂️ **Cortes exatos** do YouTube, com precisão de milissegundos, vários trechos por link e vários links por roteiro.
- 🖼️ **Quadro congelado:** `quadro 00:01:23.5` vira uma imagem com efeito Ken Burns e narração por cima.
- 💬 **Legendas animadas estilo karaokê** (palavra destacada que "pula"), com fontes profissionais: Poppins, Montserrat, Anton, Bebas Neue.
- 🌄 **Ilustrações automáticas** com fotos e vídeos gratuitos do Pexels ou do Pixabay, com zoom suave e créditos.
- 🎙️ **Legendas nos cortes** (opcional), transcritas no seu computador com faster-whisper.
- 🗣️ **Use a sua própria voz:** entregue a narração já gravada (mp3, wav, m4a, ogg do WhatsApp…), com ou sem roteiro, e o vídeo sai com cenas, ilustrações e legendas sincronizadas com a sua fala.
- 🎥 **Cortes de lives e podcasts:** a skill `/extrair-cortes` transcreve o vídeo longo, sugere os melhores trechos e gera cortes verticais com legendas.
- 📱 **Enquadramento 9:16:** `--enquadramento centro` (recorte central, padrão) ou `dividido` (duas pessoas empilhadas) ao transformar um 16:9 em Reels/Shorts/TikTok.

## Como funciona

1. No Claude Code, `/gerar-video roteiro.md` responde **só com os comandos** para baixar o script oficial ([`scripts/gerar_video.py`](scripts/gerar_video.py)) e rodá-lo. O Claude não reescreve o script, então quase nenhum token é gasto.
2. Você roda o script no terminal. Ele lê o roteiro, baixa e recorta os vídeos, narra os textos, cria as legendas animadas e as ilustrações e monta o `video_final.mp4` (H.264 + AAC), tudo no seu computador.
3. Se quiser, publique com o `publicar.py` (YouTube, Instagram, Facebook, Threads, TikTok, X, LinkedIn, Pinterest).

## Convenção do roteiro

| Elemento no `.md` | O que vira no vídeo |
| --- | --- |
| `#` / `##` (títulos) e listas (`-`, `1.`) | Começam uma cena; o texto aparece na tela |
| Parágrafos | Narração (edge-tts) com legenda animada |
| Link do YouTube (`youtube.com`, `youtu.be`, `/shorts/`) ou `fonte: meu-video.mp4` | Vídeo-fonte. Pode haver vários; cada corte usa o último citado antes dele |
| `00:01:20.500-00:01:25.250`, `1:20-1:45`, `0:05,5-0:09` | Corte exato desse trecho, com o áudio original. Aceita milissegundos e vários cortes por link |
| `quadro 00:01:23.5 por 4s` · `frame 1:23 for 4s` · `fotograma 1:23` | Congela esse quadro com Ken Burns; a narração da cena toca por cima |
| `![busca: luz do sol]` · `<!-- imagem: floresta -->` · `<!-- video: mar -->` | Fundo do Pexels/Pixabay para a cena (com `--ilustrar`). Sem termo, usa o título |
| `![descrição](foto.jpg)` | Imagem local como fundo da cena |

Frontmatter YAML, outros comentários HTML e blocos de código são ignorados. Veja o exemplo completo em [`exemplo/roteiro-exemplo.md`](exemplo/roteiro-exemplo.md):

```markdown
# Fotossíntese em um minuto
<!-- imagem: floresta tropical -->

A fotossíntese transforma luz, água e gás carbônico em energia e oxigênio.

## Veja na prática
https://www.youtube.com/watch?v=SEU_VIDEO_A
00:01:20.500-00:01:25.250
00:02:03-00:02:07.8

## Um quadro para observar
quadro 00:01:23.5 por 4s

Repare no detalhe da folha neste momento do vídeo.
```

## Pré-requisitos

- [Claude Code](https://docs.anthropic.com/en/docs/claude-code) instalado (ou use os scripts direto, sem o Claude)
- **Python 3.10+**
- **FFmpeg** (com `ffprobe`) no `PATH`. As builds comuns já trazem `libass`, que as legendas animadas exigem.
  - Windows (PowerShell): `winget install Gyan.FFmpeg`
  - macOS: `brew install ffmpeg`
  - Debian/Ubuntu: `sudo apt update && sudo apt install ffmpeg`

Depois de instalar, abra um terminal novo e confira com `ffmpeg -version`.

## Instalação da skill

**Global (qualquer pasta):**

```powershell
# Windows (PowerShell)
New-Item -ItemType Directory -Force -Path "$env:USERPROFILE\.claude\commands"
Copy-Item ".claude\commands\*.md" "$env:USERPROFILE\.claude\commands\"
```

```bash
# Linux / macOS
mkdir -p ~/.claude/commands
cp .claude/commands/*.md ~/.claude/commands/
```

**Só em um projeto:** mantenha os arquivos em `.claude/commands/` dentro do projeto. Quem clonar o repositório já encontra o `/gerar-video` e o `/extrair-cortes` ao abrir o `claude` ali.

## Como usar

```text
/gerar-video caminho/para/seu-roteiro.md
/gerar-video caminho/para/script.md en
```

A skill responde só com os comandos. Em resumo (Linux/macOS):

```bash
mkdir -p video-output && cd video-output
curl -fsSLO https://raw.githubusercontent.com/assumcaonerd/claude-skill-gerar-video/main/scripts/gerar_video.py \
     -O https://raw.githubusercontent.com/assumcaonerd/claude-skill-gerar-video/main/scripts/requirements.txt
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python gerar_video.py --roteiro ../roteiro.md --resolucao 1080x1920 --estilo-legenda tiktok
```

Windows (PowerShell):

```powershell
mkdir video-output -Force; cd video-output
foreach ($f in "gerar_video.py","requirements.txt") { Invoke-WebRequest "https://raw.githubusercontent.com/assumcaonerd/claude-skill-gerar-video/main/scripts/$f" -OutFile $f }
python -m venv .venv; .\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python gerar_video.py --roteiro ..\roteiro.md --resolucao 1080x1920 --estilo-legenda tiktok
```

Sem `--roteiro`, o script usa o único `.md` da pasta acima de `video-output/`.

## Opções do `gerar_video.py`

| Opção | Padrão | Função |
| --- | --- | --- |
| `--roteiro` | o `.md` da pasta acima | Caminho do roteiro |
| `--idioma` | `pt` (com `--audio`: detectado na fala) | Idioma da narração: `pt`, `en`, `es`, `fr`, `it`, `de`, `ja`, `zh`, `ko`, `ar`, `hi`… ou uma tag BCP-47 (`pt-PT`, `en-GB`). `auto` detecta pelo texto |
| `--voz` | conforme o idioma | Voz específica, ex.: `pt-BR-FranciscaNeural` |
| `--listar-vozes [FILTRO]` | — | Lista as vozes (ex.: `--listar-vozes es`) |
| `--resolucao` | `1920x1080` | `1080x1920` para Reels, Shorts e TikTok |
| `--enquadramento` | `centro` | Em resolução vertical com fonte 16:9: `centro` recorta a faixa central; `dividido` empilha as duas metades (podcast com 2 pessoas); `padrao` só reduz e coloca faixas (letterbox) |
| `--estilo-legenda` | `tiktok` | Estilo da legenda: `tiktok`, `impacto`, `classico` ou `minimal` |
| `--fonte-legenda` | do estilo | `poppins`, `poppins-semibold`, `montserrat`, `anton`, `bebas` ou um arquivo `.ttf/.otf` |
| `--cor-destaque` | do estilo | Cor da palavra falada, ex.: `"#FFE600"` |
| `--sem-legenda` | desligado | Não gera legendas |
| `--legendar-trechos` | desligado | Legenda também os cortes, transcrevendo o áudio com faster-whisper (`pip install faster-whisper`) |
| `--modelo-whisper` | `small` | `tiny`, `base`, `small`, `medium`, `large-v3` |
| `--audio` | — | **Sua voz já gravada** (mp3, wav, m4a, ogg/opus ou um vídeo, usando o áudio dele). Com `--roteiro`, alinha as cenas ao áudio; sem `--roteiro`, cria as cenas sozinho. Requer faster-whisper |
| `--audio-continuo` | desligado | A voz continua por cima dos cortes do YouTube (áudio original abaixado). Sem a opção, a voz pausa durante o corte |
| `--limpar-audio` | desligado | Reduz ruído (passa-altas + `afftdn`) e normaliza para -14 LUFS |
| `--cortar-silencios` | desligado | Encurta silêncios longos da voz gravada (`--audio`) e também **dentro dos cortes de vídeo** (imagem e áudio no mesmo ritmo). Padrão nos cortes: pausas de mais de 0,6 s, com 0,15 s de respiro |
| `--silencio-min` | `0.6` | Duração mínima (s) de um silêncio para ser cortado nos trechos de vídeo |
| `--silencio-respiro` | `0.15` | Segundos de silêncio mantidos no começo e no fim de cada pausa |
| `--silencio-limiar` | `-35` | Limiar em dB do `silencedetect` nos cortes. Em ambiente ruidoso, tente `-30` ou `-25` |
| `--sem-titulos` | desligado | No modo só-áudio, não mostra o título automático de cada cena |
| `--ilustrar [imagem\|video]` | desligado | Fundos do Pexels/Pixabay nas cenas narradas (padrão: `imagem`) |
| `--provedor` | `auto` | `pexels`, `pixabay` ou `auto` (o primeiro com chave no `.env`) |
| `--fonte` | automática | Fonte dos títulos na tela (útil para escritas não latinas) |
| `--video-fonte` | — | Vídeo local para os cortes, no lugar do YouTube |
| `--somente-trechos` | desligado | Baixa só os trechos (`yt-dlp --download-sections --force-keyframes-at-cuts`) |
| `--cookies-navegador` | — | Usa os cookies do seu navegador (`chrome`, `firefox`, `edge`…) quando o YouTube pede verificação |
| `--duracao-quadro` | `4` | Segundos padrão de cada `quadro` sem `por Ns` |
| `--forcar` | desligado | Ignora o cache e refaz downloads, narração e ilustrações |

### Legendas animadas

As legendas são sincronizadas palavra por palavra com a narração (usando o tempo de cada palavra que o edge-tts informa) e desenhadas pelo `libass` do FFmpeg. A palavra falada muda de cor e dá um "pulo". No formato vertical, a margem fica acima da área dos botões do TikTok e do Reels.

| Estilo | Visual |
| --- | --- |
| `tiktok` | Poppins ExtraBold, caixa alta, 3 palavras por vez, destaque amarelo |
| `impacto` | Anton, caixa alta, 2 palavras grandes, destaque ciano |
| `classico` | Poppins SemiBold sobre faixa escura, frases inteiras |
| `minimal` | Montserrat, contorno fino, discreto |

As fontes vêm do Google Fonts, sob a licença SIL Open Font License. O script as baixa na primeira execução para `fontes/`, junto com o texto da licença (`OFL-*.txt`). Para japonês, chinês e coreano, o script usa uma fonte do sistema compatível com a escrita.

### Ilustrações (Pexels / Pixabay)

1. Crie uma chave gratuita em [pexels.com/api](https://www.pexels.com/api/) (ou em [pixabay.com/api/docs](https://pixabay.com/api/docs/)).
2. Coloque a chave em um arquivo `.env` na pasta `video-output/` (veja [`scripts/.env.example`](scripts/.env.example)): `PEXELS_API_KEY=sua_chave`.
3. Rode com `--ilustrar` para usar fotos ou `--ilustrar video` para usar clipes.

Cada cena narrada ganha um fundo buscado pelo termo de `![busca: ...]` ou do comentário `<!-- imagem: ... -->`; sem termo, a busca usa o título da cena. A imagem recebe zoom suave (Ken Burns) e uma camada escura para a legenda ficar legível. Os arquivos ficam em cache em `video-output/ilustracoes/`, e os créditos dos autores vão para `video-output/creditos.txt`. Sem chave, o vídeo sai com fundo liso e um aviso.

Vozes padrão: `pt` → `pt-BR-AntonioNeural`, `en` → `en-US-AndrewNeural`, `es` → `es-MX-JorgeNeural`, `fr` → `fr-FR-HenriNeural`, `it` → `it-IT-DiegoNeural`, `de` → `de-DE-ChristophNeural`, `ja` → `ja-JP-KeitaNeural`. Para outras línguas, o script consulta a lista do edge-tts.

**Escritas não latinas:** o script detecta a escrita do texto (japonês, chinês, coreano, árabe, hebraico, hindi, tailandês…) e procura uma fonte compatível no Windows, no macOS e no Linux. Se não achar, use `--fonte`. Árabe, hebraico e escritas indianas exigem um FFmpeg com `libharfbuzz`/`libfribidi`.

## Cortes de lives e podcasts (`/extrair-cortes`)

Para transformar uma live ou um podcast longo em cortes verticais (Reels, Shorts, TikTok) com legendas animadas, use a skill `/extrair-cortes` (o arquivo é [`.claude/commands/extrair-cortes.md`](.claude/commands/extrair-cortes.md)) ou rode os scripts direto.

1. Transcreva a fonte. O `curadoria.py` tenta primeiro as legendas do YouTube; se não houver, ou se a fonte for um arquivo local, usa faster-whisper (`pip install faster-whisper`):

```bash
python scripts/curadoria.py transcrever --fonte "URL_OU_ARQUIVO" --saida cortes-trabalho
```

Isso gera `cortes-trabalho/transcricao_compacta.txt` (o que o Claude lê) e `transcricao.json`.

2. No Claude Code, `/extrair-cortes URL_OU_ARQUIVO` lê a transcrição compacta, sugere de 3 a 5 trechos (gancho nos primeiros 3 segundos, 45s a 2min30s) e **espera a sua aprovação**, inclusive se o enquadramento é `centro` ou `dividido`.
3. Salve os cortes aprovados em `cortes-trabalho/aprovados.json` (veja [`exemplo/aprovados-exemplo.json`](exemplo/aprovados-exemplo.json)) e gere um roteiro por corte:

```bash
python scripts/curadoria.py gerar-mds --fonte "URL_OU_ARQUIVO" --cortes-json cortes-trabalho/aprovados.json --saida cortes-trabalho
```

Cada `corte_01.md`, `corte_02.md`… já está no formato do `gerar_video.py` (título, `fonte:` ou URL, e o intervalo `início-fim`). A transcrição do trecho vai só num comentário, para não virar narração em TTS.

4. Renderize cada roteiro em 9:16, com legendas na fala original e, no YouTube, baixando só o trecho:

```bash
python scripts/gerar_video.py --roteiro cortes-trabalho/corte_01.md --resolucao 1080x1920 --enquadramento centro --legendar-trechos --estilo-legenda tiktok --somente-trechos --cortar-silencios
```

O MP4 sai em `cortes-trabalho/video-output/video_final.mp4`. Copie ou renomeie esse arquivo antes de renderizar o próximo corte, senão ele é sobrescrito. `--legendar-trechos` transcreve o áudio original (depois de cortar as pausas, se você usou `--cortar-silencios`) e anima as legendas; `--somente-trechos` faz o yt-dlp baixar só o intervalo. Coloque entre aspas os caminhos com espaço, emoji ou colchetes.

## Usar sua própria voz

Já gravou a narração? Entregue o áudio no lugar da voz sintética. Funciona com mp3, wav, m4a, ogg/opus (os áudios do WhatsApp) e até com um vídeo (o script usa só o áudio dele). A transcrição é feita **no seu computador**, com o [faster-whisper](https://github.com/SYSTRAN/faster-whisper); nada do áudio é enviado para fora. Instale uma vez: `pip install faster-whisper`. Na primeira vez, o modelo é baixado (o `small`, padrão, tem cerca de 500 MB; use `--modelo-whisper tiny` ou `base` para algo mais leve, ou `medium`/`large-v3` para mais precisão).

**1. Só o áudio, sem roteiro:**

```bash
python gerar_video.py --audio minha-voz.ogg --resolucao 1080x1920 --ilustrar
```

O idioma é detectado na fala. O script transcreve com o tempo de cada palavra, divide em cenas por frases e pausas (cerca de 6 segundos cada), escolhe em cada cena um título curto e as palavras-chave para buscar a ilustração (com `--ilustrar` e uma chave do Pexels/Pixabay) e anima as legendas com a pontuação da transcrição.

**2. Roteiro e áudio:**

```bash
python gerar_video.py --roteiro roteiro.md --audio minha-voz.mp3 --resolucao 1080x1920
```

Cada cena do `.md` é alinhada ao trecho falado correspondente: o script compara as palavras do roteiro com as da transcrição e, se quase nada casar, divide o áudio proporcionalmente ao tamanho de cada cena. Você não precisa ler o texto palavra por palavra. Os títulos e as listas aparecem no tempo da fala correspondente; um título sem fala (por exemplo `## Resumo` com uma lista que você não leu) vira um slide extra de poucos segundos. Os cortes e quadros do YouTube continuam entrando na ordem do roteiro. Por padrão, **a sua voz pausa durante o corte** e continua depois; com `--audio-continuo`, ela segue falando por cima do corte, com o áudio original abaixado enquanto você fala. Um exemplo está em [`exemplo/roteiro-com-audio.md`](exemplo/roteiro-com-audio.md).

**Tratamento do áudio (opcional):**
- `--limpar-audio`: filtro de ruído e volume uniforme (-14 LUFS, padrão das redes).
- `--cortar-silencios`: encurta pausas longas da gravação e, nos cortes de vídeo, tira silêncios de mais de 0,6 s (vídeo e áudio juntos, legendas alinhadas depois).

Nos dois modos, as legendas animadas seguem a sua voz palavra por palavra e o script grava `video-output/legendas.srt` ao lado do vídeo (também nos vídeos com voz sintética). Se o `faster-whisper` não estiver instalado, o script avisa com o comando de instalação.

Limites: a transcrição pode errar nomes próprios e termos técnicos (o texto das legendas vem dela, não do roteiro), e o alinhamento é aproximado.

## Publicação opcional (`publicar.py`)

Copie `scripts/publicar.py`, `scripts/requirements-publicar.txt` e `scripts/.env.example` para a pasta `video-output/` (mesmos comandos `curl`/`Invoke-WebRequest` acima, trocando os nomes dos arquivos). O padrão é **não publicar**. Nada sai do seu computador sem `--publicar`, e o script mostra um resumo e pede confirmação (`s/N`) antes de enviar (`--sim` pula a pergunta).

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
- **yt-dlp falha ou o YouTube bloqueia:** `pip install -U yt-dlp`. Se aparecer "Sign in to confirm you're not a bot", use `--cookies-navegador chrome` (ou o seu navegador). Se continuar, baixe o vídeo legalmente e use `--video-fonte arquivo.mp4`.
- **Legendas não aparecem:** o FFmpeg precisa de `libass` (as builds do winget, do brew e do apt já têm).
- **Erro no `--legendar-trechos` ou no `curadoria.py transcrever`:** `pip install faster-whisper`. O modelo é baixado na primeira vez; `--modelo-whisper tiny` é o mais leve.
- **O corte vertical veio com faixas pretas:** em 1080x1920 o padrão é `--enquadramento centro`. Se quiser as duas pessoas do podcast, use `--enquadramento dividido`. Para manter o 16:9 com faixas, use `--enquadramento padrao`.
- **Narração não é gerada:** o edge-tts precisa de internet. Confira a voz com `--listar-vozes`.
- **Letras quadradas ou faltando:** a fonte não tem a escrita. Use `--fonte` com uma fonte Noto do idioma.
- **Publicação recusada:** rode com `--verificar`, confira as permissões do app e se o token não expirou.

## Direitos autorais e termos de uso

Esta skill e os scripts são software livre (licença MIT). Isso **não** autoriza o uso de músicas, vídeos ou imagens de terceiros. Baixe, recorte e publique apenas conteúdo que você criou, que esteja em domínio público ou para o qual você tenha autorização, e respeite os termos do YouTube e de cada rede social (inclusive limites de automação e rótulos de conteúdo gerado por IA). O uso comercial pode exigir licença e, no Brasil, o recolhimento via ECAD quando houver obra musical. Isto não é aconselhamento jurídico.

## Licença

MIT — sinta-se à vontade para usar, adaptar e contribuir. Veja [LICENSE](LICENSE).

Copyright © 2026 Capitão Assumção ([assumcaonerd](https://github.com/assumcaonerd)).
