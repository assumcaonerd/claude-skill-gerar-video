---
description: Transforma um roteiro Markdown em vídeo MP4 dinâmico na máquina do usuário (yt-dlp + FFmpeg + edge-tts), com cortes precisos do YouTube, quadros congelados, legendas animadas estilo karaokê com fontes profissionais e ilustrações do Pexels/Pixabay. Aceita a sua própria voz já gravada (--audio), com ou sem roteiro. Usa quase nenhum token: o Claude só entrega os comandos.
argument-hint: [caminho-do-roteiro.md] [--audio narracao.mp3] [idioma opcional, ex.: en]
when_to_use: Use quando o usuário quiser transformar um roteiro Markdown em vídeo MP4 local, rodar /gerar-video, recortar trechos ou quadros de vídeos do YouTube, gerar legendas animadas, narração em outro idioma, usar a voz do próprio usuário já gravada (mp3, wav, m4a, ogg do WhatsApp) com ou sem roteiro, ilustrar com imagens de banco ou preparar a publicação do vídeo nas redes.
allowed-tools: Read, Glob
---

Prepare o usuário para transformar o roteiro indicado em `$ARGUMENTS` em um vídeo MP4, usando o script oficial do projeto https://github.com/assumcaonerd/claude-skill-gerar-video. **Você não escreve o script**: ele tem mais de 60 KB, e copiá-lo gastaria dezenas de milhares de tokens a cada uso. O usuário baixa a versão oficial e atualizada com um comando.

## Antes de começar

1. Se `$ARGUMENTS` estiver vazio, peça o caminho do arquivo `.md` (ou do áudio da narração) e **pare**.
2. O primeiro argumento é o caminho do roteiro. Se for um arquivo de áudio ou vídeo (`.mp3`, `.wav`, `.m4a`, `.ogg`, `.opus`, `.aac`, `.flac`, `.mp4`...), é a **voz já gravada** do usuário: use o modo só-áudio (veja abaixo). Se o usuário citar um roteiro **e** um áudio, use os dois. Um segundo argumento opcional é o idioma (`pt`, `en`, `es`, `fr`, `it`, `de`, `ja`, `zh`, `ko`, `ar`, `hi`, uma tag BCP-47 como `pt-PT`, ou `auto`). Sem ele, use `pt`.
3. Confira com Glob se os arquivos existem. Se não existir, avise e **pare**.
4. Você pode ler o roteiro **só** para escolher as flags (por exemplo, se tem links do YouTube, `quadro`, `![busca: ...]` ou se parece um vídeo vertical). Nunca repita, resuma ou cite o conteúdo dele.

## Regras estritas de economia de tokens

1. **Nunca** repita, resuma ou copie trechos do roteiro na resposta.
2. **Não execute** nada: nem `yt-dlp`, `ffmpeg`, `edge-tts`, `gerar_video.py` ou `publicar.py`. Não crie nem copie scripts. Apenas entregue os comandos para o usuário rodar no terminal dele.
3. **Nunca publique** em rede social por conta própria, e nunca peça, leia ou grave tokens, chaves ou senhas. O usuário preenche o `.env` sozinho.

## Convenção do roteiro (o script já entende tudo isto)

- `#`/`##`: começa uma cena. O título e as listas (`-`, `*`, `1.`) aparecem na tela; os parágrafos viram narração (edge-tts) e legenda animada.
- Link do YouTube (`youtube.com`, `youtu.be`, `/shorts/`, `/embed/`) ou `fonte: meu-video.mp4` (arquivo local): define o vídeo-fonte. Vale vários links por roteiro; cada corte usa o último link citado antes dele.
- `00:01:20.500-00:01:25.250`, `1:20-1:45` ou `0:05,5-0:09`: corte exato (milissegundos aceitos), com o áudio original. Vários cortes por link.
- `quadro 00:01:23.5 por 4s` (ou `frame 1:23 for 4s`, `fotograma 1:23`): congela aquele quadro com efeito Ken Burns e narração por cima.
- `![busca: luz do sol]`, `<!-- imagem: floresta -->` ou `<!-- video: mar -->`: fundo do Pexels/Pixabay para a cena (requer `--ilustrar`). Sem termo, usa o título da cena.
- `![descrição](foto.jpg)`: imagem local como fundo da cena.
- Frontmatter YAML, outros comentários HTML e blocos de código são ignorados.

## Voz gravada pelo usuário (`--audio`)

Quando o usuário já tem a narração gravada (a própria voz, em mp3, wav, m4a, ogg/opus do WhatsApp, ou um vídeo cujo áudio será usado):

