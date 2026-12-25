"""Moedas do Power Cards ganhas por tempo na call.

O saldo fica no Power Cards (site dos pacotes de cartas). O bot só conta o tempo de cada um na call
e manda "dá X moedas pro fulano" pra API do site. Detalhes da API: docs/INTEGRACAO-BOT.md no repositório power_cards.

Quem conta tempo:
- está num canal de voz com pelo menos mais uma pessoa (que também não esteja surda);
- não está surdo (fone desligado) nem no canal de AFK. Microfone mutado conta: tem gente que só escuta.

A cada `bloco_min` minutos contados, ganha `moedas_por_bloco`, até `limite_diario` moedas por dia (0 = sem limite).
Esse limite fica na memória e zera se o bot reiniciar; quem segura de verdade é o site (COINS_PER_DAY), que credita
só o que falta pro limite do dia.
Se o site estiver fora do ar, o pagamento fica numa fila e é tentado de novo no minuto seguinte, com a mesma
idempotencyKey: o site nunca paga duas vezes a mesma recompensa.
"""
import asyncio
import datetime as dt
import json
import urllib.error
import urllib.request
from typing import Optional

import discord

TICK_S = 60                 # de quanto em quanto tempo olha quem está na call
MAX_FILA = 500              # pagamentos esperando o site voltar (evita crescer sem fim)
ESPERA_S = 15
ESPERA_ACORDAR_S = 75       # o Render grátis dorme e leva até um minuto pra acordar


def chave_recusada(r: dict) -> bool:
    """O site respondeu que não aceita este bot: chave diferente (401) ou site sem BOT_API_KEY."""
    return r.get("erro") == 401 or "BOT_API_KEY" in r.get("mensagem", "")


