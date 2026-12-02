# Ressalvas da leitura do dono — C22 (insumo para a próxima rodada de treino ou de guarda)

Registro, por filme e bucket, dos defeitos que o dono apontou na leitura (e dos que os validadores acharam depois).
**Não muda nada publicado**: o texto não é editado. Categorias: `ortografia/acento`, `condição mal orientada`,
`spoiler leve de arco`, `script não latino`, `condição quebrada` (sintaxe), `spoiler de arco/desfecho`, `número no briefing`.
Etiquetas: **MEDIDO** (lido no `resultado`/`final`), **DO DONO** (apontado na leitura), **PROPOSTO**.

## Lote 1 — S com ressalva (publicados ou retidos; a ressalva não barra a publicação)

| Filme | Onde | Defeito | Categoria | Origem |
|---|---|---|---|---|
| a-fistful-of-dollars | negativas, tema "Uso de dublagem como crítica de plagio" | "plagio" sem acento | ortografia/acento | DO DONO |
| a-fistful-of-dollars | medianas, exemplo de "Trilha sonora e score de Ennio Morricone" | "iconica" sem acento | ortografia/acento | MEDIDO (tradução) |
| a-fistful-of-dollars | medianas, exemplo de "Roteiro fraco e trama confusa" | "convolvida" (palavra inexistente) | ortografia/acento | MEDIDO (tradução) |
| aladdin-2019 | medianas, tema "Atuação de Will Smith como Genio" (e o exemplo de positivas "Atuações e elenco") | "Genio" sem acento | ortografia/acento | DO DONO |
| aladdin-2019 | `talvez_evite` NEG-B: "tolera atuações elogiadas de forma limitada, embora o Gênio divirta" | expressa tolerância, não motivo para evitar | condição mal orientada | DO DONO |
| aladdin-2019 | `talvez_evite` NEG-F: "aceita uma superprodução desnecessária, mesmo reconhecendo elementos bons" | expressa aceitação, não motivo para evitar | condição mal orientada | DO DONO |
| green-book | negativas, tema "Stereótipo do resgatador branco" | "Stereótipo" (grafia mista inglês/português; o correto é "Estereótipo") | ortografia/acento | DO DONO |
| green-book | negativas, tema "Atuação doator branco é caricatura" | "doator" (palavras coladas) | ortografia/acento | DO DONO |
| green-book | positivas, exemplos de "Roteiro e desenvolvimento de personagens" e "Amizade entre personagens de origens diferentes"; `vale_a_pena` POS-B e POS-D; negativas, exemplo de "Stereótipo do resgatador branco" | arco/desfecho do motorista revelado (a mudança do motorista diante dos próprios preconceitos) | spoiler leve de arco | DO DONO (localização MEDIDA por busca de "preconceitos"/"motorista"; o dono pode corrigir) |

### Retido por teste, não por leitura
- **a-fistful-of-dollars (S)** não foi publicado: o exemplo de negativas "Ritmo lento e duração excessiva" diz "a duração de 100 minutos",
  e o briefing das condições carrega "100"; `test_briefing_nao_tem_algarismo_proibido_em_nenhum_filme` reprova (`['100']`).
  Categoria: `número no briefing`. **PROPOSTO:** o dono decide entre uma exceção estreita para duração em minutos (como as de ano em nome de
  tema e de idade de personagem) ou reescrever fora do texto publicado (regeração do bucket). Nada foi editado; o teste não foi afrouxado.

## Lote 1 — N (vão para a repescagem)

| Filme | Onde | Defeito | Categoria |
|---|---|---|---|
| 1917 | medianas, exemplo de "Atuações e desenvolvimento de personagens" | nome do ator escrito em caracteres chineses ("裘德·洛" no lugar de "Jude Law") | script não latino |
| conclave | `talvez_evite` NEG-D: "se belos contrastes e boa ambientação não bastam para justificar o ritmo" | frase quebrada ("se você se belos contrastes…"); nasce do exemplo de negativas "Fotografia e estilo visuais" | condição quebrada |
| dallas-buyers-club | positivas, exemplo de "Arco de personagem e desenvolvimento emocional" ("se transforma e aprofunda sua empatia") e `vale_a_pena` POS-C | arco do protagonista revelado | spoiler de arco |
| dallas-buyers-club | negativas, exemplo de "Tomada de poder e narrativa do resgatador branco" ("salva a comunidade LGBTQ+") e `talvez_evite` NEG-A | desfecho/papel do protagonista revelado | spoiler de arco |

