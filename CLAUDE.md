# Fonterector The Game

Jogo do Gabriel com os amigos. Tudo em português (código, comentários, textos do jogo).

## Como está montado

- `index.html` é o jogo inteiro: um `<script>` só, dividido em seções `// ───────── Nome ─────────`. Sem build.
- `servidor.py` só repassa mensagens. Toda regra de jogo roda no navegador.
- Quem decide um acerto é quem atirou; quem leva o tiro aplica o dano. Bots, zumbis e ondas são simulados pelo **host** (menor id da sala).
- Bots têm id negativo (-1 a -9); zumbis, -10 pra baixo.
- O PC da Safe House (mini VS Code) baixa Skulpt (Python) e Fengari (Lua) do jsDelivr só quando alguém roda código, dentro de um Worker. Java é traduzido pra JS na hora (`javaParaJs`).
- Bibliotecas (three.js, Skulpt, Fengari, SDK do Discord) vêm por `/npm/...`: o `servidor.py` busca no jsDelivr, só pacotes da lista `PACOTES_CDN`/`DEPS_SDK`. Dentro do Discord a página não pode sair do próprio endereço.
- Atividade do Discord: URL com `frame_id` liga o modo Discord (sala = instância, nome do Discord no jogo). O Client Secret fica em `discord.json` (fora do git) ou na variável `DISCORD_CLIENT_SECRET`.
- Modelos chegam depois da página. Se um não carregar, o jogo cai nas versões de caixa (`criarModeloCaixas`, `animarCaixas`, armas de caixinha), então nada quebra sem os assets.

## Testar

- Contexto completo, prompt de melhorias e pesquisa: `docs/claude/`. Kit de teste automático (2 jogadores, prints): `ferramentas/teste/` (`npm run teste`).

- `fonterector-teste` no `.claude/launch.json` sobe uma sala separada na porta 8778, pra não derrubar quem está jogando na 8777.
- O navegador de teste do app roda a poucos quadros por segundo e com animações reduzidas: teste a lógica chamando as funções pelo console, não pela sensação de jogo.

## Cuidados

- O repositório é **público**. As fotos de rosto (`victor.jpg`, `rezener.jpg`, `gabriel.jpg`, de pessoas reais) e `cloudflared/` ficam fora do git de propósito. O servidor só entrega as fotos da lista `FOTOS`.
- Modelos dos amigos em `assets/amigos/*.glb` (Fonterector robô, Rezener, Gabriel Font): texturas com rosto e corpo de gente real, então **fora do git** como as fotos. Carregam por cima do boneco de sempre e são mexidos pelo `animarCaixas` (`criarModeloAmigo`, `juntaAmigo`). Gabriel Font é a classe 8 (F: grito punk).
- A classe Fonterector só destranca pelo segredo do PC da Safe House (`SENHA_ROBO`, está no código da página). É trava de brincadeira, não segurança.
- Victor Gomes é secreto: libera no desafio do PC (`verificarDesafio`: imprimir VICTOR GOMES, com animação de binário). Kit: botão direito parry (`refletir`), Espaço na parede wall jump, X ultimate (ondas de ar, `moverOndas`).
- A Safe House tem dois andares: o chão de cima fica em y 3,6. Pontos de interação (`SH`) com `y` só pegam no andar certo.
- Moedas e itens da loja (navegador do PC) ficam no localStorage (`ganhar`, `comprar`). Trampolim leva pra praia secreta (z ~80, fora do muro) num voo roteirizado (`voo`); a pá cava o X e dá a chave que acorda o Rezener (classe 7: libera quando acorda; 3 abates seguidos sem morrer = Rezenades, campo `hd` no pacote 'p'). O Fonterector é o Gabriel robô (rosto no visor).
- Terceiro andar (y 6,8): ringue com o sparring (`passoBoxe`).
- Conquistas: lista `CONQUISTAS`, `conquistar(id)` (localStorage, +10 moedas). Boxe 2 jogadores: mensagens `t:'bx'` (`tratarBoxe`); quem leva o soco decide esquiva/defesa. O gato da praça se chama Shaka.
- Chefão (modo Defender, a cada 3 ondas) tem id -40 (`ID_CHEFE`); o tamanho de quem é grande vai no pacote 'p' (`es`) e a caixa de acerto acompanha.
- `bot.py` + `moedas.py`: moedas do Power Cards (outro repositório, `power_cards`) por tempo na call. O saldo mora no site; o bot só chama `POST /api/bot/coins` com `idempotencyKey` (`call:<id>:<AAAAMMDDHHMM>`), então repetir chamada nunca paga duas vezes. Falha de rede, 5xx e chave recusada (401) vão pra fila e tentam de novo; outros 4xx não. O limite por dia quem garante é o site (`COINS_PER_DAY`). `perfil.py`: `/perfil` e `/saldo`.
- `bounty.py`: `/bounty` (grupo de comandos) e os botões. A regra e o dinheiro ficam no Power Cards (`server/bounties.ts`); o bot só chama a API e desenha a mensagem. Botões têm custom_id `bounty:<acao>:<id>` e são tratados em `BotFonterector.on_interaction` → `tratar_botao`, por isso sobrevivem a reinício.
- `musica.py`: música na call (`/tocar` e cia). Um `Tocador` por servidor do Discord; entrar e sair da call só com a `trava` na mão. Botões têm custom_id `musica:<acao>` (`Musica.tratar_botao`). Só aceita links de `SITES` e só os extratores do YouTube/SoundCloud: o bot roda no PC de casa, não libere o extrator genérico do yt-dlp. O Discord exige voz criptografada (pacote `davey`, discord.py 2.7+): não volte a versão. Teste: `python ferramentas/teste/teste_musica.py`.
- Assets novos: só CC0 ou com licença que permita, com o `License.txt` junto na pasta.
