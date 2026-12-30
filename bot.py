"""Bot do Discord do Fonterector: música na call, link do jogo e moedas do Power Cards.

O que ele faz:
- música (musica.py): /tocar, /pular, /pausar, /continuar, /parar, /fila, /tocando, /volume, /repetir,
  /embaralhar e /remover
- /fonterector  → link pra jogar (o fixo e o do túnel) e quem está online agora
- /sala CODIGO  → link direto pra uma sala
- /online       → quantos estão jogando, por sala
- avisa no canal quando o túnel sobe com endereço novo e quando a primeira pessoa entra
- status do bot: a música que está tocando ou "Jogando Fonterector · N online"
- moedas do Power Cards por tempo na call (moedas.py)
- /perfil (ou /saldo): moedas, pacotes e cartas de alguém no Power Cards (perfil.py)
- /bounty: pedir um favor pagando moedas, com botões de aceitar/concluir (bounty.py)

Roda no mesmo PC do servidor (lê docs/link.txt e pergunta ao servidor em /status), então não precisa
de endereço público. Rodar, com o servidor.py e o tunel.py já rodando:  python bot.py

Configuração em discord.json (fora do git, o mesmo arquivo do login da Atividade):
  {
    "client_id": "...", "client_secret": "...",      ← da Atividade (já existia)
    "bot_token": "...",                               ← Developer Portal → Bot → Reset Token
    "canal_id": 123456789012345678,                   ← canal dos avisos (opcional)
    "power_cards_url": "https://....onrender.com",    ← site do Power Cards (moedas; opcional)
    "power_cards_key": "...",                         ← o mesmo BOT_API_KEY do site (Render → Environment)
    "moedas_por_bloco": 10, "bloco_min": 10,          ← 10 moedas a cada 10 min na call (opcional)
    "limite_diario": 200,                             ← máximo de moedas da call por dia, 0 = sem limite (opcional;
                                                        o site tem o limite dele, COINS_PER_DAY, e é ele que manda)
    "canal_bounty_id": 123456789012345678,            ← canal onde os bounties são postados (opcional)
    "volume_musica": 50                               ← volume da música ao ligar o bot, de 0 a 100 (opcional)
  }
"""
import asyncio
import json
import os
import pathlib
import re
import urllib.request
from typing import Optional

import discord
from discord import app_commands

from bounty import registrar_bounty, tratar_botao
from moedas import MoedasDaCall, PowerCards, chave_recusada
from musica import Musica, o_que_falta, registrar_musica
from perfil import registrar_perfil

AQUI = pathlib.Path(__file__).parent
LINK_FIXO = "https://gabrieldafontourabarbosa.github.io/fonterector/"
COR = 0x6366F1          # violeta do Ato 6
VIGIA_S = 30            # de quantos em quantos segundos olha o túnel e o servidor


def config() -> dict:
    cfg = {}
    arq = AQUI / "discord.json"
    if arq.exists():
        cfg = json.loads(arq.read_text(encoding="utf-8"))
    return {
        "token": os.environ.get("DISCORD_BOT_TOKEN", cfg.get("bot_token", "")),
        "canal": int(os.environ.get("DISCORD_CANAL_ID", cfg.get("canal_id", 0)) or 0),
        "servidor": cfg.get("servidor", "http://127.0.0.1:" + os.environ.get("PORTA", "8777")),
        "power_cards_url": os.environ.get("POWER_CARDS_URL", cfg.get("power_cards_url", "")),
        "power_cards_key": os.environ.get("POWER_CARDS_KEY", cfg.get("power_cards_key", "")),
        "moedas_por_bloco": int(cfg.get("moedas_por_bloco", 10)),
        "bloco_min": max(1, int(cfg.get("bloco_min", 10))),
        "limite_diario": int(cfg.get("limite_diario", 200)),
        "canal_bounty": int(os.environ.get("DISCORD_CANAL_BOUNTY_ID", cfg.get("canal_bounty_id", 0)) or 0),
        "volume_musica": int(cfg.get("volume_musica", 50)),
    }


def link_tunel() -> str:
    """Endereço atual do túnel, lido de docs/link.txt (ignora marcas de conflito do git, se tiver)."""
    try:
        texto = (AQUI / "docs" / "link.txt").read_text(encoding="utf-8")
    except OSError:
        return ""
    achou = re.findall(r"https://[a-z0-9-]+\.trycloudflare\.com", texto)
    return achou[-1] if achou else ""


