---
description: Gera um pipeline local em Python (yt-dlp + FFmpeg + edge-tts) para transformar qualquer arquivo Markdown em vídeo MP4 dinâmico, com gasto mínimo de tokens.
argument-hint: [caminho-do-roteiro.md]
when_to_use: Use quando o usuário quiser transformar um roteiro Markdown em vídeo MP4 local, rodar /gerar-video, ou gerar um vídeo com yt-dlp, FFmpeg e edge-tts sem gastar tokens na renderização.
allowed-tools: Read, Write, Edit, Glob
---

Crie um pipeline local em Python para transformar o arquivo `$ARGUMENTS` em um vídeo MP4 dinâmico.

## Antes de começar

1. Se `$ARGUMENTS` estiver vazio, peça o caminho do arquivo `.md` e **pare**. Não invente um roteiro e não crie arquivos ainda.
2. Resolva o caminho de `$ARGUMENTS` (relativo à pasta de trabalho atual, se for o caso). Se o arquivo não existir, avise e **pare**.
3. Não leia o roteiro em voz alta: o script é quem vai interpretá-lo na máquina do usuário.

## Regras estritas de economia de tokens

1. **Nunca** repita, resuma ou copie trechos do arquivo de entrada na resposta.
2. **Não execute** o download, a narração nem a renderização no seu terminal. Não rode `yt-dlp`, `ffmpeg`, `edge-tts` nem `gerar_video.py`. Apenas crie os arquivos no disco e entregue os comandos para o usuário rodar no terminal dele.
3. Configure logs silenciosos nos scripts gerados (`--quiet --no-warnings` no yt-dlp e `-loglevel error` no ffmpeg).

## Convenção do roteiro (o script deve implementar)

O gerador lê o Markdown em tempo de execução, com `pathlib`, e entende:

- Links do YouTube (`youtube.com`, `youtu.be`, `/shorts/`, `/embed/`) como vídeo-fonte.
- Minutagens no formato `00:01:20-00:01:45` ou `1:20-1:45` (hífen ou travessão) como cortes, preservando o áudio original.
- Títulos (`#`, `##`, …) e listas (`-`, `*`, `1.`) como texto na tela (slide ou sobreposição no corte).
- Parágrafos como narração com edge-tts **nos slides**. Em cortes, o áudio original é mantido e o parágrafo daquela seção é ignorado.
- O título principal (`#`) vira um slide de abertura quando não tem minutagem.
- Frontmatter YAML e blocos de código do roteiro devem ser ignorados.

## Arquivos a criar

Crie a subpasta `video-output/` no mesmo diretório do arquivo `$ARGUMENTS`, contendo:

1. `requirements.txt` com:

```text
yt-dlp>=2024.8.0
edge-tts>=6.1.0
```

2. `gerar_video.py` — copie o modelo abaixo **quase literalmente**. Só substitua `__ROTEIRO__` pelo caminho absoluto de `$ARGUMENTS` (string raw do Python, compatível com Windows). Não omita funções, flags ou tratamentos de erro. Não embuta o conteúdo do roteiro no script.

Comportamento obrigatório do script (já atendido no modelo):

