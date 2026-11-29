#!/usr/bin/env python3
"""Transcreve lives/podcasts e gera roteiros .md para o gerar_video.py.

Uso:
  python curadoria.py transcrever --fonte URL_OU_ARQUIVO --saida cortes-trabalho
  python curadoria.py gerar-mds --fonte URL_OU_ARQUIVO --cortes-json aprovados.json --saida cortes-trabalho

Projeto: https://github.com/assumcaonerd/claude-skill-gerar-video (licença MIT)
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import unicodedata
from pathlib import Path

EXTENSOES_VIDEO = {".mp4", ".mkv", ".mov", ".webm", ".m4v"}


def segundos_para_ts(segundos: float) -> str:
    if segundos < 0:
        segundos = 0.0
    h = int(segundos // 3600)
    m = int((segundos % 3600) // 60)
    s = segundos % 60
    return f"{h:02d}:{m:02d}:{s:06.3f}"


def ts_para_segundos(ts: str) -> float:
    texto = str(ts).strip().replace(",", ".")
    if re.fullmatch(r"\d+(?:\.\d+)?", texto):
        return float(texto)
    partes = texto.split(":")
    try:
        valores = [float(p) for p in partes]
    except ValueError as exc:
        raise ValueError(f"Minutagem inválida: {ts}") from exc
    if len(valores) == 2:
        return valores[0] * 60 + valores[1]
    if len(valores) == 3:
        return valores[0] * 3600 + valores[1] * 60 + valores[2]
    raise ValueError(f"Minutagem inválida: {ts}")


def normalizar_ts(ts: str) -> str:
    return segundos_para_ts(ts_para_segundos(ts))


def slug(texto: str, limite: int = 60) -> str:
    """Nome de arquivo ASCII, sem acentos (Atenção → atencao)."""
    nfkd = unicodedata.normalize("NFKD", texto or "")
    sem_acento = "".join(c for c in nfkd if not unicodedata.combining(c))
    limpo = re.sub(r"[^a-zA-Z0-9]+", "-", sem_acento.lower()).strip("-")
    return (limpo[:limite].strip("-") or "corte")


def _texto_cue_vtt(conteudo: str) -> str:
    limpo = re.sub(r"</?c[^>]*>", "", conteudo)
    limpo = re.sub(r"<\d{1,2}:\d{2}(?::\d{2})?[.,]\d{3}>", "", limpo)
    limpo = re.sub(r"<[^>]+>", "", limpo)
    linhas = []
    for bruta in limpo.splitlines():
        linha = " ".join(bruta.split()).strip()
        if linha and linha.upper() not in {"WEBVTT", "NOTE"} and not linha.lower().startswith("kind:"):
            linhas.append(linha)
    if not linhas:
        return ""
    # Funde as linhas do próprio cue: nas legendas rolantes a linha de baixo
    # estende a de cima; quando não há sobreposição (quebra de linha normal), junta.
    texto = linhas[0]
    for linha in linhas[1:]:
        resto = _resto_novo(texto, linha)
        if resto is None:
            texto = (texto + " " + linha).strip()
        elif resto:
            sep = "" if (texto.endswith(("-", "'", "’")) or resto[:1] in ",.!?;:…") else " "
            texto = (texto + sep + resto).strip()
    return texto


def _resto_novo(anterior: str, novo: str) -> str | None:
    """Trecho de `novo` que ainda não está em `anterior`, ou None se for outra fala."""
    a = " ".join(anterior.split())
    n = " ".join(novo.split())
    if not n:
        return ""
    if n == a:
        return ""
    if n.startswith(a):
        return n[len(a):].lstrip()
    if a.startswith(n):
        return ""
    pal_a, pal_n = a.split(), n.split()
    for k in range(min(len(pal_a), len(pal_n)), 0, -1):
        if pal_a[-k:] == pal_n[:k]:
            return " ".join(pal_n[k:])
    # Sobreposição por caracteres (janela rolante no meio da palavra).
    max_k = min(len(a), len(n))
    for k in range(max_k, 7, -1):
        if a.endswith(n[:k]):
            return n[k:].lstrip()
    return None


def fundir_cues_rolantes(cues: list[tuple[float, float, str]]) -> list[dict]:
    """Remove a duplicação das legendas automáticas rolantes do YouTube."""
    fundidos: list[dict] = []
    for inicio, fim, texto in cues:
        texto = " ".join(texto.split()).strip()
        if not texto:
            continue
        if not fundidos:
            fundidos.append({"inicio": inicio, "fim": fim, "texto": texto})
            continue
        atual = fundidos[-1]
        resto = _resto_novo(atual["texto"], texto)
        if resto is None:
            if inicio >= atual["fim"] - 0.2:
                fundidos.append({"inicio": inicio, "fim": fim, "texto": texto})
            else:
                if len(texto) > len(atual["texto"]):
                    atual["texto"] = texto
                atual["fim"] = max(atual["fim"], fim)
            continue
        if resto:
            sep = "" if (atual["texto"].endswith(("-", "'", "’")) or resto[:1] in ",.!?;:…") else " "
            atual["texto"] = (atual["texto"] + sep + resto).strip()
        atual["fim"] = max(atual["fim"], fim)
    return [
        {"inicio": segundos_para_ts(b["inicio"]), "fim": segundos_para_ts(b["fim"]), "texto": b["texto"]}
        for b in fundidos
    ]


def limpar_vtt_para_blocos(vtt_path: Path) -> list[dict]:
    texto = vtt_path.read_text(encoding="utf-8", errors="ignore")
    padrao = re.compile(
        r"(\d{1,2}:)?(\d{1,2}:\d{2}[.,]\d{3})\s*-->\s*(\d{1,2}:)?(\d{1,2}:\d{2}[.,]\d{3}).*?\n(.*?)(?=\n\n|\Z)",
        re.DOTALL,
    )
    cues: list[tuple[float, float, str]] = []
    for m in padrao.finditer(texto):
        ini = (m.group(1) or "") + m.group(2)
        fim = (m.group(3) or "") + m.group(4)
        limpo = _texto_cue_vtt(m.group(5))
        if not limpo:
            continue
        try:
            cues.append((ts_para_segundos(ini), ts_para_segundos(fim), limpo))
        except ValueError:
            continue
    return fundir_cues_rolantes(cues)


def extrair_transcricao_youtube(url: str, pasta_saida: Path, idioma: str = "pt") -> list[dict] | None:
    prefixo = pasta_saida / "temp_yt_sub"
    for f in pasta_saida.glob("temp_yt_sub*"):
        f.unlink()

    cmd = [
        "yt-dlp",
        "--write-sub",
        "--write-auto-sub",
        "--sub-lang",
        f"{idioma},{idioma}-BR,{idioma}-PT,en",
        "--sub-format",
        "vtt",
        "--skip-download",
        "-o",
        str(prefixo),
        url,
    ]
    subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    vtts = sorted(pasta_saida.glob("temp_yt_sub*.vtt"))
    if not vtts:
        return None
    # Prefere a legenda no idioma pedido, se yt-dlp tiver gravado mais de uma.
    escolhido = vtts[0]
    for candidato in vtts:
        nome = candidato.name.lower()
        if f".{idioma}" in nome or f"{idioma}-br" in nome:
            escolhido = candidato
            break
    blocos = limpar_vtt_para_blocos(escolhido)
    for f in pasta_saida.glob("temp_yt_sub*"):
        f.unlink()
    return blocos if blocos else None


def extrair_transcricao_whisper(
    fonte: str, pasta_saida: Path, modelo: str = "small", idioma: str | None = None
) -> list[dict]:
    try:
        from faster_whisper import WhisperModel
    except ImportError:
        print("Erro: faster-whisper não instalado. Rode: pip install faster-whisper", file=sys.stderr)
        sys.exit(1)

    origem = fonte
    temp_baixado = None
    if fonte.startswith(("http://", "https://")):
        temp_baixado = pasta_saida / "temp_audio_curadoria.m4a"
        if temp_baixado.exists():
            temp_baixado.unlink()
        print("Baixando apenas o áudio da live para transcrição local...", file=sys.stderr)
        subprocess.run(
            ["yt-dlp", "-f", "bestaudio[ext=m4a]/bestaudio", "-o", str(temp_baixado), fonte],
            check=True,
        )
        origem = str(temp_baixado)

    # Extrai WAV 16 kHz mono com o FFmpeg e entrega as amostras prontas
    # (evita depender do PyAV, que muda de API com frequência).
    wav = pasta_saida / "temp_whisper_curadoria.wav"
    if wav.exists():
        wav.unlink()
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-i", origem, "-vn", "-ac", "1", "-ar", "16000", str(wav)]
    resultado = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if resultado.returncode != 0:
        detalhe = (resultado.stderr or resultado.stdout or "").strip()
        print(f"Erro: falhou a extração de áudio para transcrição.\n{detalhe}", file=sys.stderr)
        sys.exit(1)

    print(f"Transcrevendo com faster-whisper ({modelo})...", file=sys.stderr)
    import wave

    import numpy as np

    model = WhisperModel(modelo, device="cpu", compute_type="int8")
    lingua = None if not idioma or idioma.lower() in {"auto", ""} else idioma.split("-")[0].lower()
    with wave.open(str(wav), "rb") as w:
        amostras = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0
    segments, _ = model.transcribe(amostras, language=lingua, vad_filter=True)

    blocos = []
    for seg in segments:
        texto = (seg.text or "").strip()
        if not texto:
            continue
        blocos.append({
            "inicio": segundos_para_ts(seg.start),
            "fim": segundos_para_ts(seg.end),
            "texto": texto,
        })

    if wav.exists():
        wav.unlink()
    if temp_baixado and temp_baixado.exists():
        temp_baixado.unlink()

    return blocos


def compactar_blocos(
    blocos: list[dict], max_seg: float = 18.0, max_chars: int = 360, max_gap: float = 0.8
) -> list[dict]:
    """Junta falas próximas para o Claude ler menos tokens."""
    if not blocos:
        return []
    saida: list[dict] = []
    atual = dict(blocos[0])
    for bloco in blocos[1:]:
        ini, fim = ts_para_segundos(bloco["inicio"]), ts_para_segundos(bloco["fim"])
        a_ini, a_fim = ts_para_segundos(atual["inicio"]), ts_para_segundos(atual["fim"])
        juntar = (
            ini - a_fim <= max_gap
            and (fim - a_ini) <= max_seg
            and (len(atual["texto"]) + 1 + len(bloco["texto"])) <= max_chars
        )
        if juntar:
            atual["fim"] = bloco["fim"]
            atual["texto"] = (atual["texto"].rstrip() + " " + bloco["texto"].lstrip()).strip()
        else:
            saida.append(atual)
            atual = dict(bloco)
    saida.append(atual)
    return saida


def escrever_compacta(caminho: Path, fonte: str, blocos: list[dict]) -> None:
    compactos = compactar_blocos(blocos)
    dur = ts_para_segundos(blocos[-1]["fim"]) if blocos else 0.0
    linhas = [
        f"Fonte: {fonte}",
        f"Duração: {segundos_para_ts(dur)} ({dur:.1f}s)",
        f"Blocos: {len(compactos)} (a partir de {len(blocos)} segmentos)",
        "",
        "Cada linha é um trecho contínuo. Use estes timestamps (com 0,5s de respiro) ao montar os cortes.",
        "",
    ]
    for b in compactos:
        linhas.append(f"[{b['inicio']}-{b['fim']}] {b['texto']}")
    caminho.write_text("\n".join(linhas) + "\n", encoding="utf-8")


def texto_entre(blocos: list[dict], inicio: str, fim: str) -> str:
    a, b = ts_para_segundos(inicio), ts_para_segundos(fim)
    partes = []
    for bloco in blocos:
        ini, fim_b = ts_para_segundos(bloco["inicio"]), ts_para_segundos(bloco["fim"])
        if fim_b <= a or ini >= b:
            continue
        partes.append(bloco["texto"].strip())
    return " ".join(partes).strip()


def cmd_transcrever(args: argparse.Namespace) -> None:
    pasta = Path(args.saida)
    pasta.mkdir(parents=True, exist_ok=True)
    blocos = None
    fonte = args.fonte.strip()

    if fonte.startswith(("http://", "https://")) and not args.forcar_whisper:
        print("Tentando baixar legendas do YouTube (modo rápido)...", file=sys.stderr)
        blocos = extrair_transcricao_youtube(fonte, pasta, args.idioma or "pt")
        if blocos:
            print(f"Legendas do YouTube: {len(blocos)} blocos após limpar as legendas rolantes.", file=sys.stderr)
        else:
            print("Não achei legendas no YouTube; vou transcrever com faster-whisper.", file=sys.stderr)

    if not blocos:
        if not fonte.startswith(("http://", "https://")):
            caminho = Path(fonte).expanduser()
            if not caminho.is_file():
                print(f"Erro: arquivo não encontrado: {caminho}", file=sys.stderr)
                sys.exit(1)
            fonte = str(caminho.resolve())
        blocos = extrair_transcricao_whisper(fonte, pasta, args.modelo_whisper, args.idioma)

    if not blocos:
        print("Erro: não foi possível obter a transcrição.", file=sys.stderr)
        sys.exit(1)

    json_path = pasta / "transcricao.json"
    compacta_path = pasta / "transcricao_compacta.txt"
    json_path.write_text(json.dumps(blocos, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    escrever_compacta(compacta_path, fonte, blocos)
    print(f"Transcrição: {json_path}", file=sys.stderr)
    print(f"Compacta (leia esta): {compacta_path}", file=sys.stderr)
    print(str(compacta_path))


def _fonte_no_roteiro(fonte: str, base_md: Path) -> str:
    if fonte.startswith(("http://", "https://")):
        return fonte
    caminho = Path(fonte).expanduser().resolve()
    if caminho.suffix.lower() not in EXTENSOES_VIDEO:
        print(
            f"Aviso: o parser do gerar_video.py só aceita fonte local com extensão "
            f"{', '.join(sorted(EXTENSOES_VIDEO))}. Arquivo: {caminho}",
            file=sys.stderr,
        )
    try:
        relativo = caminho.relative_to(base_md.resolve())
        valor = relativo.as_posix()
    except ValueError:
        valor = str(caminho)
    return f"fonte: {valor}"


def cmd_gerar_mds(args: argparse.Namespace) -> None:
    pasta = Path(args.saida)
    pasta.mkdir(parents=True, exist_ok=True)
    json_cortes = Path(args.cortes_json)
    if not json_cortes.is_file():
        print(f"Erro: JSON de cortes não encontrado: {json_cortes}", file=sys.stderr)
        sys.exit(1)
    try:
        cortes = json.loads(json_cortes.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        print(f"Erro: JSON inválido em {json_cortes}: {exc}", file=sys.stderr)
        sys.exit(1)
    if not isinstance(cortes, list) or not cortes:
        print("Erro: o JSON deve ser uma lista de {titulo, inicio, fim}.", file=sys.stderr)
        sys.exit(1)

    blocos: list[dict] = []
    transcricao = pasta / "transcricao.json"
    if transcricao.is_file():
        try:
            blocos = json.loads(transcricao.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            blocos = []

    fonte = args.fonte.strip()
    if not fonte.startswith(("http://", "https://")):
        caminho = Path(fonte).expanduser()
        if not caminho.is_file():
            print(f"Erro: arquivo não encontrado: {caminho}", file=sys.stderr)
            sys.exit(1)
        fonte = str(caminho.resolve())

    gerados = []
    for i, corte in enumerate(cortes, start=1):
        if not isinstance(corte, dict) or "inicio" not in corte or "fim" not in corte:
            print(f"Erro: o item {i} precisa de 'inicio' e 'fim'.", file=sys.stderr)
            sys.exit(1)
        try:
            inicio = normalizar_ts(corte["inicio"])
            fim = normalizar_ts(corte["fim"])
        except ValueError as exc:
            print(f"Erro no corte {i}: {exc}", file=sys.stderr)
            sys.exit(1)
        if ts_para_segundos(fim) <= ts_para_segundos(inicio):
            print(f"Erro: no corte {i} o fim deve ser depois do início ({inicio}-{fim}).", file=sys.stderr)
            sys.exit(1)
        titulo = str(corte.get("titulo") or f"Corte {i}").strip() or f"Corte {i}"
        nome = f"corte_{i:02d}.md"
        destino = pasta / nome
        linhas = [
            f"# {titulo}",
            f"<!-- slug: {slug(titulo)} -->",
            "",
            _fonte_no_roteiro(fonte, pasta),
            f"{inicio}-{fim}",
        ]
        trecho = texto_entre(blocos, inicio, fim) if blocos else ""
        if trecho:
            # Comentário HTML: o parser do gerar_video.py ignora, então não vira narração TTS.
            compacto = re.sub(r"\s+", " ", trecho).strip()
            if len(compacto) > 800:
                compacto = compacto[:797] + "..."
            linhas += ["", f"<!-- transcrição: {compacto} -->"]
        destino.write_text("\n".join(linhas) + "\n", encoding="utf-8")
        gerados.append(destino)
        print(str(destino))

    print(f"Gerados {len(gerados)} roteiro(s) em {pasta}.", file=sys.stderr)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Transcreve uma live/podcast e gera roteiros .md para o gerar_video.py."
    )
    sub = parser.add_subparsers(dest="comando", required=True)

    p_trans = sub.add_parser("transcrever", help="Gera transcricao_compacta.txt e transcricao.json")
    p_trans.add_argument("--fonte", required=True, help="URL do YouTube ou caminho do arquivo local")
    p_trans.add_argument("--saida", default="cortes-trabalho", help="Pasta de saída (padrão: cortes-trabalho)")
    p_trans.add_argument("--idioma", default=None, help="Código do idioma (pt, en, es...). Padrão: pt nas legendas do YouTube; auto no Whisper")
    p_trans.add_argument("--modelo-whisper", default="small", help="tiny, base, small, medium")
    p_trans.add_argument("--forcar-whisper", action="store_true", help="Ignora legenda do YouTube e usa Whisper")
    p_trans.set_defaults(func=cmd_transcrever)

    p_mds = sub.add_parser("gerar-mds", help="Gera arquivos .md compatíveis com gerar_video.py")
    p_mds.add_argument("--fonte", required=True, help="URL do YouTube ou caminho do arquivo local")
    p_mds.add_argument("--cortes-json", required=True, help="JSON com lista de {titulo, inicio, fim}")
    p_mds.add_argument("--saida", default="cortes-trabalho", help="Pasta de saída dos .md")
    p_mds.set_defaults(func=cmd_gerar_mds)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
