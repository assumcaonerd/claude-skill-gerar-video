**Idiomas:** [Português (Brasil)](README.md) · [English](README.en.md) · Español

# 🎬 Skill `/gerar-video` para Claude Code

Convierte cualquier archivo Markdown (planes de clase, guiones, resúmenes, apuntes) en un video MP4 dinámico con **Python**, **yt-dlp**, **FFmpeg** y **edge-tts**, **sin gastar tokens** en la descarga ni en el renderizado. La narración sale por defecto en portugués de Brasil y funciona en decenas de idiomas.

**Novedades de la v2:**
- ✂️ **Cortes exactos** de YouTube, con precisión de milisegundos, varios tramos por enlace y varios enlaces por guion.
- 🖼️ **Fotograma congelado:** `fotograma 00:01:23.5` se convierte en una imagen con efecto Ken Burns y la narración encima.
- 💬 **Subtítulos animados estilo karaoke** (la palabra que se dice se resalta y "salta"), con fuentes profesionales: Poppins, Montserrat, Anton, Bebas Neue.
- 🌄 **Ilustraciones automáticas** con fotos y videos gratuitos de Pexels o Pixabay, con zoom suave y créditos.
- 🎙️ **Subtítulos en los cortes** (opcional), transcritos en tu computadora con faster-whisper.
- 🗣️ **Usa tu propia voz:** entrega la narración ya grabada (mp3, wav, m4a, ogg de WhatsApp…), con o sin guion, y el video sale con escenas, ilustraciones y subtítulos sincronizados con tu voz.
- 🎥 **Cortes de lives y podcasts:** la skill `/extrair-cortes` transcribe el video largo, sugiere los mejores momentos y genera cortes verticales con subtítulos.
- 📱 **Encuadre 9:16:** `--enquadramento centro` (recorte central, predeterminado) o `dividido` (dos personas apiladas) al pasar de 16:9 a Reels/Shorts/TikTok.

## Cómo funciona

1. En Claude Code, `/gerar-video guion.md` responde **solo con los comandos** para descargar el script oficial ([`scripts/gerar_video.py`](scripts/gerar_video.py)) y ejecutarlo. Claude no reescribe el script, así que casi no gasta tokens.
2. Ejecutas el script en tu terminal. Lee el guion, descarga y recorta los videos, narra los textos, crea los subtítulos animados y las ilustraciones y arma `video_final.mp4` (H.264 + AAC), todo en tu computadora.
3. Si quieres, publica con `publicar.py` (YouTube, Instagram, Facebook, Threads, TikTok, X, LinkedIn, Pinterest).

## Convención del guion

| En el `.md` | En el video |
| --- | --- |
| `#` / `##` (títulos) y listas (`-`, `1.`) | Empiezan una escena; el texto aparece en pantalla |
| Párrafos | Narración (edge-tts) con subtítulos animados |
| Enlace de YouTube (`youtube.com`, `youtu.be`, `/shorts/`) o `fonte: mi-video.mp4` | Video fuente. Puede haber varios; cada corte usa el último mencionado antes de él |
| `00:01:20.500-00:01:25.250`, `1:20-1:45` | Corte exacto de ese tramo, con el audio original. Acepta milisegundos y varios cortes por enlace |
| `fotograma 1:23.5 durante 4s` · `quadro 00:01:23.5 por 4s` | Congela ese fotograma con Ken Burns; la narración de la escena suena encima |
| `![busca: luz del sol]` · `<!-- imagem: bosque -->` · `<!-- video: mar -->` | Fondo de Pexels/Pixabay para la escena (con `--ilustrar`). Sin término, usa el título |
| `![descripción](foto.jpg)` | Imagen local como fondo de la escena |

Se ignoran el frontmatter YAML, otros comentarios HTML y los bloques de código. Ejemplo completo: [`exemplo/roteiro-exemplo.md`](exemplo/roteiro-exemplo.md).

```markdown
# La fotosíntesis en un minuto
<!-- imagem: selva tropical -->

La fotosíntesis transforma luz, agua y dióxido de carbono en energía y oxígeno.

## Míralo en acción
https://www.youtube.com/watch?v=TU_VIDEO_A
00:01:20.500-00:01:25.250
00:02:03-00:02:07.8

## Un fotograma para observar
fotograma 00:01:23.5 durante 4s

Fíjate en el detalle de la hoja en este momento.
```

