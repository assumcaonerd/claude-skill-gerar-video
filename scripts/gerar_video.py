#!/usr/bin/env python3
"""Gera um MP4 a partir de um roteiro Markdown (yt-dlp + FFmpeg + edge-tts).

Recursos: narração em vários idiomas, legendas animadas palavra por palavra
(ASS/libass), imagens ilustrativas com efeito Ken Burns (Pexels/Pixabay),
cortes precisos de vídeos do YouTube e quadros congelados, enquadramento
vertical (centro ou tela dividida) e curadoria de cortes de lives/podcasts.

Projeto: https://github.com/assumcaonerd/claude-skill-gerar-video (licença MIT)
"""

from __future__ import annotations

import argparse
import asyncio
import difflib
import hashlib
import json
import math
import os
import platform
import re
import shutil
import struct
import subprocess
import sys
import unicodedata
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

# Claude substitui este caminho pelo .md informado em /gerar-video
# (ou use --roteiro caminho/do/roteiro.md).
DEFAULT_ROTEIRO = Path(r"__ROTEIRO__")

IDIOMA_PADRAO = "pt"
RESOLUCAO_PADRAO = "1920x1080"
FPS = 30
AUDIO_RATE = 48_000
COR_FUNDO = "0x12121A"
DURACAO_MIN_SLIDE = 3.0
MARGEM_AUDIO = 0.4
PASTA_SCRIPT = Path(__file__).resolve().parent
PASTA_FONTES = PASTA_SCRIPT / "fontes"
USER_AGENT = "claude-skill-gerar-video/2.2 (+https://github.com/assumcaonerd/claude-skill-gerar-video)"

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

TS = r"(?:\d{1,2}:)?\d{1,2}:\d{2}(?:[.,]\d{1,3})?"
YOUTUBE_RE = re.compile(
    r"https?://(?:www\.|m\.)?(?:youtube\.com/watch\?[^\s)\]>]+|youtu\.be/[^\s)\]>]+|youtube\.com/shorts/[^\s)\]>]+|youtube\.com/embed/[^\s)\]>]+)",
    re.IGNORECASE,
)
TEMPO_RE = re.compile(rf"(?P<a>{TS})\s*[-–—]\s*(?P<b>{TS})")
QUADRO_RE = re.compile(
    rf"^(?:quadro|frame|fotograma)\s+(?P<t>{TS})(?:\s+(?:por\s+|for\s+|durante\s+)?(?P<d>\d+(?:[.,]\d+)?)\s*s)?\s*$",
    re.IGNORECASE,
)
FONTE_LOCAL_RE = re.compile(r"^(?:fonte|source|v[íi]deo)\s*:\s*(?P<p>.+\.(?:mp4|mkv|mov|webm|m4v))\s*$", re.IGNORECASE)
BUSCA_COMENT_RE = re.compile(r"<!--\s*(?P<k>imagem|image|imagen|v[íi]deo)\s*:\s*(?P<q>.*?)\s*-->", re.IGNORECASE | re.DOTALL)
BUSCA_MD_RE = re.compile(r"!\[\s*(?:busca|buscar|search|b[úu]squeda)\s*:\s*(?P<q>[^\]]+)\]", re.IGNORECASE)
IMG_LOCAL_RE = re.compile(r"!\[[^\]]*\]\((?P<p>[^)\s]+\.(?:png|jpe?g|webp))\)", re.IGNORECASE)
HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*$")
FRONTMATTER_RE = re.compile(r"^---\s*\n.*?\n---\s*\n", re.DOTALL)
COMENTARIO_RE = re.compile(r"<!--.*?-->", re.DOTALL)
MARCA_BUSCA = "@@BUSCA@@"


@dataclass
class Segmento:
    tipo: str  # "slide", "corte" ou "quadro"
    titulo: str = ""
    inicio: str | None = None
    fim: str | None = None
    textos: list[str] = field(default_factory=list)
    narracao: str = ""
    fonte: str | None = None  # URL do YouTube ou caminho de vídeo local
    tempo: str | None = None  # instante do quadro
    duracao_quadro: float | None = None
    busca: str | None = None
    busca_tipo: str = "imagem"
    imagem_local: Path | None = None


def erro(msg: str, codigo: int = 1) -> None:
    print(f"Erro: {msg}", file=sys.stderr)
    raise SystemExit(codigo)


def aviso(msg: str, _vistos: set[str] = set()) -> None:  # noqa: B006
    if msg not in _vistos:
        _vistos.add(msg)
        print(f"Aviso: {msg}")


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


def normalizar_ts(ts: str) -> str:
    return ts.replace(",", ".")


def para_segundos(ts: str) -> float:
    partes = normalizar_ts(ts).split(":")
    try:
        valores = [float(p) for p in partes]
    except ValueError:
        erro(f"Minutagem inválida: {ts}")
    if len(valores) == 2:
        return valores[0] * 60 + valores[1]
    if len(valores) == 3:
        return valores[0] * 3600 + valores[1] * 60 + valores[2]
    erro(f"Minutagem inválida: {ts}")
    return 0.0


def ff_path(caminho: Path) -> str:
    """Escapa um caminho para uso dentro de filtros do FFmpeg."""
    texto = caminho.resolve().as_posix()
    return texto.replace("\\", "\\\\").replace("'", r"\'").replace(":", r"\:")


def baixar_url(url: str, destino: Path, cabecalhos: dict | None = None, timeout: int = 60) -> None:
    pedido = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, **(cabecalhos or {})})
    temp = destino.with_suffix(destino.suffix + ".part")
    with urllib.request.urlopen(pedido, timeout=timeout) as resp, temp.open("wb") as f:
        shutil.copyfileobj(resp, f)
    temp.replace(destino)


