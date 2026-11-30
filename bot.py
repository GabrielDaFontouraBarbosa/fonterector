"""Bot do Discord do Fonterector.

O que ele faz:
- /fonterector  → link pra jogar (o fixo e o do túnel) e quem está online agora
- /sala CODIGO  → link direto pra uma sala
- /online       → quantos estão jogando, por sala
- avisa no canal quando o túnel sobe com endereço novo e quando a primeira pessoa entra
- status do bot: "Jogando Fonterector · N online"

Roda no mesmo PC do servidor (lê docs/link.txt e pergunta ao servidor em /status), então não precisa
de endereço público. Rodar, com o servidor.py e o tunel.py já rodando:  python bot.py

Configuração em discord.json (fora do git, o mesmo arquivo do login da Atividade):
  {
    "client_id": "...", "client_secret": "...",      ← da Atividade (já existia)
    "bot_token": "...",                               ← Developer Portal → Bot → Reset Token
    "canal_id": 123456789012345678                    ← canal dos avisos (opcional)
  }
"""
import asyncio
import json
import os
import pathlib
import re
import urllib.request

import discord
from discord import app_commands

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
        super().__init__(intents=discord.Intents.default())
        self.cfg = cfg
        self.arvore = app_commands.CommandTree(self)
        self.ultimo_link = None
        self.ultimo_total = None

    async def setup_hook(self):
        registrar_comandos(self)
        await self.arvore.sync()                      # publica os comandos de barra no Discord
        self.loop.create_task(self.vigiar())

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
            texto = "Fonterector · fora do ar" if st is None else f"Fonterector · {total} online"
            await self.change_presence(activity=discord.Game(texto))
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
