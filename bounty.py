"""Bounties no Discord: alguém oferece moedas do Power Cards por um favor e outro membro aceita.

Quem guarda os bounties e as moedas é o Power Cards (server/bounties.ts no repositório power_cards).
Aqui fica só a cara no Discord: o comando /bounty e os botões das mensagens.

Como funciona:
- /bounty criar → as moedas da recompensa saem da conta de quem cria na hora (ficam no cofre)
  e aparece uma mensagem com botões.
- Aceitar: qualquer um, menos quem criou. Cancelar: só quem criou, enquanto ninguém aceitou (moedas voltam).
- Concluir: quem criou confirma que foi feito → a recompensa vai pra quem fez.
- Desistir: quem aceitou larga o bounty, que volta a ficar aberto.
- Disputa: se der ruim, qualquer um dos dois abre; um admin decide no site (/admin → Bounties).

Os botões guardam o número do bounty no custom_id ("bounty:aceitar:12") e são tratados em
`tratar_botao`, então continuam funcionando depois que o bot reinicia.
"""
from typing import Optional

import discord
from discord import app_commands

from moedas import PowerCards

COR_STATUS = {
    "open": 0x3B82F6,       # azul
    "accepted": 0xF59E0B,   # amarelo
    "disputed": 0xEF4444,   # vermelho
    "done": 0x22C55E,       # verde
    "cancelled": 0x6B7280,  # cinza
}
NOME_STATUS = {
    "open": "🟦 Aberto: esperando alguém aceitar",
    "accepted": "🟨 Em andamento",
    "disputed": "🟥 Em disputa: um admin vai decidir no site",
    "done": "🟩 Concluído",
    "cancelled": "⬛ Cancelado",
}
# ação do botão → caminho na API do Power Cards
ACOES = {
    "aceitar": "accept",
    "desistir": "abandon",
    "concluir": "complete",
    "cancelar": "cancel",
    "disputa": "dispute",
}


def erro(r) -> Optional[str]:
    if isinstance(r, dict) and "erro" in r:
        if r["erro"] == 0:
            return "O Power Cards não respondeu agora. Tenta de novo daqui a pouco."
        return r.get("mensagem") or f"Erro {r['erro']}"
    return None


def mencao(pessoa: Optional[dict]) -> str:
    return f"<@{pessoa['discordId']}>" if pessoa else "ninguém"


def embed_bounty(b: dict) -> discord.Embed:
    e = discord.Embed(
        title=f"🎯 Bounty #{b['id']}: {b['title']}",
        description=b.get("description") or None,
        color=COR_STATUS.get(b["status"], 0x6366F1),
    )
    e.add_field(name="Recompensa", value=f"**{b['reward']}** 🪙")
    e.add_field(name="Criado por", value=mencao(b["creator"]))
    if b.get("hunter"):
        e.add_field(name="Aceito por", value=mencao(b["hunter"]))
    e.add_field(name="Status", value=NOME_STATUS.get(b["status"], b["status"]), inline=False)
    if b.get("resolution") and b["status"] in ("done", "cancelled"):
        e.set_footer(text=b["resolution"])
    elif b["status"] == "open":
        e.set_footer(text="As moedas já estão guardadas: quem fizer recebe quando o criador confirmar.")
    elif b["status"] == "accepted":
        e.set_footer(text="Quando terminar, quem criou aperta Concluir.")
    return e


def botoes_bounty(b: dict) -> Optional[discord.ui.View]:
    status, bid = b["status"], b["id"]
    v = discord.ui.View(timeout=None)

    def add(acao, rotulo, estilo, emoji=None):
        v.add_item(discord.ui.Button(label=rotulo, style=estilo, emoji=emoji, custom_id=f"bounty:{acao}:{bid}"))

    if status == "open":
        add("aceitar", "Aceitar", discord.ButtonStyle.success, "🤝")
        add("cancelar", "Cancelar (criador)", discord.ButtonStyle.secondary)
    elif status == "accepted":
        add("concluir", "Concluir (criador)", discord.ButtonStyle.success, "✅")
        add("desistir", "Desistir", discord.ButtonStyle.secondary)
        add("disputa", "Abrir disputa", discord.ButtonStyle.danger, "⚠️")
    elif status == "disputed":
        add("atualizar", "Atualizar", discord.ButtonStyle.secondary, "🔄")
    else:
        return None
    return v


def aviso_da_acao(acao: str, b: dict, quem: discord.abc.User) -> Optional[str]:
    """Mensagem pública depois de um clique (marca quem precisa saber)."""
    if acao == "aceitar":
        return f"🤝 {quem.mention} aceitou o bounty **#{b['id']}** de {mencao(b['creator'])}. Bora!"
    if acao == "concluir":
        return f"✅ Bounty **#{b['id']}** concluído: {mencao(b['hunter'])} recebeu **{b['reward']}** 🪙."
    if acao == "desistir":
        return f"↩️ {quem.mention} desistiu do bounty **#{b['id']}**. Ele está aberto de novo."
    if acao == "cancelar":
        return f"Bounty **#{b['id']}** cancelado. As {b['reward']} moedas voltaram pra {mencao(b['creator'])}."
    if acao == "disputa":
        return (f"⚠️ {quem.mention} abriu disputa no bounty **#{b['id']}** "
                f"({mencao(b['creator'])} × {mencao(b['hunter'])}). Um admin vai decidir no site.")
    return None


def quem(usuario: discord.abc.User) -> dict:
    return {"discordId": str(usuario.id), "username": getattr(usuario, "display_name", usuario.name)[:64]}


