**Idiomas:** [Português (Brasil)](README.md) · [English](README.en.md) · Español

# 🎬 Skill `/gerar-video` para Claude Code

Convierte cualquier archivo Markdown (planes de clase, guiones, resúmenes o apuntes) en un video MP4 dinámico con **Python**, **yt-dlp**, **FFmpeg** y **edge-tts**, **sin gastar tokens** en la descarga ni en el renderizado. La narración sale por defecto en portugués de Brasil y funciona en decenas de idiomas.

La skill solo escribe un script local. Tu propia computadora descarga, recorta, narra y monta el video. Publicar en redes es **opcional**, lo haces tú con un script aparte y APIs oficiales.

## Cómo funciona

1. La skill lee tu `.md` y crea `video-output/gerar_video.py` y `video-output/requirements.txt` junto a él.
2. Ejecutas el script en tu terminal (**cero tokens** en el renderizado).
3. El script interpreta el guion, guarda en caché el video de YouTube, genera diapositivas con texto y narración, y arma `video_final.mp4` (H.264 + AAC).
4. Si quieres, publicas con `publicar.py` (YouTube, Instagram, Facebook, Threads, TikTok, X, LinkedIn, Pinterest).

## Convención del guion

| En el `.md` | En el video |
| --- | --- |
| Enlace de YouTube (`youtube.com`, `youtu.be`, `/shorts/`) | Video fuente (se descarga una vez, caché en `fonte.mp4`) |
| Tiempos `00:01:20-00:01:45` (o `1:20-1:45`) | Corte de ese tramo, con el audio original |
| Títulos (`#`, `##`) y listas (`-`, `1.`) | Texto en pantalla |
| Párrafos | Narración con edge-tts (en las diapositivas) |

Ejemplo completo en [`exemplo/roteiro-exemplo.md`](exemplo/roteiro-exemplo.md).

## Requisitos

