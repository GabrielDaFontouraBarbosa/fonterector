"""Música na call: /tocar, fila e botões de controle.

De onde vem a música: YouTube e SoundCloud, pelo yt-dlp (acha o endereço do áudio) e pelo ffmpeg (transforma no
formato que o Discord aceita). Nada é baixado pro disco: toca direto do endereço.

Como funciona:
- Cada servidor do Discord tem um `Tocador`, com a fila e uma tarefa (`rodar`) que toca uma música depois da outra.
- `/tocar` procura a música, entra na call de quem pediu e põe na fila.
- Só quem está na mesma call que o bot mexe na música.
- O bot sai sozinho: `OCIOSO_S` sem nada na fila ou `SOZINHO_S` sem ninguém ouvindo.
- `MAX_FALHAS` erros seguidos largam a fila, pra não falhar (e avisar) uma música por vez.

Os botões da mensagem "Tocando agora" têm custom_id "musica:<ação>" e são tratados em `Musica.tratar_botao`.
A fila fica na memória: reiniciou o bot, começa vazia.

Só links dos sites em `SITES` são aceitos. O bot roda no PC de casa: aceitar qualquer endereço deixaria alguém do
Discord fazer o bot abrir páginas da rede local.
"""
import asyncio
import importlib.util
import random
import re
import shlex
import shutil
import time
import urllib.parse
from dataclasses import dataclass
from typing import Optional

import discord
from discord import app_commands

COR = 0x6366F1
SITES = ("youtube.com", "youtu.be", "soundcloud.com")     # e os subdomínios (music.youtube.com, m.soundcloud.com...)
MAX_FILA = 200
MAX_LISTA = 50              # quantas músicas entram de uma playlist
MAX_FALHAS = 3              # erros seguidos até desistir da fila (o YouTube bloqueou, a internet caiu...)
OCIOSO_S = 300              # sem música na fila: espera isso e sai da call
SOZINHO_S = 60              # sem ninguém na call: espera isso e sai
FLUXO_VALE_S = 3600         # o endereço do áudio vence (umas 6 h no YouTube); depois disso pega outro
SEM_TITULO = "Sem título"
QUADRO_S = 0.02             # cada leitura do áudio são 20 ms
SEM_MARCAR = discord.AllowedMentions.none()               # título de vídeo não pode marcar @everyone

REPETIR = {"nao": "não repetir", "musica": "repetir a música", "fila": "repetir a fila"}


class ErroMusica(Exception):
    """Erro com texto pronto pra mostrar no Discord."""


# ───────── Procurar a música ─────────

@dataclass
class Faixa:
    titulo: str
    url: str                            # página da música (YouTube/SoundCloud)
    duracao: int = 0                    # segundos; 0 = não sei ou é ao vivo
    autor: str = ""
    capa: str = ""
    pedido_por: str = ""
    fluxo: str = ""                     # endereço do áudio
    agente: str = ""                    # user-agent que o yt-dlp usou pra pegar o endereço
    fluxo_em: float = 0.0               # quando pegou (time.monotonic)

    def fluxo_vale(self) -> bool:
        return bool(self.fluxo) and time.monotonic() - self.fluxo_em < FLUXO_VALE_S


def preparar_busca(texto: str) -> str:
    """Link dos sites aceitos passa direto; outro link dá erro; o resto vira busca no YouTube."""
    texto = texto.strip().strip("<>")
    if not texto:
        raise ErroMusica("Fala o nome da música ou cola um link.")
    sem_espaco = not re.search(r"\s", texto)
    link = texto
    if sem_espaco and "://" not in texto and texto.lower().split("/")[0].endswith(SITES):
        link = "https://" + texto       # colou sem o https
    if not (sem_espaco and "://" in link):
        return "ytsearch1:" + texto
    try:
        partes = urllib.parse.urlsplit(link)
        site = (partes.hostname or "").lower()
    except ValueError:
        raise ErroMusica("Esse link tá quebrado.") from None
    if site == "spotify.com" or site.endswith(".spotify.com"):
        raise ErroMusica("Do Spotify não dá pra tocar direto. Escreve o nome da música que eu acho no YouTube.")
    if site == "on.soundcloud.com":                   # link curto do app: o yt-dlp não abre
        raise ErroMusica("Esse é o link curto do SoundCloud. Abre ele no navegador e cola o endereço completo.")
    aceito = any(site == s or site.endswith("." + s) for s in SITES)
    if partes.scheme.lower() not in ("http", "https") or not aceito:
        raise ErroMusica("Só toco links do YouTube e do SoundCloud. Ou escreve o nome da música.")
    return link


