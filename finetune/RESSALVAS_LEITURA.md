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