## Padrões que a próxima rodada pode atacar (PROPOSTO)
1. **Acento e palavras coladas em títulos de tema** (4 dos 5 filmes de ressalva): o validador de ortografia (hunspell pt-BR) destaca
   as palavras desconhecidas no documento de leitura; não reprova.
2. **Script não latino em campo em português**: o validador reprova o bucket (não edita). 1 ocorrência nos 35 filmes (1917).
3. **Condição que expressa tolerância** (aladdin-2019 NEG-B/NEG-F): o reforço de regeração da condição pode citar "o motivo para evitar".
4. **Spoiler de arco** (green-book, dallas-buyers-club): critério do `LEITURA_TRAMA.md` já está no topo dos documentos de leitura.

## Rodada da API (2026-12-01) — repescagem, lotes 2, 3 e 4

Síntese pela API (DeepSeek V4.1 Flash, Featherless), exceto `conclave` (síntese local, só NEG-D regerada). Condições sempre
do DeepSeek. Votação do dono: **4 S, 19 N** de 23. Respostas em `docs/arquivo-de-estudos/finetune-c22/leitura_api_c22_*_respostas.csv`.

### S com ressalva (publicados)

| Filme | Onde | Defeito | Categoria |
|---|---|---|---|
| men-in-black | `talvez_evite` NEG-C; negativas | crítica à presença de Will Smith vira "carisma considerado decadente" do protagonista; repetição "espectadores reconhecem…, mas espectadores sentem" | perda de precisão; redação |
| the-good-the-bad-and-the-ugly | bullet "Personagens antipáticos, difíceis de torcer" | construção truncada ("por quem é difícil torcer") | redação |
| the-pursuit-of-happyness | `vale_a_pena` POS-F | exige posição prévia sobre a leitura meritocrática; abstrata como recomendação | condição pouco útil |
| transformers | positivas, "Homenagem a Peter Cullen"; condições | tema ajuda pouco na decisão; o elogio aos efeitos visuais ficou fora das condições positivas | seleção de tema |

### N (fora desta rodada; texto não editado)

| Filme | Defeito apontado pelo dono | Categoria |
|---|---|---|
| 1917 | "câmera em primeira pessoa" apresenta impressão (videogame) como descrição técnica | imprecisão factual |
| dallas-buyers-club | protagonista se redime e vira herói da comunidade (negativas, POS-B); NEG-A "despreza o filme e o elenco" | spoiler de arco; condição que pressupõe opinião |
| conclave | NEG-D regerada invertida ("aceita…, mesmo que…"); "filme… perde o interesse"; "elenco comatose" | condição mal orientada; redação; resíduo de tradução |
| harry-potter-and-the-deathly-hallows-part-1 | sacrifício de Dobby; a dança de Harry e Hermione na tenda | spoiler de trama |
| how-to-train-your-dragon | o segredo é descoberto; personagem feminina reduzida a interesse amoroso na segunda metade | spoiler de trama |
| kill-bill-vol-2 | confronto entre a Noiva e Elle; "annoyingly falante" | spoiler leve; resíduo de tradução |
| poor-things-2023 | NEG-F invertida | condição mal orientada |
| project-x-2012 | ausência de punição real; NEG-E "aceita câmera na mão" | spoiler de desfecho; condição mal orientada |
| punch-drunk-love | "tolera música dissonante"; "funcione como ansiedade", "outras aspectos", "o estados emocionais"; aceitação do amor antecipada | condição mal orientada; concordância; spoiler leve |
| rango | arco completo (de mentiroso e covarde a herói); "deconstrução" em título | spoiler de arco; ortografia |
| saving-private-ryan | NEG-B quebrada ("Talvez evite se você evite se…"); "anti-guerra" | condição quebrada; ortografia |
| snatch | POS-A muda "difícil de entender" para "papel difícil" | perda de precisão |
| spider-man-into-the-spider-verse | negativas em voz própria ("o filme é muito superestimado"); NEG-E circular | neutralidade; condição circular |
| the-big-lebowski | NEG-A "não riu" pressupõe sessão anterior | condição mal formulada |
| toy-story-3 | identidade de Lotso, a fuga e a despedida; NEG-F "tolera um desfecho emocionante" | spoiler de trama; condição mal orientada |
| vertigo | destruição do protagonista; pista sobre Kim Novak; ele molda a mulher às fantasias (negativas e NEG-D) | spoiler de trama |
| moneyball | "Phillip Seymour Hoffman" (grafia do nome) em título e corpo | nome próprio errado em título |
| scarface-1983 | ascensão e queda de Tony; título "Relação incestuosa" afirma mais que o comentário | spoiler de arco; título exagerado |
| the-dark-knight | queda de Harvey Dent; POS-C troca "sacrifício pessoal em prol do bem coletivo" por "sacrifício coletivo" | spoiler de arco; perda de precisão |

