"""Fonterector The Game — servidor relay. Só repassa mensagens entre os jogadores da mesma sala.

Rodar:  python arena-pvp/servidor.py   →  http://<seu-ip>:8777
"""
import asyncio
import itertools
import json
import os
import pathlib
import socket
import sys
import urllib.error
import urllib.parse
import urllib.request

import uvicorn
from fastapi import FastAPI, HTTPException, Request, WebSocket
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

AQUI = pathlib.Path(__file__).parent
PORTA = int(sys.argv[1]) if len(sys.argv) > 1 else 8777   # porta opcional: python servidor.py 8778
MAX_JOGADORES = 5      # por sala

app = FastAPI()
salas: dict[str, dict[int, WebSocket]] = {}    # código da sala -> {id do jogador: conexão}
ids = itertools.count(1)


@app.get("/")
def index():
    return FileResponse(AQUI / "index.html", headers={"Cache-Control": "no-store"})


FOTOS = ("victor", "rezener", "gabriel")   # rostos de gente de verdade: ficam fora do git


def _foto(nome: str, ext: str):
    """Fotos opcionais dos rostos (Victor Gomes, Rezener e o Gabriel no visor do Fonterector), em .png
    (recorte com fundo transparente, o jogo tenta primeiro) ou .jpg. Sem o arquivo, o jogo desenha um rosto simples."""
    arq = AQUI / f"{nome}.{ext}"
    if nome not in FOTOS or not arq.exists():
        raise HTTPException(404)
    return FileResponse(arq, headers={"Cache-Control": "no-cache"})   # trocou a foto, aparece no próximo F5


@app.get("/{nome}.png")
def foto_png(nome: str):
    return _foto(nome, "png")


@app.get("/{nome}.jpg")
def foto_jpg(nome: str):
    return _foto(nome, "jpg")


if (AQUI / "assets").is_dir():      # modelos de armas e cenário (ver assets/*/License.txt)
    app.mount("/assets", StaticFiles(directory=AQUI / "assets"), name="assets")


# ── Bibliotecas do CDN, repassadas por aqui ──
# Dentro do Discord a página só pode falar com o próprio endereço, então three.js, Skulpt,
# Fengari e o SDK do Discord vêm por /npm/... (o servidor busca no jsDelivr e guarda na memória).
# Só pacotes desta lista passam: não é um proxy aberto.
PACOTES_CDN = ("three@0.128.0/", "skulpt@1.2.0/", "fengari-web@0.1.4/", "@discord/embedded-app-sdk@")
DEPS_SDK = ("big-integer", "decimal.js-light", "eventemitter3", "lodash.transform", "uuid", "zod")   # o que o SDK importa
cache_cdn: dict[str, tuple[bytes, str]] = {}


def _baixar(url: str) -> tuple[bytes, str]:
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "fonterector"}), timeout=20) as r:
        return r.read(), r.headers.get("Content-Type", "application/javascript")


@app.get("/npm/{caminho:path}")
async def cdn(caminho: str):
    # o +esm do jsDelivr importa as dependências do SDK como /npm/<pacote>@<versão>/+esm: só essas passam
    dep = caminho.endswith("/+esm") and caminho.split("@")[0] in DEPS_SDK
    if not (caminho.startswith(PACOTES_CDN) or dep) or ".." in caminho:
        raise HTTPException(404)
    if caminho not in cache_cdn:
        try:
            cache_cdn[caminho] = await asyncio.to_thread(_baixar, "https://cdn.jsdelivr.net/npm/" + caminho)
        except Exception:
            raise HTTPException(502, "não deu pra baixar do CDN")
    corpo, tipo = cache_cdn[caminho]
    return Response(corpo, media_type=tipo, headers={"Cache-Control": "public, max-age=86400"})