async def tratar_botao(api: PowerCards, inter: discord.Interaction) -> bool:
    """Trata os cliques nos botões de bounty. Devolve False se o clique não era de bounty."""
    if inter.type != discord.InteractionType.component:
        return False
    partes = str((inter.data or {}).get("custom_id", "")).split(":")
    if len(partes) != 3 or partes[0] != "bounty" or not partes[2].isdigit():
        return False
    acao, bid = partes[1], int(partes[2])

    await inter.response.defer()                    # a API pode demorar (site acordando)
    if acao == "atualizar":
        r = await api.chamar("GET", f"/api/bot/bounties/{bid}")
    elif acao in ACOES:
        r = await api.chamar("POST", f"/api/bot/bounties/{bid}/{ACOES[acao]}", quem(inter.user))
    else:
        return True

    msg = erro(r)
    if msg:
        await inter.followup.send(msg, ephemeral=True)
        # mesmo com erro, mostra o estado atual (alguém pode ter mexido antes)
        r = await api.chamar("GET", f"/api/bot/bounties/{bid}")
        if erro(r):
            return True
    await inter.edit_original_response(embed=embed_bounty(r), view=botoes_bounty(r))
    if not msg:
        aviso = aviso_da_acao(acao, r, inter.user)
        if aviso:
            await inter.followup.send(aviso, allowed_mentions=discord.AllowedMentions(users=True))
    return True


def registrar_bounty(bot, api: PowerCards, canal_bounty: int = 0):
    grupo = app_commands.Group(name="bounty", description="Peça um favor e pague em moedas do Power Cards")

    @grupo.command(name="criar", description="Oferece moedas por um favor ou serviço")
    @app_commands.describe(
        titulo="O que você precisa (ex.: 'Jogar ranked comigo hoje')",
        recompensa="Quantas moedas você paga (saem da sua conta agora e ficam guardadas)",
        descricao="Detalhes (opcional)",
    )
    async def criar(inter: discord.Interaction, titulo: app_commands.Range[str, 3, 100],
                    recompensa: app_commands.Range[int, 1, 1_000_000], descricao: Optional[str] = None):
        await inter.response.defer(ephemeral=bool(canal_bounty))
        r = await api.chamar("POST", "/api/bot/bounties", {
            "creator": quem(inter.user),
            "title": titulo,
            "description": (descricao or "")[:1000] or None,
            "reward": recompensa,
            "createKey": f"discord:{inter.id}",     # repetir a chamada não cobra duas vezes
        })
        msg = erro(r)
        if msg:
            await inter.followup.send(f"Não deu pra criar: {msg}", ephemeral=True)
            return
        b = r["bounty"]
        canal = bot.get_channel(canal_bounty) if canal_bounty else None
        if canal:
            enviada = await canal.send(embed=embed_bounty(b), view=botoes_bounty(b))
            await inter.followup.send(
                f"Bounty #{b['id']} criado em {enviada.jump_url}. Você ficou com {r['balance']} 🪙.", ephemeral=True)
        else:
            await inter.followup.send(embed=embed_bounty(b), view=botoes_bounty(b))
            await inter.followup.send(f"Guardei {b['reward']} 🪙 no cofre. Você ficou com {r['balance']} 🪙.",
                                      ephemeral=True)

    @grupo.command(name="lista", description="Bounties em aberto e em andamento")
    async def lista(inter: discord.Interaction):
        await inter.response.defer()
        r = await api.chamar("GET", "/api/bot/bounties?status=active&limit=15")
        msg = erro(r)
        if msg:
            await inter.followup.send(msg, ephemeral=True)
            return
        if not r:
            await inter.followup.send("Nenhum bounty aberto agora. Crie um com `/bounty criar`.")
            return
        # abertos primeiro
        r.sort(key=lambda b: (b["status"] != "open", -b["id"]))
        linhas = []
        for b in r:
            extra = f" · aceito por {mencao(b['hunter'])}" if b.get("hunter") else ""
            linhas.append(f"**#{b['id']}** {b['title']} · **{b['reward']}** 🪙 · de {mencao(b['creator'])}"
                          f"{extra} · {NOME_STATUS[b['status']].split(':')[0]}")
        e = discord.Embed(title="🎯 Bounties", description="\n".join(linhas), color=0x6366F1)
        e.set_footer(text="Use /bounty ver numero pra ver um e aparecerem os botões.")
        await inter.followup.send(embed=e, allowed_mentions=discord.AllowedMentions.none())

    @grupo.command(name="meus", description="Bounties que você criou ou aceitou")
    async def meus(inter: discord.Interaction):
        await inter.response.defer(ephemeral=True)
        r = await api.chamar("GET", f"/api/bot/bounties?status=all&discordId={inter.user.id}&limit=15")
        msg = erro(r)
        if msg or not r:
            await inter.followup.send(msg or "Você ainda não criou nem aceitou nenhum bounty.", ephemeral=True)
            return
        linhas = []
        for b in r:
            papel = "criou" if b["creator"]["discordId"] == str(inter.user.id) else "aceitou"
            linhas.append(f"**#{b['id']}** {b['title']} · {b['reward']} 🪙 · você {papel} · {NOME_STATUS[b['status']].split(':')[0]}")
        await inter.followup.send(embed=discord.Embed(title="Seus bounties", description="\n".join(linhas), color=0x6366F1),
                                  ephemeral=True)

    @grupo.command(name="ver", description="Mostra um bounty com os botões")
    @app_commands.describe(numero="Número do bounty (ex.: 12)")
    async def ver(inter: discord.Interaction, numero: app_commands.Range[int, 1]):
        await inter.response.defer()
        r = await api.chamar("GET", f"/api/bot/bounties/{numero}")
        msg = erro(r)
        if msg:
            await inter.followup.send(msg, ephemeral=True)
            return
        await inter.followup.send(embed=embed_bounty(r), view=botoes_bounty(r) or discord.utils.MISSING)

    bot.arvore.add_command(grupo)
