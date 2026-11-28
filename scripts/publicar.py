#!/usr/bin/env python3
"""Publicação OPCIONAL do vídeo gerado, só por APIs oficiais.

Nada é publicado sem a flag --publicar. Antes de enviar, o script mostra um
resumo e pede confirmação (s/N); --sim pula a pergunta.

    python publicar.py video_final.mp4 --publicar youtube --titulo "Aula 1"
    python publicar.py video_final.mp4 --publicar youtube,tiktok --verificar

Credenciais ficam no arquivo .env (veja .env.example). Nunca versione o .env.
Projeto: https://github.com/assumcaonerd/claude-skill-gerar-video (licença MIT)
"""

from __future__ import annotations

import argparse
import json
import math
import os
import subprocess
import sys
import time
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path

REDES = ["youtube", "instagram", "facebook", "threads", "tiktok", "x", "linkedin", "pinterest"]
SEM_API = {"kwai": "O Kwai não tem API pública de publicação. Publique pelo app."}

# Variáveis obrigatórias por rede (lidas do .env ou do ambiente).
REQUISITOS = {
    "youtube": ["YOUTUBE_CLIENT_SECRETS"],
    "instagram": ["INSTAGRAM_USER_ID", "INSTAGRAM_ACCESS_TOKEN"],
    "facebook": ["FACEBOOK_PAGE_ID", "FACEBOOK_PAGE_ACCESS_TOKEN"],
    "threads": ["THREADS_USER_ID", "THREADS_ACCESS_TOKEN"],
    "tiktok": ["TIKTOK_ACCESS_TOKEN"],
    "x": ["X_USER_ACCESS_TOKEN"],
    "linkedin": ["LINKEDIN_ACCESS_TOKEN", "LINKEDIN_AUTHOR_URN"],
    "pinterest": ["PINTEREST_ACCESS_TOKEN", "PINTEREST_BOARD_ID"],
}

# Redes sem modo privado/rascunho na API: exigem --privacidade public.
SO_PUBLICO = {"instagram", "threads", "x", "linkedin", "pinterest"}
# Redes que exigem o vídeo numa URL pública (https) acessível pela rede.
EXIGE_URL = {"threads"}
AGENDAMENTO = {"youtube", "facebook"}


class FalhaPublicacao(Exception):
    pass


# --------------------------------------------------------------------------
# Utilidades
# --------------------------------------------------------------------------

def carregar_env(caminhos: list[Path]) -> Path | None:
    """Carrega KEY=VALUE de um .env simples, sem sobrescrever o ambiente."""
    for caminho in caminhos:
        if caminho.is_file():
            for linha in caminho.read_text(encoding="utf-8").splitlines():
                linha = linha.strip()
                if not linha or linha.startswith("#") or "=" not in linha:
                    continue
                chave, valor = linha.split("=", 1)
                chave = chave.strip().removeprefix("export ").strip()
                valor = valor.strip().strip('"').strip("'")
                if chave and chave not in os.environ:
                    os.environ[chave] = valor
            return caminho
    return None


def env(nome: str, padrao: str = "") -> str:
    return os.environ.get(nome, padrao).strip()


def requests_mod():
    try:
        import requests
    except ImportError:
        raise FalhaPublicacao("Instale as dependências: pip install -r requirements-publicar.txt")
    return requests


def checar(resp, contexto: str) -> dict:
    if resp.status_code >= 400:
        corpo = resp.text[:800]
        raise FalhaPublicacao(f"{contexto}: HTTP {resp.status_code} - {corpo}")
    if not resp.content:
        return {}
    try:
        return resp.json()
    except ValueError:
        return {}


def dimensoes(video: Path) -> tuple[int, int, float]:
    try:
        saida = subprocess.check_output(
            ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
             "stream=width,height:format=duration", "-of", "json", str(video)], text=True)
        dados = json.loads(saida)
        s = dados["streams"][0]
        return int(s["width"]), int(s["height"]), float(dados["format"]["duration"])
    except Exception:  # noqa: BLE001
        return 0, 0, 0.0


def ler_partes(video: Path, tamanho: int):
    with video.open("rb") as f:
        indice = 0
        while True:
            bloco = f.read(tamanho)
            if not bloco:
                break
            yield indice, bloco
            indice += 1