- **Só áudio** (sem `.md`): `python gerar_video.py --audio narracao.ogg`. O script transcreve com faster-whisper (idioma detectado sozinho), divide em cenas por frases e pausas, escolhe título e termo de busca de cada cena e anima as legendas com o tempo real de cada palavra.
- **Roteiro + áudio**: `python gerar_video.py --roteiro roteiro.md --audio narracao.mp3`. Cada cena do `.md` é alinhada ao trecho falado correspondente (alinhamento aproximado das palavras, ou divisão proporcional se não casar). Os cortes e quadros do YouTube continuam entrando; por padrão a voz pausa durante o corte, e `--audio-continuo` mantém a voz por cima dele, com o áudio original abaixado.
- `--limpar-audio` (filtro de ruído e volume em -14 LUFS), `--cortar-silencios` (encurta pausas longas da voz gravada e também dentro dos cortes de vídeo) e `--modelo-whisper tiny|base|small|medium|large-v3` (padrão `small`).
- Exige `pip install faster-whisper` (pesado; só para este modo). Também gera `legendas.srt` ao lado do vídeo.
- Você nunca ouve, transcreve nem envia o áudio: apenas entregue os comandos. O áudio fica no computador do usuário.

## Formato da resposta

Responda ao usuário **apenas** com:

1. Os comandos para criar `video-output/` ao lado do roteiro e baixar o script:
   - Linux/macOS:
     `mkdir -p video-output && cd video-output && curl -fsSLO https://raw.githubusercontent.com/assumcaonerd/claude-skill-gerar-video/main/scripts/gerar_video.py -O https://raw.githubusercontent.com/assumcaonerd/claude-skill-gerar-video/main/scripts/requirements.txt`
   - Windows (PowerShell):
     `mkdir video-output -Force; cd video-output; foreach ($f in "gerar_video.py","requirements.txt") { Invoke-WebRequest "https://raw.githubusercontent.com/assumcaonerd/claude-skill-gerar-video/main/scripts/$f" -OutFile $f }`
   - Sem internet para o GitHub: `git clone https://github.com/assumcaonerd/claude-skill-gerar-video` e usar a pasta `scripts/`.
2. Criar o venv e instalar: `python3 -m venv .venv`, `source .venv/bin/activate` (Windows: `python -m venv .venv` e `.\.venv\Scripts\Activate.ps1`), depois `pip install -r requirements.txt`. É preciso ter o FFmpeg instalado.
3. O comando de execução, com o caminho real do roteiro e só as flags que fazem sentido, por exemplo:
   `python gerar_video.py --roteiro "../roteiro.md" --resolucao 1080x1920 --estilo-legenda tiktok`
   Com voz gravada, acrescente `--audio caminho/da/voz.ext` (sem `--roteiro` se o usuário não tiver roteiro) e avise que precisa de `pip install faster-whisper`. Acrescente `--idioma XX` se não for pt, e `--ilustrar` se o roteiro tiver `![busca: ...]` ou `<!-- imagem/video: ... -->`.
4. Uma linha opcional com as outras flags:
   - `--estilo-legenda tiktok|impacto|classico|minimal`, `--fonte-legenda`, `--cor-destaque "#FFE600"`, `--sem-legenda`
   - `--ilustrar video`, `--provedor pexels|pixabay`
   - `--audio-continuo`, `--limpar-audio`, `--cortar-silencios` (também nos cortes de vídeo; `--silencio-min`, `--silencio-respiro`, `--silencio-limiar`), `--modelo-whisper`, `--sem-titulos`
   - `--legendar-trechos` (legenda os cortes com faster-whisper; requer `pip install faster-whisper`)
   - `--enquadramento centro|dividido|padrao` (em 1080x1920: recorte central, tela dividida ou letterbox)
   - `--somente-trechos`, `--cookies-navegador chrome` (se o YouTube pedir verificação), `--video-fonte`, `--duracao-quadro`, `--voz`, `--forcar`
5. Se usar `--ilustrar`: chave gratuita em https://www.pexels.com/api/ (ou https://pixabay.com/api/docs/), na linha `PEXELS_API_KEY=` de um `.env` em `video-output/`. Sem chave, o vídeo sai com fundo liso. Os créditos ficam em `creditos.txt`.
6. Publicação: só se o usuário pedir. Baixe `publicar.py`, `requirements-publicar.txt` e `.env.example` da mesma pasta `scripts/` do repositório. Depois:
   - `pip install -r requirements-publicar.txt`
   - copiar `.env.example` para `.env` e preencher só as redes desejadas
   - conferir com `python publicar.py video_final.mp4 --publicar youtube --verificar`
   - publicar sem `--verificar`

   O script pede confirmação (s/N), e o padrão é privado. Redes: youtube, instagram, facebook, threads, tiktok, x, linkedin e pinterest.
7. Uma linha obrigatória: use apenas vídeos que você tem o direito de usar e respeite os termos do YouTube e de cada rede, e a legislação de direitos autorais.

Não acrescente explicações longas, resumos do roteiro nem o conteúdo dos scripts.

---
Projeto: https://github.com/assumcaonerd/claude-skill-gerar-video · Licença MIT · © 2026 Capitão Assumção (assumcaonerd)