def status_servidor(base: str):
    """{'total': n, 'salas': {codigo: n}} ou None se o servidor não estiver rodando."""
    try:
        with urllib.request.urlopen(base + "/status", timeout=4) as r:
            return json.loads(r.read())
    except Exception:
        return None


def botao(url: str, rotulo: str = "Jogar") -> discord.ui.View:
    v = discord.ui.View()
    v.add_item(discord.ui.Button(label=rotulo, url=url, emoji="🎮"))
    return v


class BotFonterector(discord.Client):
    def __init__(self, cfg):
        intents = discord.Intents.default()
        intents.voice_states = True                   # pra saber quem está na call (já vem no default; fica explícito)
        super().__init__(intents=intents)
        self.cfg = cfg
        self.power_cards = PowerCards(cfg["power_cards_url"], cfg["power_cards_key"])
        self.moedas = MoedasDaCall(self.power_cards, cfg["moedas_por_bloco"], cfg["bloco_min"], cfg["limite_diario"])
        self.musica = Musica(self, cfg["volume_musica"])
        self.arvore = app_commands.CommandTree(self)
        self.ultimo_link = None
        self.ultimo_total = None
        self.texto_jogo = "Fonterector"               # status do bot quando não tem música

    async def publicar_comandos(self):
        """Publica os comandos de barra no Discord. Igual ao arvore.sync(), mas mantém o comando de
        entrada da Atividade (tipo 4, o "Iniciar" do Fonterector): o Discord recusa a atualização
        que deixa ele de fora (erro 50240)."""
        app = self.application_id
        payload = [c.to_dict(self.arvore) for c in self.arvore.get_commands()]
        try:
            atuais = await self.http.get_global_commands(app)
            payload += [c for c in atuais if c.get("type") == 4]
            await self.http.bulk_upsert_global_commands(app, payload=payload)
        except discord.HTTPException as e:              # sem os comandos novos, o resto do bot segue funcionando
            print(f"Não deu pra publicar os comandos de barra: {e}")

    async def setup_hook(self):
        registrar_comandos(self)
        registrar_perfil(self)
        falta = o_que_falta()
        if falta:                                     # sem as bibliotecas, o resto do bot funciona igual
            print(f"Música desligada, falta instalar: {', '.join(falta)}. Rode: pip install -r requirements.txt")
        else:
            registrar_musica(self, self.musica)
            print("Música ligada: /tocar numa call.")
        if self.power_cards.ligado:
            registrar_bounty(self, self.power_cards, self.cfg["canal_bounty"])
        await self.publicar_comandos()
        self.loop.create_task(self.vigiar())
        if self.power_cards.ligado:
            self.loop.create_task(self.conferir_power_cards())
            self.loop.create_task(self.moedas.rodar(self))
            print(f"Moedas da call ligadas: {self.cfg['moedas_por_bloco']} a cada {self.cfg['bloco_min']} min")
        else:
            print("Moedas da call desligadas (falta power_cards_url / power_cards_key no discord.json)")

    async def conferir_power_cards(self):
        """Fala logo ao ligar se o site aceita a chave: senão perfil, moedas e bounty falham um por um, sem pista."""
        r = await self.power_cards.perfil(self.application_id)
        if chave_recusada(r):
            print(f"ATENÇÃO, Power Cards recusou o bot ({r['mensagem']}). Perfil, moedas e bounty não vão funcionar:\n"
                  "  o power_cards_key do discord.json tem que ser igual ao BOT_API_KEY do site.")
        elif "erro" in r:
            print(f"Power Cards não respondeu agora ({r['mensagem']}). O bot tenta de novo quando precisar.")
        else:
            print("Power Cards conectado: perfis, moedas e bounties valendo.")

    async def on_interaction(self, inter: discord.Interaction):
        # cliques nos botões da música e dos bounties (os dos bounties funcionam mesmo depois de reiniciar o bot)
        try:
            if await self.musica.tratar_botao(inter):
                return
        except discord.HTTPException as e:
            print("  música: erro ao responder o botão:", e)
            return
        if self.power_cards.ligado:
            try:
                await tratar_botao(self.power_cards, inter)
            except discord.HTTPException as e:
                print("  bounty: erro ao responder o botão:", e)

    async def on_voice_state_update(self, membro: discord.Member, antes, depois):
        self.musica.mudou_voz(membro.guild)

    async def atualizar_presenca(self):
        """Status do bot: "Ouvindo <música>" enquanto toca, senão o do jogo."""
        musica = self.musica.tocando()
        atividade = (discord.Activity(type=discord.ActivityType.listening, name=musica[:128]) if musica
                     else discord.Game(self.texto_jogo))
        try:
            await self.change_presence(activity=atividade)
        except Exception as e:                        # sem conexão agora; o vigiar tenta de novo
            print("  não deu pra mudar o status:", repr(e))

    async def status(self):
        return await asyncio.to_thread(status_servidor, self.cfg["servidor"])

    async def avisar(self, **kw):
        canal = self.get_channel(self.cfg["canal"]) if self.cfg["canal"] else None
        if canal:
            try:
                await canal.send(**kw)
            except discord.HTTPException as e:
                print("  não deu pra mandar no canal:", e)

    async def vigiar(self):
        await self.wait_until_ready()
        while not self.is_closed():
            link = link_tunel()
            st = await self.status()
            total = st["total"] if st else None
            # status do bot
            self.texto_jogo = "Fonterector · fora do ar" if st is None else f"Fonterector · {total} online"
            await self.atualizar_presenca()
            # túnel novo no ar
            if link and link != self.ultimo_link:
                if self.ultimo_link is not None:      # não avisa só por ter ligado o bot
                    e = discord.Embed(title="🎮 O Fonterector tá no ar!", description="Endereço novo do túnel.", color=COR)
                    e.add_field(name="Link fixo", value=LINK_FIXO, inline=False)
                    e.add_field(name="Direto", value=link, inline=False)
                    await self.avisar(embed=e, view=botao(link))
                self.ultimo_link = link
            # alguém começou a jogar (de 0 pra 1+)
            if total and not self.ultimo_total and self.ultimo_total is not None:
                e = discord.Embed(title="Tem gente jogando agora", description=f"{total} na sala. Bora?", color=COR)
                await self.avisar(embed=e, view=botao(link or LINK_FIXO))
            if total is not None:
                self.ultimo_total = total
            await asyncio.sleep(VIGIA_S)


