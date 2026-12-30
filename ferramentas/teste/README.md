# Kit de teste do Fonterector

Testa o jogo num navegador automático (Playwright), com 2 jogadores na mesma sala, sem depender do CDN.

```bash
cd ferramentas/teste
npm install            # three, skulpt, fengari e playwright
npx playwright install chromium   # só na primeira vez (no PC); na nuvem já vem instalado
```

Num terminal, o servidor de teste (porta 8778, não atrapalha quem joga na 8777):

```bash
python ferramentas/teste/servidor_teste.py
```

Em outro, o teste de fumaça:

```bash
cd ferramentas/teste && npm run teste
```

Ele confere o que já quebrou antes (sinuca congelada, escada, erros de página), imprime desenhos por quadro
de cada cômodo e salva prints em `ferramentas/teste/prints/` (fora do git).

A música do bot tem teste próprio, sem Discord e sem internet (precisa do `requirements.txt` instalado):

```bash
python ferramentas/teste/teste_musica.py
```

Pra testes novos, use `util.js` (`jogador(b, sala, modo, erros)` abre um jogador já nascido).
O navegador de teste roda a poucos FPS: teste a lógica chamando funções do jogo pelo console.
Se o Chromium estiver em outro lugar, passe `CHROMIUM=/caminho/do/chrome`.