def faixa_de(info: dict) -> Faixa:
    capas = info.get("thumbnails") or []
    f = Faixa(
        titulo=info.get("title") or SEM_TITULO,
        url=info.get("webpage_url") or info.get("url") or "",
        duracao=int(info.get("duration") or 0),
        autor=info.get("channel") or info.get("uploader") or "",
        capa=info.get("thumbnail") or (capas[-1].get("url") if capas else "") or "",
    )
    if info.get("_type", "video") == "video" and info.get("url"):    # veio completo, já com o endereço do áudio
        f.fluxo = info["url"]
        f.agente = (info.get("http_headers") or {}).get("User-Agent", "")
        f.fluxo_em = time.monotonic()
    return f


def explicar_ytdlp(e: Exception) -> str:
    texto = str(e).lower()
    if "not a bot" in texto or "too many requests" in texto:
        return "O YouTube bloqueou o bot por um tempo. Tenta outra música ou espera um pouco."
    if "confirm your age" in texto:
        return "Esse vídeo tem restrição de idade, não consigo tocar."
    if "private" in texto:
        return "Esse vídeo é privado."
    if "unavailable" in texto or "not available" in texto:
        return "Esse vídeo não está disponível."
    return "Não consegui abrir essa música. Tenta outra."


def _extrair(alvo: str) -> dict:
    import yt_dlp

    opcoes = {
        "quiet": True,
        "no_warnings": True,
        "color": "never",
        "format": "bestaudio/best",
        "noplaylist": True,                       # link de vídeo com &list= toca só o vídeo
        "extract_flat": "in_playlist",            # playlist: só a lista, sem abrir vídeo por vídeo
        "playlistend": MAX_LISTA,
        "socket_timeout": 15,
        "allowed_extractors": ["youtube.*", "soundcloud.*"],     # nunca o genérico, que abre qualquer página
    }
    with yt_dlp.YoutubeDL(opcoes) as y:
        try:
            return y.extract_info(alvo, download=False) or {}
        except Exception as e:                    # o site muda e o yt-dlp quebra de todo jeito
            print("  música:", repr(e))
            raise ErroMusica(explicar_ytdlp(e)) from e


async def procurar(texto: str) -> tuple[list[Faixa], str]:
    """Acha as músicas do pedido. Devolve as faixas e o nome da playlist ("" se for música solta)."""
    alvo = preparar_busca(texto)
    info = await asyncio.to_thread(_extrair, alvo)    # o yt-dlp bloqueia: roda numa thread
    if "entries" not in info:
        return [faixa_de(info)], ""
    itens = []
    for x in info["entries"]:                         # link de canal vem como lista de listas (vídeos, shorts...)
        itens += x["entries"] if x and x.get("entries") else [x]
    faixas = [faixa_de(x) for x in itens if x and x.get("title") not in ("[Private video]", "[Deleted video]")]
    if not faixas:
        raise ErroMusica("Não achei nada com esse nome.")
    if alvo.startswith("ytsearch"):
        return faixas[:1], ""
    return faixas[:MAX_LISTA], info.get("title") or "playlist"


