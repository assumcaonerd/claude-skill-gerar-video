**Languages:** [Português (Brasil)](README.md) · English · [Español](README.es.md)

# 🎬 `/gerar-video` skill for Claude Code

Turn any Markdown file (lesson plans, scripts, summaries, study notes) into a dynamic MP4 video with **Python**, **yt-dlp**, **FFmpeg** and **edge-tts**, **without burning tokens** on downloading or rendering. Narration defaults to Brazilian Portuguese and works in dozens of languages.

The skill only writes a local script. Your own computer downloads, cuts, narrates and assembles the video. Publishing to social networks is **optional**, done by you with a separate script and official APIs.

## How it works

1. The skill reads your `.md` and creates `video-output/gerar_video.py` and `video-output/requirements.txt` next to it.
2. You run the script in your terminal (**zero tokens** spent on rendering).
3. The script parses the script file, caches YouTube sources, builds text slides with narration and assembles `video_final.mp4` (H.264 + AAC).
4. Optionally, publish with `publicar.py` (YouTube, Instagram, Facebook, Threads, TikTok, X, LinkedIn, Pinterest).

## Script convention

| In the `.md` | In the video |
| --- | --- |
| YouTube link (`youtube.com`, `youtu.be`, `/shorts/`) | Source video (downloaded once, cached as `fonte.mp4`) |
| Timestamps `00:01:20-00:01:45` (or `1:20-1:45`) | A cut of that range, with original audio |
| Headings (`#`, `##`) and lists (`-`, `1.`) | On-screen text (centered on slides, bottom on cuts) |
| Paragraphs | edge-tts narration (on slides) |

See [`exemplo/roteiro-exemplo.md`](exemplo/roteiro-exemplo.md).

## Requirements

- [Claude Code](https://docs.anthropic.com/en/docs/claude-code)
- **Python 3.10+**
- **FFmpeg** (with `ffprobe`) on your `PATH`: Windows `winget install Gyan.FFmpeg`, macOS `brew install ffmpeg`, Debian/Ubuntu `sudo apt install ffmpeg`.

## Installing the skill

Global (Linux/macOS): `mkdir -p ~/.claude/commands && cp .claude/commands/gerar-video.md ~/.claude/commands/`

Global (Windows PowerShell):

```powershell
New-Item -ItemType Directory -Force -Path "$env:USERPROFILE\.claude\commands"
Copy-Item ".claude\commands\gerar-video.md" "$env:USERPROFILE\.claude\commands\"
```

Per project: keep the file at `.claude/commands/gerar-video.md` inside the project.

## Usage

```text
/gerar-video path/to/script.md en
```

Then run the commands it gives you:

```bash
cd path/to/video-output
python3 -m venv .venv && source .venv/bin/activate   # Windows: python -m venv .venv; .\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python gerar_video.py --idioma en
```

The scripts are also in [`scripts/`](scripts/) if you want to use them without Claude Code.

## `gerar_video.py` options

| Option | Default | Purpose |
| --- | --- | --- |
| `--idioma` | `pt` | Narration language: `pt`, `en`, `es`, `fr`, `it`, `de`, `ja`, `zh`, `ko`, `ar`, `hi`… or BCP-47 (`en-GB`, `es-ES`). `auto` detects with langdetect (falls back to pt-BR) |
| `--voz` | by language | Specific voice, e.g. `en-GB-RyanNeural` |
| `--listar-vozes [FILTER]` | — | List voices (e.g. `--listar-vozes en`) |
| `--fonte` | automatic | `.ttf/.otf/.ttc` font for on-screen text |
| `--resolucao` | `1920x1080` | `1080x1920` for Reels, Shorts and TikTok |
| `--video-fonte` | — | Use a local video instead of downloading from YouTube |
| `--somente-trechos` | off | Download only the timestamps (`yt-dlp --download-sections`) |
| `--forcar` | off | Ignore the cache |

Non-Latin scripts (Japanese, Chinese, Korean, Arabic, Hebrew, Hindi, Thai…) are detected and a matching font is searched on Windows, macOS and Linux. Use `--fonte` if none is found. Arabic, Hebrew and Indic scripts need an FFmpeg build with `libharfbuzz`/`libfribidi`.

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
