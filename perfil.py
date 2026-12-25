"""/perfil (e /saldo): moedas, pacotes e fichário de alguém no Power Cards.

Os números vêm do site (GET /api/bot/users/<id>); aqui só vira mensagem do Discord.
"""
from typing import Optional

import discord
from discord import app_commands

from moedas import chave_recusada

COR = 0x6366F1
# do melhor pro pior: (sigla no site, um, vários)
RARIDADES = (
    ("UR", "ultra rara", "ultra raras"),
    ("SR", "super rara", "super raras"),
    ("R", "rara", "raras"),
    ("C", "comum", "comuns"),
)


def contar(n: int, um: str, varios: str) -> str:
    return f"{n} {um if n == 1 else varios}"


def montar_perfil(alvo: discord.abc.User, r: dict, cfg: dict) -> discord.Embed:
    """Desenha o perfil. Só mostra o que o site mandou: a versão antiga dele manda menos coisa."""
    e = discord.Embed(title=discord.utils.escape_markdown(alvo.display_name), color=COR)
    e.set_thumbnail(url=alvo.display_avatar.url)

    moedas = r.get("coins", 0)
    limite = r.get("coinsPerDay", cfg["limite_diario"])
    texto = f"**{moedas}**"
    if limite and "coinsToday" in r:
        texto += f"\nhoje: {r['coinsToday']} de {limite}"
    e.add_field(name="🪙 Moedas", value=texto)

    if r.get("unlimited"):
        e.add_field(name="📦 Pacotes hoje", value="sem limite")
    elif "freeRemaining" in r:
        gratis, custo = r["freeRemaining"], r.get("packCost", 0)
        texto = contar(gratis, "grátis", "grátis") if gratis else "grátis só amanhã"
        if custo and moedas >= custo:
            texto += f"\ndá pra comprar {moedas // custo}"
        e.add_field(name="📦 Pacotes hoje", value=texto)

    diferentes, total = r.get("uniqueCards", 0), r.get("totalCards", 0)
    if not total:
        e.description = "Ainda não abriu nenhum pacote." + (" As moedas ficam guardadas no site." if moedas else "")
        return e

    texto = contar(diferentes, "carta", "cartas")
    if r.get("cardsInPacks"):
        texto = f"{diferentes} de {r['cardsInPacks']} cartas"
    e.add_field(name="📒 Fichário", value=f"{texto}\n{total} contando repetidas")

    quantas = r.get("byRarity") or {}
    linhas = [contar(quantas[sigla], um, varios) for sigla, um, varios in RARIDADES if quantas.get(sigla)]
    if linhas:
        e.add_field(name="Raridades", value="\n".join(linhas))
    melhor = r.get("bestCard")
    if melhor:
        nome = {sigla: um for sigla, um, _ in RARIDADES}.get(melhor["rarity"], melhor["rarity"])
        carta = discord.utils.escape_markdown(melhor["name"])      # tem carta de Magic chamada "_____"
        e.add_field(name="Melhor carta", value=f"**{carta}**\n{nome}, {melhor['setName']}")
    return e


def explicar_erro(r: dict) -> str:
    if chave_recusada(r):             # só quem cuida do bot resolve
        return "O Power Cards não reconheceu a chave deste bot. Quem cuida do bot precisa conferir."
    if r["erro"] == 0 or r["erro"] >= 500:
        return "O Power Cards não respondeu. Tenta de novo daqui a um minuto."
    return f"O Power Cards deu erro: {r['mensagem']}"


def registrar_perfil(bot):
    async def mostrar(inter: discord.Interaction, membro: Optional[discord.Member]):
        if not bot.power_cards.ligado:
            await inter.response.send_message("As moedas ainda não estão ligadas neste bot.", ephemeral=True)
            return
        await inter.response.defer()                  # o site pode levar um minuto pra acordar
        alvo = membro or inter.user
        r = await bot.power_cards.perfil(alvo.id)
        if "erro" in r:
            await inter.followup.send(explicar_erro(r))
            return
        cfg = bot.cfg
        e = montar_perfil(alvo, r, cfg)
        if cfg["moedas_por_bloco"]:
            regra = f"Ganhe {cfg['moedas_por_bloco']} moedas a cada {cfg['bloco_min']} min na call com alguém"
            limite = r.get("coinsPerDay", cfg["limite_diario"])
            e.set_footer(text=regra + (f", até {limite} por dia." if limite else "."))
        abrir = discord.ui.View()
        abrir.add_item(discord.ui.Button(label="Abrir pacotes", url=bot.power_cards.url, emoji="🎴"))
        await inter.followup.send(embed=e, view=abrir)

    @bot.arvore.command(name="perfil", description="Moedas, pacotes e cartas do Power Cards")
    @app_commands.describe(membro="Ver de outra pessoa (opcional)")
    async def perfil(inter: discord.Interaction, membro: Optional[discord.Member] = None):
        await mostrar(inter, membro)

    @bot.arvore.command(name="saldo", description="O mesmo que /perfil")
    @app_commands.describe(membro="Ver de outra pessoa (opcional)")
    async def saldo(inter: discord.Interaction, membro: Optional[discord.Member] = None):
        await mostrar(inter, membro)