async def pegar_fluxo(f: Faixa):
    """Garante que a faixa tem um endereço de áudio que ainda vale."""
    if f.fluxo_vale():
        return
    nova = faixa_de(await asyncio.to_thread(_extrair, preparar_busca(f.url)))
    if not nova.fluxo:
        raise ErroMusica("Não achei o áudio dessa música.")
    f.fluxo, f.agente, f.fluxo_em = nova.fluxo, nova.agente, nova.fluxo_em
    if f.titulo == SEM_TITULO:                        # playlist do SoundCloud às vezes vem sem os nomes
        f.titulo = nova.titulo
    f.duracao, f.capa, f.autor = f.duracao or nova.duracao, nova.capa or f.capa, f.autor or nova.autor


# ───────── Áudio ─────────

def achar_ffmpeg() -> str:
    """O ffmpeg instalado no PC ou, se não tiver, o que vem no pacote imageio-ffmpeg."""
    if no_pc := shutil.which("ffmpeg"):
        return no_pc
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except (ImportError, RuntimeError):
        return ""


def o_que_falta() -> list[str]:
    """O que falta instalar pra ter música. Vazio = tudo certo."""
    falta = [pacote for modulo, pacote in (("yt_dlp", "yt-dlp"), ("nacl", "PyNaCl"), ("davey", "davey"))
             if importlib.util.find_spec(modulo) is None]
    if not achar_ffmpeg():
        falta.append("ffmpeg")
    try:
        discord.opus.Encoder.get_opus_version()       # carrega a libopus (no Windows vem com o discord.py)
    except discord.opus.OpusNotLoaded:
        falta.append("libopus")
    return falta


class Fonte(discord.PCMVolumeTransformer):
    """Áudio com volume ajustável, que conta quanto já tocou."""

    def __init__(self, original: discord.AudioSource, volume: float):
        super().__init__(original, volume)
        self.quadros = 0

    def read(self) -> bytes:
        dados = super().read()
        if dados:
            self.quadros += 1
        return dados

    @property
    def segundos(self) -> float:
        return self.quadros * QUADRO_S


def criar_fonte(f: Faixa, volume: float) -> Fonte:
    # reconecta sozinho se a conexão com o site cair no meio da música
    antes = "-nostdin -reconnect 1 -reconnect_streamed 1 -reconnect_delay_max 5"
    if f.agente:
        antes += " -user_agent " + shlex.quote(f.agente)
    return Fonte(discord.FFmpegPCMAudio(f.fluxo, executable=achar_ffmpeg(), before_options=antes, options="-vn"), volume)


# ───────── Textos ─────────

def tempo(s: float) -> str:
    s = int(s)
    h, m, s = s // 3600, s // 60 % 60, s % 60
    return f"{h}:{m:02}:{s:02}" if h else f"{m}:{s:02}"


def nome(f: Faixa, limite: int = 80) -> str:
    t = f.titulo if len(f.titulo) <= limite else f.titulo[:limite - 1] + "…"
    return discord.utils.escape_markdown(t)


def barra(passou: float, total: int, largura: int = 16) -> str:
    onde = min(largura - 1, int(passou / total * largura))
    return "▬" * onde + "🔘" + "▬" * (largura - 1 - onde)


# ───────── Tocador ─────────

