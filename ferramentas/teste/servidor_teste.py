"""Servidor de teste: o mesmo servidor.py, na porta 8778, mas as bibliotecas de /npm/ saem de
ferramentas/teste/node_modules (rode `npm install` aqui antes). Serve pra testar sem internet/CDN.

Rodar:  python ferramentas/teste/servidor_teste.py
"""
import pathlib
import sys

AQUI = pathlib.Path(__file__).parent
RAIZ = AQUI.parent.parent
sys.argv = ["servidor.py", "8778"]
sys.path.insert(0, str(RAIZ))

import servidor  # noqa: E402
import uvicorn  # noqa: E402

MODULOS = AQUI / "node_modules"


def baixar_local(url: str):
    caminho = url.split("/npm/", 1)[1]                 # ex.: three@0.128.0/build/three.min.js
    pacote, resto = caminho.split("/", 1) if not caminho.startswith("@") else ("/".join(caminho.split("/")[:2]), caminho.split("/", 2)[2])
    nome = pacote.rsplit("@", 1)[0] if pacote.count("@") > (1 if pacote.startswith("@") else 0) else pacote
    arq = MODULOS / nome / resto
    if not arq.exists():
        raise FileNotFoundError(arq)
    return arq.read_bytes(), "application/javascript"


servidor._baixar = baixar_local
uvicorn.run(servidor.app, host="127.0.0.1", port=8778, log_level="warning")
