// Teste de fumaça: 2 jogadores na Safe House. Confere o que já quebrou antes e tira prints em ./prints.
// Rodar: (servidor_teste.py ligado)  node fumaca.js
const fs = require('fs');
const { navegador, jogador, desenhos } = require('./util');
const PRINTS = __dirname + '/prints/';
fs.mkdirSync(PRINTS, { recursive: true });
(async () => {
  const b = await navegador(), erros = [], falhas = [];
  const ok = (cond, txt) => { console.log((cond ? '  ok  ' : ' FALHA ') + txt); if (!cond) falhas.push(txt); };
  const a = await jogador(b, 'FUMACA', 'safe', erros), c = await jogador(b, 'FUMACA', null, erros);
  ok(await a.evaluate(() => mapaAtual === 'casa'), 'mapa da Safe House montado');
  // sinuca: as bolas têm que andar NA TELA (já foram congeladas por engano)
  await a.evaluate(() => { pos.set(-2, 0, -22); interagir(); yaw = -Math.PI / 2; });
  const antes = await a.evaluate(() => sinuca.bolas.map(b => b.m.position.x.toFixed(3)));
  await a.evaluate(() => { atirando = true; }); await a.waitForTimeout(1200); await a.evaluate(() => { atirando = false; });
  await a.waitForTimeout(5000);
  const depois = await a.evaluate(() => sinuca.bolas.map(b => b.m.position.x.toFixed(3)));
  ok(antes.some((v, i) => v !== depois[i]), 'bolas da sinuca andam na tela');
  await a.evaluate(() => interagir());
  // escada até o andar de cima
  await a.evaluate(() => { pos.set(-5.2, 0, -27.2); yaw = -Math.PI / 2; teclas.KeyW = true; });
  await a.waitForTimeout(2600); await a.evaluate(() => { teclas.KeyW = false; });
  ok(await a.evaluate(() => pos.y > 3.4), 'sobe a escada pro 2º andar');
  // prints de referência
  for (const [n, p, y, pt] of [['praca', [0, 0, 24], 0, 0.05], ['sala', [3, 0, -17.5], 0.9, -0.1], ['andar2', [0, 3.6, -19], 1, -0.15], ['andar3', [0, 6.8, -18.5], 0, -0.1]]) {
    await a.evaluate(([p, y, pt]) => { pos.set(...p); yaw = y; pitch = pt; vel.set(0, 0, 0); }, [p, y, pt]);
    await a.waitForTimeout(700); await a.screenshot({ path: PRINTS + n + '.png' });
    console.log('       ' + n + ':', JSON.stringify(await desenhos(a)));
  }
  ok(erros.length === 0, 'nenhum erro de página' + (erros.length ? ' (' + erros.slice(0, 3).join(' | ') + ')' : ''));
  await b.close();
  console.log(falhas.length ? '\n' + falhas.length + ' falha(s)' : '\ntudo ok');
  process.exit(falhas.length ? 1 : 0);
})();