class Tocador:
    """A música de um servidor do Discord."""

    def __init__(self, bot: discord.Client, guild: discord.Guild, volume: int):
        self.bot = bot
        self.guild = guild
        self.volume = volume                          # 0 a 100
        self.fila: list[Faixa] = []
        self.atual: Optional[Faixa] = None
        self.fonte: Optional[Fonte] = None            # None enquanto a música ainda está carregando
        self.repetir = "nao"
        self.canal = None                             # canal de texto do último /tocar
        self.mensagem: Optional[discord.Message] = None      # a "Tocando agora"
        self.tarefa: Optional[asyncio.Task] = None
        self.trava = asyncio.Lock()                   # entrar e sair da call: um de cada vez
        self.novidade = asyncio.Event()               # chegou música na fila
        self.pulou = False
        self.falhas = 0                               # quantas músicas seguidas deram erro

    @property
    def voz(self) -> Optional[discord.VoiceClient]:
        return self.guild.voice_client

    @property
    def pausado(self) -> bool:
        return bool(self.voz and self.voz.is_paused())

    def ouvintes(self) -> list[discord.Member]:
        return [m for m in self.voz.channel.members if not m.bot] if self.voz else []

    # ── entrar, pôr na fila e sair ──

    def recusar(self, membro: discord.Member) -> Optional[str]:
        """Por que não dá pra tocar pra esse membro agora (None = dá)."""
        canal = membro.voice.channel if membro.voice else None
        if canal is None:
            return "Entra numa call primeiro."
        if not isinstance(canal, discord.VoiceChannel):
            return "Em palco eu não toco, só em canal de voz."
        if self.voz and self.voz.channel.id == canal.id:
            return None
        if self.ouvintes():
            return f"Já estou tocando em {self.voz.channel.mention}."
        p = canal.permissions_for(self.guild.me)
        if not (p.view_channel and p.connect and p.speak):
            return f"Não tenho permissão de conectar e falar em {canal.mention}."
        if canal.user_limit and len(canal.members) >= canal.user_limit and not p.move_members:
            return f"{canal.mention} está cheio."
        return None

    async def adicionar(self, membro: discord.Member, faixas: list[Faixa], canal_texto) -> tuple[int, int]:
        """Entra na call (se precisar) e põe as faixas na fila. Devolve (quantas entraram, posição da primeira).
        Posição 0 = é a próxima coisa a tocar."""
        async with self.trava:
            if motivo := self.recusar(membro):        # pode ter mudado enquanto procurava a música
                raise ErroMusica(motivo)
            vagas = MAX_FILA - len(self.fila)
            if vagas <= 0:
                raise ErroMusica(f"A fila está cheia ({MAX_FILA} músicas).")
            await self._entrar(membro.voice.channel)
            faixas = faixas[:vagas]
            posicao = len(self.fila) + 1 if self.atual else len(self.fila)
            self.fila += faixas
            self.canal = canal_texto
            self.novidade.set()
            if self.tarefa is None:
                self.tarefa = asyncio.create_task(self.rodar())
            return len(faixas), posicao

    async def _entrar(self, canal: discord.VoiceChannel):
        try:
            if self.voz is None:
                await canal.connect(timeout=20, self_deaf=True)
            elif self.voz.channel.id != canal.id:
                await self.voz.move_to(canal)
        except Exception as e:                        # demorou, sem permissão, internet caiu: o pedido precisa de resposta
            print("  música: não deu pra entrar na call:", repr(e))
            raise ErroMusica("Não consegui entrar na call. Tenta de novo.") from e

    async def _sair(self):
        """Limpa tudo e sai da call. Chamar com a trava na mão."""
        self.tarefa = None
        self.fila.clear()
        self.atual = self.fonte = None
        self.repetir = "nao"
        if self.voz:
            await self.voz.disconnect(force=True)
        await self._apagar_mensagem()
        await self.bot.atualizar_presenca()

    async def parar(self):
        async with self.trava:
            if self.tarefa:
                self.tarefa.cancel()
            await self._sair()

    # ── tocar ──

    async def rodar(self):
        """Toca a fila até acabar. Um erro aqui não pode deixar o bot preso na call."""
        try:
            while await self._proxima():
                pass
        except Exception as e:
            print("  música: erro no tocador:", repr(e))
            async with self.trava:
                await self._sair()

    async def _proxima(self) -> bool:
        """Toca uma música até o fim. False = saiu da call."""
        if not self.fila:
            self.novidade.clear()
            try:
                await asyncio.wait_for(self.novidade.wait(), OCIOSO_S)
            except asyncio.TimeoutError:
                async with self.trava:
                    if not self.fila:                 # ninguém pediu nada bem nessa hora
                        await self._sair()
                        return False
            return True

        faixa = self.atual = self.fila.pop(0)
        self.pulou = False
        falha, tocou = await self._tocar(faixa)
        self.atual = self.fonte = None

        if self.voz is None:                          # tiraram o bot da call
            async with self.trava:
                if self.voz is None:
                    await self._sair()
                    return False
        if tocou:
            self.falhas = 0
        if falha:
            await self._falhou(faixa, falha)
        elif tocou or self.pulou:                     # música com erro não volta pra fila, senão ficava tentando pra sempre
            if self.repetir == "musica" and not self.pulou:
                self.fila.insert(0, faixa)
            elif self.repetir == "fila":
                self.fila.append(faixa)
        if not self.fila:
            await self._apagar_mensagem()
            await self.bot.atualizar_presenca()
        return True

    async def _falhou(self, faixa: Faixa, motivo: str):
        """Avisa o erro. Vários seguidos = o problema não é a música: larga a fila em vez de falhar uma por uma."""
        self.falhas += 1
        resto = len(self.fila)
        desistir = bool(resto) and self.falhas >= MAX_FALHAS
        if desistir:
            self.fila.clear()
            self.falhas = 0
        await self.dizer(f"⚠️ **{nome(faixa)}**: {motivo}")
        if desistir:
            await self.dizer(f"{MAX_FALHAS} músicas seguidas deram erro, então limpei o resto da fila ({resto}). "
                             "Tenta de novo daqui a pouco.")

    async def _tocar(self, faixa: Faixa) -> tuple[str, bool]:
        """Devolve (texto do erro ou "", se tocou alguma coisa)."""
        try:
            await pegar_fluxo(faixa)
        except ErroMusica as e:
            return str(e), False
        if self.pulou or self.voz is None:            # pularam ou tiraram o bot enquanto carregava
            return "", False

        acabou = asyncio.Event()
        laco = asyncio.get_running_loop()

        def fim(erro):                                # roda na thread do áudio
            if erro:
                print("  música: erro no áudio:", repr(erro))
            laco.call_soon_threadsafe(acabou.set)

        try:
            fonte = criar_fonte(faixa, self.volume / 100)
            self.voz.play(fonte, after=fim, signal_type="music")
        except discord.ClientException as e:          # o ffmpeg não abriu ou a conexão caiu bem agora
            print("  música:", repr(e))
            return "não consegui começar a tocar.", False
        self.fonte = fonte
        await self._anunciar()
        await acabou.wait()
        if fonte.quadros == 0 and not self.pulou and self.voz:
            faixa.fluxo = ""                          # o endereço não prestou; se pedirem de novo, pega outro
            return "o áudio não abriu.", False
        return "", fonte.quadros > 0

    def pular(self):
        self.pulou = True
        if self.voz:
            self.voz.stop()

    def mudar_volume(self, volume: int):
        self.volume = volume
        if self.fonte:
            self.fonte.volume = volume / 100

    # ── mensagens ──

    async def dizer(self, texto: str):
        if self.canal:
            try:
                await self.canal.send(texto, allowed_mentions=SEM_MARCAR)
            except (discord.HTTPException, OSError) as e:
                print("  música: não deu pra mandar no canal:", e)

    async def _anunciar(self):
        """Manda a "Tocando agora" (e apaga a anterior, pra não encher o canal)."""
        await self._apagar_mensagem()
        try:
            self.mensagem = await self.canal.send(embed=self.embed(), view=self.botoes())
        except (discord.HTTPException, OSError) as e:            # sem permissão no canal: toca do mesmo jeito
            print("  música: não deu pra mandar no canal:", e)
        await self.bot.atualizar_presenca()

    async def _apagar_mensagem(self):
        msg, self.mensagem = self.mensagem, None
        if msg:
            try:
                await msg.delete()
            except (discord.HTTPException, OSError):             # alguém já apagou
                pass

    def embed(self) -> discord.Embed:
        f = self.atual
        titulo = f.titulo if len(f.titulo) <= 250 else f.titulo[:249] + "…"
        e = discord.Embed(title=discord.utils.escape_markdown(titulo)[:256], url=f.url or None, color=COR)
        e.set_author(name="⏸️ Pausado" if self.pausado else "🎶 Tocando agora")
        passou = self.fonte.segundos if self.fonte else 0
        if f.duracao:
            e.description = f"{barra(passou, f.duracao)}\n{tempo(passou)} / {tempo(f.duracao)}"
        if f.autor:
            e.add_field(name="Canal", value=discord.utils.escape_markdown(f.autor[:200]))
        e.add_field(name="Pedido por", value=discord.utils.escape_markdown(f.pedido_por) or "alguém")
        if self.fila:
            e.add_field(name="Depois", value=nome(self.fila[0]), inline=False)
        if f.capa:
            e.set_thumbnail(url=f.capa)
        e.set_footer(text=f"{len(self.fila)} na fila · volume {self.volume}% · {REPETIR[self.repetir]}")
        return e

    def botoes(self) -> discord.ui.View:
        v = discord.ui.View(timeout=None)

        def add(acao, emoji, rotulo, estilo=discord.ButtonStyle.secondary):
            v.add_item(discord.ui.Button(label=rotulo, emoji=emoji, style=estilo, custom_id=f"musica:{acao}"))

        if self.pausado:
            add("continuar", "▶️", "Continuar", discord.ButtonStyle.success)
        else:
            add("pausar", "⏸️", "Pausar")
        add("pular", "⏭️", "Pular")
        add("atualizar", "🔄", "Atualizar")
        add("parar", "⏹️", "Parar", discord.ButtonStyle.danger)
        return v

    def embed_fila(self) -> discord.Embed:
        linhas = []
        if self.atual:
            linhas.append(f"🎶 **{nome(self.atual)}**\n")
        for i, f in enumerate(self.fila[:10], 1):
            linhas.append(f"`{i}.` {nome(f, 60)}" + (f" · {tempo(f.duracao)}" if f.duracao else ""))
        if len(self.fila) > 10:
            linhas.append(f"… e mais {len(self.fila) - 10}")
        e = discord.Embed(title="Fila", description="\n".join(linhas), color=COR)
        total = sum(f.duracao for f in self.fila)
        e.set_footer(text=f"{len(self.fila)} na fila" + (f" · {tempo(total)}" if total else "") + f" · {REPETIR[self.repetir]}")
        return e