def obter_json(url: str, cabecalhos: dict | None = None) -> dict:
    pedido = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, **(cabecalhos or {})})
    with urllib.request.urlopen(pedido, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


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
        aviso("langdetect não instalado; usando pt. Rode: pip install langdetect")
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
# Fontes profissionais (Google Fonts, licença SIL OFL 1.1)
# --------------------------------------------------------------------------

_GF = "https://raw.githubusercontent.com/google/fonts/main/ofl"
FONTES_PRO = {
    # chave: (arquivo, família para o libass, URL da fonte, URL da licença OFL)
    "poppins": ("Poppins-ExtraBold.ttf", "Poppins ExtraBold", f"{_GF}/poppins/Poppins-ExtraBold.ttf", f"{_GF}/poppins/OFL.txt"),
    "poppins-semibold": ("Poppins-SemiBold.ttf", "Poppins SemiBold", f"{_GF}/poppins/Poppins-SemiBold.ttf", f"{_GF}/poppins/OFL.txt"),
    "montserrat": ("Montserrat-ExtraBold.ttf", "Montserrat ExtraBold",
                   "https://raw.githubusercontent.com/JulietaUla/Montserrat/master/fonts/ttf/Montserrat-ExtraBold.ttf",
                   "https://raw.githubusercontent.com/JulietaUla/Montserrat/master/OFL.txt"),
    "bebas": ("BebasNeue-Regular.ttf", "Bebas Neue", f"{_GF}/bebasneue/BebasNeue-Regular.ttf", f"{_GF}/bebasneue/OFL.txt"),
    "anton": ("Anton-Regular.ttf", "Anton", f"{_GF}/anton/Anton-Regular.ttf", f"{_GF}/anton/OFL.txt"),
}


def garantir_fonte_pro(chave: str) -> Path | None:
    """Baixa a fonte (e a licença OFL) para ./fontes na primeira execução."""
    if chave not in FONTES_PRO:
        return None
    arquivo, _familia, url, url_licenca = FONTES_PRO[chave]
    PASTA_FONTES.mkdir(parents=True, exist_ok=True)
    destino = PASTA_FONTES / arquivo
    licenca = PASTA_FONTES / f"OFL-{arquivo.split('-')[0]}.txt"
    try:
        if not destino.is_file():
            print(f"Baixando a fonte {arquivo} (Google Fonts, licença OFL)...")
            baixar_url(url, destino)
        if not licenca.is_file():
            baixar_url(url_licenca, licenca)
    except Exception as exc:  # noqa: BLE001
        aviso(f"não foi possível baixar a fonte {arquivo} ({exc}); usando fontes do sistema.")
        return destino if destino.is_file() else None
    return destino


def familia_da_fonte(caminho: Path) -> str | None:
    """Lê o nome da família (tabela 'name') de um .ttf/.otf/.ttc."""
    try:
        dados = caminho.read_bytes()
        deslocamento = 0
        if dados[:4] == b"ttcf":
            deslocamento = struct.unpack(">I", dados[12:16])[0]
        num_tabelas = struct.unpack(">H", dados[deslocamento + 4:deslocamento + 6])[0]
        for i in range(num_tabelas):
            reg = deslocamento + 12 + 16 * i
            tag, _chk, off, _tam = struct.unpack(">4sIII", dados[reg:reg + 16])
            if tag != b"name":
                continue
            _fmt, contagem, base = struct.unpack(">HHH", dados[off:off + 6])
            achados = {}
            for j in range(contagem):
                r = off + 6 + 12 * j
                plat, enc, _lang, nome_id, comp, desl = struct.unpack(">HHHHHH", dados[r:r + 12])
                if nome_id not in (1, 4):
                    continue
                bruto = dados[off + base + desl: off + base + desl + comp]
                texto = bruto.decode("utf-16-be", "ignore") if plat in (0, 3) else bruto.decode("latin-1", "ignore")
                achados.setdefault(nome_id, texto)
            return achados.get(1) or achados.get(4)
    except Exception:  # noqa: BLE001
        return None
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


def dimensao_video(caminho: Path) -> tuple[int, int]:
    saida = _ffprobe(
        ["-select_streams", "v:0", "-show_entries", "stream=width,height", "-of", "csv=p=0:s=x"],
        caminho,
    )
    m = re.fullmatch(r"(\d+)x(\d+)", saida.replace(",", "x").strip())
    if not m:
        return 0, 0
    return int(m.group(1)), int(m.group(2))


def fonte_horizontal(caminho: Path) -> bool:
    largura, altura = dimensao_video(caminho)
    return largura > altura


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
    texto = FRONTMATTER_RE.sub("", texto.replace("\r\n", "\n"), count=1)
    texto = re.sub(r"`{3}.*?`{3}", "", texto, flags=re.DOTALL)
    # Comentários de busca viram marcadores; os demais comentários são removidos.
    texto = BUSCA_COMENT_RE.sub(
        lambda m: f"\n{MARCA_BUSCA}{'video' if m.group('k').lower().startswith('v') else 'imagem'}|{m.group('q')}\n",
        texto)
    return COMENTARIO_RE.sub("", texto)


def parsear_roteiro(texto: str, base: Path | None = None) -> list[Segmento]:
    base = base or Path.cwd()
    linhas = limpar_markdown(texto).split("\n")

    secoes: list[tuple[str, list[str]]] = [("", [])]
    for linha in linhas:
        heading = HEADING_RE.match(linha)
        if heading:
            secoes.append((heading.group(2).strip(), []))
        else:
            secoes[-1][1].append(linha)

    segmentos: list[Segmento] = []
    fonte_atual: str | None = None
    for titulo, corpo in secoes:
        itens: list[tuple] = []  # ("corte", a, b, fonte) ou ("quadro", t, dur, fonte)
        bullets: list[str] = []
        paragrafos: list[str] = []
        atual: list[str] = []
        busca: str | None = None
        busca_tipo = "imagem"
        imagem_local: Path | None = None

        def fechar_paragrafo() -> None:
            if atual:
                paragrafos.append(" ".join(atual).strip())
                atual.clear()

        for linha in corpo:
            stripped = linha.strip()
            if stripped.startswith(MARCA_BUSCA):
                busca_tipo, busca = stripped[len(MARCA_BUSCA):].split("|", 1)
                busca = busca.strip() or None
                continue
            url = YOUTUBE_RE.search(stripped)
            if url:
                fechar_paragrafo()
                fonte_atual = url.group(0).rstrip(").,;")
                continue
            m = FONTE_LOCAL_RE.match(stripped)
            if m:
                fechar_paragrafo()
                caminho = Path(m.group("p").strip().strip("\"'")).expanduser()
                fonte_atual = str(caminho if caminho.is_absolute() else (base / caminho).resolve())
                continue
            m = BUSCA_MD_RE.search(stripped)
            if m:
                busca, busca_tipo = m.group("q").strip(), "imagem"
                stripped = BUSCA_MD_RE.sub("", stripped).strip()
            m = IMG_LOCAL_RE.search(stripped)
            if m:
                caminho = Path(m.group("p")).expanduser()
                imagem_local = caminho if caminho.is_absolute() else (base / caminho).resolve()
                stripped = IMG_LOCAL_RE.sub("", stripped).strip()
            if not stripped:
                fechar_paragrafo()
                continue
            m = TEMPO_RE.fullmatch(stripped)
            if m:
                fechar_paragrafo()
                itens.append(("corte", normalizar_ts(m.group("a")), normalizar_ts(m.group("b")), fonte_atual))
                continue
            m = QUADRO_RE.match(stripped)
            if m:
                fechar_paragrafo()
                dur = float(m.group("d").replace(",", ".")) if m.group("d") else None
                itens.append(("quadro", normalizar_ts(m.group("t")), dur, fonte_atual))
                continue
            if stripped.startswith(("- ", "* ", "+ ")):
                fechar_paragrafo()
                bullets.append(stripped[2:].strip())
                continue
            if re.match(r"^\d+[.)]\s+", stripped):
                fechar_paragrafo()
                bullets.append(re.sub(r"^\d+[.)]\s+", "", stripped).strip())
                continue
            atual.append(stripped)
        fechar_paragrafo()

        narracao = " ".join(paragrafos).strip()
        if not itens and not bullets and not narracao and not titulo and not imagem_local:
            continue
        if not itens:
            segmentos.append(Segmento("slide", titulo, textos=bullets[:], narracao=narracao, busca=busca,
                                      busca_tipo=busca_tipo, imagem_local=imagem_local))
            continue
        narracao_usada = False
        for item in itens:
            if item[0] == "corte":
                _, a, b, fonte = item
                if para_segundos(b) <= para_segundos(a):
                    erro(f"A minutagem {a}-{b} é inválida (o fim deve ser depois do início).")
                segmentos.append(Segmento("corte", titulo, a, b, bullets[:], "", fonte=fonte))
            else:
                _, t, dur, fonte = item
                segmentos.append(Segmento("quadro", titulo, textos=bullets[:],
                                          narracao="" if narracao_usada else narracao,
                                          fonte=fonte, tempo=t, duracao_quadro=dur))
                narracao_usada = True
    return segmentos


def montar_texto_slide(seg: Segmento, colunas: int) -> str:
    linhas: list[str] = []
    if seg.titulo:
        linhas.append(seg.titulo.strip())
    for item in seg.textos:
        linhas.append(f"• {item}")
    return quebrar("\n".join(linhas).strip(), colunas)


# --------------------------------------------------------------------------
# Narração (com tempo de cada palavra) e transcrição opcional
# --------------------------------------------------------------------------

def sintetizar(texto: str, destino: Path, voz: str) -> list[tuple[float, float, str]]:
    """Gera o MP3 e devolve [(início, fim, palavra)] a partir do WordBoundary."""
    try:
        import edge_tts
    except ImportError:
        erro("O pacote edge-tts não está instalado. Ative o venv e rode: pip install -r requirements.txt")

    palavras: list[tuple[float, float, str]] = []

    async def _gerar() -> None:
        try:
            comunicador = edge_tts.Communicate(texto, voz, boundary="WordBoundary")
        except TypeError:  # edge-tts < 7 já emite WordBoundary por padrão
            comunicador = edge_tts.Communicate(texto, voz)
        with destino.open("wb") as f:
            async for parte in comunicador.stream():
                if parte["type"] == "audio":
                    f.write(parte["data"])
                elif parte["type"] == "WordBoundary":
                    inicio = parte["offset"] / 10_000_000
                    palavras.append((inicio, inicio + parte["duration"] / 10_000_000, parte["text"]))

    try:
        asyncio.run(_gerar())
    except Exception as exc:  # noqa: BLE001
        if destino.exists():
            destino.unlink()
        erro(f"Falha ao gerar a narração com edge-tts. Confira a internet e o nome da voz ({voz}). Detalhe: {exc}")
    return palavras


def narrar_com_cache(texto: str, trabalho: Path, voz: str, forcar: bool) -> tuple[Path, list]:
    digest = hashlib.sha256(f"{voz}\n{texto}".encode("utf-8")).hexdigest()[:12]
    audio = trabalho / f"narracao_{digest}.mp3"
    tempos = trabalho / f"narracao_{digest}.json"
    if not forcar and audio.is_file() and audio.stat().st_size > 0 and tempos.is_file():
        return audio, json.loads(tempos.read_text(encoding="utf-8"))
    palavras = sintetizar(texto, audio, voz)
    tempos.write_text(json.dumps(palavras, ensure_ascii=False), encoding="utf-8")
    return audio, palavras


_MODELO_WHISPER = None


def transcrever_wav(wav: Path, idioma: str | None, modelo: str) -> tuple[list[tuple[float, float, str]], str]:
    """faster-whisper sobre um WAV 16 kHz mono. Devolve (palavras com pontuação, idioma detectado)."""
    global _MODELO_WHISPER
    from faster_whisper import WhisperModel
    if _MODELO_WHISPER is None:
        print(f"Carregando o modelo faster-whisper '{modelo}' (a primeira vez baixa o modelo)...")
        _MODELO_WHISPER = WhisperModel(modelo, device="cpu", compute_type="int8")
    lingua = None if not idioma or idioma.lower() == "auto" else idioma.split("-")[0].lower()
    # O áudio já sai do FFmpeg em 16 kHz mono; entregamos as amostras prontas
    # (evita depender do PyAV, que muda de API com frequência).
    import wave

    import numpy as np
    with wave.open(str(wav), "rb") as w:
        amostras = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0
    segmentos, info = _MODELO_WHISPER.transcribe(amostras, word_timestamps=True, language=lingua, vad_filter=True)
    palavras = [(float(w.start), float(w.end), w.word.strip()) for s in segmentos for w in (s.words or [])
                if w.word.strip()]
    return palavras, (info.language or lingua or "pt")


def transcrever(origem: Path, inicio: str | None, fim: str | None, trabalho: Path, idioma: str,
                modelo: str) -> list[tuple[float, float, str]]:
    """Transcrição local opcional dos cortes (--legendar-trechos)."""
    try:
        import faster_whisper  # noqa: F401
    except ImportError:
        aviso("--legendar-trechos precisa do faster-whisper: pip install faster-whisper")
        return []
    wav = trabalho / f"trecho_{hashlib.sha1(f'{origem}{inicio}{fim}'.encode()).hexdigest()[:10]}.wav"
    cmd = ["ffmpeg", "-y", "-loglevel", "error"]
    if inicio:
        cmd += ["-ss", inicio]
    if fim:
        cmd += ["-to", fim]
    cmd += ["-i", str(origem), "-vn", "-ac", "1", "-ar", "16000", str(wav)]
    rodar(cmd, "A extração de áudio para transcrição")
    try:
        return transcrever_wav(wav, idioma, modelo)[0]
    except Exception as exc:  # noqa: BLE001
        aviso(f"a transcrição com faster-whisper falhou ({exc}); o trecho fica sem legenda.")
        return []


# --------------------------------------------------------------------------
# Legendas animadas (ASS / libass)
# --------------------------------------------------------------------------

ESTILOS_LEGENDA = {
    # fonte, tamanho (fração do lado menor), maiúsculas, palavras por bloco,
    # contorno, sombra, caixa de fundo, efeito pop, cor de destaque padrão
    "tiktok": dict(fonte="poppins", tamanho=0.13, maiusculas=True, palavras=3, contorno=6, sombra=2,
                   caixa=False, pop=True, destaque="#FFE600"),
    "impacto": dict(fonte="anton", tamanho=0.15, maiusculas=True, palavras=2, contorno=7, sombra=3,
                    caixa=False, pop=True, destaque="#00E5FF"),
    "classico": dict(fonte="poppins-semibold", tamanho=0.075, maiusculas=False, palavras=7, contorno=14,
                     sombra=0, caixa=True, pop=False, destaque="#FFD54A"),
    "minimal": dict(fonte="montserrat", tamanho=0.07, maiusculas=False, palavras=5, contorno=2, sombra=1,
                    caixa=False, pop=False, destaque="#4FC3F7"),
}


def cor_ass(hex_cor: str, alfa: int = 0) -> str:
    h = hex_cor.strip().lstrip("#")
    if not re.fullmatch(r"[0-9a-fA-F]{6}", h):
        erro(f"Cor inválida: {hex_cor}. Use o formato #RRGGBB, ex.: #FFE600")
    r, g, b = h[0:2], h[2:4], h[4:6]
    return f"&H{alfa:02X}{b}{g}{r}".upper()


def _seg_ass(t: float) -> str:
    t = max(0.0, t)
    h = int(t // 3600)
    m = int((t % 3600) // 60)
    s = t % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def _limpa_ass(texto: str) -> str:
    return texto.replace("\\", "/").replace("{", "(").replace("}", ")").replace("\n", " ")


def gerar_ass(palavras: list, largura: int, altura: int, estilo: dict, familia: str, cor: str,
              destino: Path, duracao_total: float) -> Path | None:
    palavras = [(float(a), float(b), str(t)) for a, b, t in palavras if str(t).strip()]
    if not palavras:
        return None
    vertical = altura > largura
    menor = min(largura, altura)
    tamanho = max(24, int(menor * estilo["tamanho"]))
    if sum(largura_visual(c) == 2 for _a, _b, t in palavras for c in t) > len(palavras):
        tamanho = int(tamanho * 0.7)  # ideogramas são largos
    margem_v = int(altura * (0.24 if vertical else 0.09))
    margem_h = int(largura * 0.07)
    destaque = cor_ass(cor)
    branco, preto = "&H00FFFFFF", "&H00000000"
    fundo = "&H80000000" if estilo["caixa"] else "&H64000000"
    borda = 4 if estilo["caixa"] else 1  # 4 = uma caixa por linha (libass >= 0.17; versões antigas usam contorno)
    cab = [
        "[Script Info]", "ScriptType: v4.00+", f"PlayResX: {largura}", f"PlayResY: {altura}",
        "WrapStyle: 0", "ScaledBorderAndShadow: yes", "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, "
        "Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, "
        "MarginL, MarginR, MarginV, Encoding",
        f"Style: Legenda,{familia},{tamanho},{branco},{destaque},{fundo if estilo['caixa'] else preto},{fundo},0,0,0,0,"
        f"100,100,1,0,{borda},{estilo['contorno']},{estilo['sombra']},2,{margem_h},{margem_h},{margem_v},1",
        "", "[Events]", "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]
    # Agrupa em blocos curtos; pausas longas também quebram o bloco.
    por_bloco = estilo["palavras"]
    cjk = sum(largura_visual(c) == 2 for _a, _b, t in palavras for c in t) > len(palavras)
    # Largura útil da linha em "unidades visuais" (um ideograma CJK conta 2).
    limite_linha = max(6, int((largura - 2 * margem_h) / (tamanho * 0.5)))

    def larg(txt: str) -> int:
        return sum(largura_visual(c) for c in txt)

    blocos: list[list[tuple[float, float, str]]] = [[]]
    for p in palavras:
        atual_larg = sum(larg(x[2]) for x in blocos[-1])
        cheio = (atual_larg + larg(p[2]) > 2 * limite_linha) if cjk else len(blocos[-1]) >= por_bloco
        fim_frase = blocos[-1] and blocos[-1][-1][2].rstrip("\"')»”’").endswith(PONTUACAO_FINAL)
        if blocos[-1] and (cheio or fim_frase or p[0] - blocos[-1][-1][1] > 0.6):
            blocos.append([])
        blocos[-1].append(p)
    eventos = []
    for bi, bloco in enumerate(blocos):
        prox_bloco = blocos[bi + 1][0][0] if bi + 1 < len(blocos) else duracao_total
        for wi, (inicio, fim, _t) in enumerate(bloco):
            fim_evento = bloco[wi + 1][0] if wi + 1 < len(bloco) else min(max(fim + 0.25, fim), prox_bloco)
            if fim_evento <= inicio:
                fim_evento = inicio + 0.05
            partes = []
            texto_ev = ""
            larg_linha = 0
            for wj, (_a, _b, palavra) in enumerate(bloco):
                txt = _limpa_ass(palavra.upper() if estilo["maiusculas"] else palavra)
                if wj == wi:
                    efeito = f"\\c{destaque}"
                    if estilo["pop"]:
                        efeito += "\\fscx80\\fscy80\\t(0,90,\\fscx118\\fscy118)\\t(90,170,\\fscx100\\fscy100)"
                    peca = f"{{{efeito}}}{txt}{{\\r}}"
                else:
                    peca = txt
                # Sem espaço entre palavras de escritas CJK (japonês, chinês).
                junta = partes and largura_visual(bloco[wj - 1][2][-1:] or "a") == 2 and largura_visual(palavra[:1] or "a") == 2
                if cjk and partes and larg_linha + larg(palavra) > limite_linha:
                    texto_ev += "\\N"  # o libass não quebra linha sem espaços
                    larg_linha, junta = 0, True
                texto_ev += ("" if junta or not partes else " ") + peca
                larg_linha += larg(palavra)
                partes.append(peca)
            eventos.append(f"Dialogue: 0,{_seg_ass(inicio)},{_seg_ass(fim_evento)},Legenda,,0,0,0,,{texto_ev}")
    destino.write_text("\n".join(cab + eventos) + "\n", encoding="utf-8")
    return destino


# --------------------------------------------------------------------------
# Imagens e vídeos ilustrativos (Pexels / Pixabay)
# --------------------------------------------------------------------------

LOCALES_PEXELS = {"pt": "pt-BR", "en": "en-US", "es": "es-ES", "fr": "fr-FR", "it": "it-IT", "de": "de-DE",
                  "ja": "ja-JP", "zh": "zh-CN", "ko": "ko-KR", "ru": "ru-RU", "nl": "nl-NL", "pl": "pl-PL",
                  "tr": "tr-TR", "sv": "sv-SE", "cs": "cs-CZ", "id": "id-ID", "uk": "uk-UA", "el": "el-GR",
                  "th": "th-TH", "vi": "vi-VN", "da": "da-DK", "fi": "fi-FI", "nb": "nb-NO", "hu": "hu-HU"}


def escolher_provedor(preferido: str) -> str | None:
    if preferido in ("pexels", "auto") and os.environ.get("PEXELS_API_KEY"):
        return "pexels"
    if preferido in ("pixabay", "auto") and os.environ.get("PIXABAY_API_KEY"):
        return "pixabay"
    return None


def buscar_ilustracao(termo: str, tipo: str, vertical: bool, idioma: str, provedor: str,
                      cache: Path, largura: int) -> tuple[Path, str] | None:
    chave = hashlib.sha1(f"{provedor}|{tipo}|{vertical}|{termo.lower()}".encode()).hexdigest()[:14]
    meta = cache / f"{chave}.json"
    if meta.is_file():
        dados = json.loads(meta.read_text(encoding="utf-8"))
        if Path(dados["arquivo"]).is_file():
            return Path(dados["arquivo"]), dados["credito"]
    base = idioma.split("-")[0].lower()
    q = urllib.parse.quote(termo)
    try:
        if provedor == "pexels":
            cab = {"Authorization": os.environ["PEXELS_API_KEY"]}
            orient = "portrait" if vertical else "landscape"
            loc = LOCALES_PEXELS.get(base, "en-US")
            if tipo == "video":
                d = obter_json(f"https://api.pexels.com/videos/search?query={q}&orientation={orient}&per_page=3&locale={loc}", cab)
                if not d.get("videos"):
                    return None
                v = d["videos"][0]
                arquivos = [f for f in v["video_files"] if f.get("file_type") == "video/mp4" and f.get("width")]
                arquivos.sort(key=lambda f: abs(min(f["width"], f["height"]) - min(largura, 1080)))
                url, credito = arquivos[0]["link"], f"Vídeo: {v['user']['name']} / Pexels — {v['url']}"
                ext = ".mp4"
            else:
                d = obter_json(f"https://api.pexels.com/v1/search?query={q}&orientation={orient}&per_page=3&locale={loc}", cab)
                if not d.get("photos"):
                    return None
                f = d["photos"][0]
                url, credito = f["src"]["large2x"], f"Foto: {f['photographer']} / Pexels — {f['url']}"
                ext = ".jpg"
        else:
            chave_api = os.environ["PIXABAY_API_KEY"]
            orient = "vertical" if vertical else "horizontal"
            lang = base if base in {"pt", "en", "es", "fr", "it", "de", "ja", "zh", "ko", "ru", "nl", "pl", "tr", "sv", "cs", "id", "fi", "hu", "da", "no", "vi", "th", "bg", "ro", "el", "sk"} else "en"
            if tipo == "video":
                d = obter_json(f"https://pixabay.com/api/videos/?key={chave_api}&q={q}&per_page=3&safesearch=true&lang={lang}")
                if not d.get("hits"):
                    return None
                h = d["hits"][0]
                url, credito, ext = h["videos"]["medium"]["url"], f"Vídeo: {h['user']} / Pixabay — {h['pageURL']}", ".mp4"
            else:
                d = obter_json(f"https://pixabay.com/api/?key={chave_api}&q={q}&image_type=photo&orientation={orient}&per_page=3&safesearch=true&lang={lang}")
                if not d.get("hits"):
                    return None
                h = d["hits"][0]
                url, credito, ext = h["largeImageURL"], f"Imagem: {h['user']} / Pixabay — {h['pageURL']}", ".jpg"
        arquivo = cache / f"{chave}{ext}"
        baixar_url(url, arquivo, timeout=120)
    except Exception as exc:  # noqa: BLE001
        aviso(f"falha ao buscar ilustração para '{termo}' ({exc}); usando fundo liso.")
        return None
    meta.write_text(json.dumps({"arquivo": str(arquivo), "credito": credito, "termo": termo}, ensure_ascii=False),
                    encoding="utf-8")
    return arquivo, credito


# --------------------------------------------------------------------------
# YouTube / vídeos-fonte
# --------------------------------------------------------------------------

def id_fonte(fonte: str) -> str:
    m = re.search(r"(?:v=|youtu\.be/|shorts/|embed/)([A-Za-z0-9_-]{6,})", fonte)
    return m.group(1) if m else hashlib.sha1(fonte.encode()).hexdigest()[:10]


def eh_local(fonte: str) -> bool:
    return not fonte.lower().startswith(("http://", "https://"))


def _yt_base(cookies: str | None) -> list[str]:
    cmd = [sys.executable, "-m", "yt_dlp", "--quiet", "--no-warnings", "--no-playlist",
           "-f", "bv*[height<=1080]+ba/b[height<=1080]/bv*+ba/b", "--merge-output-format", "mp4"]
    if cookies:
        cmd += ["--cookies-from-browser", cookies]
    return cmd


def baixar_fonte(url: str, destino: Path, forcar: bool, cookies: str | None) -> None:
    if destino.is_file() and destino.stat().st_size > 0 and not forcar:
        print(f"Usando cache local: {destino.name}")
        return
    if destino.exists():
        destino.unlink()
    print(f"Baixando o vídeo-fonte com yt-dlp ({url})...")
    rodar([*_yt_base(cookies), "-o", str(destino), url], "O download com yt-dlp")
    if not destino.is_file() or destino.stat().st_size == 0:
        erro("O yt-dlp terminou, mas o vídeo não foi criado. Atualize o yt-dlp (pip install -U yt-dlp).")


def baixar_trecho(url: str, inicio: str, fim: str, destino: Path, forcar: bool, cookies: str | None) -> None:
    if destino.is_file() and destino.stat().st_size > 0 and not forcar:
        print(f"Usando cache do trecho {inicio}-{fim}")
        return
    if destino.exists():
        destino.unlink()
    print(f"Baixando só o trecho {inicio}-{fim} (cortes precisos)...")
    rodar([*_yt_base(cookies), "--force-keyframes-at-cuts", "--download-sections", f"*{inicio}-{fim}",
           "-o", str(destino), url], f"O download do trecho {inicio}-{fim}")


# --------------------------------------------------------------------------
# Renderização
# --------------------------------------------------------------------------

SAIDA_PADRAO = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", "-c:a", "aac",
                "-ar", str(AUDIO_RATE), "-ac", "2", "-b:a", "192k", "-movflags", "+faststart"]


def filtro_ken_burns(largura: int, altura: int, quadros: int, variante: int) -> str:
    zmax = 1.18
    passo = (zmax - 1.0) / max(quadros, 1)
    pre = (f"scale={largura * 2}:{altura * 2}:force_original_aspect_ratio=increase,"
           f"crop={largura * 2}:{altura * 2},")
    if variante % 3 == 0:  # aproxima no centro
        zp = f"z='min(zoom+{passo:.6f},{zmax})':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
    elif variante % 3 == 1:  # afasta
        zp = f"z='if(eq(on,0),{zmax},max(zoom-{passo:.6f},1.0))':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
    else:  # panorâmica lateral com leve zoom
        zp = f"z='{(zmax + 1) / 2:.3f}':x='(iw-iw/zoom)*on/{max(quadros, 1)}':y='ih/2-(ih/zoom/2)'"
    return pre + f"zoompan={zp}:d={quadros}:s={largura}x{altura}:fps={FPS}"


def filtro_sobreposicoes(largura: int, altura: int, texto_path: Path | None, fonte: str | None,
                         posicao: str, escurecer: bool, ass: Path | None) -> str:
    partes = []
    if escurecer:
        partes.append("drawbox=x=0:y=0:w=iw:h=ih:color=black@0.45:t=fill")
    if texto_path is not None:
        fs = max(28, min(largura, altura) // 18)
        y = {"centro": "(h-text_h)/2", "topo": f"{int(altura * 0.12)}",
             "base": f"h-text_h-{max(80, altura // 8)}"}[posicao]
        dt = [f"textfile='{ff_path(texto_path)}'", "reload=0", f"fontsize={fs}", "fontcolor=white",
              "line_spacing=14", "x=(w-text_w)/2", f"y={y}", "box=1", "boxcolor=black@0.55", "boxborderw=24",
              "shadowcolor=black@0.6", "shadowx=2", "shadowy=2"]
        if fonte:
            dt.insert(0, f"fontfile='{ff_path(Path(fonte))}'")
        partes.append("drawtext=" + ":".join(dt))
    if ass is not None:
        sub = f"subtitles=filename='{ff_path(ass)}'"
        if PASTA_FONTES.is_dir():
            sub += f":fontsdir='{ff_path(PASTA_FONTES)}'"
        partes.append(sub)
    return ",".join(partes)


def montar_vf(base: str, extra: str) -> str:
    base += ",setsar=1,format=yuv420p"
    return f"{base},{extra}" if extra else base


def filtro_padrao_corte(largura: int, altura: int) -> str:
    return (f"scale={largura}:{altura}:force_original_aspect_ratio=decrease,"
            f"pad={largura}:{altura}:(ow-iw)/2:(oh-ih)/2,fps={FPS}")


def filtro_centro_vertical(largura: int, altura: int) -> str:
    """Recorta a faixa central no aspecto de saída (9:16 em 1080x1920) e escala."""
    # Largura par: floor(ih * W/H / 2) * 2. Equivale ao crop=ih*(9/16) do usuário,
    # com arredondamento seguro para yuv420p.
    return (f"crop=floor(ih*{largura}/{altura}/2)*2:ih:"
            f"(iw-floor(ih*{largura}/{altura}/2)*2)/2:0,"
            f"scale={largura}:{altura},fps={FPS}")


def filtro_dividido_vertical(largura: int, altura: int) -> str:
    """Empilha as duas metades horizontais (podcast com 2 pessoas) em 9:16.

    Precisa de -filter_complex (dois recortes do mesmo [0:v]).
    """
    meia = (altura // 2) - (altura // 2) % 2
    metade = "floor(iw/4)*2"
    return (
        f"[0:v]crop={metade}:ih:0:0,scale={largura}:{meia}:force_original_aspect_ratio=increase,"
        f"crop={largura}:{meia}[top];"
        f"[0:v]crop={metade}:ih:iw-{metade}:0,scale={largura}:{meia}:force_original_aspect_ratio=increase,"
        f"crop={largura}:{meia}[bot];"
        f"[top][bot]vstack=inputs=2,fps={FPS}"
    )


def cadeia_enquadramento(largura: int, altura: int, origem: Path, modo: str) -> tuple[str, bool]:
    """Devolve (filtro, usar_filter_complex). Só aplica centro/dividido em 9:16 com fonte 16:9."""
    vertical = altura > largura
    modo = (modo or "padrao").lower()
    if not vertical or modo == "padrao" or not fonte_horizontal(origem):
        return filtro_padrao_corte(largura, altura), False
    if modo == "dividido":
        return filtro_dividido_vertical(largura, altura), True
    return filtro_centro_vertical(largura, altura), False


def renderizar_fundo(destino: Path, largura: int, altura: int, dur: float, audio: Path | None,
                     fundo: tuple[str, Path] | None, extra: str, variante: int,
                     audio_ss: float | None = None) -> None:
    """Slide ou quadro: fundo liso, imagem (Ken Burns) ou vídeo em loop + áudio."""
    quadros = max(1, math.ceil(dur * FPS))
    cmd = ["ffmpeg", "-y", "-loglevel", "error"]
    if fundo is None:
        cmd += ["-f", "lavfi", "-i", f"color=c={COR_FUNDO}:s={largura}x{altura}:r={FPS}"]
        base = "null"
    elif fundo[0] == "imagem":
        cmd += ["-i", str(fundo[1])]
        base = filtro_ken_burns(largura, altura, quadros, variante)
    else:
        cmd += ["-stream_loop", "-1", "-i", str(fundo[1])]
        base = (f"scale={largura}:{altura}:force_original_aspect_ratio=increase,crop={largura}:{altura},fps={FPS}")
    if audio is not None:
        if audio_ss is not None:  # trecho da voz gravada
            cmd += ["-ss", f"{audio_ss:.3f}", "-t", f"{dur:.3f}"]
        cmd += ["-i", str(audio)]
        af = ["-af", f"apad,aresample={AUDIO_RATE}"]
    else:
        cmd += ["-f", "lavfi", "-i", f"anullsrc=channel_layout=stereo:sample_rate={AUDIO_RATE}"]
        af = []
    cmd += ["-map", "0:v:0", "-map", "1:a:0", "-vf", montar_vf(base, extra), *af,
            "-t", f"{dur:.3f}", "-r", str(FPS), *SAIDA_PADRAO, str(destino)]
    rodar(cmd, f"A renderização de {destino.name}")


SILENCIO_MIN_PADRAO = 0.6
SILENCIO_RESPIRO_PADRAO = 0.15
SILENCIO_LIMIAR_PADRAO = -35.0


def detectar_silencios(origem: Path, min_dur: float, limiar_db: float) -> list[tuple[float, float]]:
    """Detecta pausas com o silencedetect do FFmpeg. Tempos em segundos a partir do início do arquivo."""
    nulo = "NUL" if platform.system() == "Windows" else "/dev/null"
    cmd = [
        "ffmpeg", "-hide_banner", "-nostats",
        "-i", str(origem), "-vn",
        "-af", f"silencedetect=noise={limiar_db}dB:d={min_dur}",
        "-f", "null", nulo,
    ]
    resultado = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    texto = (resultado.stderr or "") + (resultado.stdout or "")
    if resultado.returncode != 0 and not re.search(r"silence_start:", texto):
        aviso(f"não consegui detectar silêncios ({(resultado.stderr or '')[-300:]}). O corte fica inteiro.")
        return []
    silencios: list[tuple[float, float]] = []
    inicio_s: float | None = None
    for linha in texto.splitlines():
        m = re.search(r"silence_start:\s*(-?\d+(?:\.\d+)?)", linha)
        if m:
            inicio_s = max(0.0, float(m.group(1)))
            continue
        m = re.search(r"silence_end:\s*(-?\d+(?:\.\d+)?)", linha)
        if m and inicio_s is not None:
            silencios.append((inicio_s, max(float(m.group(1)), inicio_s)))
            inicio_s = None
    if inicio_s is not None:
        silencios.append((inicio_s, duracao(origem)))
    return silencios


def faixas_de_fala(duracao_total: float, silencios: list[tuple[float, float]],
                   respiro: float) -> list[tuple[float, float]]:
    """Intervalos a manter: tira silêncios longos, deixando `respiro` de cada lado."""
    if duracao_total <= 0.04:
        return [(0.0, max(duracao_total, 0.0))]
    a_cortar: list[tuple[float, float]] = []
    for ini, fim in silencios:
        a, b = ini + respiro, fim - respiro
        if b - a > 0.02:
            a_cortar.append((max(0.0, a), min(duracao_total, b)))
    if not a_cortar:
        return [(0.0, duracao_total)]
    mantidas: list[tuple[float, float]] = []
    cursor = 0.0
    for a, b in sorted(a_cortar):
        if a > cursor + 0.04:
            mantidas.append((cursor, a))
        cursor = max(cursor, b)
    if duracao_total > cursor + 0.04:
        mantidas.append((cursor, duracao_total))
    return mantidas or [(0.0, duracao_total)]


def juntar_faixas_av(origem: Path, faixas: list[tuple[float, float]], destino: Path) -> None:
    """Recorta e concatena faixas de vídeo e áudio no mesmo ritmo (um único filter_complex)."""
    n = len(faixas)
    if n == 0:
        erro("Nenhuma faixa com fala sobrou depois de --cortar-silencios.")
    tem = tem_audio(origem)
    filtros: list[str] = []
    elos: list[str] = []
    for i, (a, b) in enumerate(faixas):
        filtros.append(f"[0:v]trim=start={a:.4f}:end={b:.4f},setpts=PTS-STARTPTS[v{i}]")
        if tem:
            filtros.append(f"[0:a]atrim=start={a:.4f}:end={b:.4f},asetpts=PTS-STARTPTS[a{i}]")
            elos += [f"[v{i}]", f"[a{i}]"]
        else:
            elos.append(f"[v{i}]")
    if tem:
        filtros.append(f"{''.join(elos)}concat=n={n}:v=1:a=1[v][a]")
        mapas = ["-map", "[v]", "-map", "[a]"]
    else:
        filtros.append(f"{''.join(elos)}concat=n={n}:v=1:a=0[v]")
        mapas = ["-map", "[v]"]
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-i", str(origem),
           "-filter_complex", ";".join(filtros), *mapas, *SAIDA_PADRAO, str(destino)]
    rodar(cmd, "O corte dos silêncios do trecho")


def remover_pausas_do_corte(origem: Path, inicio: str | None, fim: str | None, trabalho: Path,
                            min_dur: float, respiro: float, limiar: float,
                            forcar: bool) -> tuple[Path, str | None, str | None]:
    """Tira silêncios longos de um corte (vídeo e áudio juntos). Se cortou, devolve um MP4 já enxuto sem minutagem."""
    chave = hashlib.sha1(
        f"{origem.resolve()}|{inicio}|{fim}|{min_dur}|{respiro}|{limiar}".encode("utf-8", errors="replace")
    ).hexdigest()[:12]
    destino = trabalho / f"sem_pausa_{chave}.mp4"
    if destino.is_file() and destino.stat().st_size > 0 and not forcar:
        print(f"Usando cache do trecho sem pausas ({destino.name})")
        return destino, None, None

    # Primeiro materializa o intervalo, para os tempos do silencedetect começarem em zero.
    if inicio is None and fim is None:
        bruto = origem
    else:
        bruto = trabalho / f"bruto_{chave}.mp4"
        if not bruto.is_file() or bruto.stat().st_size == 0 or forcar:
            cmd = ["ffmpeg", "-y", "-loglevel", "error"]
            if inicio is not None:
                cmd += ["-ss", inicio]
            if fim is not None:
                cmd += ["-to", fim]
            cmd += ["-i", str(origem), *SAIDA_PADRAO, str(bruto)]
            rodar(cmd, "A extração do trecho para cortar silêncios")

    if not tem_audio(bruto):
        aviso("o trecho não tem áudio; --cortar-silencios é ignorado neste corte.")
        return origem, inicio, fim

    dur = duracao(bruto)
    silencios = detectar_silencios(bruto, min_dur, limiar)
    faixas = faixas_de_fala(dur, silencios, respiro)
    if not silencios or (len(faixas) == 1 and faixas[0][0] <= 0.02 and abs(faixas[0][1] - dur) <= 0.08):
        print("Nenhum silêncio longo para cortar neste trecho.")
        return origem, inicio, fim

    retirado = max(0.0, dur - sum(b - a for a, b in faixas))
    print(f"Cortando silêncios do trecho: {len(silencios)} pausa(s), cerca de {retirado:.1f} s a menos "
          f"(mín. {min_dur:.2f}s, respiro {respiro:.2f}s, limiar {limiar:g} dB).")
    juntar_faixas_av(bruto, faixas, destino)
    return destino, None, None


def renderizar_corte(origem: Path, destino: Path, largura: int, altura: int, inicio: str | None,
                     fim: str | None, extra: str, enquadramento: str = "padrao") -> None:
    # -ss antes de -i com recodificação = corte preciso no quadro (não só em keyframes).
    cmd = ["ffmpeg", "-y", "-loglevel", "error"]
    if inicio is not None:
        cmd += ["-ss", inicio]
    if fim is not None:
        cmd += ["-to", fim]
    cmd += ["-i", str(origem)]
    tem = tem_audio(origem)
    if not tem:
        cmd += ["-f", "lavfi", "-i", f"anullsrc=channel_layout=stereo:sample_rate={AUDIO_RATE}"]
    base, complexo = cadeia_enquadramento(largura, altura, origem, enquadramento)
    vf = montar_vf(base, extra)
    if complexo:
        # montar_vf entra no final da cadeia do vstack; o resultado é rotulado [v].
        cmd += ["-filter_complex", f"{vf}[v]", "-map", "[v]", "-map", "0:a:0" if tem else "1:a:0"]
        if not tem:
            cmd += ["-shortest"]
    else:
        if tem:
            cmd += ["-map", "0:v:0", "-map", "0:a:0"]
        else:
            cmd += ["-map", "0:v:0", "-map", "1:a:0", "-shortest"]
        cmd += ["-vf", vf]
    cmd += [*SAIDA_PADRAO, str(destino)]
    rodar(cmd, f"O corte {destino.name}")


def extrair_quadro(origem: Path, instante: str | None, destino: Path, forcar: bool) -> None:
    if destino.is_file() and not forcar:
        return
    cmd = ["ffmpeg", "-y", "-loglevel", "error"]
    if instante:
        cmd += ["-ss", instante]
    cmd += ["-i", str(origem), "-frames:v", "1", "-q:v", "2", str(destino)]
    rodar(cmd, f"A extração do quadro {instante or ''}")


def concatenar(partes: list[Path], destino: Path, trabalho: Path) -> None:
    lista = trabalho / "concat.txt"
    linhas = [f"file '{p.resolve().as_posix().replace(chr(39), chr(39) + chr(92) + chr(39) + chr(39))}'" for p in partes]
    lista.write_text("\n".join(linhas) + "\n", encoding="utf-8")
    rodar(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(lista),
           "-c", "copy", "-movflags", "+faststart", str(destino)], "A concatenação final")


def renderizar_corte_voz(origem: Path, destino: Path, largura: int, altura: int, inicio: str | None,
                         dur: float, voz: Path, voz_ss: float, extra: str,
                         enquadramento: str = "padrao") -> None:
    """Corte com a voz gravada por cima e o áudio original abaixado (ducking) enquanto a voz fala."""
    cmd = ["ffmpeg", "-y", "-loglevel", "error"]
    if inicio is not None:
        cmd += ["-ss", inicio]
    cmd += ["-t", f"{dur:.3f}", "-i", str(origem), "-ss", f"{voz_ss:.3f}", "-t", f"{dur:.3f}", "-i", str(voz)]
    base, complexo = cadeia_enquadramento(largura, altura, origem, enquadramento)
    if not complexo:
        base = base + ",tpad=stop_mode=clone:stop_duration=1"
    vf = montar_vf(base, extra)
    if complexo:
        # A cadeia já começa em [0:v]...; acrescenta tpad no fim e rotula [v].
        video = f"{vf},tpad=stop_mode=clone:stop_duration=1[v]"
    else:
        video = f"[0:v]{vf}[v]"
    if tem_audio(origem):
        fc = (f"{video};[0:a]aresample={AUDIO_RATE},volume=0.8[o];"
              f"[1:a]aresample={AUDIO_RATE},asplit=2[v1][v2];"
              "[o][v1]sidechaincompress=threshold=0.02:ratio=12:attack=10:release=350[d];"
              "[d][v2]amix=inputs=2:duration=longest:normalize=0[a]")
    else:
        fc = f"{video};[1:a]aresample={AUDIO_RATE}[a]"
    cmd += ["-filter_complex", fc, "-map", "[v]", "-map", "[a]", "-t", f"{dur:.3f}", *SAIDA_PADRAO, str(destino)]
    rodar(cmd, f"O corte com voz {destino.name}")


# --------------------------------------------------------------------------
# Voz gravada pelo usuário (--audio): limpeza, transcrição, cenas e alinhamento
# --------------------------------------------------------------------------

PONTUACAO_FINAL = (".", "?", "!", "…", "。", "！", "？")
CHAVE_ENGANO = "O modo --audio precisa do faster-whisper (transcrição local). Instale com:\n  pip install faster-whisper"

STOPWORDS = {
    "pt": "a o as os um uma uns umas de do da dos das em no na nos nas por para com sem sob sobre entre ate "
          "e ou mas que se como quando onde porque pois ja nao sim mais menos muito muita muitos muitas "
          "ele ela eles elas eu tu voce voces nos nosso nossa seu sua seus suas meu minha meus minhas "
          "isso isto esse essa esses essas aquele aquela este esta estes estas ao aos aquilo "
          "ser sao era foi fui sou esta estao estava tem tinha ter tenho temos ha vai vou vamos fazer faz "
          "pode podem tambem so ainda entao assim aqui ali la ai depois antes cada outro outra todo toda todos todas".split(),
    "en": "a an the and or but if of to in on at by for with from as is are was were be been being am it its "
          "this that these those i you he she we they me him her us them my your his our their not no yes so "
          "do does did done have has had will would can could should may might just very more most some any "
          "than then there here when where what which who how why about into over after before up down out".split(),
    "es": "el la los las un una unos unas de del al en por para con sin sobre entre y o pero que se como cuando "
          "donde porque ya no si mas menos muy mucho mucha muchos muchas el ella ellos ellas yo tu usted nosotros "
          "su sus mi mis este esta estos estas ese esa eso esto aquel ser es son era fue soy esta estan estaba "
          "tiene tenia tener tengo hay va voy vamos hacer puede tambien solo aun entonces asi aqui alli despues antes "
          "cada otro otra todo toda todos todas lo le les me te nos".split(),
    "fr": "le la les un une des de du au aux en dans par pour avec sans sur sous entre et ou mais que qui se "
          "comme quand ou parce deja ne pas non oui plus moins tres il elle ils elles je tu vous nous son sa ses "
          "mon ma mes ce cet cette ces etre est sont etait suis avoir a ont avait fait faire peut aussi seulement "
          "encore alors ici apres avant chaque autre tout toute tous toutes y lui leur leurs".split(),
    "de": "der die das den dem des ein eine einen einem einer und oder aber dass wenn als wie wo weil schon nicht "
          "kein ja nein mehr sehr er sie es wir ihr ich du mein dein sein unser zu von mit bei nach aus auf in an "
          "fur uber unter vor ist sind war waren bin hat haben hatte wird werden kann auch nur noch dann hier "
          "jeder andere alle dieser diese dieses".split(),
    "it": "il lo la i gli le un una uno di del della dei delle a al alla ai alle da dal in nel nella con su per "
          "tra fra e o ma che se come quando dove perche gia non si no piu meno molto lui lei loro io tu noi voi "
          "suo sua suoi sue mio mia questo questa questi queste quello essere e sono era fu sei ha hanno aveva "
          "fare puo anche solo ancora allora qui dopo prima ogni altro altra tutto tutta tutti tutte".split(),
}


def _sem_acento(t: str) -> str:
    t = unicodedata.normalize("NFKD", t.casefold())
    return "".join(c for c in t if not unicodedata.combining(c))


def exigir_whisper() -> None:
    try:
        import faster_whisper  # noqa: F401
    except ImportError:
        erro(CHAVE_ENGANO)


def preparar_audio(origem: Path, trabalho: Path, limpar: bool, cortar: bool, forcar: bool) -> Path:
    """Converte qualquer áudio (ou o áudio de um vídeo) em WAV 48 kHz estéreo, com limpeza opcional."""
    if not tem_audio(origem):
        erro(f"O arquivo não tem faixa de áudio: {origem}")
    st = origem.stat()
    chave = hashlib.sha1(f"{origem}|{st.st_size}|{st.st_mtime_ns}|{limpar}|{cortar}".encode()).hexdigest()[:10]
    destino = trabalho / f"audio_{chave}.wav"
    if destino.is_file() and destino.stat().st_size > 0 and not forcar:
        return destino
    filtros: list[str] = []
    if limpar:
        filtros += ["highpass=f=80", "afftdn=nf=-25"]
    if cortar:
        filtros.append("silenceremove=start_periods=1:start_threshold=-45dB:stop_periods=-1:"
                       "stop_duration=0.8:stop_threshold=-45dB:stop_silence=0.35")
    if limpar:
        filtros.append("loudnorm=I=-14:TP=-1.5:LRA=11")
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-i", str(origem), "-vn"]
    if filtros:
        cmd += ["-af", ",".join(filtros)]
    cmd += ["-ar", str(AUDIO_RATE), "-ac", "2", "-c:a", "pcm_s16le", str(destino)]
    print("Preparando o áudio" + (" (limpeza)" if limpar else "") + (" (cortando silêncios)" if cortar else "") + "...")
    rodar(cmd, "A preparação do áudio")
    return destino


def transcrever_audio(master: Path, trabalho: Path, idioma: str | None, modelo: str,
                      forcar: bool) -> tuple[list[tuple[float, float, str]], str]:
    """Transcrição com tempo de cada palavra (pontuação mantida). Devolve (palavras, idioma)."""
    chave = f"{master.stem}_{modelo}_{(idioma or 'auto').split('-')[0].lower()}"
    cache = trabalho / f"transcricao_{chave}.json"
    if cache.is_file() and not forcar:
        dados = json.loads(cache.read_text(encoding="utf-8"))
        return [tuple(p) for p in dados["palavras"]], dados["idioma"]
    exigir_whisper()
    wav16 = trabalho / f"{master.stem}_16k.wav"
    rodar(["ffmpeg", "-y", "-loglevel", "error", "-i", str(master), "-ac", "1", "-ar", "16000", str(wav16)],
          "A conversão do áudio para a transcrição")
    print(f"Transcrevendo com faster-whisper '{modelo}' (a primeira vez baixa o modelo; pode demorar)...")
    try:
        palavras, lingua = transcrever_wav(wav16, idioma, modelo)
    except Exception as exc:  # noqa: BLE001
        erro(f"A transcrição falhou: {exc}\nSe o modelo não baixou, confira a internet ou tente --modelo-whisper base.")
    if not palavras:
        erro("Não encontrei fala no áudio. Confira o arquivo (volume, idioma) ou tente --modelo-whisper medium.")
    cache.write_text(json.dumps({"palavras": palavras, "idioma": lingua}, ensure_ascii=False), encoding="utf-8")
    return palavras, lingua


def _agrupar_pontuacao(palavras: list[tuple[float, float, str]]) -> list[tuple[float, float, str]]:
    """Cola símbolos soltos (— , ?) na palavra anterior."""
    saida: list[tuple[float, float, str]] = []
    for ini, fim, txt in palavras:
        if saida and not any(c.isalnum() for c in txt):
            a, _b, t = saida[-1]
            saida[-1] = (a, max(fim, _b), t + txt)
        else:
            saida.append((ini, fim, txt))
    return saida


def dividir_frases(palavras: list) -> list[list]:
    frases: list[list] = [[]]
    for p in palavras:
        atual = frases[-1]
        if atual:
            pausa = p[0] - atual[-1][1]
            longa = p[0] - atual[0][0] > 12.0 and (atual[-1][2].endswith((",", ";", ":")) or pausa > 0.3)
            if pausa > 0.8 or longa:
                frases.append([])
        frases[-1].append(p)
        if p[2].rstrip("\"')»”’").endswith(PONTUACAO_FINAL):
            frases.append([])
    return [f for f in frases if f]


def palavras_chave(texto: str, idioma: str, n: int = 3) -> list[str]:
    escrita = detectar_escrita(texto)
    if escrita in {"cjk", "hangul"}:
        return [texto.strip().replace(" ", "")[:10]]
    base = idioma.split("-")[0].lower()
    parar = set(STOPWORDS.get(base, [])) if escrita == "latin" else set()
    contagem: dict[str, dict] = {}
    inicio_frase = True
    for bruto in re.findall(r"\S+", texto):
        palavra = re.sub(r"^\W+|\W+$", "", bruto)
        if re.fullmatch(r"[^\W\d_]{3,}", palavra):
            chave = _sem_acento(palavra)
            if chave not in parar and (escrita != "latin" or len(chave) >= 4):
                d = contagem.setdefault(chave, {"forma": palavra, "n": 0, "nome": False, "pos": len(contagem)})
                d["n"] += 1
                if palavra[:1].isupper() and not inicio_frase:
                    d["nome"] = True
                    d["forma"] = palavra
        inicio_frase = bruto.endswith(PONTUACAO_FINAL)
    def pontos(d: dict) -> float:
        forma = _sem_acento(d["forma"])
        verbo = base in {"pt", "es", "it", "fr"} and len(forma) > 4 and forma.endswith(
            ("ando", "endo", "indo", "amos", "emos", "imos", "am", "em", "ar", "er", "ir", "ou", "ava", "ia"))
        return d["n"] * 2 + min(len(forma), 12) / 4 + (1.5 if d["nome"] else 0) - (1.5 if verbo else 0)

    return [d["forma"] for d in sorted(contagem.values(), key=lambda d: (-pontos(d), d["pos"]))[:n]]


def montar_cenas_audio(palavras: list, total: float, idioma: str, ilustrar: str | None,
                       com_titulos: bool) -> tuple[list[Segmento], list[float]]:
    """Modo só-áudio: divide em frases/pausas, agrupa em cenas de ~6 s e escolhe título e busca."""
    cenas: list[list] = [[]]
    for f in dividir_frases(palavras):
        atual = cenas[-1]
        dur_atual = (atual[-1][1] - atual[0][0]) if atual else 0.0
        dur_f = f[-1][1] - f[0][0]
        if atual and (dur_atual >= 6.0 or dur_atual + dur_f > 11.0):
            cenas.append([])
        cenas[-1].extend(f)
    cenas = [c for c in cenas if c]
    limites = [0.0]
    for a, b in zip(cenas, cenas[1:]):
        limites.append((a[-1][1] + b[0][0]) / 2)
    limites.append(total)
    segmentos: list[Segmento] = []
    for c in cenas:
        texto = " ".join(p[2] for p in c)
        chaves = palavras_chave(texto, idioma)
        titulo = " · ".join(k[:1].upper() + k[1:] for k in chaves[:2]) if com_titulos else ""
        segmentos.append(Segmento("slide", titulo, narracao=texto, busca=" ".join(chaves[:2]) or None,
                                  busca_tipo=ilustrar or "imagem"))
    return segmentos, limites


def _quebrar_tokens(texto: str) -> list[str]:
    saida: list[str] = []
    for tok in texto.split():
        if any(largura_visual(c) == 2 for c in tok):
            saida.extend(list(tok))
        else:
            saida.append(tok)
    return saida


def _chave_tok(t: str) -> str:
    return re.sub(r"\W", "", _sem_acento(t))[:6]


def alinhar(textos: list[str], palavras: list) -> tuple[list, float]:
    """Alinha o texto de cada trecho do roteiro às palavras transcritas.

    Devolve ([(início, fim, razão_casada) ou None], confiança). Usa difflib sobre tokens
    normalizados e interpola entre as âncoras; se quase nada casar, divide proporcionalmente.
    """
    audio: list[tuple[str, float, float]] = []
    for ini, fim, t in palavras:
        subs = _quebrar_tokens(t) or [t]
        d = (fim - ini) / len(subs)
        for k, s in enumerate(subs):
            c = _chave_tok(s)
            if c:
                audio.append((c, ini + k * d, ini + (k + 1) * d))
    roteiro: list[str] = []
    dono: list[int] = []
    for si, tx in enumerate(textos):
        for s in _quebrar_tokens(tx):
            c = _chave_tok(s)
            if c:
                roteiro.append(c)
                dono.append(si)
    if not roteiro or not audio:
        return [None] * len(textos), 0.0
    sm = difflib.SequenceMatcher(None, roteiro, [a[0] for a in audio], autojunk=False)
    ancoras: dict[int, int] = {}
    for b in sm.get_matching_blocks():
        if b.size >= 2 or (b.size == 1 and len(roteiro[b.a]) >= 5):
            for k in range(b.size):
                ancoras[b.a + k] = b.b + k
    confianca = len(ancoras) / len(roteiro)
    nr, na = len(roteiro), len(audio)
    if confianca < 0.3:
        mapa = [min(na - 1, int(i * na / nr)) for i in range(nr)]
    else:
        pts = [(-1, -1)] + sorted(ancoras.items()) + [(nr, na)]
        mapa, j = [], 0
        for i in range(nr):
            while pts[j + 1][0] <= i and j + 1 < len(pts) - 1:
                j += 1
            (pr, pa), (nx, nxa) = pts[j], pts[j + 1]
            if i in ancoras:
                mapa.append(ancoras[i])
            else:
                mapa.append(int(round(pa + (i - pr) * (nxa - pa) / max(nx - pr, 1))))
        mapa = [min(max(m, 0), na - 1) for m in mapa]
    resultado: list = [None] * len(textos)
    for si in range(len(textos)):
        idx = [i for i, d in enumerate(dono) if d == si]
        if not idx:
            continue
        ini = audio[mapa[idx[0]]][1]
        fim = audio[mapa[idx[-1]]][2]
        casados = sum(1 for i in idx if i in ancoras) / len(idx)
        resultado[si] = (ini, max(fim, ini + 0.2), casados)
    return resultado, confianca


@dataclass
class Item:
    seg: Segmento
    a: float | None = None  # trecho do áudio (início e fim, em segundos); None = inserção
    b: float | None = None
    janela: bool = False  # corte com a voz por cima (--audio-continuo)


def melhor_corte(palavras: list, fim_ant: float, ini_prox: float) -> float:
    """Ponto de divisão entre dois trechos: o meio da maior pausa entre o fim de um e o início do outro.
    Fala improvisada (que não está no roteiro) fica inteira com a cena seguinte, em vez de ser cortada ao meio."""
    if ini_prox <= fim_ant:
        return (fim_ant + ini_prox) / 2
    melhor, anterior = (fim_ant, ini_prox), fim_ant
    maior = -1.0
    for p in sorted(x for x in palavras if x[0] >= fim_ant - 0.05 and x[1] <= ini_prox + 0.05):
        if p[0] - anterior > maior:
            maior, melhor = p[0] - anterior, (anterior, p[0])
        anterior = max(anterior, p[1])
    if ini_prox - anterior > maior:
        melhor = (anterior, ini_prox)
    return (melhor[0] + melhor[1]) / 2


def planejar_audio(segmentos: list[Segmento], palavras: list, total: float, continuo: bool) -> list[Item]:
    """Mapeia cada trecho do roteiro a um intervalo do áudio gravado e define as inserções."""
    def texto_alinhavel(s: Segmento) -> str:
        if s.tipo == "corte":
            return ""
        if s.narracao:
            return s.narracao
        if s.tipo == "slide":
            return " ".join([s.titulo, *s.textos]).strip()
        return ""

    candidatos = [i for i, s in enumerate(segmentos) if texto_alinhavel(s)]
    if not candidatos:
        erro("O roteiro não tem texto (parágrafos ou títulos) para alinhar com o áudio. "
             "Use o modo só-áudio (sem --roteiro) ou escreva o texto falado no .md.")
    spans, conf = alinhar([texto_alinhavel(segmentos[i]) for i in candidatos], palavras)
    # Slides sem parágrafo cujo texto não foi falado viram inserções com duração fixa.
    falados = [i for i, sp in zip(candidatos, spans)
               if segmentos[i].narracao or (sp is not None and sp[2] >= 0.5)]
    if len(falados) != len(candidatos):
        spans, conf = alinhar([texto_alinhavel(segmentos[i]) for i in falados], palavras)
    if conf < 0.3:
        aviso("o roteiro quase não bate com o que foi dito no áudio; dividi o áudio proporcionalmente ao "
              "tamanho de cada cena. Confira o resultado ou use o modo só-áudio.")
    else:
        print(f"Alinhamento do roteiro com o áudio: {conf * 100:.0f}% das palavras casaram.")
    ini = {i: sp for i, sp in zip(falados, spans)}
    ordem = list(falados)
    # Limites contínuos entre trechos falados: meio da pausa entre o fim de um e o início do próximo.
    lim = [0.0]
    for k in range(1, len(ordem)):
        fim_ant, ini_prox = ini[ordem[k - 1]][1], ini[ordem[k]][0]
        meio = melhor_corte(palavras, fim_ant, ini_prox)
        lim.append(min(max(meio, lim[-1] + 0.3), total))
    lim.append(total)
    fim_de = {i: lim[k + 1] for k, i in enumerate(ordem)}
    itens: list[Item] = []
    pos = 0.0
    for idx, seg in enumerate(segmentos):
        if idx in fim_de:
            b = max(fim_de[idx], pos + 0.3)
            itens.append(Item(seg, pos, b))
            pos = b
            continue
        if continuo and seg.tipo == "corte":
            proximo = next((j for j in ordem if j > idx), None)
            limite = fim_de[proximo] if proximo is not None else total
            clipe = para_segundos(seg.fim or "0") - para_segundos(seg.inicio or "0")
            d = min(clipe, limite - pos - (1.2 if proximo is not None else 0.0))
            if d >= 1.0:
                itens.append(Item(seg, pos, pos + d, janela=True))
                pos += d
                continue
        itens.append(Item(seg))
    return itens


def palavras_do_trecho(palavras: list, a: float, b: float) -> list[tuple[float, float, str]]:
    """Palavras cujo meio cai em [a, b), com o tempo relativo ao início do trecho."""
    return [(max(0.0, p[0] - a), min(b - a, p[1] - a), p[2]) for p in palavras if a <= (p[0] + p[1]) / 2 < b]


def _tempo_srt(t: float) -> str:
    ms = int(round(max(0.0, t) * 1000))
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


def gerar_srt(palavras: list[tuple[float, float, str]], destino: Path) -> bool:
    """Legendas por frase (quebra em pontuação, pausa ou ~42 caracteres)."""
    cues: list[list] = [[]]
    for p in palavras:
        atual = cues[-1]
        if atual:
            chars = sum(len(x[2]) + 1 for x in atual)
            cjk = sum(largura_visual(c) == 2 for x in atual for c in x[2]) > len(atual)
            if (p[0] - atual[-1][1] > 0.6 or chars + len(p[2]) > (22 if cjk else 42) or len(atual) >= 12
                    or atual[-1][2].rstrip("\"')»”’").endswith(PONTUACAO_FINAL)):
                cues.append([])
        cues[-1].append(p)
    cues = [c for c in cues if c]
    if not cues:
        return False
    blocos = []
    for n, c in enumerate(cues, start=1):
        fim = c[-1][1] + 0.15
        if n < len(cues):
            fim = min(fim, cues[n][0][0])
        fim = max(fim, c[0][0] + 0.2)
        cjk = sum(largura_visual(ch) == 2 for x in c for ch in x[2]) > len(c)
        texto = ("" if cjk else " ").join(x[2] for x in c)
        blocos.append(f"{n}\n{_tempo_srt(c[0][0])} --> {_tempo_srt(fim)}\n{texto}\n")
    destino.write_text("\n".join(blocos), encoding="utf-8")
    return True


# --------------------------------------------------------------------------
# Principal
# --------------------------------------------------------------------------

def carregar_env(caminhos: list[Path]) -> None:
    for caminho in caminhos:
        if caminho.is_file():
            for linha in caminho.read_text(encoding="utf-8").splitlines():
                linha = linha.strip()
                if linha and not linha.startswith("#") and "=" in linha:
                    k, v = linha.split("=", 1)
                    k = k.strip().removeprefix("export ").strip()
                    if k and k not in os.environ:
                        os.environ[k] = v.strip().strip('"').strip("'")
            return


def main() -> None:
    parser = argparse.ArgumentParser(description="Transforma um roteiro Markdown em um vídeo MP4 (H.264 + AAC).")
    parser.add_argument("--roteiro", type=Path, default=None,
                        help="Caminho do arquivo Markdown (opcional quando se usa --audio).")
    g = parser.add_argument_group("idioma e voz")
    g.add_argument("--idioma", default=None,
                   help="pt, en, es, fr, it, de, ja, zh, ko, ar, hi... ou BCP-47 (pt-PT, en-GB). 'auto' detecta. "
                        "Padrão: pt (com --audio, o idioma é detectado na fala).")
    g.add_argument("--voz", default=None, help="Voz do edge-tts (substitui a escolhida por --idioma).")
    g.add_argument("--listar-vozes", nargs="?", const="", metavar="FILTRO", help="Lista as vozes e sai.")
    g = parser.add_argument_group("visual")
    g.add_argument("--resolucao", default=RESOLUCAO_PADRAO, help="1920x1080 (horizontal) ou 1080x1920 (vertical).")
    g.add_argument("--enquadramento", choices=["padrao", "centro", "dividido"], default="centro",
                   help="Como adaptar vídeos 16:9 para 9:16: 'centro' (crop 9:16, padrão), "
                        "'dividido' (2 pessoas empilhadas) ou 'padrao' (letterbox). "
                        "Só entra em resolução vertical com fonte horizontal.")
    g.add_argument("--fonte", type=Path, default=None, help="Fonte .ttf/.otf/.ttc para títulos e tópicos.")
    g.add_argument("--ilustrar", nargs="?", const="imagem", choices=["imagem", "video"], default=None,
                   help="Fundo com imagens (padrão) ou vídeos do Pexels/Pixabay (chave no .env).")
    g.add_argument("--provedor", choices=["auto", "pexels", "pixabay"], default="auto")
    g = parser.add_argument_group("legendas animadas")
    g.add_argument("--estilo-legenda", choices=sorted(ESTILOS_LEGENDA), default="tiktok")
    g.add_argument("--fonte-legenda", default=None,
                   help="poppins, montserrat, bebas, anton, um arquivo .ttf/.otf ou o nome de uma fonte instalada.")
    g.add_argument("--cor-destaque", default=None, help="Cor da palavra falada, ex.: #FFE600")
    g.add_argument("--sem-legenda", action="store_true", help="Não gera legendas animadas.")
    g.add_argument("--legendar-trechos", action="store_true",
                   help="Legenda também os cortes do YouTube com faster-whisper (local, opcional).")
    g.add_argument("--modelo-whisper", default="small", help="tiny, base, small, medium... (padrão: small)")
    g = parser.add_argument_group("voz gravada (requer faster-whisper)")
    g.add_argument("--audio", type=Path, default=None,
                   help="Narração já gravada (mp3, wav, m4a, ogg/opus ou um vídeo, usando o áudio dele). "
                        "Com --roteiro, alinha as cenas ao áudio; sem --roteiro, cria as cenas sozinho.")
    g.add_argument("--audio-continuo", action="store_true",
                   help="A voz continua por cima dos cortes do YouTube (áudio original abaixado). "
                        "Padrão: a voz pausa durante o corte.")
    g.add_argument("--limpar-audio", action="store_true",
                   help="Filtro de ruído (passa-altas + afftdn) e normalização para -14 LUFS.")
    g.add_argument("--sem-titulos", action="store_true", help="No modo só-áudio, não mostra títulos nas cenas.")
    g = parser.add_argument_group("silêncios")
    g.add_argument("--cortar-silencios", action="store_true",
                   help="Encurta silêncios longos: na voz gravada (--audio) e também dentro dos cortes de "
                        "vídeo (imagem e áudio no mesmo ritmo). Padrão nos cortes: pausas de mais de 0,6 s, "
                        "deixando 0,15 s de respiro.")
    g.add_argument("--silencio-min", type=float, default=SILENCIO_MIN_PADRAO, metavar="SEG",
                   help=f"Duração mínima (s) de um silêncio para ser cortado nos trechos de vídeo (padrão: {SILENCIO_MIN_PADRAO}).")
    g.add_argument("--silencio-respiro", type=float, default=SILENCIO_RESPIRO_PADRAO, metavar="SEG",
                   help=f"Segundos de silêncio mantidos no começo e no fim de cada pausa (padrão: {SILENCIO_RESPIRO_PADRAO}).")
    g.add_argument("--silencio-limiar", type=float, default=SILENCIO_LIMIAR_PADRAO, metavar="DB",
                   help=f"Limiar em dB do silencedetect nos cortes (padrão: {SILENCIO_LIMIAR_PADRAO:g}). "
                        "Em ambientes ruidosos, tente -30 ou -25.")
    g = parser.add_argument_group("vídeos-fonte")
    g.add_argument("--video-fonte", type=Path, default=None,
                   help="Vídeo local usado em todas as minutagens e quadros, em vez do YouTube.")
    g.add_argument("--somente-trechos", action="store_true",
                   help="Baixa só as minutagens (yt-dlp --download-sections --force-keyframes-at-cuts).")
    g.add_argument("--duracao-quadro", type=float, default=4.0, help="Segundos de cada quadro sem narração.")
    g.add_argument("--cookies-navegador", default=None,
                   help="Repassa cookies do navegador ao yt-dlp (chrome, firefox, edge...) se o YouTube bloquear.")
    parser.add_argument("--forcar", action="store_true", help="Ignora o cache e refaz tudo.")
    args = parser.parse_args()

    if args.listar_vozes is not None:
        listar_vozes(args.listar_vozes)
        return

    exigir_ffmpeg()
    audio_arq: Path | None = None
    if args.audio:
        audio_arq = args.audio.expanduser()
        audio_arq = (Path.cwd() / audio_arq).resolve() if not audio_arq.is_absolute() else audio_arq.resolve()
        if not audio_arq.is_file():
            erro(f"Áudio não encontrado: {audio_arq}")
        exigir_whisper()
    elif args.audio_continuo or args.limpar_audio:
        erro("--audio-continuo e --limpar-audio só funcionam com --audio arquivo.")
    if args.silencio_min <= 0 or args.silencio_respiro < 0:
        erro("--silencio-min deve ser maior que 0 e --silencio-respiro não pode ser negativo.")
    if args.roteiro is None and "__ROTEIRO__" not in str(DEFAULT_ROTEIRO):
        args.roteiro = DEFAULT_ROTEIRO
    if args.roteiro is None and audio_arq is None:
        candidatos = sorted(PASTA_SCRIPT.parent.glob("*.md"))
        if len(candidatos) != 1:
            erro("Informe o roteiro: python gerar_video.py --roteiro caminho/do/roteiro.md "
                 "(ou --audio narracao.mp3 para criar o vídeo só a partir da sua voz)")
        args.roteiro = candidatos[0]
        print(f"Roteiro: {args.roteiro}")
    roteiro: Path | None = None
    if args.roteiro is not None:
        roteiro = args.roteiro.expanduser()
        roteiro = (Path.cwd() / roteiro).resolve() if not roteiro.is_absolute() else roteiro.resolve()
        if not roteiro.is_file():
            erro(f"Arquivo de roteiro não encontrado: {roteiro}")
    base_dir = roteiro.parent if roteiro else audio_arq.parent  # type: ignore[union-attr]
    carregar_env([Path.cwd() / ".env", PASTA_SCRIPT / ".env", base_dir / ".env"])

    largura, altura = analisar_resolucao(args.resolucao)
    vertical = altura > largura
    saida_dir = base_dir / "video-output"
    trabalho = saida_dir / "trabalho"
    cache_ilustra = saida_dir / "ilustracoes"
    trabalho.mkdir(parents=True, exist_ok=True)

    # Voz gravada: prepara o áudio e transcreve (tempo de cada palavra, com pontuação).
    master: Path | None = None
    palavras_audio: list = []
    total_audio = 0.0
    idioma = (args.idioma or ("auto" if audio_arq else IDIOMA_PADRAO)).strip()
    if audio_arq:
        master = preparar_audio(audio_arq, trabalho, args.limpar_audio, args.cortar_silencios, args.forcar)
        total_audio = duracao(master)
        dica = None if idioma.lower() == "auto" else idioma
        palavras_audio, lingua = transcrever_audio(master, trabalho, dica, args.modelo_whisper, args.forcar)
        palavras_audio = _agrupar_pontuacao(palavras_audio)
        if idioma.lower() == "auto":
            idioma = lingua
            print(f"Idioma detectado na fala: {idioma}")
        print(f"Áudio: {total_audio:.1f} s, {len(palavras_audio)} palavras transcritas.")

    limites: list[float] = []
    if roteiro is not None:
        segmentos = parsear_roteiro(roteiro.read_text(encoding="utf-8"), roteiro.parent)
    else:
        segmentos, limites = montar_cenas_audio(palavras_audio, total_audio, idioma, args.ilustrar,
                                                not args.sem_titulos)
        print(f"Modo só-áudio: {len(segmentos)} cena(s) criada(s) a partir da fala.")
    if not segmentos:
        erro("O roteiro não gerou nenhum segmento. Use títulos, minutagens (00:01:20-00:01:45), quadros "
             "(quadro 00:01:23.5), listas ou parágrafos. Veja o exemplo no README.")
    texto_total = "\n".join(s.titulo + "\n" + "\n".join(s.textos) + "\n" + s.narracao for s in segmentos)

    if idioma.lower() == "auto":
        idioma = detectar_idioma(" ".join(s.narracao for s in segmentos) or texto_total)
        print(f"Idioma detectado: {idioma}")
    precisa_narracao = audio_arq is None and any(s.narracao for s in segmentos if s.tipo != "corte")
    voz = args.voz or (resolver_voz(idioma) if precisa_narracao else VOZES_PADRAO.get(idioma.lower(), ""))
    if precisa_narracao:
        print(f"Voz da narração: {voz}")

    # Fontes: títulos (drawtext) e legendas (libass).
    escrita = detectar_escrita(texto_total)
    if args.fonte:
        fonte_path = args.fonte.expanduser().resolve()
        if not fonte_path.is_file():
            erro(f"Fonte não encontrada: {fonte_path}")
        fonte_titulo: str | None = str(fonte_path)
    elif escrita == "latin":
        pro = garantir_fonte_pro("poppins")
        fonte_titulo = str(pro) if pro else encontrar_fonte(escrita, idioma)
    else:
        fonte_titulo = encontrar_fonte(escrita, idioma)
    if fonte_titulo is None:
        aviso(f"nenhuma fonte para a escrita '{escrita}' encontrada. Use --fonte caminho/da/fonte.ttf")
    if escrita in {"arabe", "hebraico", "devanagari", "bengali", "tamil", "tailandes"}:
        aviso("essa escrita precisa de FFmpeg com libharfbuzz/libfribidi para ser exibida corretamente.")

    estilo = dict(ESTILOS_LEGENDA[args.estilo_legenda])
    cor = args.cor_destaque or estilo["destaque"]
    cor_ass(cor)  # valida cedo
    familia_legenda = "Arial"
    if not args.sem_legenda:
        escolha = args.fonte_legenda or estilo["fonte"]
        caminho_escolha = Path(escolha).expanduser()
        if caminho_escolha.suffix.lower() in (".ttf", ".otf", ".ttc") and caminho_escolha.is_file():
            PASTA_FONTES.mkdir(parents=True, exist_ok=True)
            copia = PASTA_FONTES / caminho_escolha.name
            if not copia.exists():
                shutil.copy2(caminho_escolha, copia)
            familia_legenda = familia_da_fonte(copia) or caminho_escolha.stem
        elif escolha.lower() in FONTES_PRO:
            arquivo = garantir_fonte_pro(escolha.lower())
            familia_legenda = (familia_da_fonte(arquivo) if arquivo else None) or FONTES_PRO[escolha.lower()][1]
        else:
            familia_legenda = escolha  # fonte instalada no sistema
        if escrita != "latin":
            estilo["maiusculas"] = False  # o libass usa fallback do sistema para glifos ausentes

    colunas = 22 if vertical else 42
    if escrita in {"cjk", "hangul"}:
        colunas = 24 if vertical else 40

    provedor = escolher_provedor(args.provedor) if args.ilustrar else None
    if args.ilustrar and provedor is None:
        aviso("--ilustrar sem PEXELS_API_KEY/PIXABAY_API_KEY no .env; usando fundos lisos.")
    if provedor:
        cache_ilustra.mkdir(parents=True, exist_ok=True)

    # Vídeos-fonte (download único por link, com cache).
    video_local: Path | None = None
    if args.video_fonte:
        video_local = args.video_fonte.expanduser().resolve()
        if not video_local.is_file():
            erro(f"Vídeo local não encontrado: {video_local}")
    baixados: dict[str, Path] = {}

    def origem_de(seg: Segmento) -> Path:
        if video_local is not None:
            return video_local
        if not seg.fonte:
            erro("Há minutagens ou quadros sem link do YouTube antes deles. Inclua o link, uma linha "
                 "'fonte: arquivo.mp4' ou use --video-fonte.")
        if eh_local(seg.fonte):
            caminho = Path(seg.fonte)
            if not caminho.is_file():
                erro(f"Vídeo local não encontrado: {caminho}")
            return caminho
        if seg.fonte not in baixados:
            destino = saida_dir / f"fonte_{id_fonte(seg.fonte)}.mp4"
            baixar_fonte(seg.fonte, destino, args.forcar, args.cookies_navegador)
            baixados[seg.fonte] = destino
        return baixados[seg.fonte]

    if audio_arq and roteiro is not None:
        plano = planejar_audio(segmentos, palavras_audio, total_audio, args.audio_continuo)
    elif audio_arq:
        plano = [Item(s, limites[k], limites[k + 1]) for k, s in enumerate(segmentos)]
    else:
        plano = [Item(s) for s in segmentos]

    creditos: list[str] = []
    finais: list[Path] = []
    palavras_srt: list[tuple[float, float, str]] = []
    t_acum = 0.0
    for i, item in enumerate(plano, start=1):
        seg = item.seg
        palavras: list = []
        destino = trabalho / f"seg_{i:03d}.mp4"
        texto = montar_texto_slide(seg, colunas)
        textfile = None
        if texto:
            textfile = trabalho / f"texto_{i:03d}.txt"
            textfile.write_text(texto, encoding="utf-8")
        legendas = not args.sem_legenda

        if seg.tipo in ("slide", "quadro"):
            audio, palavras, audio_ss = None, [], None
            if item.a is not None and master is not None:  # voz gravada
                audio, audio_ss = master, item.a
                dur = item.b - item.a  # type: ignore[operator]
                palavras = palavras_do_trecho(palavras_audio, item.a, item.b)  # type: ignore[arg-type]
            else:
                if seg.narracao and audio_arq is None:
                    print(f"Narração do segmento {i}...")
                    audio, palavras = narrar_com_cache(seg.narracao, trabalho, voz, args.forcar)
                if audio:
                    dur = max(DURACAO_MIN_SLIDE, duracao(audio) + MARGEM_AUDIO)
                elif seg.tipo == "quadro":
                    dur = seg.duracao_quadro or args.duracao_quadro
                else:
                    dur = DURACAO_MIN_SLIDE + 0.6 * max(len(seg.textos), 1)

            fundo: tuple[str, Path] | None = None
            if seg.tipo == "quadro":
                fonte_seg = seg.fonte or ""
                quadro_png = trabalho / f"quadro_{id_fonte(fonte_seg or 'local')}_{(seg.tempo or '0').replace(':', '-')}.png"
                if video_local is None and fonte_seg and not eh_local(fonte_seg) and args.somente_trechos:
                    t0 = para_segundos(seg.tempo or "0")
                    trecho = trabalho / f"quadro_{id_fonte(fonte_seg)}_{t0:.3f}.mp4"
                    baixar_trecho(fonte_seg, f"{t0:.3f}", f"{t0 + 1.5:.3f}", trecho, args.forcar, args.cookies_navegador)
                    extrair_quadro(trecho, None, quadro_png, args.forcar)
                else:
                    extrair_quadro(origem_de(seg), seg.tempo, quadro_png, args.forcar)
                fundo = ("imagem", quadro_png)
            elif seg.imagem_local is not None:
                if seg.imagem_local.is_file():
                    fundo = ("imagem", seg.imagem_local)
                else:
                    aviso(f"imagem não encontrada: {seg.imagem_local}")
            elif provedor:
                termo = seg.busca or seg.titulo or " ".join(seg.textos[:1])
                if termo:
                    achado = buscar_ilustracao(termo, seg.busca_tipo if seg.busca else args.ilustrar, vertical,
                                               idioma, provedor, cache_ilustra, largura)
                    if achado:
                        arquivo, credito = achado
                        fundo = ("video" if arquivo.suffix == ".mp4" else "imagem", arquivo)
                        creditos.append(f"Segmento {i} ({termo}): {credito}")

            ass = None
            if legendas and palavras:
                ass = gerar_ass(palavras, largura, altura, estilo, familia_legenda, cor,
                                trabalho / f"legenda_{i:03d}.ass", dur)
            posicao = "topo" if ass else "centro"
            extra = filtro_sobreposicoes(largura, altura, textfile, fonte_titulo, posicao, fundo is not None, ass)
            print(f"Renderizando {'quadro' if seg.tipo == 'quadro' else 'slide'} {i}/{len(plano)}...")
            renderizar_fundo(destino, largura, altura, dur, audio, fundo, extra, i, audio_ss)
        else:
            if video_local is None and seg.fonte and not eh_local(seg.fonte) and args.somente_trechos:
                origem = trabalho / f"trecho_{id_fonte(seg.fonte)}_{seg.inicio}_{seg.fim}.mp4".replace(":", "-")
                baixar_trecho(seg.fonte, seg.inicio or "", seg.fim or "", origem, args.forcar, args.cookies_navegador)
                inicio = fim = None
            else:
                origem, inicio, fim = origem_de(seg), seg.inicio, seg.fim
            ass = None
            if item.janela and master is not None and args.cortar_silencios:
                aviso("--cortar-silencios não é aplicado em cortes com a voz por cima "
                      "(--audio-continuo), para não dessincronizar a narração.")
            elif args.cortar_silencios:
                origem, inicio, fim = remover_pausas_do_corte(
                    origem, inicio, fim, trabalho,
                    args.silencio_min, args.silencio_respiro, args.silencio_limiar, args.forcar)
            if item.janela and master is not None:  # voz gravada por cima do corte
                palavras = palavras_do_trecho(palavras_audio, item.a, item.b)  # type: ignore[arg-type]
                ass = gerar_ass(palavras, largura, altura, estilo, familia_legenda, cor,
                                trabalho / f"legenda_{i:03d}.ass", item.b - item.a) if (legendas and palavras) else None  # type: ignore[operator]
                extra = filtro_sobreposicoes(largura, altura, textfile, fonte_titulo, "topo" if ass else "base",
                                             False, ass)
                print(f"Recortando trecho {i}/{len(plano)} com a sua voz por cima ({seg.inicio}-{seg.fim})...")
                renderizar_corte_voz(origem, destino, largura, altura, inicio, item.b - item.a, master, item.a, extra, args.enquadramento)  # type: ignore[operator]
                finais.append(destino)
                palavras_srt += [(t_acum + a, t_acum + b, w) for a, b, w in palavras]
                t_acum += duracao(destino)
                continue
            if legendas and args.legendar_trechos:
                palavras = transcrever(origem, inicio, fim, trabalho, idioma, args.modelo_whisper)
                dur_corte = (para_segundos(fim) - para_segundos(inicio)) if inicio and fim else duracao(origem)
                ass = gerar_ass(palavras, largura, altura, estilo, familia_legenda, cor,
                                trabalho / f"legenda_{i:03d}.ass", dur_corte) if palavras else None
            extra = filtro_sobreposicoes(largura, altura, textfile, fonte_titulo, "topo" if ass else "base",
                                         False, ass)
            faixa = f"{inicio}-{fim}" if inicio and fim else (
                f"{seg.inicio}-{seg.fim}, sem pausas" if args.cortar_silencios else f"{seg.inicio}-{seg.fim}")
            print(f"Recortando trecho {i}/{len(plano)} ({faixa})...")
            renderizar_corte(origem, destino, largura, altura, inicio, fim, extra, args.enquadramento)
        finais.append(destino)
        palavras_srt += [(t_acum + a, t_acum + b, w) for a, b, w in palavras]
        t_acum += duracao(destino)

    final = saida_dir / "video_final.mp4"
    print("Unindo os segmentos em video_final.mp4...")
    concatenar(finais, final, trabalho)
    if gerar_srt(palavras_srt, saida_dir / "legendas.srt"):
        print(f"Legendas: {saida_dir / 'legendas.srt'}")
    arquivo_creditos = saida_dir / "creditos.txt"
    linhas_credito = ["Créditos das ilustrações (Pexels/Pixabay):", *creditos] if creditos else []
    if PASTA_FONTES.is_dir() and any(PASTA_FONTES.glob("OFL-*.txt")):
        linhas_credito += ["", "Fontes: Google Fonts (Poppins, Montserrat, Bebas Neue, Anton), licença SIL OFL 1.1. "
                           f"Licenças em {PASTA_FONTES}."]
    if linhas_credito:
        arquivo_creditos.write_text("\n".join(linhas_credito) + "\n", encoding="utf-8")
        print(f"Créditos: {arquivo_creditos}")
    print(f"Pronto: {final}")
    print("Para publicar (opcional), veja publicar.py no README do projeto.")


if __name__ == "__main__":
    if platform.system() == "Windows":
        try:
            sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
        except Exception:  # noqa: BLE001
            pass
    main()
