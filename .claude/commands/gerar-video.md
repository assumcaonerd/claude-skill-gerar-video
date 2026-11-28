---
description: Gera um pipeline local em Python (yt-dlp + FFmpeg + edge-tts) para transformar qualquer arquivo Markdown em vídeo MP4 dinâmico, em vários idiomas, com gasto mínimo de tokens. Publicação nas redes é opcional e feita pelo próprio usuário.
argument-hint: [caminho-do-roteiro.md] [idioma opcional, ex.: en]
when_to_use: Use quando o usuário quiser transformar um roteiro Markdown em vídeo MP4 local, rodar /gerar-video, gerar narração em outro idioma ou preparar a publicação do vídeo no YouTube, Instagram, TikTok e outras redes.
allowed-tools: Read, Write, Edit, Glob
---

Crie um pipeline local em Python para transformar o arquivo indicado em `$ARGUMENTS` em um vídeo MP4 dinâmico.

## Antes de começar

1. Se `$ARGUMENTS` estiver vazio, peça o caminho do arquivo `.md` e **pare**. Não invente um roteiro e não crie arquivos ainda.
2. O primeiro argumento é o caminho do roteiro. Um segundo argumento opcional é o idioma (`pt`, `en`, `es`, `fr`, `it`, `de`, `ja`, `zh`, `ko`, `ar`, `hi`, uma tag BCP-47 como `pt-PT`, ou `auto`). Sem ele, use `pt`.
3. Resolva o caminho do roteiro (relativo à pasta atual, se for o caso). Se o arquivo não existir, avise e **pare**.
4. Não leia o roteiro em voz alta: o script é quem vai interpretá-lo na máquina do usuário.

## Regras estritas de economia de tokens

1. **Nunca** repita, resuma ou copie trechos do arquivo de entrada na resposta.
2. **Não execute** o download, a narração, a renderização nem a publicação. Não rode `yt-dlp`, `ffmpeg`, `edge-tts`, `gerar_video.py` nem `publicar.py`. Apenas crie os arquivos no disco e entregue os comandos para o usuário rodar no terminal dele.
3. Os scripts já usam logs silenciosos (`--quiet --no-warnings` no yt-dlp e `-loglevel error` no ffmpeg).
4. **Nunca publique** em rede social por conta própria, nem peça, leia ou grave tokens e senhas. A publicação é opcional e só acontece quando o usuário roda `publicar.py` com `--publicar`.

## Convenção do roteiro (já implementada no script)

- Link do YouTube (`youtube.com`, `youtu.be`, `/shorts/`, `/embed/`): vídeo-fonte.
- Minutagens `00:01:20-00:01:45` ou `1:20-1:45`: cortes, com o áudio original.
- Títulos (`#`, `##`) e listas (`-`, `*`, `1.`): texto na tela.
- Parágrafos: narração com edge-tts nos slides.
- Frontmatter YAML, comentários HTML e blocos de código são ignorados.

## Arquivos a criar

Crie a subpasta `video-output/` no mesmo diretório do roteiro, contendo:

1. `requirements.txt`:

```text
yt-dlp>=2024.8.0
edge-tts>=6.1.0
# Opcional: detecção automática de idioma (--idioma auto)
langdetect>=1.0.9
```

2. `gerar_video.py`: copie o modelo abaixo **literalmente**. Só substitua `__ROTEIRO__` pelo caminho absoluto do roteiro (string raw do Python). Não omita funções, flags ou tratamentos de erro, e não embuta o conteúdo do roteiro no script.

Recursos do script: `--idioma` (voz padrão por idioma, ou `auto` com langdetect e volta para pt-BR), `--voz` (substitui a voz), `--listar-vozes [FILTRO]`, `--fonte` (fonte para escritas não latinas; o script já escolhe fontes por sistema e escrita), `--resolucao` (`1920x1080` ou `1080x1920`), `--video-fonte` (vídeo local em vez do YouTube), `--somente-trechos` (`yt-dlp --download-sections`) e `--forcar` (ignora o cache). Ele normaliza todos os segmentos (mesma resolução, 30 fps, H.264, AAC 48 kHz) antes de concatenar em `video_final.mp4`.

