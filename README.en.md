**Languages:** [Português (Brasil)](README.md) · English · [Español](README.es.md)

# 🎬 `/gerar-video` skill for Claude Code

Turn any Markdown file (lesson plans, scripts, summaries, study notes) into a dynamic MP4 video with **Python**, **yt-dlp**, **FFmpeg** and **edge-tts**, **without spending tokens** on downloading or rendering. Narration defaults to Brazilian Portuguese and works in dozens of languages.

**New in v2:**
- ✂️ **Exact YouTube cuts** with millisecond precision, several clips per link and several links per script.
- 🖼️ **Freeze frames:** `frame 00:01:23.5` becomes a still with a Ken Burns effect and narration on top.
- 💬 **Animated karaoke-style captions** (the spoken word is highlighted and pops), in professional fonts: Poppins, Montserrat, Anton, Bebas Neue.
- 🌄 **Automatic illustrations** from free Pexels or Pixabay photos and videos, with a gentle zoom and credits.
- 🎙️ **Captions on clips** (optional), transcribed on your computer with faster-whisper.
- 🗣️ **Use your own voice:** supply narration you already recorded (mp3, wav, m4a, WhatsApp ogg…), with or without a script, and get scenes, illustrations and captions synced to your speech.
- 🎥 **Clips from lives and podcasts:** the `/extrair-cortes` skill transcribes a long video, suggests the best moments and renders vertical cuts with captions.
- 📱 **9:16 framing:** `--enquadramento centro` (center crop, default) or `dividido` (two people stacked) when turning a 16:9 source into Reels/Shorts/TikTok.

## How it works

1. In Claude Code, `/gerar-video script.md` replies **only with the commands** to download the official script ([`scripts/gerar_video.py`](scripts/gerar_video.py)) and run it. Claude doesn't rewrite the script, so almost no tokens are used.
2. You run the script in your terminal. It reads the script file, downloads and trims the videos, narrates the text, builds the animated captions and illustrations, and assembles `video_final.mp4` (H.264 + AAC), all on your computer.
3. Optionally, publish with `publicar.py` (YouTube, Instagram, Facebook, Threads, TikTok, X, LinkedIn, Pinterest).

## Script convention

| In the `.md` | In the video |
| --- | --- |
| `#` / `##` headings and lists (`-`, `1.`) | Start a scene; the text appears on screen |
| Paragraphs | Narration (edge-tts) with animated captions |
| YouTube link (`youtube.com`, `youtu.be`, `/shorts/`) or `fonte: my-video.mp4` | Source video. There can be several; each cut uses the last one mentioned before it |
| `00:01:20.500-00:01:25.250`, `1:20-1:45` | Exact cut of that range, with the original audio. Milliseconds and multiple cuts per link are supported |
| `frame 1:23.5 for 4s` · `quadro 00:01:23.5 por 4s` | Freezes that frame with Ken Burns; the scene's narration plays over it |
| `![busca: sunlight]` · `<!-- imagem: forest -->` · `<!-- video: ocean -->` | Pexels/Pixabay background for the scene (with `--ilustrar`). Without a term, the heading is used |
| `![description](photo.jpg)` | Local image as the scene background |

YAML frontmatter, other HTML comments and code blocks are ignored. Full example: [`exemplo/roteiro-exemplo.md`](exemplo/roteiro-exemplo.md).

```markdown
# Photosynthesis in one minute
<!-- imagem: rainforest -->

Photosynthesis turns light, water and carbon dioxide into energy and oxygen.

## See it in action
https://www.youtube.com/watch?v=YOUR_VIDEO_A
00:01:20.500-00:01:25.250
00:02:03-00:02:07.8

## A frame to look at
frame 00:01:23.5 for 4s

Notice the leaf detail at this moment.
```

## Requirements

