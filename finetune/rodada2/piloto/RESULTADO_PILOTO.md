# Resultado do piloto de preferência

Data: 2026-12-31. 8 filmes, 24 buckets, leitura cega do dono: SFT-r1 em Q6_K × API (Featherless `-1017`), mesma amostra
e prompt atual. Nada foi treinado. Números de `resultado.json`; resposta original em `leitura/resposta_do_dono.txt`.

## Medido

| | local | API |
|---|---|---|
| preferido | **2 de 24** | **22 de 24 (92%; IC 95% por filme 79 a 100%)** |
| publicável | 23 de 24 | 24 de 24 |
| buckets com algum defeito | 15 | 10 |
| escrita | 11 | 7 |
| genérico | 3 | 0 |
| outro | 3 | 3 |
| spoiler | 1 | 0 |
| invenção | 0 | 0 |

- Empates: **0 de 24**. Lado A escolhido 11 vezes e B 13: sem sinal de viés de posição.
- **Pares úteis: 18** (0,75 por bucket; IC 95% por filme 0,50 a 0,92). Em 16 o escolhido é a API; em 2, o local.
- Todos são `par_preferencia`; nenhum é `par_defeito`. O único N (bucket 14) não virou par: o melhor lado tinha
  ressalva de escrita.
- Os 6 buckets perdidos caíram pela mesma regra, sempre com a API como melhor lado.
- Em 6 dos 16 pares com a API escolhida, o local não tinha defeito marcado (buckets 5, 6, 11, 12, 18, 22). O defeito
  marcado não explica sozinho a preferência.

**Não medido:** minutos por filme e pares por hora. O dono não anotou o tempo.

## Projeção do braço DPO (ESTIMADO, supondo 0,75 par por bucket)

| pares úteis | buckets | leitura a 2 / 3 / 4 min por bucket | Windows | US$ |
|---|---|---|---|---|
| 60 | 80 | 2,7 / 4,0 / 5,3 h | 3,5 h | 0,17 |
| **100** | **133** | **4,4 / 6,7 / 8,9 h** | **5,9 h** | **0,29** |
| 150 | 200 | 6,7 / 10,0 / 13,3 h | 8,8 h | 0,44 |

Os minutos por bucket são suposição. Há 327 buckets de treino possíveis (109 filmes × 3).

**Mínimo PROPOSTO: 100 pares úteis, de pelo menos 30 filmes.** É julgamento meu, não medida: nenhum dado do projeto diz
quantos bastam. Os 18 do piloto não contam, porque o lado local deles é o SFT-r1; o DPO partiria do SFT-r2.

## Recomendação: não abrir o braço DPO agora

1. Em 16 de 18 pares o escolhido é a API. O DPO ensinaria sobretudo "escreva como a API", que é o que o SFT-r2 já faz,
   com ~314 exemplos e sem leitura do dono.
2. O SFT-r2 muda o prompt, a quantidade de dados e a guarda nos alvos. A distância pode mudar, e pares feitos com o
   SFT-r1 ficariam velhos.
3. Decidir depois do SFT-r2, com uma leitura curta no dev. Se a API ainda vencer com folga, o DPO volta à mesa.

**DECISÃO do dono (2026-12-31): braço DPO adiado.** Volta a ser decidido depois do SFT-r2, com uma leitura cega curta no
dev, sem anotar tempo.

## Vícios apontados pelo dono, por origem

O dono listou os vícios por versão A/B; aqui estão separados pelo mapa.

| origem | vícios |
|---|---|
| local | "o voz-off", "zanzarróico", "obstrusivos", "no meio do espectro", "novel", "quente e natural", "impressionam a todos", tópicos genéricos, 1 spoiler |
| API | "o que enxerga", "cansa a paciência", "rewatches", "rewatchável", "Cerveja e amizade", tópico duplicado, "sem que isso se traduza…" |

Ele também apontou, nos dois lados: fórmulas repetidas, observação geral que repete os tópicos, temas parecidos separados
para completar seis e adjetivos genéricos. Dois deles foram contados (MEDIDO):

| | local | API |
|---|---|---|
| tópicos que abrem com "Reviews", "Este grupo", "Espectadores", "Pessoas" ou "Críticas" | 71 de 144 | 106 de 144 |
| "envolvente", "marcante", "impactante", "cativante" | 36 | 18 |

A fórmula de abertura é mais forte na API, a professora: alvos gerados com o prompt atual tendem a ensiná-la.

## O que isto diz sobre o critério final

- Com a preferência de hoje, a chance de aprovar é ~0% em todos os pacotes do rascunho. Para passar, o local teria de
  subir de 8% para perto da metade das preferências.
- Empates parecem raros (limite superior de 95%: ~12%). É o cenário em que a proposta de partida reprova até lados
  equivalentes, em ~76% das vezes.
- O local já é quase sempre **publicável** (23 de 24), só não é o **preferido**. São perguntas diferentes.
- Qualquer mudança no critério a partir daqui é feita conhecendo o piloto, e isso tem de ficar escrito nele.

## Limites

- Um leitor, 8 filmes, só síntese; condições não foram testadas.
- O modelo local é o da rodada 1, treinado com o prompt antigo e lido com o atual.
- A instrução dada no chat definiu "melhor" por clareza, português, temas específicos do filme e ausência de spoiler.
- Os lados foram sorteados, mas estilos diferentes podem ser reconhecíveis.
