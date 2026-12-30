"""Testa a música do bot sem Discord e sem internet: python ferramentas/teste/teste_musica.py

O áudio é de verdade (um tom gerado pelo ffmpeg, servido por HTTP local, lido e codificado em Opus como numa call).
O Discord (servidor, call, canal de texto) e a busca no YouTube são de mentira.
"""
import asyncio
import functools
import http.server
import json
import pathlib
import subprocess
import sys
import tempfile
import threading
import time
import types
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

import discord

import bot as modulo_bot
import musica
from musica import ErroMusica, Faixa, Musica, preparar_busca


# ───────── Discord de mentira ─────────

class Canal(discord.VoiceChannel):
    __slots__ = ("gente", "pode")

    def __init__(self, id, guild):
        self.id, self.guild, self.name, self.user_limit = id, guild, f"call{id}", 0
        self.gente, self.pode = [], True

    members = property(lambda self: self.gente)

    def permissions_for(self, _):
        return types.SimpleNamespace(view_channel=True, connect=self.pode, speak=self.pode, move_members=False)

    async def connect(self, **_):
        self.guild.voice_client = Voz(self)


class Voz:
    """Faz o papel do VoiceClient: lê a fonte numa thread, codifica em Opus e chama o `after` no fim."""

    def __init__(self, canal):
        self.channel, self.fonte, self.parou, self.pausa = canal, None, False, False
        self.fio = None
        self.opus = discord.opus.Encoder()
        self.bytes_opus = 0

    def play(self, fonte, *, after, **_):
        self.fonte, self.parou, self.pausa = fonte, False, False

        def tocar():
            while not self.parou:
                if self.pausa:
                    time.sleep(0.005)
                    continue
                dados = fonte.read()
                if not dados:
                    break
                self.bytes_opus += len(self.opus.encode(dados, self.opus.SAMPLES_PER_FRAME))
                time.sleep(0.001)                 # 20x mais rápido que o normal
            fonte.cleanup()
            self.fonte = None
            after(None)
        self.fio = threading.Thread(target=tocar, daemon=True)
        self.fio.start()

    def stop(self): self.parou = True
    def pause(self): self.pausa = bool(self.fonte)
    def resume(self): self.pausa = False
    def is_paused(self): return self.pausa
    async def move_to(self, canal): self.channel = canal

    async def disconnect(self, force=False):
        self.stop()
        if self.fio:
            await asyncio.to_thread(self.fio.join)
        self.channel.guild.voice_client = None


class Texto:
    def __init__(self): self.ditos, self.apagados = [], 0

    async def send(self, texto=None, embed=None, **_):
        self.ditos.append(texto or embed.title)

        async def delete(): self.apagados += 1
        return types.SimpleNamespace(delete=delete)


def pessoa(canal, id=1, bot=False):
    m = types.SimpleNamespace(id=id, bot=bot, display_name=f"p{id}", voice=types.SimpleNamespace(channel=canal))
    if canal:
        canal.gente.append(m)
    return m


# ───────── Testes ─────────

class TesteBusca(unittest.TestCase):
    def test_nome_vira_busca(self):
        self.assertEqual(preparar_busca(" evidências "), "ytsearch1:evidências")
        self.assertEqual(preparar_busca("AC/DC thunderstruck"), "ytsearch1:AC/DC thunderstruck")

    def test_links_aceitos(self):
        for link in ("https://www.youtube.com/watch?v=abc", "https://youtu.be/abc", "https://music.youtube.com/watch?v=a",
                     "https://soundcloud.com/a/b"):
            self.assertEqual(preparar_busca(link), link)
        self.assertEqual(preparar_busca("youtu.be/abc"), "https://youtu.be/abc")
        self.assertEqual(preparar_busca("<https://youtu.be/abc>"), "https://youtu.be/abc")

    def test_links_recusados(self):
        for link in ("http://127.0.0.1:8777/status", "http://192.168.0.1", "file:///etc/passwd", "https://notyoutube.com/a",
                     "https://youtube.com.mal.com/a", "https://youtube.com@10.0.0.1/a", "https://open.spotify.com/track/1",
                     "https://on.soundcloud.com/abc",
                     "ftp://youtube.com/a", "http://[youtube.com/a", "  "):
            with self.assertRaises(ErroMusica, msg=link):
                preparar_busca(link)

    def test_yt_dlp_nao_abre_site_qualquer(self):
        with self.assertRaises(ErroMusica):
            musica._extrair("http://127.0.0.1:1/x.mp3")

    def test_playlist(self):
        lista = {"_type": "playlist", "title": "Rock", "entries": [
            {"_type": "url", "url": "https://youtu.be/1", "title": "um", "duration": 61.0, "channel": "c"},
            {"_type": "url", "url": "https://youtu.be/2", "title": "[Private video]"},
            {"_type": "playlist", "title": "Vídeos", "entries": [{"_type": "url", "url": "https://youtu.be/3", "title": None}]},
        ]}
        with mock.patch.object(musica, "_extrair", return_value=lista):
            faixas, nome = asyncio.run(musica.procurar("https://youtube.com/playlist?list=x"))
        self.assertEqual((nome, [f.titulo for f in faixas]), ("Rock", ["um", musica.SEM_TITULO]))
        self.assertFalse(faixas[0].fluxo)             # ainda falta pegar o áudio
        completo = {"title": "três", "webpage_url": "https://youtu.be/3", "url": "https://audio", "duration": 9,
                    "http_headers": {"User-Agent": "UA"}}
        with mock.patch.object(musica, "_extrair", return_value=completo) as extrair:
            asyncio.run(musica.pegar_fluxo(faixas[1]))
            asyncio.run(musica.pegar_fluxo(faixas[1]))            # ainda vale: não pede de novo
        self.assertEqual(extrair.call_count, 1)
        self.assertEqual((faixas[1].titulo, faixas[1].fluxo, faixas[1].agente), ("três", "https://audio", "UA"))