def aguardar(func, descricao: str, intervalo: int = 10, limite: int = 900):
    inicio = time.time()
    while True:
        pronto, valor = func()
        if pronto:
            return valor
        if time.time() - inicio > limite:
            raise FalhaPublicacao(f"Tempo esgotado aguardando {descricao}.")
        print(f"  ...aguardando {descricao}")
        time.sleep(intervalo)


def iso_para_unix(iso: str) -> int:
    dt = datetime.fromisoformat(iso.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        raise FalhaPublicacao("Use --agendar com fuso horário, ex.: 2026-12-01T10:00:00-03:00")
    return int(dt.timestamp())


# --------------------------------------------------------------------------
# YouTube Data API v3 (OAuth de app instalado + upload resumível)
# --------------------------------------------------------------------------

def publicar_youtube(video: Path, o: argparse.Namespace) -> str:
    try:
        from google.auth.transport.requests import Request
        from google.oauth2.credentials import Credentials
        from google_auth_oauthlib.flow import InstalledAppFlow
        from googleapiclient.discovery import build
        from googleapiclient.errors import HttpError
        from googleapiclient.http import MediaFileUpload
    except ImportError:
        raise FalhaPublicacao("Instale: pip install -r requirements-publicar.txt (bibliotecas do Google)")

    escopos = ["https://www.googleapis.com/auth/youtube.upload"]
    segredo = Path(env("YOUTUBE_CLIENT_SECRETS", "client_secret.json"))
    token_arq = Path(env("YOUTUBE_TOKEN_FILE", "token_youtube.json"))
    creds = None
    if token_arq.is_file():
        creds = Credentials.from_authorized_user_file(str(token_arq), escopos)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            if not segredo.is_file():
                raise FalhaPublicacao(f"Arquivo OAuth não encontrado: {segredo}")
            creds = InstalledAppFlow.from_client_secrets_file(str(segredo), escopos).run_local_server(port=0)
        token_arq.write_text(creds.to_json(), encoding="utf-8")

    status = {"privacyStatus": o.privacidade, "selfDeclaredMadeForKids": False}
    if o.agendar:
        status["privacyStatus"] = "private"  # exigência da API para publishAt
        status["publishAt"] = datetime.fromtimestamp(iso_para_unix(o.agendar), timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    if o.ia:
        status["containsSyntheticMedia"] = True
    corpo = {
        "snippet": {"title": o.titulo[:100], "description": o.descricao[:5000],
                    "tags": o.tags, "categoryId": env("YOUTUBE_CATEGORY_ID", "27")},
        "status": status,
    }
    yt = build("youtube", "v3", credentials=creds)
    midia = MediaFileUpload(str(video), mimetype="video/mp4", chunksize=8 * 1024 * 1024, resumable=True)
    pedido = yt.videos().insert(part="snippet,status", body=corpo, media_body=midia)
    resposta, tentativas = None, 0
    while resposta is None:
        try:
            progresso, resposta = pedido.next_chunk()
            if progresso:
                print(f"  YouTube: {int(progresso.progress() * 100)}%")
        except HttpError as exc:
            if exc.resp.status in (500, 502, 503, 504) and tentativas < 5:
                tentativas += 1
                time.sleep(2 ** tentativas)
                continue
            raise FalhaPublicacao(f"YouTube: {exc}")
    return f"https://youtu.be/{resposta['id']}"


# --------------------------------------------------------------------------
# Meta: Instagram Reels, Facebook Page, Threads
# --------------------------------------------------------------------------

def _graph() -> str:
    return env("META_GRAPH_VERSION", "v27.0")


def publicar_instagram(video: Path, o: argparse.Namespace) -> str:
    rq = requests_mod()
    ig, token = env("INSTAGRAM_USER_ID"), env("INSTAGRAM_ACCESS_TOKEN")
    host = env("INSTAGRAM_API_HOST", "graph.facebook.com")
    base = f"https://{host}/{_graph()}"
    params = {"media_type": "REELS", "caption": o.legenda[:2200], "share_to_feed": "true", "access_token": token}
    if o.url_publica:
        params["video_url"] = o.url_publica
        cont = checar(rq.post(f"{base}/{ig}/media", data=params, timeout=60), "Instagram (container)")
    else:
        if host != "graph.facebook.com":
            raise FalhaPublicacao("Upload direto (resumível) só existe com Facebook Login (graph.facebook.com). "
                                  "Com Instagram Login, use --url-publica.")
        params["upload_type"] = "resumable"
        cont = checar(rq.post(f"{base}/{ig}/media", data=params, timeout=60), "Instagram (sessão resumível)")
        uri = cont.get("uri") or f"https://rupload.facebook.com/ig-api-upload/{_graph()}/{cont['id']}"
        with video.open("rb") as f:
            checar(rq.post(uri, data=f, timeout=600, headers={
                "Authorization": f"OAuth {token}", "offset": "0", "file_size": str(video.stat().st_size)}),
                "Instagram (envio do vídeo)")
    cid = cont["id"]

    def pronto():
        d = checar(rq.get(f"{base}/{cid}", params={"fields": "status_code,status", "access_token": token}, timeout=30),
                   "Instagram (status)")
        if d.get("status_code") == "ERROR":
            raise FalhaPublicacao(f"Instagram recusou o vídeo: {d.get('status')}")
        return d.get("status_code") == "FINISHED", d

    aguardar(pronto, "processamento do Instagram")
    pub = checar(rq.post(f"{base}/{ig}/media_publish", data={"creation_id": cid, "access_token": token}, timeout=60),
                 "Instagram (publicação)")
    return f"Instagram media id {pub.get('id')}"


def publicar_facebook(video: Path, o: argparse.Namespace) -> str:
    rq = requests_mod()
    page, token = env("FACEBOOK_PAGE_ID"), env("FACEBOOK_PAGE_ACCESS_TOKEN")
    base = f"https://graph.facebook.com/{_graph()}"
    w, h, _ = dimensoes(video)
    tamanho = video.stat().st_size
    if h > w:  # vertical: Reels da Página (3 fases)
        ini = checar(rq.post(f"{base}/{page}/video_reels", data={"upload_phase": "start", "access_token": token},
                             timeout=60), "Facebook Reels (início)")
        vid = ini["video_id"]
        url = ini.get("upload_url") or f"https://rupload.facebook.com/video-upload/{_graph()}/{vid}"
        with video.open("rb") as f:
            checar(rq.post(url, data=f, timeout=600, headers={
                "Authorization": f"OAuth {token}", "offset": "0", "file_size": str(tamanho)}), "Facebook Reels (envio)")
        dados = {"access_token": token, "video_id": vid, "upload_phase": "finish",
                 "description": o.legenda, "title": o.titulo}
        if o.agendar:
            dados.update(video_state="SCHEDULED", scheduled_publish_time=str(iso_para_unix(o.agendar)))
        else:
            dados["video_state"] = "DRAFT" if o.privacidade == "private" else "PUBLISHED"
        checar(rq.post(f"{base}/{page}/video_reels", data=dados, timeout=60), "Facebook Reels (finalização)")
        return f"Facebook Reel video_id {vid} ({dados['video_state']})"
    # horizontal: vídeo comum da Página
    dados = {"access_token": token, "title": o.titulo, "description": o.legenda}
    if o.agendar:
        dados.update(published="false", scheduled_publish_time=str(iso_para_unix(o.agendar)))
    elif o.privacidade == "private":
        dados["published"] = "false"
    with video.open("rb") as f:
        d = checar(rq.post(f"https://graph-video.facebook.com/{_graph()}/{page}/videos", data=dados,
                           files={"source": (video.name, f, "video/mp4")}, timeout=1800), "Facebook (vídeo)")
    return f"Facebook video id {d.get('id')}"


def publicar_threads(video: Path, o: argparse.Namespace) -> str:
    rq = requests_mod()
    uid, token = env("THREADS_USER_ID"), env("THREADS_ACCESS_TOKEN")
    base = "https://graph.threads.net/v1.0"
    cont = checar(rq.post(f"{base}/{uid}/threads", data={
        "media_type": "VIDEO", "video_url": o.url_publica, "text": o.legenda[:500], "access_token": token},
        timeout=60), "Threads (container)")
    cid = cont["id"]

    def pronto():
        d = checar(rq.get(f"{base}/{cid}", params={"fields": "status,error_message", "access_token": token},
                          timeout=30), "Threads (status)")
        if d.get("status") in ("ERROR", "EXPIRED"):
            raise FalhaPublicacao(f"Threads: {d.get('status')} {d.get('error_message', '')}")
        return d.get("status") == "FINISHED", d

    aguardar(pronto, "processamento do Threads", intervalo=30, limite=600)
    pub = checar(rq.post(f"{base}/{uid}/threads_publish", data={"creation_id": cid, "access_token": token},
                         timeout=60), "Threads (publicação)")
    return f"Threads media id {pub.get('id')}"


# --------------------------------------------------------------------------
# TikTok Content Posting API
# --------------------------------------------------------------------------

def publicar_tiktok(video: Path, o: argparse.Namespace) -> str:
    rq = requests_mod()
    token = env("TIKTOK_ACCESS_TOKEN")
    modo = env("TIKTOK_MODO", "inbox").lower()  # inbox (rascunho no app) ou direct
    base = "https://open.tiktokapis.com/v2/post/publish"
    cab = {"Authorization": f"Bearer {token}", "Content-Type": "application/json; charset=UTF-8"}
    tamanho = video.stat().st_size
    mb = 1024 * 1024
    if tamanho <= 64 * mb:
        chunk, total = tamanho, 1
    else:
        chunk = 10 * mb
        total = tamanho // chunk  # a última parte absorve o resto (até 128 MB)
    fonte = {"source": "FILE_UPLOAD", "video_size": tamanho, "chunk_size": chunk, "total_chunk_count": total}

    if modo == "direct":
        info = checar(rq.post(f"{base}/creator_info/query/", headers=cab, timeout=30), "TikTok (creator_info)")
        opcoes = info.get("data", {}).get("privacy_level_options", [])
        desejado = {"private": "SELF_ONLY", "unlisted": "MUTUAL_FOLLOW_FRIENDS",
                    "public": "PUBLIC_TO_EVERYONE"}[o.privacidade]
        if desejado not in opcoes:
            raise FalhaPublicacao(f"TikTok não permite '{desejado}' nesta conta/app. Opções: {opcoes}. "
                                  "Apps sem auditoria só publicam como SELF_ONLY.")
        corpo = {"post_info": {"title": o.legenda[:2200], "privacy_level": desejado, "disable_duet": False,
                               "disable_comment": False, "disable_stitch": False,
                               "brand_content_toggle": False, "brand_organic_toggle": False, "is_aigc": o.ia},
                 "source_info": fonte}
        url_init = f"{base}/video/init/"
    else:
        corpo = {"source_info": fonte}
        url_init = f"{base}/inbox/video/init/"
    d = checar(rq.post(url_init, headers=cab, json=corpo, timeout=60), "TikTok (init)")["data"]
    publish_id, upload_url = d["publish_id"], d["upload_url"]

    with video.open("rb") as f:
        for i in range(total):
            inicio = i * chunk
            fim = tamanho - 1 if i == total - 1 else inicio + chunk - 1
            f.seek(inicio)
            bloco = f.read(fim - inicio + 1)
            checar(rq.put(upload_url, data=bloco, timeout=600, headers={
                "Content-Range": f"bytes {inicio}-{fim}/{tamanho}", "Content-Length": str(len(bloco)),
                "Content-Type": "video/mp4"}), f"TikTok (parte {i + 1}/{total})")

    def pronto():
        s = checar(rq.post(f"{base}/status/fetch/", headers=cab, json={"publish_id": publish_id}, timeout=30),
                   "TikTok (status)").get("data", {})
        st = s.get("status")
        if st == "FAILED":
            raise FalhaPublicacao(f"TikTok: {s.get('fail_reason')}")
        return st in ("PUBLISH_COMPLETE", "SEND_TO_USER_INBOX"), st

    estado = aguardar(pronto, "processamento do TikTok")
    if estado == "SEND_TO_USER_INBOX":
        return "TikTok: enviado para as notificações do app (finalize a publicação no celular)"
    return f"TikTok: publicado ({publish_id})"


# --------------------------------------------------------------------------
# X (API v2: upload em partes + criação do post)
# --------------------------------------------------------------------------

def publicar_x(video: Path, o: argparse.Namespace) -> str:
    rq = requests_mod()
    token = env("X_USER_ACCESS_TOKEN")
    base = "https://api.x.com/2"
    cab = {"Authorization": f"Bearer {token}"}
    tamanho = video.stat().st_size
    ini = checar(rq.post(f"{base}/media/upload/initialize", headers={**cab, "Content-Type": "application/json"},
                         json={"media_type": "video/mp4", "total_bytes": tamanho, "media_category": "tweet_video"},
                         timeout=60), "X (initialize)")
    mid = ini["data"]["id"]
    for indice, bloco in ler_partes(video, 4 * 1024 * 1024):
        checar(rq.post(f"{base}/media/upload/{mid}/append", headers=cab, data={"segment_index": str(indice)},
                       files={"media": ("parte.bin", bloco, "application/octet-stream")}, timeout=300),
               f"X (append {indice})")
    fin = checar(rq.post(f"{base}/media/upload/{mid}/finalize", headers=cab, timeout=60), "X (finalize)")
    info = fin.get("data", {}).get("processing_info")
    while info and info.get("state") in ("pending", "in_progress"):
        time.sleep(int(info.get("check_after_secs", 5)))
        st = checar(rq.get(f"{base}/media/upload", headers=cab, params={"command": "STATUS", "media_id": mid},
                           timeout=30), "X (status)")
        info = st.get("data", {}).get("processing_info")
    if info and info.get("state") == "failed":
        raise FalhaPublicacao(f"X recusou o vídeo: {info.get('error')}")
    texto = o.legenda if len(o.legenda) <= 280 else o.legenda[:277] + "..."
    post = checar(rq.post(f"{base}/tweets", headers={**cab, "Content-Type": "application/json"},
                          json={"text": texto, "media": {"media_ids": [mid]}}, timeout=60), "X (post)")
    return f"https://x.com/i/web/status/{post['data']['id']}"


# --------------------------------------------------------------------------
# LinkedIn (Videos API + Posts API)
# --------------------------------------------------------------------------

def publicar_linkedin(video: Path, o: argparse.Namespace) -> str:
    rq = requests_mod()
    token, autor = env("LINKEDIN_ACCESS_TOKEN"), env("LINKEDIN_AUTHOR_URN")
    cab = {"Authorization": f"Bearer {token}", "LinkedIn-Version": env("LINKEDIN_VERSION", "202611"),
           "X-Restli-Protocol-Version": "2.0.0", "Content-Type": "application/json"}
    base = "https://api.linkedin.com/rest"
    ini = checar(rq.post(f"{base}/videos?action=initializeUpload", headers=cab, timeout=60, json={
        "initializeUploadRequest": {"owner": autor, "fileSizeBytes": video.stat().st_size,
                                    "uploadCaptions": False, "uploadThumbnail": False}}),
        "LinkedIn (initializeUpload)")["value"]
    etags = []
    with video.open("rb") as f:
        for instr in ini["uploadInstructions"]:
            f.seek(instr["firstByte"])
            bloco = f.read(instr["lastByte"] - instr["firstByte"] + 1)
            r = rq.put(instr["uploadUrl"], data=bloco, timeout=600,
                       headers={"Content-Type": "application/octet-stream"})
            checar(r, "LinkedIn (envio de parte)")
            etags.append(r.headers.get("ETag", "").strip('"'))
    urn = ini["video"]
    checar(rq.post(f"{base}/videos?action=finalizeUpload", headers=cab, timeout=60, json={
        "finalizeUploadRequest": {"video": urn, "uploadToken": ini.get("uploadToken", ""),
                                  "uploadedPartIds": etags}}), "LinkedIn (finalizeUpload)")

    def pronto():
        d = checar(rq.get(f"{base}/videos/{urllib.parse.quote(urn, safe='')}", headers=cab, timeout=30),
                   "LinkedIn (status)")
        if d.get("status") == "PROCESSING_FAILED":
            raise FalhaPublicacao(f"LinkedIn: falha no processamento {d.get('processingFailureReason', '')}")
        return d.get("status") == "AVAILABLE", d

    aguardar(pronto, "processamento do LinkedIn")
    r = rq.post(f"{base}/posts", headers=cab, timeout=60, json={
        "author": autor, "commentary": o.legenda[:3000], "visibility": "PUBLIC",
        "distribution": {"feedDistribution": "MAIN_FEED", "targetEntities": [], "thirdPartyDistributionChannels": []},
        "content": {"media": {"title": o.titulo[:200], "id": urn}},
        "lifecycleState": "PUBLISHED", "isReshareDisabledByAuthor": False})
    checar(r, "LinkedIn (post)")
    return f"LinkedIn post {r.headers.get('x-restli-id', '')}"


# --------------------------------------------------------------------------
# Pinterest API v5 (Pin de vídeo)
# --------------------------------------------------------------------------

def publicar_pinterest(video: Path, o: argparse.Namespace) -> str:
    rq = requests_mod()
    token, board = env("PINTEREST_ACCESS_TOKEN"), env("PINTEREST_BOARD_ID")
    base = env("PINTEREST_API_BASE", "https://api.pinterest.com/v5")
    cab = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
    reg = checar(rq.post(f"{base}/media", headers=cab, json={"media_type": "video"}, timeout=60),
                 "Pinterest (registro de mídia)")
    with video.open("rb") as f:
        checar(rq.post(reg["upload_url"], data=reg.get("upload_parameters", {}),
                       files={"file": (video.name, f, "video/mp4")}, timeout=1800), "Pinterest (envio)")
    mid = reg["media_id"]

    def pronto():
        d = checar(rq.get(f"{base}/media/{mid}", headers=cab, timeout=30), "Pinterest (status)")
        if d.get("status") == "failed":
            raise FalhaPublicacao("Pinterest recusou o vídeo.")
        return d.get("status") == "succeeded", d

    aguardar(pronto, "processamento do Pinterest")
    pin = {"board_id": board, "title": o.titulo[:100], "description": o.legenda[:800],
           "media_source": {"source_type": "video_id", "media_id": mid, "cover_image_key_frame_time": 1}}
    if o.link:
        pin["link"] = o.link
    d = checar(rq.post(f"{base}/pins", headers=cab, json=pin, timeout=60), "Pinterest (pin)")
    return f"https://www.pinterest.com/pin/{d.get('id')}/"


PUBLICADORES = {
    "youtube": publicar_youtube, "instagram": publicar_instagram, "facebook": publicar_facebook,
    "threads": publicar_threads, "tiktok": publicar_tiktok, "x": publicar_x,
    "linkedin": publicar_linkedin, "pinterest": publicar_pinterest,
}


# --------------------------------------------------------------------------
# Principal
# --------------------------------------------------------------------------

def avaliar(rede: str, o: argparse.Namespace) -> str | None:
    """Retorna o motivo para pular a rede, ou None se puder publicar."""
    faltando = [v for v in REQUISITOS[rede] if not env(v)]
    if faltando:
        return "faltam no .env: " + ", ".join(faltando)
    if rede in SO_PUBLICO and o.privacidade != "public":
        return "a API dessa rede não tem modo privado; use --privacidade public para publicar"
    if rede in EXIGE_URL and not o.url_publica:
        return "exige o vídeo numa URL pública: use --url-publica https://..."
    if o.agendar and rede not in AGENDAMENTO:
        return "agendamento não suportado por este script nessa rede (não será publicado agora)"
    return None


def main() -> None:
    p = argparse.ArgumentParser(description="Publica (opcionalmente) um vídeo nas redes, por APIs oficiais.")
    p.add_argument("video", type=Path, nargs="?", default=Path("video_final.mp4"))
    p.add_argument("--publicar", default="", help="Redes separadas por vírgula: " + ",".join(REDES))
    p.add_argument("--titulo", default="", help="Título (YouTube, LinkedIn, Pinterest, Facebook).")
    p.add_argument("--descricao", default="", help="Descrição/legenda do post.")
    p.add_argument("--descricao-arquivo", type=Path, help="Lê a descrição de um arquivo de texto.")
    p.add_argument("--tags", default="", help="Tags separadas por vírgula (YouTube) e hashtags na legenda.")
    p.add_argument("--privacidade", choices=["private", "unlisted", "public"], default="private",
                   help="Padrão: private. Redes sem modo privado exigem 'public'.")
    p.add_argument("--agendar", help="Data ISO com fuso (YouTube e Facebook), ex.: 2026-12-01T10:00:00-03:00")
    p.add_argument("--url-publica", help="URL https pública do mesmo vídeo (Threads; Instagram opcional).")
    p.add_argument("--link", help="Link de destino do Pin (Pinterest).")
    p.add_argument("--ia", action="store_true", help="Marca o conteúdo como gerado/alterado por IA (YouTube, TikTok).")
    p.add_argument("--env", type=Path, help="Caminho do arquivo .env (padrão: ./.env ou ao lado do script).")
    p.add_argument("--verificar", action="store_true", help="Só confere configuração; não envia nada.")
    p.add_argument("--sim", action="store_true", help="Não pergunta a confirmação antes de enviar.")
    o = p.parse_args()

    if not o.publicar.strip():
        print("Nada a publicar. O padrão é NÃO publicar.\n"
              "Exemplo: python publicar.py video_final.mp4 --publicar youtube --titulo \"Minha aula\"")
        return

    redes, pular = [], {}
    for nome in [r.strip().lower() for r in o.publicar.split(",") if r.strip()]:
        if nome in SEM_API:
            pular[nome] = SEM_API[nome]
        elif nome not in REDES:
            pular[nome] = "rede desconhecida"
        elif nome not in redes:
            redes.append(nome)

    usado = carregar_env([o.env] if o.env else [Path.cwd() / ".env", Path(__file__).resolve().parent / ".env"])
    video = o.video.expanduser().resolve()
    if not video.is_file():
        print(f"Erro: vídeo não encontrado: {video}", file=sys.stderr)
        raise SystemExit(1)
    if o.descricao_arquivo:
        o.descricao = o.descricao_arquivo.read_text(encoding="utf-8").strip()
    o.tags = [t.strip().lstrip("#") for t in o.tags.split(",") if t.strip()]
    o.titulo = o.titulo or video.stem
    hashtags = " ".join("#" + t.replace(" ", "") for t in o.tags)
    o.legenda = "\n\n".join(x for x in [o.descricao or o.titulo, hashtags] if x)

    prontas = []
    for r in redes:
        motivo = avaliar(r, o)
        if motivo:
            pular[r] = motivo
        else:
            prontas.append(r)

    w, h, dur = dimensoes(video)
    print("=" * 60)
    print("RESUMO DA PUBLICAÇÃO")
    print(f"  Vídeo:       {video.name} ({video.stat().st_size / 1_048_576:.1f} MB, {w}x{h}, {dur:.0f}s)")
    print(f"  Título:      {o.titulo}")
    print(f"  Legenda:     {o.legenda.replace(chr(10), ' ')[:120]}{'...' if len(o.legenda) > 120 else ''}")
    print(f"  Privacidade: {o.privacidade}" + (f" | agendado para {o.agendar}" if o.agendar else ""))
    print(f"  .env:        {usado or 'não encontrado'}")
    print(f"  Vai enviar:  {', '.join(prontas) or 'nenhuma rede'}")
    for r, motivo in pular.items():
        print(f"  Pulando {r}: {motivo}")
    print("=" * 60)

    if not prontas:
        return
    if o.verificar:
        print("Modo --verificar: nada foi enviado.")
        return
    if not o.sim:
        try:
            resp = input("Publicar agora? [s/N] ").strip().lower()
        except EOFError:
            resp = ""
        if resp not in ("s", "sim", "y", "yes"):
            print("Cancelado. Nada foi publicado.")
            return

    resultados = {}
    for r in prontas:
        print(f"\n>> {r}")
        try:
            resultados[r] = "OK: " + PUBLICADORES[r](video, o)
        except FalhaPublicacao as exc:
            resultados[r] = f"FALHOU: {exc}"
        except Exception as exc:  # noqa: BLE001
            resultados[r] = f"FALHOU (erro inesperado): {exc}"
        print(f"   {resultados[r]}")

    print("\nRESULTADO")
    for r, res in resultados.items():
        print(f"  {r}: {res}")
    if any(v.startswith("FALHOU") for v in resultados.values()):
        raise SystemExit(2)


if __name__ == "__main__":
    main()
