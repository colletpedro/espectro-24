# Reclassificação dos 19 N pela regra do gate (PROPOSTA; o dono confirma)

Regra (2026-12-01, `docs/LEITURA_TRAMA.md`):
- **REPROVA (N):** spoiler concreto pela régua; frase quebrada ou trecho em outra língua ou alfabeto; condição invertida
  que o código não conseguiu corrigir; afirmação falsa sobre o filme.
- **RESSALVA (S):** acento ou palavra errada isolada; condição fraca, mas compreensível; imprecisão menor; voz um pouco
  própria.

Base: as suas justificativas (CSVs da rodada da API, `RESSALVAS_LEITURA.md`) e as 12 respostas da régua. O texto dos
filmes é o que você já leu; nada foi regerado. Spoiler que você não rejulgou eu classifiquei pela régua nova, e marquei
**(borda)** onde a decisão é sua de fato.

Preencha a última coluna com `S` (confirmo a proposta) ou `N` (não confirmo). Só os confirmados como S são publicados.

**Voto do dono (2026-12-02, no chat; a última coluna diz se o filme publica):** 11 S e 8 N. Diverge da proposta em 5 filmes, que passam a S: dallas-buyers-club, conclave, poor-things-2023, rango e vertigo. Eu apontei que vertigo (trechos 8–10 julgados NÃO PODE) e conclave e poor-things-2023 (condição invertida, REPROVA pela regra) contrariam a própria régua; o dono respondeu "confirmo o que eu falei". Publicados no commit `6ae3df6` (repositório principal).

| # | Filme | Proposta | Motivo (uma frase) | Trecho decisivo | voto do dono (2026-12-02): publica? |
|---|---|---|---|---|---|
| 1 | 1917 | **S** | imprecisão menor e atribuída ao grupo de reviews, não afirmação do site **(borda: pode ler como afirmação falsa)** | medianas: "a câmera em primeira pessoa fazem lembrar um jogo eletrônico" | **S** |
| 2 | dallas-buyers-club | **N** | spoiler concreto: diz o resultado do arco (vira herói da comunidade) | negativas: "passa por uma jornada de redenção e se torna herói da comunidade" | **S** |
| 3 | conclave | **N** | condição invertida que o código não corrigiu | NEG-D: "aceita belos contrastes e boa ambientação, mesmo que o ritmo não os justifique" | **S** |
| 4 | harry-potter-and-the-deathly-hallows-part-1 | **N** | spoiler concreto (você julgou NÃO PODE: trechos 1 e 2) | positivas: "Impacto emocional do sacrifício de Dobby" | N |
| 5 | how-to-train-your-dragon | **N** | spoiler concreto (você julgou NÃO PODE: trechos 5 e 6) | negativas: "esconde um segredo e depois é descoberto" | N |
| 6 | kill-bill-vol-2 | **S** | o confronto é citado para comentar a cena, como a dança (trecho 3, PODE); "annoyingly" é uma palavra isolada **(borda: palavra em outra língua)** | positivas: "com destaque para o confronto entre a Noiva e Elle"; medianas: "annoyingly falante" | **S** |
| 7 | poor-things-2023 | **N** | condição invertida que o código não corrigiu | NEG-F: "tolera ressalvas ao filme mas se atrai pelo esmero visual" | **S** |
| 8 | project-x-2012 | **N** | spoiler concreto (o desfecho: ficam sem punição) e condição invertida | negativas: "os atos destrutivos ficam sem punição real"; NEG-E: "aceita câmera na mão" | N |
| 9 | punch-drunk-love | **N** | condição invertida (o arco "aceitação do amor" é abstrato e passaria) | NEG-C: "tolera música dissonante e alta que causa incômodo" | N |
| 10 | rango | **N** | spoiler concreto: estado final do arco, mesmo padrão do dallas **(borda: "jornada de transformação" pode)** | positivas: "passa de mentiroso e covarde a herói verdadeiro" | **S** |
| 11 | saving-private-ryan | **N** | frase quebrada | NEG-B: "evite se a mensagem anti-guerra soa contraditória…" (lê "Talvez evite se você evite se…") | N |
| 12 | snatch | **S** | imprecisão menor no elogio; quantidade residual não pesou para você | POS-A: "um papel cômico e difícil de Brad Pitt" | **S** |
| 13 | spider-man-into-the-spider-verse | **S** | voz própria e condição circular, ambas compreensíveis **(borda: "O filme é muito superestimado" é voz própria forte)** | negativas: "O filme é muito superestimado e não corresponde ao hype" | **S** |
| 14 | the-big-lebowski | **S** | condição fraca, mas compreensível | NEG-A: "não riu com piadas forçadas e repetitivas" | **S** |
| 15 | toy-story-3 | **N** | condição invertida; e spoiler (o vilão é uma revelação do filme) | NEG-F: "tolera um desfecho emocionante"; positivas: "Vilão marcante (Lotso)" | N |
| 16 | vertigo | **N** | spoiler concreto (você julgou NÃO PODE: trechos 8, 9 e 10) | positivas: "Kim Novak, que impressiona em papéis distintos" | **S** |
| 17 | moneyball | **S** | grafia errada de um nome, isolada | medianas: "Phillip Seymour Hoffman" | **S** |
| 18 | scarface-1983 | **N** | spoiler concreto: o desfecho do protagonista | positivas: "de imigrante a poderoso criminoso e sua queda inevitável" | N |
| 19 | the-dark-knight | **N** | spoiler concreto: o destino de um personagem | positivas: "a queda de Harvey Dent" | N |

**Resumo da proposta:** 6 S (1917, kill-bill-vol-2, snatch, spider-man-into-the-spider-verse, the-big-lebowski,
moneyball) e 13 N.

**Comparação com a sua "leitura comum":** ela passava 9 filmes. A proposta mantém 6 deles e reprova 3:
conclave, poor-things-2023 e saving-private-ryan, porque condição invertida e frase quebrada agora são REPROVA.

**O que acontece depois (PROPOSTO, conforme o pedido):**
- Os S confirmados são publicados num commit só.
- Antes disso, eu verifico que os validadores aceitam o bullet do snatch com quantidade residual. Se não aceitarem, eu
  aviso e não publico, sem afrouxar nada.
- Os N vão para a correção na origem e para a regeração.