class TesteTocador(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        cls.pasta = tempfile.TemporaryDirectory()
        subprocess.run([musica.achar_ffmpeg(), "-loglevel", "error", "-f", "lavfi", "-i", "sine=duration=2",
                        "-c:a", "libopus", cls.pasta.name + "/tom.webm"], check=True)

        class Mudo(http.server.SimpleHTTPRequestHandler):
            def log_message(self, *_): pass
        cls.site = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Mudo, directory=cls.pasta.name))
        threading.Thread(target=cls.site.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.site.shutdown()
        cls.site.server_close()
        cls.pasta.cleanup()

    def setUp(self):
        self.guild = types.SimpleNamespace(id=9, voice_client=None, me=object())
        self.call, self.texto = Canal(1, self.guild), Texto()
        self.eu = pessoa(self.call)
        self.presencas = 0

        async def presenca(): self.presencas += 1
        self.musica = Musica(types.SimpleNamespace(atualizar_presenca=presenca))
        self.t = self.musica.tocador(self.guild)

    async def asyncTearDown(self):
        await self.t.parar()

    def faixa(self, titulo, arquivo="tom.webm"):
        return Faixa(titulo, "https://youtu.be/x", 2, agente="Teste 'com' \"aspas\"", fluxo_em=time.monotonic(),
                     fluxo=f"http://127.0.0.1:{self.site.server_port}/{arquivo}")

    async def por(self, *titulos, quem=None):
        return await self.t.adicionar(quem or self.eu, [self.faixa(x) for x in titulos], self.texto)

    async def ate(self, condicao, espera=8):
        fim = time.monotonic() + espera
        while not condicao():
            self.assertLess(time.monotonic(), fim, "demorou demais")
            await asyncio.sleep(0.005)

    async def test_toca_a_fila_em_ordem(self):
        self.assertEqual(await self.por("a"), (1, 0))
        await self.ate(lambda: self.t.fonte)
        self.assertEqual(await self.por("b", "c"), (2, 1))
        voz = self.t.voz
        await self.ate(lambda: self.t.fonte and self.t.fonte.segundos > 1.9)
        await self.ate(lambda: not self.t.atual and not self.t.fila)
        self.assertEqual(self.texto.ditos, ["a", "b", "c"])
        self.assertEqual(self.texto.apagados, 3)
        self.assertGreater(voz.bytes_opus, 5000)
        self.assertIsNotNone(self.t.voz)              # continua na call esperando mais música

    async def test_pular_e_repetir(self):
        self.t.repetir = "musica"
        await self.por("a", "b")
        await self.ate(lambda: self.texto.ditos == ["a", "a"])    # repetiu
        self.t.pular()                                            # pular sai da repetição
        await self.ate(lambda: self.texto.ditos[-1] == "b")
        self.t.repetir = "fila"
        await self.por("c")
        self.t.pular()
        await self.ate(lambda: self.texto.ditos[-1] == "c")
        self.assertEqual([f.titulo for f in self.t.fila], ["b"])

    async def test_musica_com_erro_nao_trava_nem_repete(self):
        self.t.repetir = "musica"
        await self.t.adicionar(self.eu, [self.faixa("ruim", "naoexiste"), self.faixa("boa")], self.texto)
        await self.ate(lambda: self.texto.ditos[-1:] == ["boa"])
        self.assertIn("ruim", self.texto.ditos[1])
        self.assertEqual(len(self.texto.ditos), 3)

    async def test_muitos_erros_seguidos_largam_a_fila(self):
        ruins = [self.faixa(f"r{i}", "naoexiste") for i in range(8)]
        await self.t.adicionar(self.eu, ruins, self.texto)
        await self.ate(lambda: not self.t.atual and not self.t.fila)
        avisos = [d for d in self.texto.ditos if d.startswith("⚠️")]
        self.assertEqual(len(avisos), musica.MAX_FALHAS)          # e não 8
        self.assertIn("limpei o resto da fila (5)", self.texto.ditos[-1])
        await self.por("boa")                         # continua funcionando depois
        await self.ate(lambda: self.texto.ditos[-1] == "boa" and self.t.falhas == 0 and not self.t.atual)

    async def test_erro_ao_entrar_na_call_vira_resposta(self):
        for erro in (OSError("sem internet"), asyncio.TimeoutError(), discord.ClientException("x")):
            with mock.patch.object(Canal, "connect", side_effect=erro):
                with self.assertRaises(ErroMusica):
                    await self.por("a")
        self.assertEqual((self.t.fila, self.t.tarefa), ([], None))
        await self.por("a")                           # a trava não ficou presa
        await self.ate(lambda: self.texto.ditos == ["a"])

    async def test_pausa_e_volume(self):
        await self.por("a")
        await self.ate(lambda: self.t.fonte)
        self.t.voz.pause()
        self.t.mudar_volume(10)
        self.assertAlmostEqual(self.t.fonte.volume, 0.1)
        self.assertEqual(self.t.embed().author.name, "⏸️ Pausado")
        await asyncio.sleep(0.05)
        antes = self.t.fonte.quadros
        await asyncio.sleep(0.1)
        self.assertEqual(self.t.fonte.quadros, antes)
        self.t.voz.resume()
        await self.ate(lambda: not self.t.atual)

    async def test_tiraram_o_bot_da_call(self):
        await self.por("a", "b")
        await self.ate(lambda: self.t.fonte)
        voz, self.guild.voice_client = self.t.voz, None
        voz.stop()
        await self.ate(lambda: self.t.tarefa is None)
        self.assertEqual(self.t.fila, [])
        await self.por("c")                           # e dá pra chamar de novo
        await self.ate(lambda: self.texto.ditos[-1] == "c")

    async def test_sai_quando_ocioso(self):
        with mock.patch.object(musica, "OCIOSO_S", 0.05):
            await self.por("a")
            await self.ate(lambda: self.t.tarefa is None)
        self.assertIsNone(self.t.voz)

    async def test_sai_quando_sozinho(self):
        with mock.patch.object(musica, "SOZINHO_S", 0.05):
            await self.por("a")
            self.call.gente.clear()
            self.musica.mudou_voz(self.guild)
            self.call.gente.append(self.eu)           # voltou a tempo: não sai
            self.musica.mudou_voz(self.guild)
            await asyncio.sleep(0.1)
            self.assertIsNotNone(self.t.voz)
            self.call.gente.clear()
            self.musica.mudou_voz(self.guild)
            await self.ate(lambda: self.t.voz is None)

    async def test_quem_pode_mexer(self):
        await self.por("a", "b")
        outra = Canal(2, self.guild)
        intruso = pessoa(outra, 2)
        self.assertIn("Já estou tocando", self.t.recusar(intruso))
        self.assertIn("Entra numa call", self.t.recusar(pessoa(None, 3)))
        inter = types.SimpleNamespace(guild_id=9, user=intruso)
        self.assertIsNone(self.musica.controle(inter)[0])
        inter.user = self.eu
        self.assertIs(self.musica.controle(inter)[0], self.t)
        self.call.gente.clear()                       # sozinho na call: pode ser chamado pra outra
        await self.por("c", quem=intruso)
        self.assertEqual(self.t.voz.channel.id, 2)
        sem = Canal(3, self.guild)
        sem.pode = False
        outra.gente.clear()
        self.assertIn("permissão", self.t.recusar(pessoa(sem, 4)))

    async def test_dois_pedidos_ao_mesmo_tempo(self):
        await asyncio.gather(self.por("a"), self.por("b"))
        await self.ate(lambda: self.texto.ditos == ["a", "b"])

    async def test_comandos_de_ponta_a_ponta(self):
        arvore = {}

        def command(name, description):
            return lambda f: arvore.__setitem__(name, f)
        bot = types.SimpleNamespace(arvore=types.SimpleNamespace(command=command), get_guild=lambda _: self.guild)
        musica.registrar_musica(bot, self.musica)

        async def usar(nome, *args):
            r = types.SimpleNamespace(send_message=mock.AsyncMock(), defer=mock.AsyncMock())
            i = types.SimpleNamespace(guild_id=9, user=self.eu, channel=self.texto, response=r,
                                      followup=types.SimpleNamespace(send=mock.AsyncMock()))
            await arvore[nome](i, *args)
            chamada = i.followup.send.call_args or r.send_message.call_args
            return chamada.args[0] if chamada.args else chamada.kwargs["embed"]

        async def achar(texto):
            if texto == "nada":
                raise ErroMusica("Não achei.")
            return [self.faixa(x) for x in texto.split("+")], "Lista" if "+" in texto else ""
        with mock.patch.object(musica, "procurar", achar):
            self.assertIn("Usa `/tocar`", await usar("pular"))
            self.assertEqual(await usar("tocar", "nada"), "Não achei.")
            self.assertIsNone(self.t.voz)             # não entra na call à toa
            self.assertIn("Já vai: **a**", await usar("tocar", "a"))
            await self.ate(lambda: self.t.fonte)
            self.assertIn("2 músicas de **Lista**", await usar("tocar", "b+c"))
            self.assertIn("posição 3", await usar("tocar", "@everyone *d*"))
        await usar("pausar")
        self.assertTrue(self.t.pausado)
        fila = (await usar("fila")).description
        self.assertIn("`3.` @everyone \\*d\\*", fila)
        self.assertIn("**b**", await usar("remover", 1))
        self.assertIn("só tem 2", await usar("remover", 3))
        self.assertIn("30%", await usar("volume", 30))
        await usar("embaralhar")
        await usar("repetir", types.SimpleNamespace(value="fila", name="repetir a fila"))
        self.assertEqual(self.t.repetir, "fila")
        self.assertEqual((await usar("tocando")).title, "a")
        await usar("continuar")
        await usar("pular")
        await self.ate(lambda: len(self.texto.ditos) == 2)
        await usar("parar")
        self.assertIsNone(self.t.voz)

    async def test_botoes(self):
        await self.por("a", "b")
        await self.ate(lambda: self.t.fonte)

        def clique(acao):
            resposta = types.SimpleNamespace(send_message=mock.AsyncMock(), edit_message=mock.AsyncMock())
            return types.SimpleNamespace(type=discord.InteractionType.component, data={"custom_id": acao}, guild_id=9,
                                         user=self.eu, response=resposta)
        self.assertFalse(await self.musica.tratar_botao(clique("bounty:aceitar:1")))
        c = clique("musica:pausar")
        self.assertTrue(await self.musica.tratar_botao(c))
        self.assertTrue(self.t.pausado)
        self.assertEqual(c.response.edit_message.call_args.kwargs["view"].children[0].custom_id, "musica:continuar")
        await self.musica.tratar_botao(clique("musica:pular"))    # pular funciona pausado
        await self.ate(lambda: self.texto.ditos[-1] == "b")
        await self.musica.tratar_botao(clique("musica:parar"))
        self.assertIsNone(self.t.voz)


class TesteBot(unittest.IsolatedAsyncioTestCase):
    async def test_comandos(self):
        """O bot inteiro registra os comandos num formato que o Discord aceita."""
        with mock.patch.dict("os.environ", {"POWER_CARDS_URL": "http://x", "POWER_CARDS_KEY": "k"}):
            b = modulo_bot.BotFonterector(modulo_bot.config())
        b.publicar_comandos = mock.AsyncMock()
        b.loop = mock.Mock(create_task=lambda c: c.close())
        await b.setup_hook()
        comandos = {c.name: c.to_dict(b.arvore) for c in b.arvore.get_commands()}
        for nome in ("tocar", "pular", "pausar", "continuar", "parar", "fila", "tocando", "volume", "repetir",
                     "embaralhar", "remover", "fonterector", "sala", "online", "perfil", "saldo", "bounty"):
            self.assertIn(nome, comandos)
        self.assertEqual(comandos["tocar"]["options"][0]["name"], "musica")
        self.assertEqual(comandos["tocar"]["contexts"], [0])      # só dentro de servidor
        cru = json.dumps([comandos[n] for n in comandos])
        self.assertLess(max(len(c["description"]) for c in comandos.values()), 101)
        self.assertNotIn("…", cru)                    # o discord.py corta com … o que não foi descrito
        self.assertEqual([c["value"] for c in comandos["repetir"]["options"][0]["choices"]], ["nao", "musica", "fila"])


if __name__ == "__main__":
    unittest.main(warnings="ignore")
