# Fonterector — contexto pra quem vai mexer (Claude ou gente)

Leia junto com o `CLAUDE.md` da raiz (regras curtas). Aqui está o mapa mais completo.

## O que é

Jogo de tiro 3D no navegador, feito pro Gabriel jogar com os amigos. Tudo em português (código,
comentários, textos). Os personagens são os próprios amigos: Victor Gomes, Felipe Smite Lime,
Rezener e o Fonterector (o Gabriel em versão robô).

## Stack (não trocar)

- `index.html`: o jogo inteiro, um `<script>` só (~6 mil linhas), sem build, sem framework.
- three.js **r128** (+ GLTFLoader, OBJLoader/MTLLoader, SkeletonUtils dos `examples/js`).
  Vem por `/npm/three@0.128.0/...`.
- `servidor.py`: FastAPI + uvicorn. Só repassa mensagens de WebSocket entre os jogadores da mesma sala,
  serve as fotos de rosto e repassa as bibliotecas do jsDelivr (só pacotes da lista `PACOTES_CDN`/`DEPS_SDK`).
- `tunel.py`: túnel Cloudflare rápido (endereço muda a cada reconexão) + grava `docs/link.txt`,
  que a página do GitHub Pages usa pra redirecionar.
- Sons são sintetizados (WebAudio). Texturas são desenhadas em canvas. Modelos `.glb`/`.obj` em `assets/` (CC0).

## Mapa do `index.html` (seções `// ───────── Nome ─────────`, na ordem)

| Seção | O que tem |
|---|---|
| Ajustes | `PERSONAGENS` (classes, índice importa!), `ARMAS`, constantes de física |
| Cena | renderer, céu em shader, `CLIMAS`, materiais compartilhados `M(cor)`, `caixa()`/`enfeite()`, `montarMapa` (congela e funde o mapa) |
| Fase: pátio industrial | mapa do arcade/defender |
| Texturas e fusão do mapa | texturas procedurais, `fundirMapa` (funde peças paradas por material), `fundirGrupo` (cor no vértice) |
| Safe House | `SH` (pontos de interação, com `y` por andar), `mapaCasa` (3 andares) |
| Bonecos low-poly | `criarModeloCaixas` (corpo de caixas, cabeças com foto), `animarCaixas` |
| Boneco com esqueleto | modelo Quaternius UAL, `animar` (mistura clipes pernas/braços) |
| Arma em primeira pessoa | `montarVM`, `maoVM`, `poseVM` (recarga em etapas, balanço) |
| Estado / Título e loadout / Rede / Controles / Física / Armas / Katana / Skills / Bots / Salas / Menu / Modos | o núcleo do jogo |
| Defender o Fonterector | ondas de zumbis (host), chefão (id -40) |
| Efeitos | rastros, faíscas, explosões, mísseis, raios |
| Safe House: cama, sinuca, dardos, dados e o baseado | atividades (`atividade`), `entrarAtividade`/`sairAtividade` |
| Safe House com vida | grama/flores instanciadas, nuvens, pássaros, Shaka (gato), chafariz, TV |
| Fonterector Code | PC do quarto: editor, Worker (Skulpt/Fengari/Java→JS), loja, desafios, segredos |
| Segredo (ovo) / Raio / Power-ups / Chefão / Andar de cima / Bolar / Victor / Desafio / Moedas / Praia / Rezener / Terceiro andar / Conquistas / Boxe 2J / Rezenades | conteúdo, um sistema por seção |
| Loop | `quadro()`: física → atividades → rede → câmera → render |

## Regras de rede (o que mais quebra)

- Cada jogador manda `t:'p'` 20x/s com a posição e o estado. Campos extras: `em` (emote/pose: 4 deitado, 5 guarda de boxe),
  `es` (tamanho), `hd` (Rezenades), `ov` (ovo aberto), `rz` (Rezener acordado), `n` (nome do Discord).
- **Quem atira decide o acerto; quem leva aplica o dano** (`ferir` → `t:'hit'`). Bots, zumbis, chefão e ondas: só o **host** (menor id) simula.
- Os outros jogadores são desenhados 100 ms no passado (`interpolarRemoto`).
- Mensagens: `p, hit, morri, tiro, missil, boom, raio, fx (k: nevoa|giro|furia|pisao|parry|onda|rezenades), skill, sinuca, dardo, dardos, dado, fumou, ovo, reze, bx, chefe, querchefe, querbot, quermodo, modo, reiniciar, basecaiu`.
- O servidor descarta mensagem > 2000 caracteres.

## Armadilhas já pisadas (não repetir)

1. **Peça que se mexe precisa de `userData.mexe = true`** antes do fim de `montarMapa`, senão é congelada e fundida
   (foi assim que a sinuca "parou").
2. `fundirMapa` pula material com `vertexColors`, `map` ou `transparent`. Material compartilhado `M(cor)`: nunca mude a cor dele
   (o chão tem material próprio por isso).
3. **Índice de `PERSONAGENS` é usado em vários lugares** (skills, save, `escolha.c === 6`). Classe nova vai **no fim** da lista.
4. Função com nome repetido sobrescreve a outra sem erro (`animarFogo` quebrou o título). Procure o nome antes de criar.
5. `let`/`const` declarados mais pra baixo não podem ser usados por código que roda **durante** o carregamento
   (`montarMapa('industrial')` roda cedo). Use dentro de funções chamadas depois.
6. Ponto de luz criado durante o jogo faz o three.js recompilar todos os materiais (engasgo). Prefira luz que já existe e só mude a intensidade.
7. Fotos de rosto (`victor.jpg`, `rezener.jpg`, `gabriel.jpg`) **nunca vão pro git** (repositório público). O jogo funciona sem elas.

## Como testar (sem jogo real)

Kit em `ferramentas/teste/` (ver o README de lá): sobe um servidor de teste na porta 8778 que serve as bibliotecas de uma cópia
local (o CDN pode estar bloqueado), e scripts Playwright abrem 2 jogadores, chamam funções pelo console e tiram prints.
O navegador de teste roda a poucos FPS: teste lógica, não sensação.

Checagem rápida de sintaxe do script:

```bash
python3 -c "import re;s=open('index.html').read();open('/tmp/jogo.js','w').write(re.findall(r'<script>(.*?)</script>',s,re.S)[-1])" && node --check /tmp/jogo.js
```