```python
#!/usr/bin/env python3
"""Gera um MP4 a partir de um roteiro Markdown (yt-dlp + FFmpeg + edge-tts).

Projeto: https://github.com/assumcaonerd/claude-skill-gerar-video (licença MIT)
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import platform
import re
import shutil
import subprocess
import sys
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

# Claude substitui este caminho pelo .md informado em /gerar-video.
DEFAULT_ROTEIRO = Path(r"__ROTEIRO__")

IDIOMA_PADRAO = "pt"
RESOLUCAO_PADRAO = "1920x1080"
FPS = 30
AUDIO_RATE = 48_000
COR_FUNDO = "0x12121A"
DURACAO_MIN_SLIDE = 3.0
MARGEM_AUDIO = 0.4

# Voz padrão do edge-tts por idioma (código curto ou BCP-47). Tags que não
# estão aqui são resolvidas consultando a lista de vozes do edge-tts.
VOZES_PADRAO = {
    "pt": "pt-BR-AntonioNeural",
    "pt-br": "pt-BR-AntonioNeural",
    "pt-pt": "pt-PT-DuarteNeural",
    "en": "en-US-AndrewNeural",
    "en-us": "en-US-AndrewNeural",
    "en-gb": "en-GB-RyanNeural",
    "es": "es-MX-JorgeNeural",
    "es-mx": "es-MX-JorgeNeural",
    "es-es": "es-ES-AlvaroNeural",
    "es-ar": "es-AR-TomasNeural",
    "fr": "fr-FR-HenriNeural",
    "fr-ca": "fr-CA-AntoineNeural",
    "it": "it-IT-DiegoNeural",
    "de": "de-DE-ChristophNeural",
    "nl": "nl-NL-MaartenNeural",
    "pl": "pl-PL-MarekNeural",
    "ru": "ru-RU-DmitryNeural",
    "uk": "uk-UA-OstapNeural",
    "tr": "tr-TR-AhmetNeural",
    "el": "el-GR-NestorasNeural",
    "cs": "cs-CZ-AntoninNeural",
    "ro": "ro-RO-EmilNeural",
    "hu": "hu-HU-TamasNeural",
    "sv": "sv-SE-MattiasNeural",
    "da": "da-DK-JeppeNeural",
    "fi": "fi-FI-HarriNeural",
    "nb": "nb-NO-FinnNeural",
    "no": "nb-NO-FinnNeural",
    "ca": "ca-ES-EnricNeural",
    "ja": "ja-JP-KeitaNeural",
    "zh": "zh-CN-YunxiNeural",
    "zh-cn": "zh-CN-YunxiNeural",
    "zh-tw": "zh-TW-YunJheNeural",
    "ko": "ko-KR-InJoonNeural",
    "ar": "ar-SA-HamedNeural",
    "he": "he-IL-AvriNeural",
    "fa": "fa-IR-FaridNeural",
    "ur": "ur-PK-AsadNeural",
    "hi": "hi-IN-MadhurNeural",
    "bn": "bn-IN-BashkarNeural",
    "ta": "ta-IN-ValluvarNeural",
    "th": "th-TH-NiwatNeural",
    "vi": "vi-VN-NamMinhNeural",
    "id": "id-ID-ArdiNeural",
    "ms": "ms-MY-OsmanNeural",
    "fil": "fil-PH-AngeloNeural",
    "tl": "fil-PH-AngeloNeural",
    "sw": "sw-KE-RafikiNeural",
}

YOUTUBE_RE = re.compile(
    r"https?://(?:www\.|m\.)?(?:youtube\.com/watch\?[^\s)\]>]+|youtu\.be/[^\s)\]>]+|youtube\.com/shorts/[^\s)\]>]+|youtube\.com/embed/[^\s)\]>]+)",
    re.IGNORECASE,
)
TEMPO_RE = re.compile(
    r"(?P<a>(?:\d{1,2}:)?\d{1,2}:\d{2})\s*[-–—]\s*(?P<b>(?:\d{1,2}:)?\d{1,2}:\d{2})"
)
HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*$")
FRONTMATTER_RE = re.compile(r"^---\s*\n.*?\n---\s*\n", re.DOTALL)
COMENTARIO_RE = re.compile(r"<!--.*?-->", re.DOTALL)


@dataclass
class Segmento:
    tipo: str  # "corte" ou "slide"
    titulo: str = ""
    inicio: str | None = None
    fim: str | None = None
    textos: list[str] = field(default_factory=list)
    narracao: str = ""


def erro(msg: str, codigo: int = 1) -> None:
    print(f"Erro: {msg}", file=sys.stderr)
    raise SystemExit(codigo)


def exigir_ffmpeg() -> None:
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        erro(
            "FFmpeg não encontrado no PATH. Instale-o e abra um novo terminal.\n"
            "  Windows:  winget install Gyan.FFmpeg\n"
            "  macOS:    brew install ffmpeg\n"
            "  Ubuntu:   sudo apt update && sudo apt install ffmpeg"
        )


def analisar_resolucao(valor: str) -> tuple[int, int]:
    m = re.fullmatch(r"(\d+)x(\d+)", valor.strip().lower())
    if not m:
        erro("Resolução inválida. Use LARGURAxALTURA, por exemplo 1920x1080 ou 1080x1920.")
    largura, altura = int(m.group(1)), int(m.group(2))
    if largura < 320 or altura < 320 or largura % 2 or altura % 2:
        erro("A resolução precisa ser par e ter pelo menos 320x320.")
    return largura, altura


def para_segundos(ts: str) -> float:
    partes = [int(p) for p in ts.split(":")]
    if len(partes) == 2:
        return partes[0] * 60 + partes[1]
    if len(partes) == 3:
        return partes[0] * 3600 + partes[1] * 60 + partes[2]
    erro(f"Minutagem inválida: {ts}")
    return 0.0


def ff_path(caminho: Path) -> str:
    """Escapa um caminho para uso dentro de filtros do FFmpeg (drawtext)."""
    texto = caminho.resolve().as_posix()
    return texto.replace("\\", "\\\\").replace("'", r"\'").replace(":", r"\:")


# --------------------------------------------------------------------------
# Idioma, vozes e escrita
# --------------------------------------------------------------------------

def _listar_vozes_edge() -> list[dict]:
    try:
        import edge_tts
    except ImportError:
        erro("O pacote edge-tts não está instalado. Ative o venv e rode: pip install -r requirements.txt")
    try:
        return asyncio.run(edge_tts.list_voices())
    except Exception as exc:  # noqa: BLE001
        erro(f"Não foi possível obter a lista de vozes do edge-tts (precisa de internet). Detalhe: {exc}")
    return []


def listar_vozes(filtro: str) -> None:
    filtro = (filtro or "").strip().lower()
    vozes = sorted(_listar_vozes_edge(), key=lambda v: (v["Locale"], v["ShortName"]))
    achadas = [
        v for v in vozes
        if not filtro or v["Locale"].lower().startswith(filtro) or v["ShortName"].lower().startswith(filtro)
    ]
    for v in achadas:
        print(f"{v['ShortName']:<40} {v['Locale']:<10} {v.get('Gender', '')}")
    print(f"\n{len(achadas)} voz(es). Use com: python gerar_video.py --voz NOME_DA_VOZ")


def detectar_idioma(texto: str) -> str:
    """Detecção leve com langdetect (opcional). Volta para pt se não der."""
    amostra = texto.strip()
    if len(amostra) < 20:
        return IDIOMA_PADRAO
    try:
        from langdetect import DetectorFactory, detect
    except ImportError:
        print("Aviso: langdetect não instalado; usando pt. Rode: pip install langdetect")
        return IDIOMA_PADRAO
    DetectorFactory.seed = 0
    try:
        return detect(amostra).lower()
    except Exception:  # noqa: BLE001
        return IDIOMA_PADRAO


def resolver_voz(idioma: str) -> str:
    tag = idioma.strip().lower().replace("_", "-")
    if tag in VOZES_PADRAO:
        return VOZES_PADRAO[tag]
    vozes = _listar_vozes_edge()
    for v in vozes:
        if v["Locale"].lower() == tag:
            return v["ShortName"]
    base = tag.split("-")[0]
    if base in VOZES_PADRAO:
        return VOZES_PADRAO[base]
    for v in vozes:
        if v["Locale"].lower().split("-")[0] == base:
            return v["ShortName"]
    erro(f"Nenhuma voz encontrada para o idioma '{idioma}'. Veja as opções com --listar-vozes.")
    return ""


def detectar_escrita(texto: str) -> str:
    contagem = {"cjk": 0, "hangul": 0, "arabe": 0, "hebraico": 0, "devanagari": 0,
                "bengali": 0, "tamil": 0, "tailandes": 0}
    for c in texto:
        o = ord(c)
        if 0x3040 <= o <= 0x30FF or 0x4E00 <= o <= 0x9FFF or 0x3400 <= o <= 0x4DBF or 0xFF00 <= o <= 0xFFEF:
            contagem["cjk"] += 1
        elif 0xAC00 <= o <= 0xD7AF or 0x1100 <= o <= 0x11FF:
            contagem["hangul"] += 1
        elif 0x0600 <= o <= 0x06FF or 0x0750 <= o <= 0x077F or 0xFB50 <= o <= 0xFEFF:
            contagem["arabe"] += 1
        elif 0x0590 <= o <= 0x05FF:
            contagem["hebraico"] += 1
        elif 0x0900 <= o <= 0x097F:
            contagem["devanagari"] += 1
        elif 0x0980 <= o <= 0x09FF:
            contagem["bengali"] += 1
        elif 0x0B80 <= o <= 0x0BFF:
            contagem["tamil"] += 1
        elif 0x0E00 <= o <= 0x0E7F:
            contagem["tailandes"] += 1
    escrita, n = max(contagem.items(), key=lambda kv: kv[1])
    return escrita if n > 0 else "latin"


_WIN = Path(r"C:\Windows\Fonts")
_MAC = Path("/System/Library/Fonts")
_MAC_SUP = Path("/System/Library/Fonts/Supplemental")
_MAC_LIB = Path("/Library/Fonts")

FONTES_POR_ESCRITA: dict[str, list[Path]] = {
    "latin": [
        _WIN / "arial.ttf", _WIN / "segoeui.ttf",
        _MAC_SUP / "Arial.ttf", _MAC_LIB / "Arial.ttf", _MAC / "Helvetica.ttc",
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
        Path("/usr/share/fonts/TTF/DejaVuSans.ttf"),
        Path("/usr/share/fonts/dejavu/DejaVuSans.ttf"),
        Path("/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf"),
        Path("/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf"),
    ],
    "cjk": [
        _WIN / "YuGothM.ttc", _WIN / "meiryo.ttc", _WIN / "msyh.ttc", _WIN / "msgothic.ttc",
        _MAC / "Hiragino Sans GB.ttc", _MAC / "PingFang.ttc", _MAC_LIB / "Arial Unicode.ttf",
        _MAC_SUP / "Arial Unicode.ttf",
        Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"),
        Path("/usr/share/fonts/noto-cjk/NotoSansCJK-Regular.ttc"),
        Path("/usr/share/fonts/google-noto-cjk/NotoSansCJK-Regular.ttc"),
        Path("/usr/share/fonts/truetype/wqy/wqy-microhei.ttc"),
    ],
    "hangul": [
        _WIN / "malgun.ttf", _MAC / "AppleSDGothicNeo.ttc", _MAC_SUP / "AppleGothic.ttf",
        Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"),
        Path("/usr/share/fonts/noto-cjk/NotoSansCJK-Regular.ttc"),
        Path("/usr/share/fonts/truetype/nanum/NanumGothic.ttf"),
    ],
    "arabe": [
        _WIN / "arial.ttf", _WIN / "tahoma.ttf", _MAC_SUP / "Arial.ttf", _MAC / "GeezaPro.ttc",
        Path("/usr/share/fonts/truetype/noto/NotoSansArabic-Regular.ttf"),
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
    ],
    "hebraico": [
        _WIN / "arial.ttf", _MAC_SUP / "Arial.ttf", _MAC_SUP / "Arial Hebrew.ttc",
        Path("/usr/share/fonts/truetype/noto/NotoSansHebrew-Regular.ttf"),
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
    ],
    "devanagari": [
        _WIN / "Nirmala.ttf", _WIN / "Nirmala.ttc", _WIN / "mangal.ttf",
        _MAC_SUP / "Devanagari Sangam MN.ttc", _MAC / "Kohinoor.ttc",
        Path("/usr/share/fonts/truetype/noto/NotoSansDevanagari-Regular.ttf"),
        Path("/usr/share/fonts/truetype/lohit-devanagari/Lohit-Devanagari.ttf"),
    ],
    "bengali": [
        _WIN / "Nirmala.ttf", _WIN / "Nirmala.ttc", _WIN / "vrinda.ttf",
        _MAC_SUP / "Bangla Sangam MN.ttc",
        Path("/usr/share/fonts/truetype/noto/NotoSansBengali-Regular.ttf"),
    ],
    "tamil": [
        _WIN / "Nirmala.ttf", _WIN / "Nirmala.ttc", _WIN / "latha.ttf",
        _MAC_SUP / "Tamil Sangam MN.ttc",
        Path("/usr/share/fonts/truetype/noto/NotoSansTamil-Regular.ttf"),
    ],
    "tailandes": [
        _WIN / "LeelawUI.ttf", _WIN / "tahoma.ttf", _MAC / "Thonburi.ttc",
        Path("/usr/share/fonts/truetype/noto/NotoSansThai-Regular.ttf"),
        Path("/usr/share/fonts/truetype/tlwg/Garuda.ttf"),
    ],
}

LANG_FC = {"cjk": "ja", "hangul": "ko", "arabe": "ar", "hebraico": "he", "devanagari": "hi",
           "bengali": "bn", "tamil": "ta", "tailandes": "th", "latin": "pt"}


def encontrar_fonte(escrita: str, idioma: str) -> str | None:
    candidatos = list(FONTES_POR_ESCRITA.get(escrita, []))
    if escrita == "cjk" and idioma.lower().startswith("zh"):
        # Para chinês, prefira fontes chinesas no Windows/macOS.
        candidatos.sort(key=lambda p: 0 if p.name.lower() in {"msyh.ttc", "pingfang.ttc", "hiragino sans gb.ttc"} else 1)
    for fonte in candidatos:
        try:
            if fonte.is_file():
                return str(fonte)
        except OSError:
            continue
    fc_list = shutil.which("fc-list")
    if fc_list:
        lang = LANG_FC.get(escrita, "pt")
        if escrita == "cjk" and idioma.lower().startswith("zh"):
            lang = "zh-cn"
        for consulta in ([f":lang={lang}", "file"], ["file"]):
            try:
                saida = subprocess.check_output([fc_list, *consulta], text=True, stderr=subprocess.DEVNULL)
            except (subprocess.CalledProcessError, OSError):
                continue
            arquivos = [linha.split(":", 1)[0].strip() for linha in saida.splitlines()]
            arquivos = [a for a in arquivos if a.lower().endswith((".ttf", ".otf", ".ttc"))]
            arquivos.sort(key=lambda a: (0 if "sans" in a.lower() else 1, 0 if "regular" in a.lower() else 1))
            for a in arquivos:
                if Path(a).is_file():
                    return a
    return None


# --------------------------------------------------------------------------
# Utilidades de FFmpeg
# --------------------------------------------------------------------------

def rodar(cmd: list[str], titulo: str) -> None:
    resultado = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if resultado.returncode != 0:
        detalhe = (resultado.stderr or resultado.stdout or "").strip()
        erro(f"{titulo} falhou.\nComando: {' '.join(cmd)}\n{detalhe}")


def _ffprobe(args: list[str], caminho: Path) -> str:
    resultado = subprocess.run(["ffprobe", "-v", "error", *args, str(caminho)],
                               capture_output=True, text=True)
    return resultado.stdout.strip() if resultado.returncode == 0 else ""


def duracao(caminho: Path) -> float:
    saida = _ffprobe(["-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1"], caminho)
    try:
        return float(saida)
    except ValueError:
        return 0.0


def tem_audio(caminho: Path) -> bool:
    return bool(_ffprobe(["-select_streams", "a", "-show_entries", "stream=codec_type", "-of", "csv=p=0"], caminho))


def largura_visual(c: str) -> int:
    return 2 if unicodedata.east_asian_width(c) in ("W", "F") else 1


def quebrar(texto: str, largura: int) -> str:
    """Quebra linhas por largura visual (CJK conta 2) e corta palavras longas."""
    linhas: list[str] = []
    for bruto in texto.splitlines():
        paragrafo = bruto.strip()
        if not paragrafo:
            linhas.append("")
            continue
        tokens: list[str] = []
        for palavra in paragrafo.split():
            if sum(largura_visual(c) for c in palavra) <= largura:
                tokens.append(palavra)
            else:
                pedaco = ""
                for c in palavra:
                    if sum(largura_visual(x) for x in pedaco + c) > largura:
                        tokens.append(pedaco)
                        pedaco = c
                    else:
                        pedaco += c
                if pedaco:
                    tokens.append(pedaco)
        atual = ""
        for tok in tokens:
            cjk = all(largura_visual(c) == 2 for c in tok)
            sep = "" if (cjk and atual and largura_visual(atual[-1]) == 2) else " "
            ensaio = f"{atual}{sep}{tok}" if atual else tok
            if sum(largura_visual(c) for c in ensaio) <= largura:
                atual = ensaio
            else:
                if atual:
                    linhas.append(atual)
                atual = tok
        if atual:
            linhas.append(atual)
    return "\n".join(linhas).strip()


# --------------------------------------------------------------------------
# Roteiro
# --------------------------------------------------------------------------

def limpar_markdown(texto: str) -> str:
    texto = FRONTMATTER_RE.sub("", texto, count=1)
    texto = COMENTARIO_RE.sub("", texto)
    return re.sub(r"`{3}.*?`{3}", "", texto, flags=re.DOTALL)


def extrair_url(texto: str) -> str | None:
    encontrado = YOUTUBE_RE.search(texto)
    return encontrado.group(0).rstrip(").,;") if encontrado else None


def parsear_roteiro(texto: str) -> tuple[str | None, list[Segmento]]:
    texto = limpar_markdown(texto)
    url = extrair_url(texto)
    linhas = texto.replace("\r\n", "\n").split("\n")

    secoes: list[tuple[str, list[str]]] = [("", [])]
    for linha in linhas:
        heading = HEADING_RE.match(linha)
        if heading:
            secoes.append((heading.group(2).strip(), []))
        else:
            secoes[-1][1].append(linha)

    segmentos: list[Segmento] = []
    for titulo, corpo in secoes:
        tempos: list[tuple[str, str]] = []
        bullets: list[str] = []
        paragrafos: list[str] = []
        atual: list[str] = []

        def fechar_paragrafo() -> None:
            if atual:
                paragrafos.append(" ".join(atual).strip())
                atual.clear()

        for linha in corpo:
            stripped = linha.strip()
            if YOUTUBE_RE.search(stripped):
                continue
            if TEMPO_RE.fullmatch(stripped):
                fechar_paragrafo()
                m = TEMPO_RE.fullmatch(stripped)
                tempos.append((m.group("a"), m.group("b")))
                continue
            if stripped.startswith(("- ", "* ", "+ ")):
                fechar_paragrafo()
                bullets.append(stripped[2:].strip())
                continue
            if re.match(r"^\d+[.)]\s+", stripped):
                fechar_paragrafo()
                bullets.append(re.sub(r"^\d+[.)]\s+", "", stripped).strip())
                continue
            if not stripped:
                fechar_paragrafo()
                continue
            atual.append(stripped)
        fechar_paragrafo()

        narracao = " ".join(paragrafos).strip()
        if not tempos and not bullets and not narracao and not titulo:
            continue
        if tempos:
            for inicio, fim in tempos:
                if para_segundos(fim) <= para_segundos(inicio):
                    erro(f"A minutagem {inicio}-{fim} é inválida (o fim deve ser depois do início).")
                segmentos.append(Segmento("corte", titulo, inicio, fim, bullets[:], narracao))
        else:
            segmentos.append(Segmento("slide", titulo, textos=bullets[:], narracao=narracao))
    return url, segmentos


def montar_texto_slide(seg: Segmento, colunas: int) -> str:
    linhas: list[str] = []
    if seg.titulo:
        linhas.append(seg.titulo.strip())
    for item in seg.textos:
        linhas.append(f"• {item}")
    return quebrar("\n".join(linhas).strip(), colunas)


# --------------------------------------------------------------------------
# Narração e downloads
# --------------------------------------------------------------------------

def sintetizar(texto: str, destino: Path, voz: str) -> None:
    try:
        import edge_tts
    except ImportError:
        erro("O pacote edge-tts não está instalado. Ative o venv e rode: pip install -r requirements.txt")

    async def _gerar() -> None:
        await edge_tts.Communicate(texto, voz).save(str(destino))

    try:
        asyncio.run(_gerar())
    except Exception as exc:  # noqa: BLE001
        if destino.exists():
            destino.unlink()
        erro(f"Falha ao gerar a narração com edge-tts. Confira a internet e o nome da voz ({voz}). Detalhe: {exc}")


def _yt_base() -> list[str]:
    return [sys.executable, "-m", "yt_dlp", "--quiet", "--no-warnings", "--no-playlist",
            "-f", "bv*+ba/b", "--merge-output-format", "mp4"]


def baixar_fonte(url: str, destino: Path, forcar: bool) -> None:
    if destino.is_file() and destino.stat().st_size > 0 and not forcar:
        print(f"Usando cache local: {destino.name}")
        return
    if destino.exists():
        destino.unlink()
    print("Baixando o vídeo-fonte com yt-dlp...")
    rodar([*_yt_base(), "-o", str(destino), url], "O download com yt-dlp")
    if not destino.is_file() or destino.stat().st_size == 0:
        erro("O yt-dlp terminou, mas fonte.mp4 não foi criado. Atualize o yt-dlp (pip install -U yt-dlp).")


def baixar_trecho(url: str, inicio: str, fim: str, destino: Path, forcar: bool) -> None:
    if destino.is_file() and destino.stat().st_size > 0 and not forcar:
        print(f"Usando cache do trecho {inicio}-{fim}")
        return
    if destino.exists():
        destino.unlink()
    print(f"Baixando só o trecho {inicio}-{fim}...")
    rodar([*_yt_base(), "--force-keyframes-at-cuts", "--download-sections", f"*{inicio}-{fim}",
           "-o", str(destino), url], f"O download do trecho {inicio}-{fim}")


# --------------------------------------------------------------------------
# Renderização
# --------------------------------------------------------------------------

def filtro_video(largura: int, altura: int, texto_path: Path | None, fonte: str | None,
                 centralizar: bool = True) -> str:
    base = (
        f"scale={largura}:{altura}:force_original_aspect_ratio=decrease,"
        f"pad={largura}:{altura}:(ow-iw)/2:(oh-ih)/2,setsar=1,fps={FPS},format=yuv420p"
    )
    if texto_path is None:
        return base
    fs = max(28, altura // 22)
    # Slides: texto no centro. Cortes: texto embaixo, para não cobrir o vídeo.
    y = "(h-text_h)/2" if centralizar else f"h-text_h-{max(80, altura // 8)}"
    partes = [
        f"textfile='{ff_path(texto_path)}'", "reload=0", f"fontsize={fs}", "fontcolor=white",
        "line_spacing=14", "x=(w-text_w)/2", f"y={y}", "box=1", "boxcolor=black@0.55", "boxborderw=20",
    ]
    if fonte:
        partes.insert(0, f"fontfile='{ff_path(Path(fonte))}'")
    return f"{base},drawtext=" + ":".join(partes)


SAIDA_PADRAO = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-c:a", "aac",
                "-ar", str(AUDIO_RATE), "-ac", "2", "-b:a", "192k", "-shortest", "-movflags", "+faststart"]


def renderizar_slide(destino: Path, largura: int, altura: int, dur: float, audio: Path | None, vf: str) -> None:
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi",
           "-i", f"color=c={COR_FUNDO}:s={largura}x{altura}:d={dur:.3f}:r={FPS}"]
    if audio is not None:
        cmd += ["-i", str(audio)]
    else:
        cmd += ["-f", "lavfi", "-i", f"anullsrc=channel_layout=stereo:sample_rate={AUDIO_RATE}"]
    cmd += ["-map", "0:v:0", "-map", "1:a:0", "-vf", vf, *SAIDA_PADRAO, str(destino)]
    rodar(cmd, f"A renderização de {destino.name}")


def renderizar_corte(origem: Path, destino: Path, inicio: str | None, fim: str | None, vf: str) -> None:
    cmd = ["ffmpeg", "-y", "-loglevel", "error"]
    if inicio is not None:
        cmd += ["-ss", inicio]
    if fim is not None:
        cmd += ["-to", fim]
    cmd += ["-i", str(origem)]
    if tem_audio(origem):
        cmd += ["-map", "0:v:0", "-map", "0:a:0"]
    else:
        cmd += ["-f", "lavfi", "-i", f"anullsrc=channel_layout=stereo:sample_rate={AUDIO_RATE}",
                "-map", "0:v:0", "-map", "1:a:0"]
    cmd += ["-vf", vf, *SAIDA_PADRAO, str(destino)]
    rodar(cmd, f"O corte {destino.name}")


def concatenar(partes: list[Path], destino: Path, trabalho: Path) -> None:
    lista = trabalho / "concat.txt"
    linhas = [f"file '{p.resolve().as_posix().replace(chr(39), chr(39) + chr(92) + chr(39) + chr(39))}'" for p in partes]
    lista.write_text("\n".join(linhas) + "\n", encoding="utf-8")
    rodar(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(lista),
           "-c", "copy", "-movflags", "+faststart", str(destino)], "A concatenação final")


# --------------------------------------------------------------------------
# Principal
# --------------------------------------------------------------------------

def main() -> None:
    parser = argparse.ArgumentParser(description="Transforma um roteiro Markdown em um vídeo MP4 (H.264 + AAC).")
    parser.add_argument("--roteiro", type=Path, default=DEFAULT_ROTEIRO, help="Caminho do arquivo Markdown.")
    parser.add_argument("--idioma", default=IDIOMA_PADRAO,
                        help="Idioma da narração: pt, en, es, fr, it, de, ja, zh, ko, ar, hi... "
                             "ou uma tag BCP-47 (pt-PT, en-GB, es-ES). Use 'auto' para detectar. Padrão: pt.")
    parser.add_argument("--voz", default=None, help="Voz do edge-tts (substitui a escolhida por --idioma).")
    parser.add_argument("--listar-vozes", nargs="?", const="", metavar="FILTRO",
                        help="Lista as vozes do edge-tts (ex.: --listar-vozes pt-BR) e sai.")
    parser.add_argument("--fonte", type=Path, default=None,
                        help="Arquivo de fonte .ttf/.otf/.ttc para os textos na tela.")
    parser.add_argument("--resolucao", default=RESOLUCAO_PADRAO,
                        help="LARGURAxALTURA. 1920x1080 (horizontal) ou 1080x1920 (vertical).")
    parser.add_argument("--video-fonte", type=Path, default=None,
                        help="Vídeo local para recortar as minutagens, em vez de baixar do YouTube.")
    parser.add_argument("--somente-trechos", action="store_true",
                        help="Baixa só as minutagens com yt-dlp --download-sections.")
    parser.add_argument("--forcar", action="store_true", help="Ignora o cache e refaz tudo.")
    args = parser.parse_args()

    if args.listar_vozes is not None:
        listar_vozes(args.listar_vozes)
        return

    exigir_ffmpeg()

    roteiro = args.roteiro.expanduser()
    roteiro = (Path.cwd() / roteiro).resolve() if not roteiro.is_absolute() else roteiro.resolve()
    if not roteiro.is_file():
        erro(f"Arquivo de roteiro não encontrado: {roteiro}")

    largura, altura = analisar_resolucao(args.resolucao)
    vertical = altura > largura

    saida_dir = roteiro.parent / "video-output"
    trabalho = saida_dir / "trabalho"
    trabalho.mkdir(parents=True, exist_ok=True)

    url, segmentos = parsear_roteiro(roteiro.read_text(encoding="utf-8"))
    if not segmentos:
        erro("O roteiro não gerou nenhum segmento. Use títulos, minutagens (00:01:20-00:01:45), "
             "listas ou parágrafos. Veja o exemplo no README.")

    texto_total = "\n".join([s.titulo + "\n" + "\n".join(s.textos) + "\n" + s.narracao for s in segmentos])

    idioma = args.idioma.strip()
    if idioma.lower() == "auto":
        idioma = detectar_idioma(" ".join(s.narracao for s in segmentos) or texto_total)
        print(f"Idioma detectado: {idioma}")
    precisa_narracao = any(s.tipo == "slide" and s.narracao for s in segmentos)
    voz = args.voz or (resolver_voz(idioma) if precisa_narracao else VOZES_PADRAO.get(idioma.lower(), ""))
    if precisa_narracao:
        print(f"Voz da narração: {voz}")

    escrita = detectar_escrita(texto_total)
    if args.fonte:
        fonte_path = args.fonte.expanduser().resolve()
        if not fonte_path.is_file():
            erro(f"Fonte não encontrada: {fonte_path}")
        fonte: str | None = str(fonte_path)
    else:
        fonte = encontrar_fonte(escrita, idioma)
        if fonte is None:
            print(f"Aviso: nenhuma fonte para a escrita '{escrita}' encontrada. Use --fonte caminho/da/fonte.ttf")
    if escrita in {"arabe", "hebraico", "devanagari", "bengali", "tamil", "tailandes"}:
        print("Aviso: essa escrita precisa de um FFmpeg compilado com libharfbuzz/libfribidi para ser exibida "
              "corretamente. Se as letras saírem separadas ou invertidas, atualize o FFmpeg.")

    colunas = 22 if vertical else 42
    if escrita in {"cjk", "hangul"}:
        colunas = 24 if vertical else 40  # largura visual (cada ideograma conta 2)

    precisa_video = any(s.tipo == "corte" for s in segmentos)
    fonte_mp4 = saida_dir / "fonte.mp4"
    video_local: Path | None = None
    if args.video_fonte:
        video_local = args.video_fonte.expanduser().resolve()
        if not video_local.is_file():
            erro(f"Vídeo local não encontrado: {video_local}")
    elif precisa_video:
        if not url:
            erro("Há minutagens no roteiro, mas nenhum link do YouTube. Inclua o link ou use --video-fonte.")
        if not args.somente_trechos:
            baixar_fonte(url, fonte_mp4, args.forcar)

    finais: list[Path] = []
    for i, seg in enumerate(segmentos, start=1):
        destino = trabalho / f"seg_{i:03d}.mp4"
        texto = montar_texto_slide(seg, colunas)
        textfile = None
        if texto:
            textfile = trabalho / f"texto_{i:03d}.txt"
            textfile.write_text(texto, encoding="utf-8")
        vf = filtro_video(largura, altura, textfile, fonte, centralizar=(seg.tipo == "slide"))

        if seg.tipo == "slide":
            audio: Path | None = None
            if seg.narracao:
                digest = hashlib.sha256(f"{voz}\n{seg.narracao}".encode("utf-8")).hexdigest()[:12]
                audio = trabalho / f"narracao_{digest}.mp3"
                if args.forcar or not audio.is_file() or audio.stat().st_size == 0:
                    print(f"Gerando narração do segmento {i}...")
                    sintetizar(seg.narracao, audio, voz)
            dur = max(DURACAO_MIN_SLIDE, duracao(audio) + MARGEM_AUDIO) if audio else DURACAO_MIN_SLIDE + 0.6 * max(len(seg.textos), 1)
            print(f"Renderizando slide {i}/{len(segmentos)}...")
            renderizar_slide(destino, largura, altura, dur, audio, vf)
        else:
            if video_local is not None:
                origem, inicio, fim = video_local, seg.inicio, seg.fim
            elif args.somente_trechos:
                origem = trabalho / f"trecho_{i:03d}.mp4"
                baixar_trecho(url or "", seg.inicio or "", seg.fim or "", origem, args.forcar)
                inicio = fim = None
            else:
                origem, inicio, fim = fonte_mp4, seg.inicio, seg.fim
            print(f"Recortando trecho {i}/{len(segmentos)} ({seg.inicio}-{seg.fim})...")
            renderizar_corte(origem, destino, inicio, fim, vf)
        finais.append(destino)

    final = saida_dir / "video_final.mp4"
    print("Unindo os segmentos em video_final.mp4...")
    concatenar(finais, final, trabalho)
    print(f"Pronto: {final}")
    print("Para publicar (opcional), veja publicar.py no README do projeto.")


if __name__ == "__main__":
    if platform.system() == "Windows":
        try:
            sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
        except Exception:  # noqa: BLE001
            pass
    main()

```