class PowerCards:
    """Cliente da API do bot no Power Cards."""

    def __init__(self, url: str, chave: str):
        self.url = url.rstrip("/")
        self.chave = chave

    @property
    def ligado(self) -> bool:
        return bool(self.url and self.chave)

    def _chamar(self, metodo: str, caminho: str, corpo=None, espera: int = ESPERA_S):
        req = urllib.request.Request(
            self.url + caminho,
            method=metodo,
            data=json.dumps(corpo).encode() if corpo is not None else None,
            headers={
                "Authorization": f"Bearer {self.chave}",
                "Content-Type": "application/json",
                "User-Agent": "fonterector-bot",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=espera) as r:
                return json.loads(r.read() or b"{}")
        except urllib.error.HTTPError as e:
            try:
                dados = json.loads(e.read() or b"{}")
            except ValueError:
                dados = {}
            return {"erro": e.code, "mensagem": dados.get("message", str(e))}
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            return {"erro": 0, "mensagem": f"site fora do ar ({e})"}

    async def chamar(self, metodo: str, caminho: str, corpo=None):
        """Chamada genérica (sem travar o bot). Erro vem como {"erro": código, "mensagem": ...}."""
        return await asyncio.to_thread(self._chamar, metodo, caminho, corpo)

    async def dar_moedas(self, discord_id: int, nome: str, quantia: int, motivo: str, chave: Optional[str] = None) -> dict:
        # urllib bloqueia: roda numa thread pra não travar o bot
        corpo = {"discordId": str(discord_id), "username": nome[:64], "amount": quantia, "reason": motivo}
        if chave:
            corpo["idempotencyKey"] = chave
        return await asyncio.to_thread(self._chamar, "POST", "/api/bot/coins", corpo)

    async def perfil(self, discord_id: int) -> dict:
        # tem gente olhando pra resposta: vale esperar o site acordar
        return await asyncio.to_thread(self._chamar, "GET", f"/api/bot/users/{discord_id}", None, ESPERA_ACORDAR_S)


def conta_na_call(membro: discord.Member) -> bool:
    """Se o tempo desse membro na call vale moeda agora."""
    v = membro.voice
    if membro.bot or not v or not v.channel or v.self_deaf or v.deaf:
        return False
    afk = membro.guild.afk_channel
    if afk and v.channel.id == afk.id:
        return False
    outros = [
        m for m in v.channel.members
        if not m.bot and m.id != membro.id and m.voice and not (m.voice.self_deaf or m.voice.deaf)
    ]
    return len(outros) >= 1


class MoedasDaCall:
    """Conta os minutos de cada um na call e paga em blocos."""

    def __init__(self, api: PowerCards, moedas_por_bloco: int = 10, bloco_min: int = 10, limite_diario: int = 200):
        self.api = api
        self.moedas_por_bloco = moedas_por_bloco
        self.bloco_min = bloco_min
        self.limite_diario = limite_diario
        self.minutos: dict[int, int] = {}          # id do membro → minutos contados ainda não pagos
        self.ganho_hoje: dict[int, int] = {}       # id do membro → moedas da call já ganhas hoje
        self.dia = dt.date.today()
        self.fila: list[dict] = []                 # pagamentos que falharam (site fora do ar)
        self.motivo_fila = ""                      # o que o site respondeu na última falha

    def _virar_dia(self, hoje: dt.date):
        if hoje != self.dia:
            self.dia = hoje
            self.ganho_hoje.clear()

    def contar_minuto(self, membros: list[discord.Member], agora: dt.datetime) -> list[dict]:
        """Soma 1 minuto pra quem está valendo e devolve os pagamentos que fecharam um bloco."""
        self._virar_dia(agora.date())
        pagar = []
        vistos = set()
        for m in membros:
            if m.id in vistos or not conta_na_call(m):
                continue
            vistos.add(m.id)
            if self.limite_diario and self.ganho_hoje.get(m.id, 0) >= self.limite_diario:
                continue
            self.minutos[m.id] = self.minutos.get(m.id, 0) + 1
            if self.minutos[m.id] >= self.bloco_min:
                self.minutos[m.id] = 0
                quantia = self.moedas_por_bloco
                if self.limite_diario:
                    quantia = min(quantia, self.limite_diario - self.ganho_hoje.get(m.id, 0))
                self.ganho_hoje[m.id] = self.ganho_hoje.get(m.id, 0) + quantia
                pagar.append({
                    "discord_id": m.id,
                    "nome": m.display_name,
                    "quantia": quantia,
                    "motivo": f"{self.bloco_min} min na call",
                    # única por pessoa e minuto: repetir a chamada não paga de novo
                    "chave": f"call:{m.id}:{agora:%Y%m%d%H%M}",
                })
        # quem saiu da call perde os minutos soltos (não acumula de um dia pro outro)
        for mid in list(self.minutos):
            if mid not in vistos:
                del self.minutos[mid]
        return pagar

    async def pagar(self, pagamentos: list[dict]):
        pendentes = self.fila + pagamentos
        self.fila = []
        for p in pendentes:
            r = await self.api.dar_moedas(p["discord_id"], p["nome"], p["quantia"], p["motivo"], p["chave"])
            erro = r.get("erro")
            if erro is None:
                continue
            if erro == 0 or erro >= 500 or erro in (401, 429):
                # fora do ar, ocupado ou com a chave trocada (arruma no site): tenta depois, com a mesma idempotencyKey
                self.fila.append(p)
                self.motivo_fila = r.get("mensagem", "")
            else:
                # outros 4xx = pedido errado; tentar de novo não resolve
                print(f"  moedas: {p['nome']} não recebeu ({erro}: {r.get('mensagem')})")
        if len(self.fila) > MAX_FILA:
            print(f"  moedas: fila cheia, descartando {len(self.fila) - MAX_FILA} pagamento(s) antigo(s)")
            self.fila = self.fila[-MAX_FILA:]

    async def rodar(self, bot: discord.Client):
        await bot.wait_until_ready()
        avisou_erro = False
        while not bot.is_closed():
            await asyncio.sleep(TICK_S)
            try:
                membros = [m for g in bot.guilds for c in g.voice_channels for m in c.members]
                await self.pagar(self.contar_minuto(membros, dt.datetime.now()))
                if self.fila and not avisou_erro:
                    print(f"  moedas: {len(self.fila)} pagamento(s) na fila, o Power Cards não aceitou ({self.motivo_fila})")
                avisou_erro = bool(self.fila)
            except Exception as e:      # um erro aqui não pode derrubar o resto do bot
                print("  moedas: erro no loop:", repr(e))