# ───────── Ligação com o bot ─────────

class Musica:
    """Guarda o tocador de cada servidor e cuida do que vem do Discord."""

    def __init__(self, bot: discord.Client, volume: int = 50):
        self.bot = bot
        self.volume = max(0, min(100, volume))
        self.tocadores: dict[int, Tocador] = {}
        self.sozinho: dict[int, asyncio.Task] = {}    # servidor → espera pra sair da call vazia

    def tocador(self, guild: discord.Guild) -> Tocador:
        if guild.id not in self.tocadores:
            self.tocadores[guild.id] = Tocador(self.bot, guild, self.volume)
        t = self.tocadores[guild.id]
        t.guild = guild                               # quando o bot reconecta, o discord.py troca o objeto
        return t

    def tocando(self) -> str:
        """Título de uma música tocando agora (pro status do bot), ou ""."""
        return next((t.atual.titulo for t in self.tocadores.values() if t.atual and t.fonte), "")

    def controle(self, inter: discord.Interaction) -> tuple[Optional[Tocador], str]:
        """O tocador, se quem pediu pode mexer nele; senão, o motivo."""
        t = self.tocadores.get(inter.guild_id)
        if not t or not t.voz:
            return None, "Não estou tocando nada. Usa `/tocar`."
        onde = inter.user.voice.channel if getattr(inter.user, "voice", None) else None
        if onde is None or onde.id != t.voz.channel.id:
            return None, f"Só quem está em {t.voz.channel.mention} mexe na música."
        return t, ""

    def mudou_voz(self, guild: discord.Guild):
        """Alguém entrou ou saiu de uma call: se o bot ficou sozinho, começa a contar pra sair."""
        t = self.tocadores.get(guild.id)
        espera = self.sozinho.get(guild.id)
        vazio = bool(t and t.voz and not t.ouvintes())
        if vazio and not espera:
            self.sozinho[guild.id] = asyncio.create_task(self._sair_sozinho(t))
        elif not vazio and espera:
            espera.cancel()
            del self.sozinho[guild.id]

    async def _sair_sozinho(self, t: Tocador):
        await asyncio.sleep(SOZINHO_S)
        self.sozinho.pop(t.guild.id, None)            # daqui pra frente não dá mais pra cancelar
        if t.voz and not t.ouvintes():
            await t.parar()

    async def tratar_botao(self, inter: discord.Interaction) -> bool:
        """Trata os cliques nos botões da música. Devolve False se o clique não era daqui."""
        if inter.type != discord.InteractionType.component:
            return False
        prefixo, _, acao = str((inter.data or {}).get("custom_id", "")).partition(":")
        if prefixo != "musica":
            return False
        t, motivo = self.controle(inter)
        if t and not t.atual:
            t, motivo = None, "Essa música já acabou."
        if not t:
            await inter.response.send_message(motivo, ephemeral=True)
            return True
        quem = discord.utils.escape_markdown(inter.user.display_name)
        if acao == "pular":
            await inter.response.send_message(f"⏭️ {quem} pulou **{nome(t.atual)}**.", allowed_mentions=SEM_MARCAR)
            t.pular()
        elif acao == "parar":
            await inter.response.send_message(f"⏹️ {quem} parou a música.", allowed_mentions=SEM_MARCAR)
            await t.parar()
        else:
            if acao == "pausar":
                t.voz.pause()
            elif acao == "continuar":
                t.voz.resume()
            await inter.response.edit_message(embed=t.embed(), view=t.botoes())
        return True


