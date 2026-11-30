# Pesquisa inicial: o que melhorar no Fonterector (sem trocar a stack)

Feita com o kit de `ferramentas/teste/` (prints dos 3 andares + contagem de desenhos) e lendo o código.
Base pro prompt de `docs/claude/PROMPT-MELHORIAS.md`.

## 1. Casa da Safe House: bugs encontrados

Achados nos prints e no código (`mapaCasa`, `montarAndarDeCima`, `montarTerceiroAndar`):

| # | Onde | O que acontece | Provável causa | Como corrigir |
|---|---|---|---|---|
| 1 | Piso do 2º e 3º andar | Linhas brancas cortando o chão | As tábuas são 3 planos separados (em volta do buraco da escada) com folga entre eles; aparece a laje branca embaixo | Planos encostando exatamente, ou um piso só com o recorte do buraco |
| 2 | Teto do térreo | Linha pontilhada clara atravessando o teto | Emenda entre os 3 pedaços da laje (vértices em T / faces na mesma altura) | Laje em pedaços que não se sobrepõem, ou um leve recuo; ou tampar com uma moldura |
| 3 | Janelas | De dentro da casa não existe janela, só parede lisa | As janelas são caixas coladas do lado de fora | Recortar o vão na parede (paredes em pedaços) ou pôr um "vidro" também do lado de dentro |
| 4 | 3º andar | Sem teto: o telhado vermelho fica logo acima, chapado | O telhado é um cone dupla face, sem forro | Forro (laje fina) a ~3 m e telhado por cima; ou telhado com inclinação e caibros visíveis |
| 5 | Escadas | Degraus são caixas maciças até o chão (bloco laranja enorme) | `caixa()` com altura cheia por degrau | Degraus finos + viga lateral, ou manter colisão maciça invisível e desenhar só o degrau |
| 6 | Luzes | Até ~10 luzes pontuais só na casa (mais 1 por jogador de Rezenades) | Cada luz entra no cálculo de todos os materiais; luz nova durante o jogo recompila todos os shaders (engasgo) | Limitar a 3–4 luzes fixas por mapa; brilho falso com sprite; Rezenades sem `PointLight` |
| 7 | Móveis | Vários são caixas simples (sofá, mesa, balcão); alguns enfeites flutuam alguns cm | Feito à mão, sem conferência | Kit de móveis CC0 (Kenney Furniture Kit) ou caixas com bordas/pernas; conferir apoio no chão |

Pra confirmar outros (gente presa, buracos na colisão), andar por todos os cômodos com o kit de teste e checar `bate(pos)` em grade.

## 2. Desempenho (medido no navegador de teste)

| Lugar | Desenhos por quadro | Triângulos |
|---|---|---|
| Praça | 193 | ~40 mil |
| Sala (térreo) | 80 | ~37 mil |
| 2º andar | 61 | ~33 mil |
| 3º andar | 68 | ~33 mil |

O que ainda pesa na praça: pássaros, borboletas e o Shaka (várias peças cada), copas das árvores (1 por árvore),
sprites dos postes, e os bonecos. Ideias:
- Pássaros/borboletas: `InstancedMesh` (todos num desenho só) com a batida de asa no próprio movimento.
- Copas: todas as árvores numa malha só e o balanço feito por shader simples (ou balanço só nas mais próximas).
- Sombra de mancha dos bonecos: já é barata; ok.
- Medir de novo depois de cada mudança (o kit imprime os números).

## 3. Bonecos dos amigos (rosto com foto)

Como funciona hoje: `rostoFoto(arquivo, pele, cabelo, careca)` pinta um canvas 512×256 que vira a textura de uma
esfera (a cabeça). O rosto ocupa a faixa da frente (4%–46% da largura). Victor e Rezener usam isso; o Fonterector usa a foto
num visor plano. Fotos ficam fora do git (`FOTOS` no `servidor.py`).

Melhorias possíveis:
- **Cabeça com frente achatada**: hoje é uma esfera inteira com a foto enrolada; o rosto estica nas bordas.
  Uma cabeça com a frente mais plana (ou um "disco" de rosto na frente e a esfera atrás com cabelo/pele) deixa a foto natural.
- **Recorte padrão**: rosto centralizado, olhos a ~40% da altura, queixo encostando embaixo, fundo cortado.
  Dá pra recortar automático com Python (PIL) a partir de coordenadas que eu passo olhando a foto.
- **Silhueta**: o que faz reconhecer de longe é cabelo, porte, roupa e acessório (óculos, boné, barba), não o rosto.
  Cada amigo merece um traço marcante: cabelo comprido do Fonterector, careca + barba + óculos do Rezener, etc.
- **Boneco de esqueleto**: ele já reaproveita a cabeça do boneco de caixas, então a melhoria vale pros dois.

## 4. Assets CC0 que encaixam na stack (glTF/GLB, three.js r128)

- **Quaternius**: [Universal Base Characters](https://quaternius.com/packs/universalbasecharacters.html) (corpos base, glTF, CC0)
  e [Modular Character Outfits - Fantasy](https://quaternius.com/packs/modularcharacteroutfitsfantasy.html) (roupas modulares,
  CC0, feitas pra encaixar nos corpos base). O jogo já usa a animação universal da Quaternius (UAL), então o esqueleto deve casar.
- **Kenney**: [Furniture Kit](https://kenney.nl/assets/furniture-kit) (140 móveis, CC0) pra trocar os móveis de caixa.
  Conferir no download se vem em GLB (o jogo já carrega GLB do Kenney no pátio industrial).
- **OpenGameArt**: [3D human parts pack](https://opengameart.org/content/3d-human-parts-pack) (partes de corpo CC0). Conferir a licença na página.
- Cuidado: vários pacotes de CGTrader/itch são "royalty free" pago ou CC-BY (exige crédito). Regra do projeto: só CC0
  ou licença que permita, com `License.txt` na pasta.

Técnica: fundir geometria parada (já feito em `fundirMapa`) e usar `InstancedMesh` pra coisa repetida são o caminho padrão
pra cortar desenhos por quadro no three.js
([fórum do three.js](https://discourse.threejs.org/t/what-is-the-most-efficient-way-to-render-complex-geometry/25326),
[merge com grupos](https://discourse.threejs.org/t/merge-buffer-geometries-with-multiple-materials-and-groups/5264)).
Merge com grupos de material continua sendo 1 desenho por material, então vale juntar por material (como já fazemos).

## 5. Fluxo de trabalho

O que mais causou bug até aqui: mudança que quebra uma coisa antiga sem ninguém perceber (sinuca congelada, nome de função
repetido, conflito no `docs/link.txt`). Sugestões:

1. **Teste de fumaça antes de cada PR**: `ferramentas/teste/fumaca.js` (já existe). Ir somando um teste por bug consertado.
2. **Checagem de sintaxe** do script (uma linha, está no `CONTEXTO.md`).
3. **`docs/link.txt` fora do caminho**: o `tunel.py` faz commit nele na `main` do seu PC, e isso conflita com os merges.
   Opções: o túnel commitar numa branch própria (ex.: `link`), ou o GitHub Pages ler o link de um Gist.
   Enquanto não mudar: antes de `git pull`, rode `git checkout -- docs/link.txt` se ele aparecer modificado.
4. **Uma branch por assunto** (casa, bonecos, bot) em vez de uma branch só pra tudo: PR menor, revisão mais fácil.
5. **Prints de referência**: guardar os prints do kit de cada versão boa pra comparar antes/depois.