## Publicação opcional

Só mencione a publicação se o usuário pedir ou se o roteiro indicar uma rede social. Nesse caso, **não** escreva o código de publicação: dê os comandos para baixar o script oficial do projeto na pasta `video-output/`:

- Linux/macOS: `curl -fsSLO https://raw.githubusercontent.com/assumcaonerd/claude-skill-gerar-video/main/scripts/publicar.py -O https://raw.githubusercontent.com/assumcaonerd/claude-skill-gerar-video/main/scripts/requirements-publicar.txt -O https://raw.githubusercontent.com/assumcaonerd/claude-skill-gerar-video/main/scripts/.env.example`
- Windows (PowerShell): `foreach ($f in "publicar.py","requirements-publicar.txt",".env.example") { Invoke-WebRequest "https://raw.githubusercontent.com/assumcaonerd/claude-skill-gerar-video/main/scripts/$f" -OutFile $f }`

Depois: `pip install -r requirements-publicar.txt`, copiar `.env.example` para `.env` e preencher só as redes desejadas, conferir com `python publicar.py video_final.mp4 --publicar youtube --verificar` e publicar sem `--verificar`. O script mostra um resumo e pede confirmação (s/N). O padrão é privado (`--privacidade private`), e o agendamento usa `--agendar 2026-12-01T10:00:00-03:00` (YouTube e Facebook). Redes: youtube, instagram, facebook, threads, tiktok, x, linkedin, pinterest. O Kwai não tem API pública.

## Formato da resposta

Responda ao usuário **apenas** com:

1. Os comandos curtos para entrar em `video-output/`, criar um venv, instalar as dependências e executar `gerar_video.py` (com `--idioma` se não for pt). Linux/macOS: `python3 -m venv .venv` e `source .venv/bin/activate`. Windows PowerShell: `python -m venv .venv` e `.\.venv\Scripts\Activate.ps1`.
2. Uma linha opcional citando `--voz`, `--resolucao 1080x1920`, `--video-fonte` e `--forcar`.
3. Os comandos de publicação, somente se o usuário pediu.
4. Uma linha obrigatória: use apenas vídeos que você tem o direito de usar e respeite os termos do YouTube e de cada rede, e a legislação de direitos autorais.

Não acrescente explicações longas, resumos do roteiro nem o conteúdo dos arquivos gerados.
