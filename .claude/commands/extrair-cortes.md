---
description: Extrai os melhores cortes de uma live ou podcast longo e gera os vídeos verticais com legendas usando curadoria.py e gerar_video.py.
argument-hint: [URL do YouTube ou caminho do arquivo local] [enquadramento opcional: centro|dividido]
when_to_use: Use quando o usuário quiser recortar os melhores trechos de uma live, podcast ou vídeo longo, gerar cortes verticais (Reels/Shorts/TikTok) com legendas animadas, ou rodar /extrair-cortes.
allowed-tools: Read, Glob
---

Ajude o usuário a extrair cortes de uma live ou podcast usando os scripts oficiais do projeto https://github.com/assumcaonerd/claude-skill-gerar-video, com o mínimo de tokens possível. **Você não escreve nem cola os scripts**: eles são baixados do repositório. O valor do Claude aqui é ler a transcrição compacta, sugerir os cortes e esperar a aprovação.

`$ARGUMENTS` traz a fonte (URL do YouTube ou arquivo local) e, se houver um segundo argumento, o enquadramento (`centro` ou `dividido`). Sem fonte, peça e **pare**.

## Regras estritas de economia de tokens

1. **Nunca** copie, resuma ou reescreva `curadoria.py` nem `gerar_video.py`. Só entregue os comandos para baixar a versão oficial e rodá-la.
2. **Não execute** `yt-dlp`, `ffmpeg`, `curadoria.py` ou `gerar_video.py`. O usuário roda no terminal dele. Você só **lê** `cortes-trabalho/transcricao_compacta.txt` (e, depois, os `.md` gerados) quando o arquivo já existir.
3. Nunca repita a transcrição inteira na resposta: use só o necessário para montar a tabela de cortes.
4. Nunca peça, leia ou grave tokens, chaves ou senhas.

## Passo 0: baixar os scripts (se ainda não estiverem no projeto)

Se a pasta `scripts/` deste repositório já tiver `curadoria.py` e `gerar_video.py`, use esses arquivos e pule o download. Caso contrário, instrua o usuário a baixar:

- Linux/macOS:
  `mkdir -p scripts && curl -fsSLo scripts/curadoria.py https://raw.githubusercontent.com/assumcaonerd/claude-skill-gerar-video/main/scripts/curadoria.py && curl -fsSLo scripts/gerar_video.py https://raw.githubusercontent.com/assumcaonerd/claude-skill-gerar-video/main/scripts/gerar_video.py && curl -fsSLo scripts/requirements.txt https://raw.githubusercontent.com/assumcaonerd/claude-skill-gerar-video/main/scripts/requirements.txt`
- Windows (PowerShell):
  `mkdir scripts -Force; foreach ($f in "curadoria.py","gerar_video.py","requirements.txt") { Invoke-WebRequest "https://raw.githubusercontent.com/assumcaonerd/claude-skill-gerar-video/main/scripts/$f" -OutFile "scripts/$f" }`
- Sem internet para o GitHub: `git clone https://github.com/assumcaonerd/claude-skill-gerar-video` e usar a pasta `scripts/`.

Ambiente (FFmpeg precisa estar instalado): `python3 -m venv .venv`, `source .venv/bin/activate` (Windows: `python -m venv .venv` e `.\.venv\Scripts\Activate.ps1`), `pip install -r scripts/requirements.txt`. A transcrição local e as legendas dos cortes exigem também `pip install faster-whisper`.

## Passo 1: Transcrição

Se o arquivo `cortes-trabalho/transcricao_compacta.txt` ainda não existir para a fonte informada, entregue (e não execute):

```bash
python scripts/curadoria.py transcrever --fonte "FONTE_DO_USUARIO" --saida cortes-trabalho
```

O comando tenta primeiro as legendas automáticas do YouTube (modo rápido). Se não houver legenda, ou se a fonte for um arquivo local, transcreve com faster-whisper. Saídas: `cortes-trabalho/transcricao_compacta.txt` (o que você deve ler) e `cortes-trabalho/transcricao.json`. Peça ao usuário para rodar o comando e avisar quando terminar. Só então leia a transcrição compacta.