- Compatível com Windows, Linux e macOS, só com `pathlib` e a biblioteca padrão (+ yt-dlp e edge-tts).
- Confere `ffmpeg` e `ffprobe` na inicialização e imprime instruções de instalação se faltarem.
- Cache inteligente: só baixa `fonte.mp4` se ele ainda não existir (a não ser `--forcar`).
- `--somente-trechos` usa `yt-dlp --download-sections` e `--force-keyframes-at-cuts` para baixar só as minutagens.
- Voz padrão `pt-BR-AntonioNeural`, configurável com `--voz` (ex.: `pt-BR-FranciscaNeural`).
- Resolução padrão `1920x1080`, configurável com `--resolucao` (aceite `1080x1920` para o formato vertical).
- Textos do `drawtext` vão para um arquivo UTF-8 (`textfile=`), nunca interpolados crus no filtro. Escape de caminhos no estilo do FFmpeg (`\:` no drive do Windows).
- Fonte tipográfica opcional e multiplataforma (Arial no Windows/macOS; DejaVu, Liberation ou Noto no Linux; `fc-list` como fallback; se nada for encontrado, o FFmpeg usa a fonte padrão).
- Quebra de linha dos textos da tela em colunas adequadas à orientação.
- Todos os segmentos são normalizados para a mesma resolução, 30 fps, `yuv420p`, H.264, AAC estéreo 48 kHz, antes da concatenação. Segmentos sem áudio recebem silêncio (`anullsrc`).
- Idempotente: reutiliza `fonte.mp4`, trechos baixados e narrações (hash de voz + texto). `--forcar` refaz tudo. Cortes e slides finais são sempre re-renderizados.
- `--no-playlist` no yt-dlp. Resultado em `video_final.mp4` com `-movflags +faststart`.

Modelo do script:

```python
#!/usr/bin/env python3
"""Gera um MP4 a partir de um roteiro Markdown (yt-dlp + FFmpeg + edge-tts)."""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

# Claude substitui este caminho pelo .md informado em /gerar-video.
DEFAULT_ROTEIRO = Path(r"__ROTEIRO__")

VOZ_PADRAO = "pt-BR-AntonioNeural"
RESOLUCAO_PADRAO = "1920x1080"
FPS = 30
AUDIO_RATE = 48_000
COR_FUNDO = "0x12121A"
DURACAO_MIN_SLIDE = 3.0
MARGEM_AUDIO = 0.4

YOUTUBE_RE = re.compile(
    r"https?://(?:www\.)?(?:youtube\.com/watch\?[^\s)\]>]+|youtu\.be/[^\s)\]>]+|youtube\.com/shorts/[^\s)\]>]+|youtube\.com/embed/[^\s)\]>]+)",
    re.IGNORECASE,
)
TEMPO_RE = re.compile(
    r"(?P<a>(?:\d{1,2}:)?\d{1,2}:\d{2})\s*[-–—]\s*(?P<b>(?:\d{1,2}:)?\d{1,2}:\d{2})"
)
HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*$")
FRONTMATTER_RE = re.compile(r"^---\s*\n.*?\n---\s*\n", re.DOTALL)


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
        erro("Resolução inválida. Use o formato LARGURAxALTURA, por exemplo 1920x1080 ou 1080x1920.")
    largura, altura = int(m.group(1)), int(m.group(2))
    if largura < 320 or altura < 320 or largura % 2 or altura % 2:
        erro("A resolução precisa ser par e ter pelo menos 320x320.")
    return largura, altura


def para_segundos(ts: str) -> float:
    partes = [int(p) for p in ts.split(":")]
    if len(partes) == 2:
        mm, ss = partes
        return mm * 60 + ss
    if len(partes) == 3:
        hh, mm, ss = partes
        return hh * 3600 + mm * 60 + ss
    erro(f"Minutagem inválida: {ts}")
    return 0.0


def ff_path(caminho: Path) -> str:
    """Escapa o caminho para filtros do FFmpeg (drawtext etc.)."""
    texto = caminho.resolve().as_posix().replace("\\", "/")
    texto = texto.replace("\\", "\\\\").replace("'", r"\'").replace(":", r"\:")
    return texto


def encontrar_fonte() -> str | None:
    candidatos = [
        Path(r"C:\Windows\Fonts\arial.ttf"),
        Path(r"C:\Windows\Fonts\segoeui.ttf"),
        Path("/System/Library/Fonts/Supplemental/Arial.ttf"),
        Path("/Library/Fonts/Arial.ttf"),
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
        Path("/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf"),
        Path("/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf"),
        Path("/usr/share/fonts/truetype/freefont/FreeSans.ttf"),
        Path("/usr/share/fonts/TTF/DejaVuSans.ttf"),
    ]
    for fonte in candidatos:
        if fonte.is_file():
            return str(fonte)
    fc_list = shutil.which("fc-list")
    if fc_list:
        try:
            saida = subprocess.check_output(
                [fc_list, ":language=pt", "file"],
                text=True,
                stderr=subprocess.DEVNULL,
            )
        except subprocess.CalledProcessError:
            saida = ""
        if not saida.strip():
            try:
                saida = subprocess.check_output(
                    [fc_list, "file"],
                    text=True,
                    stderr=subprocess.DEVNULL,
                )
            except subprocess.CalledProcessError:
                saida = ""
        for linha in saida.splitlines():
            caminho = linha.split(":", 1)[0].strip()
            if caminho.lower().endswith((".ttf", ".otf")) and Path(caminho).is_file():
                return caminho
    return None


def rodar(cmd: list[str], titulo: str) -> None:
    resultado = subprocess.run(cmd, capture_output=True, text=True)
    if resultado.returncode != 0:
        detalhe = (resultado.stderr or resultado.stdout or "").strip()
        erro(f"{titulo} falhou.\nComando: {' '.join(cmd)}\n{detalhe}")


def duracao(caminho: Path) -> float:
    resultado = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(caminho),
        ],
        capture_output=True,
        text=True,
    )
    if resultado.returncode != 0:
        erro(f"Não foi possível ler a duração de {caminho.name}.")
    try:
        return float(resultado.stdout.strip())
    except ValueError:
        return 0.0


def tem_audio(caminho: Path) -> bool:
    resultado = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-select_streams",
            "a",
            "-show_entries",
            "stream=codec_type",
            "-of",
            "csv=p=0",
            str(caminho),
        ],
        capture_output=True,
        text=True,
    )
    return bool(resultado.stdout.strip())


def quebrar(texto: str, largura: int) -> str:
    linhas: list[str] = []
    for bruto in texto.splitlines():
        paragrafo = bruto.strip()
        if not paragrafo:
            linhas.append("")
            continue
        atual = ""
        for palavra in paragrafo.split():
            ensaio = f"{atual} {palavra}".strip()
            if len(ensaio) <= largura:
                atual = ensaio
            else:
                if atual:
                    linhas.append(atual)
                atual = palavra
        if atual:
            linhas.append(atual)
    return "\n".join(linhas).strip()


def limpar_markdown(texto: str) -> str:
    texto = FRONTMATTER_RE.sub("", texto, count=1)
    texto = re.sub(r"`{3}.*?`{3}", "", texto, flags=re.DOTALL)
    return texto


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
            if YOUTUBE_RE.search(linha):
                continue
            tempo = TEMPO_RE.search(linha.strip())
            if tempo and TEMPO_RE.fullmatch(linha.strip()):
                fechar_paragrafo()
                tempos.append((tempo.group("a"), tempo.group("b")))
                continue
            stripped = linha.strip()
            if stripped.startswith(("- ", "* ", "+ ")):
                fechar_paragrafo()
                bullets.append(stripped[2:].strip())
                continue
            if re.match(r"^\d+\.\s+", stripped):
                fechar_paragrafo()
                bullets.append(re.sub(r"^\d+\.\s+", "", stripped).strip())
                continue
            if not stripped:
                fechar_paragrafo()
                continue
            atual.append(stripped)
        fechar_paragrafo()

        narracao = " ".join(paragrafos).strip()
        textos = bullets[:]
        if not tempos and not textos and not narracao and not titulo:
            continue

        if tempos:
            for inicio, fim in tempos:
                if para_segundos(fim) <= para_segundos(inicio):
                    erro(f"A minutagem {inicio}-{fim} é inválida (o fim deve ser depois do início).")
                segmentos.append(
                    Segmento(
                        tipo="corte",
                        titulo=titulo,
                        inicio=inicio,
                        fim=fim,
                        textos=textos,
                        narracao=narracao,
                    )
                )
        else:
            segmentos.append(
                Segmento(tipo="slide", titulo=titulo, textos=textos, narracao=narracao)
            )
    return url, segmentos


def montar_texto_slide(seg: Segmento, colunas: int) -> str:
    linhas: list[str] = []
    if seg.titulo:
        linhas.append(seg.titulo.strip())
    for item in seg.textos:
        linhas.append(f"• {item}")
    return quebrar("\n".join(linhas).strip(), colunas)


def sintetizar(texto: str, destino: Path, voz: str) -> None:
    try:
        import edge_tts
    except ImportError:
        erro("O pacote edge-tts não está instalado. Ative o venv e rode: pip install -r requirements.txt")

    async def _gerar() -> None:
        communicate = edge_tts.Communicate(texto, voz)
        await communicate.save(str(destino))

    try:
        asyncio.run(_gerar())
    except Exception as exc:  # noqa: BLE001
        erro(
            "Falha ao gerar a narração com edge-tts. Confira a internet e o nome da voz "
            f"({voz}). Detalhe: {exc}"
        )


def baixar_fonte(url: str, destino: Path, forcar: bool) -> None:
    if destino.is_file() and destino.stat().st_size > 0 and not forcar:
        print(f"Usando cache local: {destino.name}")
        return
    yt = [sys.executable, "-m", "yt_dlp"]
    if destino.exists():
        destino.unlink()
    print("Baixando o vídeo-fonte com yt-dlp...")
    rodar(
        [
            *yt,
            "--quiet",
            "--no-warnings",
            "--no-playlist",
            "-f",
            "bv*+ba/b",
            "--merge-output-format",
            "mp4",
            "-o",
            str(destino),
            url,
        ],
        "O download com yt-dlp",
    )
    if not destino.is_file() or destino.stat().st_size == 0:
        erro("O yt-dlp terminou, mas fonte.mp4 não foi criado. Atualize o yt-dlp e tente de novo.")


def baixar_trecho(url: str, inicio: str, fim: str, destino: Path, forcar: bool) -> None:
    if destino.is_file() and destino.stat().st_size > 0 and not forcar:
        print(f"Usando cache do trecho {inicio}-{fim}")
        return
    yt = [sys.executable, "-m", "yt_dlp"]
    if destino.exists():
        destino.unlink()
    print(f"Baixando só o trecho {inicio}-{fim}...")
    rodar(
        [
            *yt,
            "--quiet",
            "--no-warnings",
            "--no-playlist",
            "--force-keyframes-at-cuts",
            "--download-sections",
            f"*{inicio}-{fim}",
            "-f",
            "bv*+ba/b",
            "--merge-output-format",
            "mp4",
            "-o",
            str(destino),
            url,
        ],
        f"O download do trecho {inicio}-{fim}",
    )


def filtro_video(largura: int, altura: int, texto_path: Path | None, fonte: str | None) -> str:
    base = (
        f"scale={largura}:{altura}:force_original_aspect_ratio=decrease,"
        f"pad={largura}:{altura}:(ow-iw)/2:(oh-ih)/2,fps={FPS},format=yuv420p"
    )
    if texto_path is None:
        return base
    fs = max(28, altura // 22)
    y = "(h-text_h)/2" if altura > largura else "h-text_h-80"
    partes = [
        f"textfile='{ff_path(texto_path)}'",
        "reload=0",
        f"fontsize={fs}",
        "fontcolor=white",
        "line_spacing=14",
        "x=(w-text_w)/2",
        f"y={y}",
        "box=1",
        "boxcolor=black@0.55",
        "boxborderw=20",
    ]
    if fonte:
        partes.insert(0, f"fontfile='{ff_path(Path(fonte))}'")
    return f"{base},drawtext=" + ":".join(partes)


def gravar_textfile(trabalho: Path, indice: int, conteudo: str) -> Path:
    caminho = trabalho / f"texto_{indice:03d}.txt"
    caminho.write_text(conteudo, encoding="utf-8")
    return caminho


def renderizar_slide(
    destino: Path,
    largura: int,
    altura: int,
    dur: float,
    audio: Path | None,
    vf: str,
) -> None:
    cmd = [
        "ffmpeg",
        "-y",
        "-loglevel",
        "error",
        "-f",
        "lavfi",
        "-i",
        f"color=c={COR_FUNDO}:s={largura}x{altura}:d={dur:.3f}:r={FPS}",
    ]
    if audio is not None:
        cmd += ["-i", str(audio)]
    else:
        cmd += [
            "-f",
            "lavfi",
            "-i",
            f"anullsrc=channel_layout=stereo:sample_rate={AUDIO_RATE}",
        ]
    cmd += [
        "-vf",
        vf,
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        "20",
        "-c:a",
        "aac",
        "-ar",
        str(AUDIO_RATE),
        "-ac",
        "2",
        "-b:a",
        "192k",
        "-shortest",
        "-movflags",
        "+faststart",
        str(destino),
    ]
    rodar(cmd, f"A renderização de {destino.name}")


def renderizar_corte(
    origem: Path,
    destino: Path,
    largura: int,
    altura: int,
    inicio: str | None,
    fim: str | None,
    vf: str,
) -> None:
    cmd = ["ffmpeg", "-y", "-loglevel", "error"]
    if inicio is not None:
        cmd += ["-ss", inicio]
    if fim is not None:
        cmd += ["-to", fim]
    cmd += ["-i", str(origem)]
    if not tem_audio(origem):
        cmd += [
            "-f",
            "lavfi",
            "-i",
            f"anullsrc=channel_layout=stereo:sample_rate={AUDIO_RATE}",
        ]
    cmd += [
        "-vf",
        vf,
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        "20",
        "-c:a",
        "aac",
        "-ar",
        str(AUDIO_RATE),
        "-ac",
        "2",
        "-b:a",
        "192k",
        "-shortest",
        "-movflags",
        "+faststart",
        str(destino),
    ]
    rodar(cmd, f"O corte {destino.name}")


def concatenar(partes: list[Path], destino: Path, trabalho: Path) -> None:
    lista = trabalho / "concat.txt"
    linhas = []
    for parte in partes:
        caminho = parte.resolve().as_posix().replace("'", r"'\''")
        linhas.append(f"file '{caminho}'")
    lista.write_text("\n".join(linhas) + "\n", encoding="utf-8")
    rodar(
        [
            "ffmpeg",
            "-y",
            "-loglevel",
            "error",
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            str(lista),
            "-c",
            "copy",
            "-movflags",
            "+faststart",
            str(destino),
        ],
        "A concatenação final",
    )


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Transforma um roteiro Markdown em um vídeo MP4 (H.264 + AAC)."
    )
    parser.add_argument(
        "--roteiro",
        type=Path,
        default=DEFAULT_ROTEIRO,
        help="Caminho do arquivo Markdown de entrada.",
    )
    parser.add_argument(
        "--voz",
        default=VOZ_PADRAO,
        help=f"Voz do edge-tts (padrão: {VOZ_PADRAO}). Ex.: pt-BR-FranciscaNeural",
    )
    parser.add_argument(
        "--resolucao",
        default=RESOLUCAO_PADRAO,
        help="Resolução LARGURAxALTURA. Use 1920x1080 (horizontal) ou 1080x1920 (vertical).",
    )
    parser.add_argument(
        "--somente-trechos",
        action="store_true",
        help="Em vez de baixar o vídeo inteiro, baixa só as minutagens com --download-sections.",
    )
    parser.add_argument(
        "--forcar",
        action="store_true",
        help="Ignora o cache e refaz download, narração e renderização.",
    )
    args = parser.parse_args()
    exigir_ffmpeg()

    roteiro = args.roteiro.expanduser()
    if not roteiro.is_absolute():
        roteiro = (Path.cwd() / roteiro).resolve()
    else:
        roteiro = roteiro.resolve()
    if not roteiro.is_file():
        erro(f"Arquivo de roteiro não encontrado: {roteiro}")

    largura, altura = analisar_resolucao(args.resolucao)
    colunas = 22 if altura > largura else 42
    fonte = encontrar_fonte()

    saida_dir = roteiro.parent / "video-output"
    trabalho = saida_dir / "trabalho"
    saida_dir.mkdir(parents=True, exist_ok=True)
    trabalho.mkdir(parents=True, exist_ok=True)

    url, segmentos = parsear_roteiro(roteiro.read_text(encoding="utf-8"))
    if not segmentos:
        erro(
            "O roteiro não gerou nenhum segmento. Use títulos, minutagens no formato "
            "00:01:20-00:01:45, listas ou parágrafos. Veja o exemplo no README."
        )

    precisa_video = any(s.tipo == "corte" for s in segmentos)
    if precisa_video and not url:
        erro("Há minutagens no roteiro, mas nenhum link do YouTube foi encontrado.")

    fonte_mp4 = saida_dir / "fonte.mp4"
    if precisa_video and url and not args.somente_trechos:
        baixar_fonte(url, fonte_mp4, args.forcar)

    finais: list[Path] = []
    for i, seg in enumerate(segmentos, start=1):
        destino = trabalho / f"seg_{i:03d}.mp4"
        texto = montar_texto_slide(seg, colunas)
        textfile = gravar_textfile(trabalho, i, texto) if texto else None
        vf = filtro_video(largura, altura, textfile, fonte)

        audio: Path | None = None
        if seg.tipo == "slide" and seg.narracao:
            digest = hashlib.sha256(f"{args.voz}\n{seg.narracao}".encode("utf-8")).hexdigest()[:12]
            audio = trabalho / f"narracao_{digest}.mp3"
            if args.forcar or not audio.is_file() or audio.stat().st_size == 0:
                print(f"Gerando narração do segmento {i}...")
                sintetizar(seg.narracao, audio, args.voz)

        if seg.tipo == "slide":
            if audio is not None:
                dur = max(DURACAO_MIN_SLIDE, duracao(audio) + MARGEM_AUDIO)
            else:
                dur = DURACAO_MIN_SLIDE + 0.6 * max(len(seg.textos), 1)
            print(f"Renderizando slide {i}/{len(segmentos)}...")
            renderizar_slide(destino, largura, altura, dur, audio, vf)
        else:
            if args.somente_trechos:
                assert url and seg.inicio and seg.fim
                origem = trabalho / f"trecho_{i:03d}.mp4"
                baixar_trecho(url, seg.inicio, seg.fim, origem, args.forcar)
                inicio = fim = None
            else:
                origem = fonte_mp4
                inicio, fim = seg.inicio, seg.fim
                if not origem.is_file():
                    erro("fonte.mp4 não está disponível para recortar os trechos.")
            print(f"Recortando trecho {i}/{len(segmentos)} ({seg.inicio}-{seg.fim})...")
            renderizar_corte(origem, destino, largura, altura, inicio, fim, vf)
        finais.append(destino)

    final = saida_dir / "video_final.mp4"
    print("Unindo os segmentos em video_final.mp4...")
    concatenar(finais, final, trabalho)
    print(f"Pronto: {final}")


if __name__ == "__main__":
    main()

```

## Formato da resposta

Responda ao usuário **apenas** com:

1. Os comandos curtos para criar um venv na pasta `video-output/`, instalar as dependências e executar `gerar_video.py`. Use os comandos do sistema do usuário (Linux/macOS com `source .venv/bin/activate`; Windows PowerShell com `.\.venv\Scripts\Activate.ps1`). Inclua `python3` no Unix e `python` no Windows.
2. Uma linha opcional mencionando as flags `--voz`, `--resolucao`, `--somente-trechos` e `--forcar`.
3. Uma linha obrigatória: o usuário deve usar apenas vídeos que tenha o direito de usar e respeitar os termos do YouTube e a legislação de direitos autorais.

Não acrescente explicações longas, resumos do roteiro nem o conteúdo dos arquivos gerados.