def registrar_comandos(bot: BotFonterector):
    @bot.arvore.command(name="fonterector", description="Link pra jogar o Fonterector e quem está online")
    async def fonterector(inter: discord.Interaction):
        st, link = await bot.status(), link_tunel()
        e = discord.Embed(title="FONTERECTOR THE GAME", description="Ato 6 — O Despertar de Rezener", color=COR)
        e.add_field(name="Link", value=LINK_FIXO, inline=False)
        if link:
            e.add_field(name="Direto (túnel)", value=link, inline=False)
        e.add_field(name="Online", value="servidor desligado" if st is None else f"{st['total']} jogando", inline=False)
        await inter.response.send_message(embed=e, view=botao(link or LINK_FIXO))

    @bot.arvore.command(name="sala", description="Link direto pra uma sala do Fonterector")
    @app_commands.describe(codigo="Código da sala (letras e números, até 8)")
    async def sala(inter: discord.Interaction, codigo: str):
        codigo = re.sub(r"[^A-Z0-9]", "", codigo.upper())[:8]
        if not codigo:
            await inter.response.send_message("Código inválido. Use letras e números.", ephemeral=True)
            return
        base = link_tunel() or LINK_FIXO.rstrip("/")
        url = base.rstrip("/") + "/?sala=" + codigo
        await inter.response.send_message(f"Sala **{codigo}**: {url}", view=botao(url, "Entrar na sala"))

    @bot.arvore.command(name="online", description="Quantos estão jogando o Fonterector agora")
    async def online(inter: discord.Interaction):
        st = await bot.status()
        if st is None:
            await inter.response.send_message("O servidor do Fonterector tá desligado agora.")
            return
        salas = st.get("salas") or {}
        linhas = [f"• **{c}**: {n}" for c, n in sorted(salas.items(), key=lambda x: -x[1])]
        texto = f"**{st['total']}** jogando" + ("\n" + "\n".join(linhas) if linhas else "")
        await inter.response.send_message(texto)


def main():
    cfg = config()
    if not cfg["token"]:
        raise SystemExit("Falta o bot_token no discord.json (Developer Portal → Bot → Reset Token).")
    BotFonterector(cfg).run(cfg["token"])


if __name__ == "__main__":
    main()