- [Claude Code](https://docs.anthropic.com/en/docs/claude-code)
- **Python 3.10+**
- **FFmpeg** (con `ffprobe`) en el `PATH`: Windows `winget install Gyan.FFmpeg`, macOS `brew install ffmpeg`, Debian/Ubuntu `sudo apt install ffmpeg`.

## Instalación de la skill

Global (Linux/macOS): `mkdir -p ~/.claude/commands && cp .claude/commands/gerar-video.md ~/.claude/commands/`

Global (Windows PowerShell):

```powershell
New-Item -ItemType Directory -Force -Path "$env:USERPROFILE\.claude\commands"
Copy-Item ".claude\commands\gerar-video.md" "$env:USERPROFILE\.claude\commands\"
```

Por proyecto: deja el archivo en `.claude/commands/gerar-video.md` dentro del proyecto.

## Uso

```text
/gerar-video ruta/al/guion.md es
```

Luego ejecuta los comandos que te da:

```bash
cd ruta/al/video-output
python3 -m venv .venv && source .venv/bin/activate   # Windows: python -m venv .venv; .\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python gerar_video.py --idioma es
```

Los scripts también están en [`scripts/`](scripts/).

## Opciones de `gerar_video.py`

| Opción | Por defecto | Función |
| --- | --- | --- |
| `--idioma` | `pt` | Idioma de la narración: `pt`, `en`, `es`, `fr`, `it`, `de`, `ja`… o BCP-47 (`es-ES`, `es-AR`). `auto` detecta con langdetect (vuelve a pt-BR) |
| `--voz` | según el idioma | Voz concreta, p. ej. `es-ES-AlvaroNeural` |
| `--listar-vozes [FILTRO]` | — | Lista las voces (p. ej. `--listar-vozes es`) |
| `--fonte` | automática | Fuente `.ttf/.otf/.ttc` para el texto en pantalla |
| `--resolucao` | `1920x1080` | `1080x1920` para Reels, Shorts y TikTok |
| `--video-fonte` | — | Usa un video local en vez de descargarlo de YouTube |
| `--somente-trechos` | desactivado | Descarga solo los tramos (`yt-dlp --download-sections`) |
| `--forcar` | desactivado | Ignora la caché |

Las escrituras no latinas (japonés, chino, coreano, árabe, hebreo, hindi, tailandés…) se detectan y el script busca una fuente compatible en Windows, macOS y Linux. Si no la encuentra, usa `--fonte`.

## Publicación opcional (`publicar.py`)

Copia `scripts/publicar.py`, `scripts/requirements-publicar.txt` y `scripts/.env.example` a `video-output/`. Por defecto **no se publica nada**: sin `--publicar` no se sube nada, y el script muestra un resumen y pide confirmación (`s/N`) antes de enviar (`--sim` la omite).

```bash
pip install -r requirements-publicar.txt
cp .env.example .env
python publicar.py video_final.mp4 --publicar youtube,tiktok --titulo "Clase 1" --verificar
```

Opciones: `--privacidade private|unlisted|public` (por defecto `private`), `--agendar` (YouTube y Facebook), `--url-publica` (Threads; opcional en Instagram), `--link` (Pinterest), `--ia` (etiqueta de contenido sintético en YouTube y TikTok), `--verificar` (no envía nada). Las redes sin modo privado (Instagram, Threads, X, LinkedIn, Pinterest) exigen `--privacidade public`.

| Red | Cuenta y app | Credenciales en `.env` | Costo y aprobación |
| --- | --- | --- | --- |
| YouTube | Proyecto de Google Cloud con YouTube Data API v3 y cliente OAuth "App de escritorio" | `client_secret.json` (inicio de sesión en el navegador la primera vez) | Gratis dentro de la cuota diaria. Google cambió en 2026 las reglas de visibilidad para proyectos no verificados; si los videos quedan privados, solicita la auditoría |
| Instagram (Reels) | Cuenta profesional vinculada a una Página; app de Meta con `instagram_content_publish` | `INSTAGRAM_USER_ID`, `INSTAGRAM_ACCESS_TOKEN` | Gratis; App Review para terceros. Subida directa (reanudable) solo con Facebook Login; con Instagram Login se necesita `--url-publica` |
| Página de Facebook | Página y app de Meta con `pages_manage_posts`, `pages_read_engagement`, `publish_video` | `FACEBOOK_PAGE_ID`, `FACEBOOK_PAGE_ACCESS_TOKEN` | Gratis; App Review para terceros |
| Threads | App de Meta con `threads_basic`, `threads_content_publish` | `THREADS_USER_ID`, `THREADS_ACCESS_TOKEN` | Gratis; requiere URL pública del video |
| TikTok | App en TikTok for Developers con Content Posting API | `TIKTOK_ACCESS_TOKEN`, `TIKTOK_MODO` (`inbox`/`direct`) | Gratis. Sin auditoría solo `SELF_ONLY` (máx. 5 usuarios/día); publicar en público requiere la auditoría |
| X | App en el X Developer Console, OAuth 2.0 (`tweet.write`, `media.write`) | `X_USER_ACCESS_TOKEN` | **De pago** (créditos pay-per-use) |
| LinkedIn | App con "Share on LinkedIn" (perfil) o Community Management API (Página) | `LINKEDIN_ACCESS_TOKEN`, `LINKEDIN_AUTHOR_URN` | Gratis; la API de Páginas requiere aprobación |
| Pinterest | Cuenta Business; app con `pins:write`, `boards:read` | `PINTEREST_ACCESS_TOKEN`, `PINTEREST_BOARD_ID` | Gratis; el acceso de producción requiere aprobación (sandbox para pruebas) |
| Kwai | — | — | No tiene API pública de publicación |

`publicar.py` no ejecuta el OAuth de estas redes (salvo YouTube): genera el token en el panel de desarrolladores de cada una y pégalo en `.env`. Nunca subas `.env`, `token*.json` ni `client_secret*.json` (ya están en `.gitignore`).

## Derechos de autor y términos de uso

La skill y los scripts son software libre (MIT). Eso **no** te da derechos sobre música, videos o imágenes de terceros. Descarga, recorta y publica solo contenido propio, de dominio público o con licencia, y respeta los términos de YouTube y de cada red (incluidos los límites de automatización y las etiquetas de contenido generado por IA). No es asesoría legal.

## Licencia

MIT. Ver [LICENSE](LICENSE). Copyright © 2026 Capitão Assumção ([assumcaonerd](https://github.com/assumcaonerd)).