## Requisitos

- [Claude Code](https://docs.anthropic.com/en/docs/claude-code) (o usa los scripts directamente, sin Claude)
- **Python 3.10+**
- **FFmpeg** (con `ffprobe`) en el `PATH`. Las versiones habituales incluyen `libass`, que los subtítulos animados necesitan. Windows: `winget install Gyan.FFmpeg` · macOS: `brew install ffmpeg` · Debian/Ubuntu: `sudo apt install ffmpeg`

## Instalación de la skill

```bash
# Linux / macOS
mkdir -p ~/.claude/commands && cp .claude/commands/*.md ~/.claude/commands/
```

```powershell
# Windows (PowerShell)
New-Item -ItemType Directory -Force -Path "$env:USERPROFILE\.claude\commands"
Copy-Item ".claude\commands\*.md" "$env:USERPROFILE\.claude\commands\"
```

Para usarla solo en un proyecto, deja los archivos en `.claude/commands/` dentro de ese proyecto (`/gerar-video` y `/extrair-cortes`).

## Uso

```text
/gerar-video ruta/al/guion.md es
```

La skill responde solo con los comandos. En resumen (Linux/macOS):

```bash
mkdir -p video-output && cd video-output
curl -fsSLO https://raw.githubusercontent.com/assumcaonerd/claude-skill-gerar-video/main/scripts/gerar_video.py \
     -O https://raw.githubusercontent.com/assumcaonerd/claude-skill-gerar-video/main/scripts/requirements.txt
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python gerar_video.py --roteiro ../guion.md --idioma es --resolucao 1080x1920
```

En Windows, descarga los archivos con `foreach ($f in "gerar_video.py","requirements.txt") { Invoke-WebRequest "https://raw.githubusercontent.com/assumcaonerd/claude-skill-gerar-video/main/scripts/$f" -OutFile $f }` y activa el venv con `.\.venv\Scripts\Activate.ps1`. Sin `--roteiro`, el script usa el único `.md` de la carpeta que está encima de `video-output/`.

## Opciones de `gerar_video.py`

| Opción | Por defecto | Qué hace |
| --- | --- | --- |
| `--roteiro` | el `.md` de la carpeta superior | Ruta del guion |
| `--idioma` | `pt` (con `--audio`: detectado en el habla) | Idioma de la narración (`es`, `en`, `fr`, `ja`…, una etiqueta BCP-47 como `es-ES`, o `auto`) |
| `--voz` | según el idioma | Voz concreta, p. ej. `es-ES-ElviraNeural` |
| `--listar-vozes [FILTRO]` | — | Lista las voces |
| `--resolucao` | `1920x1080` | `1080x1920` para Reels, Shorts y TikTok |
| `--enquadramento` | `centro` | En un encuadre vertical con fuente 16:9: `centro` recorta la franja central; `dividido` apila las dos mitades (podcast con 2 personas); `padrao` solo reduce y añade bandas (letterbox) |
| `--estilo-legenda` | `tiktok` | Estilo: `tiktok`, `impacto`, `classico`, `minimal` |
| `--fonte-legenda` | del estilo | `poppins`, `poppins-semibold`, `montserrat`, `anton`, `bebas` o un archivo `.ttf/.otf` |
| `--cor-destaque` | del estilo | Color de la palabra que se dice, p. ej. `"#FFE600"` |
| `--sem-legenda` | desactivado | Sin subtítulos |
| `--legendar-trechos` | desactivado | Subtitula también los cortes, transcribiéndolos con faster-whisper (`pip install faster-whisper`) |
| `--modelo-whisper` | `small` | `tiny`, `base`, `small`, `medium`, `large-v3` |
| `--audio` | — | **Tu voz ya grabada** (mp3, wav, m4a, ogg/opus o un video, usando su audio). Con `--roteiro`, alinea las escenas al audio; sin él, crea las escenas solo. Requiere faster-whisper |
| `--audio-continuo` | desactivado | La voz sigue sobre los cortes de YouTube (audio original atenuado). Sin la opción, la voz hace una pausa durante el corte |
| `--limpar-audio` | desactivado | Reduce el ruido (paso alto + `afftdn`) y normaliza a -14 LUFS |
| `--cortar-silencios` | desactivado | Acorta los silencios largos de la narración grabada (`--audio`) y también **dentro de los cortes de video** (imagen y audio al mismo ritmo). En los cortes, por defecto: pausas de más de 0,6 s, dejando 0,15 s de respiro |
| `--silencio-min` | `0.6` | Duración mínima (s) de un silencio para recortarlo en los tramos de video |
| `--silencio-respiro` | `0.15` | Segundos de silencio que se conservan al inicio y al final de cada pausa |
| `--silencio-limiar` | `-35` | Umbral en dB de `silencedetect` en los cortes. En un ambiente ruidoso, prueba `-30` o `-25` |
| `--sem-titulos` | desactivado | En el modo solo audio, no muestra el título automático de cada escena |
| `--ilustrar [imagem\|video]` | desactivado | Fondos de Pexels/Pixabay en las escenas narradas |
| `--provedor` | `auto` | `pexels`, `pixabay` o `auto` |
| `--fonte` | automática | Fuente de los títulos en pantalla |
| `--video-fonte` | — | Video local para los cortes en lugar de YouTube |
| `--somente-trechos` | desactivado | Descarga solo los tramos (`--download-sections --force-keyframes-at-cuts`) |
| `--cookies-navegador` | — | Usa las cookies de tu navegador (`chrome`, `firefox`, `edge`…) cuando YouTube pide verificación |
| `--duracao-quadro` | `4` | Segundos por defecto de cada `fotograma` sin `durante Ns` |
| `--forcar` | desactivado | Ignora la caché |

**Estilos de subtítulos.** Los subtítulos se sincronizan palabra por palabra con la narración (usando los tiempos de cada palabra que da edge-tts) y los dibuja el `libass` de FFmpeg. `tiktok`: Poppins ExtraBold, mayúsculas, 3 palabras a la vez, resaltado amarillo. `impacto`: Anton, 2 palabras grandes, cian. `classico`: Poppins SemiBold sobre una franja oscura. `minimal`: Montserrat con contorno fino. Las fuentes vienen de Google Fonts con la licencia SIL Open Font License; el script las descarga en `fontes/` la primera vez, junto con el texto de la licencia. En los videos verticales, los subtítulos quedan por encima de los botones de TikTok/Reels.

**Ilustraciones.** Consigue una clave gratuita en [pexels.com/api](https://www.pexels.com/api/) (o en [pixabay.com/api/docs](https://pixabay.com/api/docs/)) y ponla en un archivo `.env` dentro de `video-output/` como `PEXELS_API_KEY=...` (ver [`scripts/.env.example`](scripts/.env.example)). Ejecuta con `--ilustrar` (fotos) o `--ilustrar video` (clips). Los archivos se guardan en caché en `video-output/ilustracoes/`, y los créditos de los autores van a `video-output/creditos.txt`. Sin clave, sale un fondo liso con un aviso.

**Solución de problemas.**
- *YouTube dice "Sign in to confirm you're not a bot":* ejecuta `pip install -U yt-dlp` y añade `--cookies-navegador chrome`. O descarga el video legalmente y usa `--video-fonte archivo.mp4`.
- *No aparecen los subtítulos:* tu FFmpeg necesita `libass`.
- *Faltan caracteres:* usa `--fonte` con una fuente Noto de ese idioma.

## Cortes de lives y podcasts (`/extrair-cortes`)

Para convertir una live o un podcast largo en cortes verticales (Reels, Shorts, TikTok) con subtítulos animados, usa la skill `/extrair-cortes` ([`.claude/commands/extrair-cortes.md`](.claude/commands/extrair-cortes.md)) o ejecuta los scripts directamente.

1. Transcribe la fuente. `curadoria.py` intenta primero los subtítulos de YouTube; si no hay, o si la fuente es un archivo local, usa faster-whisper (`pip install faster-whisper`):

```bash
python scripts/curadoria.py transcrever --fonte "URL_O_ARCHIVO" --saida cortes-trabalho
```

Esto genera `cortes-trabalho/transcricao_compacta.txt` (lo que lee Claude) y `transcricao.json`.

2. En Claude Code, `/extrair-cortes URL_O_ARCHIVO` lee la transcripción compacta, sugiere de 3 a 5 tramos (gancho en los primeros 3 segundos, 45s a 2min30s) y **espera tu aprobación**, incluido si el encuadre es `centro` o `dividido`.
3. Guarda los cortes aprobados en `cortes-trabalho/aprovados.json` (véase [`exemplo/aprovados-exemplo.json`](exemplo/aprovados-exemplo.json)) y genera un guion por corte:

```bash
python scripts/curadoria.py gerar-mds --fonte "URL_O_ARCHIVO" --cortes-json cortes-trabalho/aprovados.json --saida cortes-trabalho
```

Cada `corte_01.md`, `corte_02.md`… ya está en el formato que espera `gerar_video.py` (título, `fonte:` o URL, y el intervalo `inicio-fin`). La transcripción del tramo va solo en un comentario HTML, para que no se convierta en narración TTS.

4. Renderiza cada guion en 9:16, con subtítulos en el audio original y, en YouTube, descargando solo el tramo:

```bash
python scripts/gerar_video.py --roteiro cortes-trabalho/corte_01.md --resolucao 1080x1920 --enquadramento centro --legendar-trechos --estilo-legenda tiktok --somente-trechos --cortar-silencios
```

El MP4 sale en `cortes-trabalho/video-output/video_final.mp4`. Cópialo o cámbiale el nombre antes de renderizar el siguiente corte, o se sobrescribirá. `--legendar-trechos` transcribe el audio original (después de quitar las pausas, si usaste `--cortar-silencios`) y anima los subtítulos; `--somente-trechos` hace que yt-dlp descargue solo el intervalo. Pon entre comillas las rutas con espacios, emoji o corchetes.

## Usa tu propia voz

¿Ya grabaste la narración? Entrega el audio en lugar de la voz sintética. Funciona con mp3, wav, m4a, ogg/opus (los audios de WhatsApp) e incluso con un video (solo se usa su audio). La transcripción se hace **en tu computadora** con [faster-whisper](https://github.com/SYSTRAN/faster-whisper); el audio no sale de tu equipo. Instala una vez: `pip install faster-whisper`. El modelo se descarga la primera vez (el `small`, por defecto, ronda los 500 MB; usa `--modelo-whisper tiny` o `base` para algo más ligero, `medium`/`large-v3` para más precisión).

**1. Solo el audio, sin guion:**

```bash
python gerar_video.py --audio mi-voz.ogg --resolucao 1080x1920 --ilustrar
```

El idioma se detecta en el habla. El script transcribe con el tiempo de cada palabra, divide en escenas por frases y pausas (unos 6 segundos cada una), elige para cada escena un título corto y palabras clave para buscar la ilustración (con `--ilustrar` y una clave de Pexels/Pixabay) y anima los subtítulos conservando la puntuación de la transcripción.

**2. Guion y audio:**

```bash
python gerar_video.py --roteiro guion.md --audio mi-voz.mp3 --resolucao 1080x1920
```

Cada escena del `.md` se alinea con el tramo hablado correspondiente: el script compara las palabras del guion con las de la transcripción y, si casi nada coincide, reparte el audio en proporción al tamaño de cada escena. No hace falta leer el texto palabra por palabra. Los títulos y las listas aparecen mientras se dice la parte correspondiente; un título sin habla (por ejemplo `## Resumen` con una lista que no leíste) se convierte en una diapositiva extra de pocos segundos. Los cortes y fotogramas de YouTube siguen entrando en el orden del guion. Por defecto, **tu voz hace una pausa durante el corte** y continúa después; con `--audio-continuo`, sigue hablando sobre el corte, con el audio original atenuado mientras hablas. Ejemplo en [`exemplo/roteiro-com-audio.md`](exemplo/roteiro-com-audio.md).

**Tratamiento del audio (opcional):** `--limpar-audio` (reducción de ruido y volumen uniforme a -14 LUFS) y `--cortar-silencios` (acorta las pausas largas de la grabación y también dentro de los cortes de video, manteniendo la imagen y los subtítulos sincronizados).

En ambos modos, los subtítulos animados siguen tu voz palabra por palabra y el script guarda `video-output/legendas.srt` junto al video (también en los videos con voz sintética). Si falta `faster-whisper`, el script indica el comando de instalación.

Límites: la transcripción puede equivocarse con nombres propios y términos técnicos (el texto de los subtítulos viene de ella, no de tu guion), y el alineamiento es aproximado.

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