- [Claude Code](https://docs.anthropic.com/en/docs/claude-code) (or run the scripts directly, without Claude)
- **Python 3.10+**
- **FFmpeg** (with `ffprobe`) on your `PATH`. Common builds include `libass`, which the animated captions need. Windows: `winget install Gyan.FFmpeg` · macOS: `brew install ffmpeg` · Debian/Ubuntu: `sudo apt install ffmpeg`

## Installing the skill

```bash
# Linux / macOS
mkdir -p ~/.claude/commands && cp .claude/commands/*.md ~/.claude/commands/
```

```powershell
# Windows (PowerShell)
New-Item -ItemType Directory -Force -Path "$env:USERPROFILE\.claude\commands"
Copy-Item ".claude\commands\*.md" "$env:USERPROFILE\.claude\commands\"
```

To use it in a single project, keep the files in `.claude/commands/` inside that project (`/gerar-video` and `/extrair-cortes`).

## Usage

```text
/gerar-video path/to/script.md en
```

The skill replies only with the commands. In short (Linux/macOS):

```bash
mkdir -p video-output && cd video-output
curl -fsSLO https://raw.githubusercontent.com/assumcaonerd/claude-skill-gerar-video/main/scripts/gerar_video.py \
     -O https://raw.githubusercontent.com/assumcaonerd/claude-skill-gerar-video/main/scripts/requirements.txt
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python gerar_video.py --roteiro ../script.md --idioma en --resolucao 1080x1920
```

On Windows, download the files with `foreach ($f in "gerar_video.py","requirements.txt") { Invoke-WebRequest "https://raw.githubusercontent.com/assumcaonerd/claude-skill-gerar-video/main/scripts/$f" -OutFile $f }` and activate the venv with `.\.venv\Scripts\Activate.ps1`. Without `--roteiro`, the script uses the only `.md` in the folder above `video-output/`.

## `gerar_video.py` options

| Option | Default | What it does |
| --- | --- | --- |
| `--roteiro` | the `.md` one folder up | Script file path |
| `--idioma` | `pt` (with `--audio`: detected from speech) | Narration language (`en`, `es`, `fr`, `ja`…, a BCP-47 tag such as `en-GB`, or `auto`) |
| `--voz` | per language | A specific voice, e.g. `en-US-JennyNeural` |
| `--listar-vozes [FILTER]` | — | List voices |
| `--resolucao` | `1920x1080` | `1080x1920` for Reels, Shorts and TikTok |
| `--enquadramento` | `centro` | On a vertical frame with a 16:9 source: `centro` center-crops; `dividido` stacks the left and right halves (two-person podcast); `padrao` letterboxes |
| `--estilo-legenda` | `tiktok` | Caption style: `tiktok`, `impacto`, `classico`, `minimal` |
| `--fonte-legenda` | from the style | `poppins`, `poppins-semibold`, `montserrat`, `anton`, `bebas`, or a `.ttf/.otf` file |
| `--cor-destaque` | from the style | Colour of the spoken word, e.g. `"#FFE600"` |
| `--sem-legenda` | off | No captions |
| `--legendar-trechos` | off | Also caption the clips by transcribing them with faster-whisper (`pip install faster-whisper`) |
| `--modelo-whisper` | `small` | `tiny`, `base`, `small`, `medium`, `large-v3` |
| `--audio` | — | **Your recorded voice** (mp3, wav, m4a, ogg/opus, or a video whose audio is used). With `--roteiro`, scenes are aligned to the audio; without it, scenes are built automatically. Needs faster-whisper |
| `--audio-continuo` | off | The voice keeps playing over YouTube cuts (original audio ducked). Without it, the voice pauses during the cut |
| `--limpar-audio` | off | Noise reduction (high-pass + `afftdn`) and loudness normalisation to -14 LUFS |
| `--cortar-silencios` | off | Shorten long silences in recorded narration (`--audio`) and also **inside video cuts** (picture and sound together). Default on cuts: pauses longer than 0.6 s, leaving 0.15 s of padding |
| `--silencio-min` | `0.6` | Minimum silence length (s) to remove from video cuts |
| `--silencio-respiro` | `0.15` | Seconds of silence kept at the start and end of each removed pause |
| `--silencio-limiar` | `-35` | `silencedetect` threshold in dB on cuts. In a noisy room, try `-30` or `-25` |
| `--sem-titulos` | off | In audio-only mode, hide the automatic scene titles |
| `--ilustrar [imagem\|video]` | off | Pexels/Pixabay backgrounds for narrated scenes |
| `--provedor` | `auto` | `pexels`, `pixabay` or `auto` |
| `--fonte` | automatic | Font for on-screen headings |
| `--video-fonte` | — | Local video for the cuts instead of YouTube |
| `--somente-trechos` | off | Download only the clips (`--download-sections --force-keyframes-at-cuts`) |
| `--cookies-navegador` | — | Use your browser cookies (`chrome`, `firefox`, `edge`…) when YouTube asks you to sign in |
| `--duracao-quadro` | `4` | Default seconds for each `frame` without `for Ns` |
| `--forcar` | off | Ignore the cache |

**Caption styles.** Captions are synced word by word with the narration (using edge-tts word timings) and rendered by FFmpeg's `libass`. `tiktok`: Poppins ExtraBold, upper case, 3 words at a time, yellow highlight. `impacto`: Anton, 2 big words, cyan. `classico`: Poppins SemiBold on a dark band. `minimal`: Montserrat with a thin outline. The fonts come from Google Fonts under the SIL Open Font License; the script downloads them to `fontes/` on first run, along with their licence text. On vertical videos, captions sit above the TikTok/Reels button area.

**Illustrations.** Get a free key at [pexels.com/api](https://www.pexels.com/api/) (or [pixabay.com/api/docs](https://pixabay.com/api/docs/)) and put it in a `.env` file in `video-output/` as `PEXELS_API_KEY=...` (see [`scripts/.env.example`](scripts/.env.example)). Then run with `--ilustrar` (photos) or `--ilustrar video` (clips). Files are cached in `video-output/ilustracoes/` and author credits go to `video-output/creditos.txt`. Without a key, you get a plain background and a warning.

**Troubleshooting.**
- *YouTube says "Sign in to confirm you're not a bot":* run `pip install -U yt-dlp` and add `--cookies-navegador chrome`. Or download the video legally and use `--video-fonte file.mp4`.
- *Captions are missing:* your FFmpeg needs `libass`.
- *Glyphs are missing:* use `--fonte` with a Noto font for that language.

## Clips from lives and podcasts (`/extrair-cortes`)

To turn a long live or podcast into vertical clips (Reels, Shorts, TikTok) with animated captions, use the `/extrair-cortes` skill ([`.claude/commands/extrair-cortes.md`](.claude/commands/extrair-cortes.md)) or run the scripts directly.

1. Transcribe the source. `curadoria.py` first tries YouTube captions; if there are none, or if the source is a local file, it uses faster-whisper (`pip install faster-whisper`):

```bash
python scripts/curadoria.py transcrever --fonte "URL_OR_FILE" --saida cortes-trabalho
```

This writes `cortes-trabalho/transcricao_compacta.txt` (what Claude reads) and `transcricao.json`.

2. In Claude Code, `/extrair-cortes URL_OR_FILE` reads the compact transcript, suggests 3 to 5 clips (a hook in the first 3 seconds, 45s to 2m30s) and **waits for your approval**, including whether framing should be `centro` or `dividido`.
3. Save the approved clips as `cortes-trabalho/aprovados.json` (see [`exemplo/aprovados-exemplo.json`](exemplo/aprovados-exemplo.json)) and generate one script per clip:

```bash
python scripts/curadoria.py gerar-mds --fonte "URL_OR_FILE" --cortes-json cortes-trabalho/aprovados.json --saida cortes-trabalho
```

Each `corte_01.md`, `corte_02.md`… is already in the format `gerar_video.py` expects (a heading, `fonte:` or a URL, and the `start-end` range). The clip's transcript is only an HTML comment, so it does not become TTS narration.

4. Render each script at 9:16, captioning the original speech and, on YouTube, downloading only that range:

```bash
python scripts/gerar_video.py --roteiro cortes-trabalho/corte_01.md --resolucao 1080x1920 --enquadramento centro --legendar-trechos --estilo-legenda tiktok --somente-trechos --cortar-silencios
```

The MP4 is written to `cortes-trabalho/video-output/video_final.mp4`. Copy or rename it before rendering the next clip, or it will be overwritten. `--legendar-trechos` transcribes the original audio (after pause removal, if you used `--cortar-silencios`) and animates the captions; `--somente-trechos` makes yt-dlp download only the range. Quote paths that contain spaces, emoji or brackets.

## Use your own voice

Already recorded the narration? Pass the audio instead of the synthetic voice. It works with mp3, wav, m4a, ogg/opus (WhatsApp voice notes) and even a video file (only its audio is used). Transcription runs **on your computer** with [faster-whisper](https://github.com/SYSTRAN/faster-whisper); the audio never leaves your machine. Install once: `pip install faster-whisper`. The model downloads on first use (the default `small` is about 500 MB; use `--modelo-whisper tiny` or `base` for lighter, `medium`/`large-v3` for more accuracy).

**1. Audio only, no script:**

```bash
python gerar_video.py --audio my-voice.ogg --resolucao 1080x1920 --ilustrar
```

The language is detected from the speech. The script transcribes with per-word timestamps, splits the speech into scenes by sentences and pauses (about 6 seconds each), picks a short title and search keywords for each scene (illustrations need `--ilustrar` and a Pexels/Pixabay key) and animates the captions, keeping the punctuation from the transcription.

**2. Script and audio:**

```bash
python gerar_video.py --roteiro script.md --audio my-voice.mp3 --resolucao 1080x1920
```

Each scene of the `.md` is aligned to the matching spoken part: the script compares the words of the script with the transcript, and if almost nothing matches it splits the audio in proportion to each scene's length. You don't have to read the text word for word. Titles and lists appear while the matching part is spoken; a title with no speech (for example `## Summary` with a list you never read) becomes a short extra slide. YouTube cuts and frames are still inserted in script order. By default **your voice pauses during the cut** and continues afterwards; with `--audio-continuo` it keeps talking over the cut while the original audio is ducked. See [`exemplo/roteiro-com-audio.md`](exemplo/roteiro-com-audio.md).

**Audio cleanup (optional):** `--limpar-audio` (denoise and even loudness at -14 LUFS) and `--cortar-silencios` (shorten long pauses in the recording, and also inside video cuts, keeping picture and captions in sync).

In both modes the animated captions follow your voice word by word, and the script writes `video-output/legendas.srt` next to the video (also for synthetic-voice videos). If `faster-whisper` is missing, the script tells you the install command.

Limits: the transcript may misspell names and technical terms (caption text comes from it, not from your script), and alignment is approximate.

## Optional publishing (`publicar.py`)

Copy `scripts/publicar.py`, `scripts/requirements-publicar.txt` and `scripts/.env.example` into `video-output/`. Default is **no publishing**: nothing is uploaded without `--publicar`, and the script prints a summary and asks for confirmation (`s/N`) first (`--sim` skips it).

```bash
pip install -r requirements-publicar.txt
cp .env.example .env
python publicar.py video_final.mp4 --publicar youtube,tiktok --titulo "Lesson 1" --verificar
```

Options: `--privacidade private|unlisted|public` (default `private`), `--agendar` (YouTube and Facebook), `--url-publica` (Threads; optional for Instagram), `--link` (Pinterest), `--ia` (synthetic-content label on YouTube and TikTok), `--verificar` (sends nothing). Networks without a private mode (Instagram, Threads, X, LinkedIn, Pinterest) require `--privacidade public`.

| Network | Account and app | `.env` credentials | Cost and approval |
| --- | --- | --- | --- |
| YouTube | Google Cloud project with YouTube Data API v3 and a "Desktop app" OAuth client | `client_secret.json` (browser login the first time) | Free within the daily quota. Google changed visibility rules for unverified projects in 2026; if uploads stay private, request the compliance audit |
| Instagram (Reels) | Professional account linked to a Page; Meta app with `instagram_content_publish` | `INSTAGRAM_USER_ID`, `INSTAGRAM_ACCESS_TOKEN` | Free; App Review for third-party use. Direct (resumable) upload only with Facebook Login; Instagram Login needs `--url-publica` |
| Facebook Page | Page and Meta app with `pages_manage_posts`, `pages_read_engagement`, `publish_video` | `FACEBOOK_PAGE_ID`, `FACEBOOK_PAGE_ACCESS_TOKEN` | Free; App Review for third-party use. Vertical → Reel, horizontal → Page video |
| Threads | Meta app with `threads_basic`, `threads_content_publish` | `THREADS_USER_ID`, `THREADS_ACCESS_TOKEN` | Free; needs a public video URL |
| TikTok | TikTok for Developers app with Content Posting API | `TIKTOK_ACCESS_TOKEN`, `TIKTOK_MODO` (`inbox`/`direct`) | Free. Unaudited apps can only post `SELF_ONLY` (max 5 users/day); public posting needs the app audit |
| X | X Developer Console app, OAuth 2.0 (`tweet.write`, `media.write`) | `X_USER_ACCESS_TOKEN` | **Paid** (pay-per-use credits) |
| LinkedIn | LinkedIn app with "Share on LinkedIn" (member) or Community Management API (Page) | `LINKEDIN_ACCESS_TOKEN`, `LINKEDIN_AUTHOR_URN` | Free; Page API needs approval |
| Pinterest | Business account; app with `pins:write`, `boards:read` | `PINTEREST_ACCESS_TOKEN`, `PINTEREST_BOARD_ID` | Free; production access needs approval (sandbox for testing) |
| Kwai | — | — | No public posting API |

`publicar.py` does not run these networks' OAuth flows (except YouTube): generate the token in each developer dashboard and paste it into `.env`. Never commit `.env`, `token*.json` or `client_secret*.json` (already in `.gitignore`).

## Copyright and terms of use

The skill and scripts are free software (MIT). That does **not** grant rights to third-party music, videos or images. Only download, cut and publish content you created, that is in the public domain, or that you are licensed to use, and follow YouTube's and each network's terms (including automation limits and AI-content labels). Not legal advice.

## License

MIT. See [LICENSE](LICENSE). Copyright © 2026 Capitão Assumção ([assumcaonerd](https://github.com/assumcaonerd)).