def registrar_musica(bot, musica: Musica):
    def comando(nome_cmd: str, descricao: str):
        """Comando de barra que só existe dentro de servidor (em conversa privada não tem call)."""
        def decorar(f):
            return bot.arvore.command(name=nome_cmd, description=descricao)(app_commands.guild_only()(f))
        return decorar

    async def pegar(inter: discord.Interaction, precisa_tocar: bool = False) -> Optional[Tocador]:
        t, motivo = musica.controle(inter)
        if t and precisa_tocar and not t.atual:
            t, motivo = None, "Não tem nada tocando agora."
        if not t:
            await inter.response.send_message(motivo, ephemeral=True)
        return t

    async def responder(inter: discord.Interaction, texto: str):
        await inter.response.send_message(texto, allowed_mentions=SEM_MARCAR)

    @comando("tocar", "Toca uma música na call (ou põe na fila)")
    @app_commands.describe(musica_ou_link="Nome da música, ou link do YouTube ou SoundCloud (playlist também vale)")
    @app_commands.rename(musica_ou_link="musica")
    async def tocar(inter: discord.Interaction, musica_ou_link: app_commands.Range[str, 1, 500]):
        guild = bot.get_guild(inter.guild_id)
        if guild is None:                             # instalaram só os comandos, sem o bot
            await inter.response.send_message("O bot não está neste servidor, só os comandos. Adiciona ele de novo "
                                              "com o escopo `bot`.", ephemeral=True)
            return
        t = musica.tocador(guild)
        if motivo := t.recusar(inter.user):
            await inter.response.send_message(motivo, ephemeral=True)
            return
        await inter.response.defer()                  # procurar leva alguns segundos
        try:
            faixas, lista = await procurar(musica_ou_link)
            for f in faixas:
                f.pedido_por = inter.user.display_name
            quantas, posicao = await t.adicionar(inter.user, faixas, inter.channel)
        except ErroMusica as e:
            await inter.followup.send(str(e), allowed_mentions=SEM_MARCAR)
            return
        if lista:
            texto = f"➕ {quantas} músicas de **{discord.utils.escape_markdown(lista[:100])}** na fila."
            if quantas < len(faixas):
                texto += " O resto não coube."
        elif posicao == 0:
            texto = f"🎶 Já vai: **{nome(faixas[0])}**"
        else:
            texto = f"➕ **{nome(faixas[0])}** na fila (posição {posicao})."
        await inter.followup.send(texto, allowed_mentions=SEM_MARCAR)

    @comando("pular", "Pula a música que está tocando")
    async def pular(inter: discord.Interaction):
        if t := await pegar(inter, precisa_tocar=True):
            await responder(inter, f"⏭️ Pulei **{nome(t.atual)}**.")
            t.pular()

    @comando("pausar", "Pausa a música")
    async def pausar(inter: discord.Interaction):
        if t := await pegar(inter, precisa_tocar=True):
            if not t.fonte:
                await inter.response.send_message("Ainda está carregando, tenta daqui a pouco.", ephemeral=True)
                return
            t.voz.pause()
            await responder(inter, "⏸️ Pausado. `/continuar` pra voltar.")

    @comando("continuar", "Volta a tocar de onde pausou")
    async def continuar(inter: discord.Interaction):
        if t := await pegar(inter, precisa_tocar=True):
            t.voz.resume()
            await responder(inter, "▶️ Voltando.")

    @comando("parar", "Para a música, limpa a fila e sai da call")
    async def parar(inter: discord.Interaction):
        if t := await pegar(inter):
            await responder(inter, "⏹️ Parei e limpei a fila.")
            await t.parar()

    @comando("fila", "Mostra as próximas músicas")
    async def fila(inter: discord.Interaction):
        t = musica.tocadores.get(inter.guild_id)      # só olhar pode de fora da call
        if not t or not (t.atual or t.fila):
            await inter.response.send_message("A fila está vazia. Usa `/tocar`.", ephemeral=True)
            return
        await inter.response.send_message(embed=t.embed_fila())

    @comando("tocando", "Mostra a música de agora")
    async def tocando(inter: discord.Interaction):
        t = musica.tocadores.get(inter.guild_id)
        if not t or not t.atual:
            await inter.response.send_message("Não tem nada tocando agora.", ephemeral=True)
            return
        await inter.response.send_message(embed=t.embed(), view=t.botoes())

    @comando("volume", "Muda o volume da música pra todo mundo")
    @app_commands.describe(porcento="De 0 a 100")
    async def volume(inter: discord.Interaction, porcento: app_commands.Range[int, 0, 100]):
        if t := await pegar(inter):
            t.mudar_volume(porcento)
            await responder(inter, f"🔊 Volume em {porcento}%.")

    @comando("repetir", "Repete a música ou a fila")
    @app_commands.choices(modo=[app_commands.Choice(name=texto, value=chave) for chave, texto in REPETIR.items()])
    async def repetir(inter: discord.Interaction, modo: app_commands.Choice[str]):
        if t := await pegar(inter):
            t.repetir = modo.value
            await responder(inter, f"🔁 Agora: {modo.name}.")

    @comando("embaralhar", "Embaralha a fila")
    async def embaralhar(inter: discord.Interaction):
        if t := await pegar(inter):
            random.shuffle(t.fila)
            await responder(inter, f"🔀 Fila embaralhada ({len(t.fila)} na fila).")

    @comando("remover", "Tira uma música da fila")
    @app_commands.describe(numero="O número dela no /fila")
    async def remover(inter: discord.Interaction, numero: app_commands.Range[int, 1, MAX_FILA]):
        if t := await pegar(inter):
            if numero > len(t.fila):
                await inter.response.send_message(f"A fila só tem {len(t.fila)}.", ephemeral=True)
                return
            await responder(inter, f"🗑️ Tirei **{nome(t.fila.pop(numero - 1))}** da fila.")
