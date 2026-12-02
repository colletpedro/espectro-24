# Revisor de defeitos — relatório (2026-12-01)

Pré-registro: `PREREGISTRO.md` (commit `508d1a6`). Congelamento: `congelado.json` (commit `70d4df3`, prompt v2 e
regra mecânica v1). Código: `scripts/revisor_defeitos.py` (commit `c713912`). Nada regerado nem publicado.

## Resultado na validação (MEDIDO; 9 filmes, 253 trechos, 16 com defeito apontado pelo dono)

| Revisor | Tipo | Dono | Marcados | Acertos | Recall (IC 95%) | Precisão (IC 95%) | Passa |
|---|---|---|---|---|---|---|---|
| mecânico v1 | condição invertida | 2 | 2 | 2 | 1,00 (0,34–1,00) | 1,00 (0,34–1,00) | **sim** |
| LLM v2 | spoiler | 6 | 4 | 3 | 0,50 (0,19–0,81) | 0,75 (0,30–0,95) | não |
| LLM v2 | condição invertida | 2 | 6 | 2 | 1,00 (0,34–1,00) | 0,33 (0,10–0,70) | não |
| LLM v2 | escrita | 3 | 3 | 2 | 0,67 (0,21–0,94) | 0,67 (0,21–0,94) | não |
| LLM v2 | outro | 5 | 0 | 0 | 0,00 (0,00–0,43) | — | não |
| LLM v2 | qualquer defeito (não decide) | 16 | 13 | 8 | 0,50 | 0,62 | — |
| LLM v2 | spoiler só da régua nova (não decide) | 2 | 4 | 0 | 0,00 | 0,00 | — |

**Leitura:** o revisor LLM é NEGATIVO em todos os tipos. A leitura do dono continua sendo o único gate. O validador
mecânico de condição invertida passou, mas com n = 2: o IC inferior de 0,34 não sustenta usá-lo como gate. Ele serve, no
máximo, como aviso na leitura (PROPOSTO). Na calibração, o mecânico teve 5/5 de recall e 5/6 de precisão.

## Calibração (informativo; 21 filmes, 579 trechos, 55 com defeito)

| Tipo | v1 recall / precisão | v2 recall / precisão |
|---|---|---|
| spoiler | 0,30 / 1,00 | 0,48 / 1,00 |
| condição invertida (LLM) | 1,00 / 0,42 | 1,00 / 0,42 |
| escrita | 0,53 / 0,53 | 0,74 / 0,52 |
| outro | 0,60 / 0,67 | 0,50 / 0,83 |

## Exemplos

Acertos (validação):
- spoiler: "a queda de Harvey Dent" (the-dark-knight); "sua queda inevitável" (scarface-1983); "o confronto entre a Noiva e Elle" (kill-bill-vol-2).
- escrita: "裘德·洛" (1917, lote 1); "annoyingly falante" (kill-bill-vol-2).
- condição invertida: "aceita câmera na mão, embora…" (project-x-2012 NEG-E); "tolera ressalvas ao filme…" (poor-things-2023 NEG-F).

Erros (validação):
- spoiler perdido: os 2 da régua nova (how-to-train-your-dragon, "esconde um segredo e depois é descoberto" e "se perde
  na segunda metade, reduzida a um interesse amoroso") e "os atos destrutivos ficam sem punição real" (project-x-2012).
- spoiler em excesso: "O desfecho do embate com Bill divide opiniões" (kill-bill-vol-2). Pela régua, qualificar o desfecho pode.
- condição invertida marcada em "Vale a pena" (1917 POS-E, scarface-1983 POS-F), contra a instrução explícita do prompt;
  e em frases de evitar ("evita reações de nojo", "não se envolve com…").
- outro: nenhum dos 5 achado ("câmera em primeira pessoa", título "Relação incestuosa", "sacrifício coletivo",
  "parte do público", NEG-C do men-in-black). Vários dependem de comparar com as reviews, que o revisor não vê.
- escrita perdida: a repetição "espectadores reconhecem…, mas espectadores sentem" (men-in-black).

## Limites da medição

- Gabarito = o que o dono APONTOU. O revisor achou erros reais que o dono não anotou e que contam como alarme falso.
  Na validação: "mestre-obra" (1917, lote 1). Na calibração: "indígenos", "medias", "sua carisma", "freqüente". A
  precisão de escrita está subestimada (não medido quanto).
- O mesmo texto pode ter rótulos diferentes. "elenco comatose" é `escrita` no conclave da API e `nenhum` no conclave do
  lote 1, porque o dono só apontou na segunda leitura.
- 23 dos 29 spoilers do gabarito são da régua antiga (voto original, não rejulgado). Vários arcos abstratos ali seriam
  PODE pela régua nova.
- n pequeno na validação (2 a 6 positivos por tipo): os IC são largos em tudo.

## Desvios de protocolo

1. `mecanico_v0` rodou uma vez na calibração antes do commit do pré-registro (US$ 0; registrado no PREREGISTRO).
2. A validação foi interrompida por um 401 do Featherless na 9ª de 10 unidades. A chave respondeu em seguida a uma
   consulta gratuita, e a MESMA execução congelada foi retomada pelo checkpoint, sem repetir unidades. O 401 não
   custou nada: o saldo bate com o livro-caixa.

## Custo (MEDIDO)

57 chamadas, US$ 0,0401 (v1 na calibração 0,0165; v2 na calibração 0,0167; v2 na validação 0,0069). Saldo
Featherless de 18,3310 para 18,2909 (diferença 0,0401). ESTIMADO antes: US$ 0,055 (pior caso 0,33). Teto: US$ 1,00.