# ── Login do Discord (Atividade) ──
# O Client ID é público. O Client Secret NUNCA vai pro git: vem da variável de ambiente
# DISCORD_CLIENT_SECRET ou do arquivo discord.json (que está no .gitignore).
def discord_cfg() -> dict:
    cfg = {}
    arq = AQUI / "discord.json"
    if arq.exists():
        cfg = json.loads(arq.read_text(encoding="utf-8"))
    return {"client_id": os.environ.get("DISCORD_CLIENT_ID", cfg.get("client_id", "")),
            "client_secret": os.environ.get("DISCORD_CLIENT_SECRET", cfg.get("client_secret", ""))}


@app.get("/discord/config")
def discord_config():
    return {"client_id": discord_cfg()["client_id"]}


@app.post("/discord/token")
async def discord_token(req: Request):
    """Troca o código que o Discord deu pro jogador por um token (precisa do segredo, por isso é aqui)."""
    cfg = discord_cfg()
    codigo = str((await req.json()).get("code", ""))
    if not cfg["client_id"] or not cfg["client_secret"] or not codigo:
        raise HTTPException(400, "Discord não configurado no servidor")
    dados = urllib.parse.urlencode({"client_id": cfg["client_id"], "client_secret": cfg["client_secret"],
                                    "grant_type": "authorization_code", "code": codigo}).encode()

    def trocar():
        r = urllib.request.Request("https://discord.com/api/oauth2/token", data=dados,
                                   headers={"Content-Type": "application/x-www-form-urlencoded", "User-Agent": "fonterector"})
        try:
            with urllib.request.urlopen(r, timeout=15) as resp:
                return json.loads(resp.read())
        except urllib.error.HTTPError as e:
            return {"erro": e.code}

    resp = await asyncio.to_thread(trocar)
    if "access_token" not in resp:
        return JSONResponse({"erro": "o Discord recusou o código"}, status_code=401)
    return {"access_token": resp["access_token"]}


async def repassar(sala: dict[int, WebSocket], de: int, texto: str):
    for i, c in list(sala.items()):
        if i != de:
            try:
                await c.send_text(texto)
            except Exception:
                sala.pop(i, None)


@app.get("/status")
def status(req: Request):
    """Quantos estão jogando, por sala. Usado pelo bot do Discord (bot.py).
    Os códigos das salas só aparecem pra quem chama do próprio PC: quem vem pelo túnel
    (Cloudflare manda o cabeçalho cf-connecting-ip) vê só o total, senão qualquer um entraria nas salas."""
    local = req.client is not None and req.client.host in ("127.0.0.1", "::1") and "cf-connecting-ip" not in req.headers
    por_sala = {codigo: len(s) for codigo, s in salas.items() if s}
    resp = {"total": sum(por_sala.values())}
    if local:
        resp["salas"] = por_sala
    return resp


@app.websocket("/ws")
async def ws(sock: WebSocket):
    await sock.accept()
    codigo = "".join(ch for ch in (sock.query_params.get("sala") or "GERAL").upper() if ch.isalnum())[:8] or "GERAL"
    sala = salas.setdefault(codigo, {})
    if len(sala) >= MAX_JOGADORES:
        await sock.send_text(json.dumps({"t": "cheio"}))
        await sock.close()
        return
    meu = next(ids)
    sala[meu] = sock
    await sock.send_text(json.dumps({"t": "oi", "id": meu}))
    try:
        while True:
            msg = await sock.receive_text()
            if msg.startswith("{") and len(msg) < 2000:
                # carimba quem mandou: {"t":...} -> {"id":N,"t":...}
                await repassar(sala, meu, '{"id":%d,%s' % (meu, msg[1:]))
    except Exception:
        pass  # jogador saiu, ou a conexão já tinha caído quando outro tentou mandar pra ela
    finally:
        sala.pop(meu, None)
        if not sala and salas.get(codigo) is sala:
            salas.pop(codigo, None)      # sala vazia some
        await repassar(sala, meu, json.dumps({"id": meu, "t": "saiu"}))


def ip_local() -> str:
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        return s.getsockname()[0]
    except Exception:
        return "127.0.0.1"
    finally:
        s.close()


if __name__ == "__main__":
    print(f"\n  Fonterector The Game -> mande pro amigo: http://{ip_local()}:{PORTA}\n")
    uvicorn.run(app, host="0.0.0.0", port=PORTA, log_level="warning")
