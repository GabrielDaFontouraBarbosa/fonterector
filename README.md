# Fonterector The Game

![Partida no modo Arcade contra bots](docs/demo.gif)

Jogo de tiro em primeira pessoa, multiplayer, que roda no navegador. Low poly, até 5 jogadores por sala.

**Ato 5 — Victor Gomes morre de novo.**

## Rodar

```bash
pip install -r requirements.txt
python servidor.py
```

Abre em `http://localhost:8777`. Na mesma rede Wi‑Fi, os outros entram pelo IP que o servidor imprime.

### Jogar com quem está longe

Precisa do [cloudflared](https://github.com/cloudflare/cloudflared/releases/latest) (`cloudflared-windows-amd64.exe`) salvo como `cloudflared/cloudflared.exe`. Com o servidor rodando, em outro terminal:

```bash
python tunel.py
```

**Link fixo pros amigos: https://gabrieldafontourabarbosa.github.io/fonterector/**

O túnel ganha um endereço novo toda vez que reconecta. O `tunel.py` grava o endereço atual em `docs/link.txt` e manda pro GitHub; a página do link fixo lê esse arquivo e redireciona. Leva até um minuto pra atualizar depois que o túnel sobe.

## Modos

- **Arcade** — todos contra todos, primeiro a 10 abates vence. `B` / `N` chamam e tiram bots.
- **Defender o Fonterector** — todos juntos contra ondas de zumbis que atacam o obelisco do centro.
- **Safe House** — lobby: casa, praça com fonte, árvores. Sem dano, pra ficar de boa.

Criar sala gera um link `?sala=XXXX`; quem abrir esse link cai na mesma partida.

## Classes

| Classe | Vida | Arma | Skill (`F`) |
|---|---|---|---|
| Brutus | 150 | primária + secundária | Escudo: 60% menos dano por 4 s |
| Recruta | 100 | primária + secundária | Adrenalina: cura 60 e corre mais |
| Sombra | 75 | primária + secundária | Salto sombrio: teleporta 9 m |
| Victor Gomes | 110 | katana em combo de 3, com dash | Corte giratório |
| Fonterector 🔒 | 140 | mísseis teleguiados (senha no loadout) | Salva de 5 mísseis |
| Felipe Smite Lime | 115 | raio em cadeia (Zeus) | Fúria de Zeus: chuva de raios |

## Controles

`WASD` anda · `Shift` corre · `Espaço` pula · `C` agacha · clique atira · botão direito mira · `R` recarrega · `F` skill · `C` correndo desliza · `1` `2` `Q` troca de arma · `L` loadout · `Esc` menu · `T` `G` `H` emotes

## Arquivos

- `index.html` — o jogo inteiro (three.js r128 via CDN)
- `servidor.py` — servidor FastAPI: entrega a página e repassa as mensagens entre os jogadores de cada sala
- `assets/` — modelos 3D CC0 (licenças em cada pasta) e `assets/amigo/PulseRifle.glb`, feito por um amigo do Gabriel
- `tunel.py` e `docs/` — túnel público e a página do link fixo
- `victor.jpg` — opcional, fora do git: foto pintada na cabeça do Victor Gomes. Sem ela aparece um rosto desenhado.

## Créditos

- Armas: [Ultimate Gun Pack](https://opengameart.org/content/low-poly-guns-pack), Quaternius (CC0)
- Boneco e animações: [Universal Animation Library](https://quaternius.com/packs/universalanimationlibrary.html), Quaternius (CC0)
- Cenário: [City Kit Industrial](https://kenney.nl/assets/city-kit-industrial), Kenney (CC0)
- Míssil: [Blaster Kit](https://kenney.nl/assets/blaster-kit), Kenney (CC0)

## Bot do Discord

O bot toca música na call, dá o link do jogo e cuida das moedas do Power Cards.

### Música

Entra numa call e usa `/tocar`:

| Comando | O que faz |
|---|---|
| `/tocar musica` | procura no YouTube pelo nome, ou aceita link do YouTube e do SoundCloud (playlist: as 50 primeiras) |
| `/pular` `/pausar` `/continuar` `/parar` | controlam a música (a mensagem "Tocando agora" tem os botões) |
| `/fila` `/tocando` | mostram o que vem depois e o que toca agora |
| `/volume` `/repetir` `/embaralhar` `/remover` | mexem no volume e na fila |

Só quem está na mesma call mexe na música. O bot sai sozinho depois de 5 min sem música ou 1 min sem ninguém na call.
Enquanto toca, o status dele mostra a música.

- **Instalar ou atualizar**: `pip install -r requirements.txt`. Já vem tudo, até o ffmpeg. Precisa de Python 3.11 ou mais novo.
- **Permissões**: o cargo do bot precisa de `Conectar` e `Falar` (Configurações do servidor → Cargos).
- **O YouTube parou de tocar?** Ele muda sempre e o yt-dlp corrige rápido: `pip install -U "yt-dlp[default,deno]"` e reinicie o bot.
- Opcional no `discord.json`: `"volume_musica": 50` (volume ao ligar, de 0 a 100).
- O YouTube não permite bots nos termos dele. Use só entre amigos, não como bot público.

Se faltar alguma biblioteca, o bot avisa ao ligar e o resto funciona igual. Código em `musica.py`;
teste sem Discord: `python ferramentas/teste/teste_musica.py`.

### Jogo e instalação

O `bot.py` responde `/fonterector` (link pra jogar e quem está online), `/sala CODIGO` (link direto pra sala) e `/online`.
Ele também avisa num canal quando o túnel sobe com endereço novo e quando a primeira pessoa entra, e o status dele mostra
"Fonterector · N online". Roda no mesmo PC do servidor, sem precisar de endereço público.

1. **Developer Portal** (o mesmo app da Atividade) → **Bot** → **Reset Token**. Copie o token (não mande pra ninguém).
2. **OAuth2 → URL Generator**: marque `bot` e `applications.commands`; em permissões do bot, `Send Messages`, `Embed Links`,
   `View Channels`, `Connect` e `Speak`. Abra a URL gerada e adicione o bot no seu servidor.
3. No Discord, ative o Modo Desenvolvedor (Configurações → Avançado), clique com o botão direito no canal dos avisos → **Copiar ID**.
4. No `discord.json` (fora do git), acrescente:
   ```json
   { "bot_token": "COLE_O_TOKEN", "canal_id": 123456789012345678 }
   ```
   (junto com o `client_id`/`client_secret` que já estavam lá)
5. `pip install -r requirements.txt` e, com o `servidor.py` e o `tunel.py` rodando: `python bot.py`.

Os comandos de barra podem levar alguns minutos pra aparecer no Discord na primeira vez.

### Moedas do Power Cards

O bot dá moedas do [Power Cards](https://github.com/GabrielDaFontouraBarbosa/power_cards) (o site dos pacotes de cartas)
por tempo na call: **10 moedas a cada 10 min**, até 200 por dia. Conta quem está numa call com pelo menos mais uma pessoa,
sem estar surdo nem no canal de AFK (microfone mutado conta). `/perfil` (ou `/saldo`) mostra as moedas, os pacotes
do dia e as cartas de alguém (`perfil.py`). O saldo e o limite do dia ficam no site; o bot só avisa quanto dar (`moedas.py`).

Pra ligar, acrescente no `discord.json`:
```json
{ "power_cards_url": "https://SEU-POWER-CARDS.onrender.com", "power_cards_key": "A_MESMA_BOT_API_KEY_DO_SITE" }
```
Opcionais: `"moedas_por_bloco": 10`, `"bloco_min": 10`, `"limite_diario": 200` (0 = sem limite; o site tem o próprio, `COINS_PER_DAY`, e vale o menor).
Ao ligar, o bot diz se o site aceitou a chave. Se disser que recusou, copie a do `discord.json` pro `BOT_API_KEY` do site.
Sem `power_cards_url`/`power_cards_key` o resto do bot funciona igual, só sem moedas.
Se o site estiver dormindo, os pagamentos ficam numa fila e saem quando ele voltar, sem pagar ninguém duas vezes.
Reiniciar o bot perde só os minutos ainda não fechados num bloco de 10.

### Bounties

Alguém oferece moedas por um favor (jogar junto, ajudar num trabalho, o que for) e outro membro aceita.
Liga junto com as moedas: se `power_cards_url`/`power_cards_key` estão no `discord.json`, o `/bounty` aparece.

- `/bounty criar titulo recompensa descricao` → as moedas saem da sua conta na hora e ficam guardadas.
  Aparece uma mensagem com os botões.
- **Aceitar**: qualquer um menos quem criou. **Cancelar**: só quem criou, enquanto ninguém aceitou (moedas voltam).
- **Concluir**: quem criou confirma que foi feito e a recompensa vai pra quem fez.
- **Desistir**: quem aceitou larga, e o bounty volta a ficar aberto.
- **Abrir disputa**: se der ruim, qualquer um dos dois abre; um admin decide no site do Power Cards (`/admin` → Bounties).
- `/bounty lista` (abertos e em andamento), `/bounty meus`, `/bounty ver numero` (mostra de novo com os botões).

Opcional: `"canal_bounty_id": 123...` no `discord.json` faz todos os bounties serem postados num canal só (tipo um mural).
Os botões continuam funcionando depois que o bot reinicia. Código em `bounty.py`.