## Passo 2: Curadoria

1. Leia `cortes-trabalho/transcricao_compacta.txt`.
2. Selecione de **3 a 5 trechos** com início e fim naturais (ideia completa, gancho forte nos primeiros 3 segundos, duração entre **45s e 2m30s**).
3. Adicione 0,5s de respiro antes e depois nos timestamps, sem sair dos limites do vídeo.
4. Apresente uma tabela com: **#**, **Título viral sugerido**, **Início**, **Fim**, **Duração** e **Por que funciona**.
5. **Aguarde a aprovação do usuário** (quais cortes ele quer gerar e se o enquadramento é `centro` ou `dividido`). Sem resposta, não avance. Se `$ARGUMENTS` já trouxer o enquadramento, use-o como sugestão, mas confirme.

`centro` (padrão) recorta a faixa vertical central de um vídeo 16:9. `dividido` empilha as duas metades (podcast com 2 pessoas lado a lado). `padrao` só reduz e coloca faixas (letterbox).

## Passo 3: Geração dos roteiros e renderização

Após a aprovação:

1. Salve `cortes-trabalho/aprovados.json` no formato `[{"titulo": "...", "inicio": "00:10:05.000", "fim": "00:11:20.500"}]`.
2. Entregue:

   ```bash
   python scripts/curadoria.py gerar-mds --fonte "FONTE_DO_USUARIO" --cortes-json cortes-trabalho/aprovados.json --saida cortes-trabalho
   ```

   Sempre coloque a fonte e os caminhos entre aspas, sobretudo no Windows, se o nome tiver espaço, emoji ou colchetes (`"C:\Videos\Escola Bíblica [EBD] 📖.mp4"`). Os scripts usam `pathlib` e não passam pelo shell.

   Isso grava `cortes-trabalho/corte_01.md`, `corte_02.md`, etc. Cada arquivo já vem no formato que o `gerar_video.py` entende: um título, a fonte (`https://...` ou `fonte: arquivo.mp4`) e o intervalo `início-fim`. A transcrição do trecho vai só num comentário HTML, para não virar narração em TTS.

3. Para cada `corte_NN.md` gerado, entregue o `gerar_video.py` com legendas no áudio original e, no YouTube, download só dos trechos:

   ```bash
   python scripts/gerar_video.py --roteiro "cortes-trabalho/corte_01.md" --resolucao 1080x1920 --enquadramento ENQUADRAMENTO --legendar-trechos --estilo-legenda tiktok --somente-trechos
   ```

   Troque `corte_01.md` pelo arquivo correspondente e `ENQUADRAMENTO` por `centro` ou `dividido` (o que o usuário aprovou). Se o usuário pedir para **remover pausas ou silêncios longos** de dentro do corte, acrescente `--cortar-silencios` (e, se precisar, `--silencio-min`, `--silencio-respiro` ou `--silencio-limiar`). O script detecta as pausas, recorta vídeo e áudio no mesmo ritmo e só então transcreve para as legendas ficarem alinhadas. Padrão: silêncios de mais de 0,6 s, deixando 0,15 s de respiro.

   `--legendar-trechos` transcreve a fala original com faster-whisper e anima as legendas (ASS). `--somente-trechos` no YouTube baixa só o intervalo (não é uma flag de “sem TTS”; o `.md` gerado já não tem parágrafos de narração nem slides de título). O título do corte pode aparecer como faixa no vídeo. Coloque `--roteiro` e outros caminhos entre aspas se tiverem espaço, emoji ou colchetes.

4. O MP4 de cada roteiro sai em `cortes-trabalho/video-output/video_final.mp4`. Avise o usuário a copiar ou renomear esse arquivo antes de renderizar o próximo corte (a pasta de saída é a mesma e será sobrescrita). Alternativa: renderizar cada corte numa cópia do `.md` em pasta própria.

Use apenas conteúdo que o usuário tem o direito de usar e respeite os termos do YouTube, de cada rede social e a lei de direitos autorais.

---
Projeto: https://github.com/assumcaonerd/claude-skill-gerar-video · Licença MIT · © 2026 Capitão Assumção (assumcaonerd)
