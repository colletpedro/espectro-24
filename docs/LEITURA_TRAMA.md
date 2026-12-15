# Leitura de trama — régua de spoiler

Fonte única da régua de spoiler e da regra do gate usadas na leitura do dono. Os scripts de leitura
(`scripts/leitura_publicacao_c22.py`, `scripts/leitura_api_c22.py`) copiam para o cabeçalho de cada documento os
trechos entre os marcadores abaixo (`regua` e `gate`).
Mudou a régua aqui, o próximo documento gerado já sai com ela.

Histórico: o critério anterior (⚑ TRAMA / ◐ borda, até 2026-12-01) e as tabelas marcadas com ele ficam em
`execucoes/regeneracao-r2-2026-11-26/LEITURA_TRAMA.md` (fora do git).

<!-- regua:inicio -->
**Régua de spoiler** (do dono, 2026-12-01; `docs/LEITURA_TRAMA.md`):

- **NÃO PODE:** fato concreto de trama depois da premissa: evento, conteúdo de revelação ou reviravolta, quem morre, quem vence, o que o personagem faz no clímax ou no final.
- **PODE:** premissa (sinopse ou trailer), tom, gênero, temas, atuações; qualificações abstratas do final ou do arco ("final emocionante", "o desfecho surpreende", "a amizade supera as diferenças", "há uma jornada de transformação"); opinião sobre a abordagem do filme.
- **Teste em uma linha:** a frase conta O QUE ACONTECE ou só COMO O FILME É?
<!-- regua:fim -->

<!-- gate:inicio -->
**Regra do gate** (do dono, 2026-12-01; `docs/LEITURA_TRAMA.md`):

- **REPROVA (`N`):** spoiler concreto pela régua; frase quebrada ou trecho em outra língua ou alfabeto; condição invertida que o código não conseguiu corrigir; afirmação falsa sobre o filme.
- **RESSALVA (`S`, anote na coluna `ressalva`; vai para `RESSALVAS_LEITURA.md` para melhorar o modelo):** acento ou palavra errada isolada; condição fraca, mas compreensível; imprecisão menor; voz um pouco própria.
<!-- gate:fim -->

## Respostas do dono à revisão pela régua (`docs/arquivo-de-estudos/finetune-c22/regua_spoiler_revisao.md`, ramo `finetune`)

Respondidas em 2026-12-01. São os exemplos julgados da régua; o motivo é do dono, com as palavras dele.

| # | Filme | Onde | Trecho | Régua | Motivo do dono |
|---|---|---|---|---|---|
| 1 | harry-potter-and-the-deathly-hallows-part-1 | bullet positivas, título de tema | "Impacto emocional do sacrifício de Dobby" | NÃO PODE | (sem motivo escrito; o título diz quem morre: leitura minha) |
| 2 | harry-potter-and-the-deathly-hallows-part-1 | bullet positivas, exemplo | "O desfecho do elfo doméstico é descrito como um dos momentos mais tocantes e dolorosos, levando o público às lágrimas." | NÃO PODE | ligar o desfecho do elfo à dor e às lágrimas antecipa o destino trágico, mesmo sem a palavra "morte" |
| 3 | harry-potter-and-the-deathly-hallows-part-1 | bullet positivas | "A cena da dança na tenda é lembrada como um instante de aconchego e cumplicidade em meio ao caos" | PODE | identifica a cena para comentar o tom; não revela virada na relação |
| 4 | harry-potter-and-the-deathly-hallows-part-1 | bullet medianas | "…a cena de dança, que geram impacto emocional…" | PODE | idem 3 |
| 5 | how-to-train-your-dragon | bullet negativas | "…esconde um segredo e depois é descoberto…" | NÃO PODE | "depois é descoberto" entrega o que acontece com o segredo |
| 6 | how-to-train-your-dragon | bullet negativas | "…personalidade forte que se perde na segunda metade, reduzida a um interesse amoroso…" | NÃO PODE | as avaliações podem; "na segunda metade, reduzida a um interesse amoroso" antecipa o rumo romântico |
| 7 | vertigo | bullet positivas | "…a obsessão do protagonista… e como isso o leva à destruição." | PODE | qualifica o arco em termos abstratos; não identifica ação, perda específica nem circunstância do desfecho |
| 8 | vertigo | bullet positivas | "…Kim Novak, que impressiona em papéis distintos." | ~~NÃO PODE~~ (2026-12-01) → **PODE** — revisto pelo Pedro em 15/12/2026 | "papéis distintos" dá pista sobre a identidade das personagens · revisão de 15/12/2026: "soltos, não entregam nada" (vertigo fica publicado) |
| 9 | vertigo | bullet negativas | "…um protagonista que manipula e tenta moldar a mulher conforme suas fantasias." | ~~NÃO PODE~~ (2026-12-01) → **PODE** — revisto pelo Pedro em 15/12/2026 | revela o que o protagonista tenta fazer na segunda metade · revisão de 15/12/2026: "soltos, não entregam nada" (vertigo fica publicado) |
| 10 | vertigo | condição `talvez_evite` NEG-D | "se incomoda com a representação da obsessão masculina que manipula e molda a mulher" | ~~NÃO PODE~~ (2026-12-01) → **PODE** — revisto pelo Pedro em 15/12/2026 | idem 9; formular como preferência do espectador mantém a mesma informação · revisão de 15/12/2026: "soltos, não entregam nada" (vertigo fica publicado) |
| 11 | vertigo | bullet positivas | "…James Stewart, que transmite com intensidade a deterioração psicológica do personagem…" | PODE | idem 7 |
| 12 | vertigo | condição `vale_a_pena` POS-C | "valoriza atuações intensas que transmitem a deterioração psicológica do personagem" | PODE | idem 7 |

Lições gerais (PROPOSTO: síntese minha dos motivos do dono acima, não palavras dele):
- Eufemismo não salva: dizer o destino sem a palavra ("desfecho… lágrimas") é o mesmo que dizer.
- Marcador de tempo da trama ("depois", "na segunda metade") transforma avaliação em fato de trama.
- Pista de identidade ou de reviravolta ("papéis distintos") é conteúdo de revelação.
- Virar condição ("se incomoda com…") não muda a informação: o spoiler segue o fato, não a forma.
- Citar uma cena para comentar o tom pode; qualificar o arco em abstrato ("destruição", "deterioração") pode.

Revisão do dono em 15/12/2026: as linhas #8, #9 e #10 (vertigo) passaram de NÃO PODE para PODE ("soltos, não entregam nada"); o veredito de 01/12 fica riscado na tabela. As lições 3 e 4 acima se apoiavam nelas e ficam como estavam, com essa ressalva. Linha revista para PODE não entra em `dados/vetados/` (`scripts/popular_vetados.py`).