**Cenário de leitura comum (DO DONO, não aplicado):** se o critério fosse o de um leitor comum, 9 dos 19 N passariam com
ressalva (1917, conclave, kill-bill-vol-2, poor-things-2023, saving-private-ryan, snatch, spider-man-into-the-spider-verse,
the-big-lebowski, moneyball): 13 S e 10 N. Publicado só o voto original (4 S).

### Padrões (MEDIDO por contagem nesta tabela; PROPOSTO como alvo)
1. **Spoiler de trama ou arco na síntese da API:** 10 dos 19 N (dallas, harry-potter, how-to-train, kill-bill, project-x,
   rango, toy-story-3, vertigo, scarface, the-dark-knight; kill-bill leve). Trocar a síntese local pela API **não** resolveu
   o spoiler: é o defeito dominante da rodada.
2. **Condição invertida em "Talvez evite" (tolerância/aceitação em vez de motivo):** 5 filmes (conclave, poor-things,
   project-x, punch-drunk-love, toy-story-3), além de aladdin-2019 no lote 1. Vem do estágio de condições (DeepSeek),
   não da síntese. Candidato a validador mecânico: verbo inicial `aceita`/`tolera`/`releva` no lado `talvez_evite`
   (medir contra rótulo manual antes de implementar).
3. **Perda de precisão ao resumir** (men-in-black, snatch, the-dark-knight) e **resíduo de tradução** (annoyingly,
   comatose).

## Gate revisado (2026-12-02) — 11 dos 19 N publicados pelo voto do dono

Regra: `docs/LEITURA_TRAMA.md` (reprova × ressalva). Proposta e voto: `docs/arquivo-de-estudos/finetune-c22/reclassificacao_19.md`.
Texto não editado; as ressalvas abaixo são as da tabela da rodada da API.

| Filme | Ressalva | Observação |
|---|---|---|
| 1917 | "câmera em primeira pessoa… jogo eletrônico" (medianas) | imprecisão atribuída ao grupo de reviews |
| kill-bill-vol-2 | confronto Noiva × Elle; "annoyingly falante" | cena citada para comentar; palavra em inglês isolada |
| snatch | POS-A "papel cômico e difícil de Brad Pitt" | perda de precisão |
| spider-man-into-the-spider-verse | "O filme é muito superestimado" (voz própria); NEG-E circular | NEG-B ("Superestimado") retida pela R13, não vai ao ar |
| the-big-lebowski | NEG-A "não riu…" | condição fraca, compreensível |
| moneyball | "Phillip Seymour Hoffman" | grafia de nome |
| dallas-buyers-club | "se torna herói da comunidade" | **decisão do dono**: a proposta era N (estado final do arco) |
| rango | "de mentiroso e covarde a herói verdadeiro"; "deconstrução" | **decisão do dono**: a proposta era N (estado final do arco) |
| conclave | NEG-D invertida ("aceita belos contrastes…") | **decisão do dono contra a regra do gate** (condição invertida = REPROVA) |
| poor-things-2023 | NEG-F invertida ("tolera ressalvas ao filme…") | **decisão do dono contra a regra do gate** |
| vertigo | "papéis distintos", "moldar a mulher" (negativas e NEG-D) | **decisão do dono contra a régua**: trechos 8, 9 e 10 julgados NÃO PODE e publicados |

Ficam N e vão para a regeração: harry-potter-and-the-deathly-hallows-part-1, how-to-train-your-dragon, project-x-2012,
punch-drunk-love, saving-private-ryan, toy-story-3, scarface-1983, the-dark-knight.

**Para o modelo (PROPOSTO):** os 3 publicados contra a regra continuam sendo EXEMPLOS DE DEFEITO para treino e para o
gabarito do revisor: o voto de publicar não muda o rótulo do trecho.

