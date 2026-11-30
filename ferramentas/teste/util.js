// Ajudantes pros testes: abre um jogador já dentro de uma sala e com o boneco nascido.
const { chromium } = require('playwright');
const URL_JOGO = process.env.URL_JOGO || 'http://127.0.0.1:8778/';

async function navegador() {
  const opcoes = { args: ['--use-gl=swiftshader', '--enable-unsafe-swiftshader'] };
  if (process.env.CHROMIUM) opcoes.executablePath = process.env.CHROMIUM;
  try { return await chromium.launch(opcoes); }
  catch (e) {                                // versão do Playwright sem o navegador baixado: tenta o Chromium da máquina
    const reserva = ['/opt/pw-browsers/chromium', '/usr/bin/chromium', '/usr/bin/google-chrome'].find(c => require('fs').existsSync(c));
    if (!reserva) throw e;
    return chromium.launch({ ...opcoes, executablePath: reserva, args: [...opcoes.args, '--headless', '--no-sandbox'] });
  }
}
// abre um jogador; erros de página vão pra lista `erros`
async function jogador(b, sala, modo, erros, { limpar = true, largura = 1100, altura = 680 } = {}) {
  const p = await b.newPage({ viewport: { width: largura, height: altura } });
  p.on('pageerror', e => erros.push(String(e)));
  p.on('console', m => { if (m.type() === 'error' && !m.text().includes('404')) erros.push(m.text()); });
  await p.goto(URL_JOGO);
  await p.waitForFunction(() => typeof entrar === 'function');
  await p.evaluate(([s, m, l]) => { if (l) localStorage.clear(); entrar(); entrarNaSala(s, m); }, [sala, modo, limpar]);
  await p.waitForFunction(() => meuId > 0 && eu);
  await p.evaluate(() => $('jogar').click());
  await p.waitForTimeout(1200);
  return p;
}
// desenhos por quadro e triângulos da cena principal agora
const desenhos = p => p.evaluate(() => {
  renderer.info.autoReset = false; renderer.info.reset(); renderer.render(cena, camera);
  const r = { desenhos: renderer.info.render.calls, triangulos: renderer.info.render.triangles };
  renderer.info.autoReset = true; return r;
});
module.exports = { navegador, jogador, desenhos };
