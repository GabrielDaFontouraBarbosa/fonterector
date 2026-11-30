# Prompt: deixar a experiência do Fonterector melhor (sem trocar a stack)

Copie tudo entre as linhas `---` e mande numa sessão nova do Claude Code, com o repositório aberto.
Anexe as fotos de referência dos amigos na mesma mensagem (uma ou mais por pessoa, de frente, rosto bem iluminado).

---

Você vai trabalhar no **Fonterector The Game** (este repositório). Antes de qualquer coisa, leia `CLAUDE.md`,
`docs/claude/CONTEXTO.md` e `docs/claude/PESQUISA-INICIAL.md`. Tudo em português (código, comentários, textos do jogo).

**Não troque a stack**: continua um `index.html` só, sem build, three.js r128, `servidor.py` (FastAPI) só repassando
mensagens. Pode adicionar assets CC0 (com `License.txt` na pasta) e arquivos de apoio, mas nada de framework, bundler ou outro motor.

**Objetivo**: o jogo ficar mais bonito, mais "redondo" e sem bugs visuais, mantendo o FPS (ou melhorando).
Trabalhe em etapas, nesta ordem. Em cada etapa: faça, teste com o kit de `ferramentas/teste/` (2 jogadores, prints),
olhe os prints você mesmo, corrija o que ficou feio, faça commit e me mostre antes/depois.

1. **Casa da Safe House sem bugs.** Percorra os 3 andares com prints (cada cômodo, escadas, sacada, telhado por dentro
   e por fora). Liste tudo que estiver errado: faces piscando (z-fighting), peças atravessando parede, móveis flutuando
   ou enterrados, buracos na colisão, lugares onde o jogador fica preso ou cai, texturas esticadas, luz estourada ou escura demais.
   Conserte tudo e mostre a lista com o antes/depois. Não mude a planta sem me perguntar.

2. **Bonecos dos amigos parecidos com eles.** Para cada personagem que é amigo meu (Victor Gomes, Rezener, Felipe Smite Lime,
   o Fonterector = eu de robô, e quem mais eu indicar), use as fotos que eu anexar como referência:
   - Recorte o rosto (de frente, centralizado, ~256×256) e salve como `<nome>.jpg` na raiz. Esses arquivos **não vão pro git**:
     adicione no `.gitignore` e na lista `FOTOS` do `servidor.py`. O jogo tem que funcionar sem eles (rosto desenhado de reserva).
   - Ajuste o corpo de cada um pela foto: altura/porte (`esc`), cor de pele, cabelo (careca, raspado, comprido, cacheado),
     barba, óculos, roupa típica, acessório marcante. Uma silhueta reconhecível de longe vale mais que detalhe de perto.
   - Melhore a geometria da cabeça pra foto encaixar sem esticar (o rosto fica na frente, cabelo/nuca atrás) e funcione
     tanto no boneco de caixas quanto no de esqueleto.
   - Mostre um print de cada um na vitrine do loadout, de frente e de lado.

3. **Modelos e geometria em geral.** Melhore o que mais aparece na tela, sem estourar desenhos por quadro:
   mãos e armas em primeira pessoa, bonecos (articulações, proporção, sombra), móveis da casa, árvores, praia.
   Use `fundirGrupo`/`fundirMapa` e InstancedMesh pra manter poucos desenhos. Se valer a pena, proponha assets CC0
   (Kenney, Quaternius) e me pergunte antes de baixar.

4. **Desempenho.** Meça desenhos por quadro e triângulos (renderer.info) na praça, dentro da casa e no pátio industrial,
   antes e depois. Evite criar luz durante o jogo (recompila tudo e engasga): troque por luzes fixas reaproveitadas.

5. **Fluxo de trabalho.** Proponha (e faça o que for simples) melhorias no jeito de trabalhar neste projeto:
   testes automáticos com o kit de teste, um script único que roda os testes principais, checagem de sintaxe,
   e qualquer coisa que diminua bug que volta.

Regras:
- Nunca faça commit das fotos nem do `discord.json`.
- Classe nova vai no fim de `PERSONAGENS`. Peça que se mexe no mapa precisa de `userData.mexe = true`.
- Se algo for gosto pessoal (cor, estilo, nome), pergunte em vez de decidir sozinho.
- No fim, abra um PR com o resumo e os prints.

---

## Dicas pra mandar as fotos

- 1 a 3 fotos por amigo, de frente, sem óculos escuros, rosto ocupando boa parte da imagem.
- Diga quem é quem ("o careca de óculos é o Rezener").
- Se quiser, mande também uma foto de corpo inteiro pra roupa e altura.
