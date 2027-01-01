# Pré-registro da avaliação no dev

Data: 2027-01-01. Escrito **antes** de treinar o SFT-r2 e de gerar qualquer saída dele. Código:
`scripts/finetune/rodada2_dev.py`, que fixa o sha256 deste texto e só mede, escolhe o candidato ou abre os reservados com ele
commitado. Mudança daqui em diante só datada e antes de gerar.

## Braços

10 filmes dev, 30 buckets, com as entradas já congeladas em `testes/entrada` (`testes/plano.json`, sha256
`3685d5a3c5e5c080c2000ea749cdfb57023242871124e2900b07f83c4aa039a0`).

| braço | modelo | quantização |
|---|---|---|
| r1_q6 | checkpoint-70 da rodada 1 | Q6_K |
| r2_q6 | SFT-r2, época de menor perda de síntese na validação | Q6_K |
| r2_q4 | o mesmo adaptador, exportado na mesma execução | Q4_K_M |

Todos com o prompt **atual** e a produção do piloto: retentativa de JSON, validadores, guarda de quantidade e a chamada extra
dela. Mesma máquina, amostragem, seed, versão do Ollama e `src`; `medir` recusa se diferirem, ou se o GGUF, a amostra ou o
contexto não forem os esperados. Uma saída por bucket.

O braço **base** da Fase 1 (Qwen3-8B sem ajuste) saiu desta avaliação: não entra na decisão do candidato nem no critério
final. Fica como ablação descritiva à parte, se houver cota e noites.

**Falhas:** queda de memória ou chamada que falha é refeita. Duas quedas por memória, ou três chamadas que falham com o
servidor de pé, encerram o bucket sem saída válida. Falha na chamada extra da guarda conta como chamada que falha.

## Candidato

Com o DPO adiado, o único candidato é o **SFT-r2 em Q6_K**. O dev não escolhe entre modelos; decide se ele segue.

**Requisito mínimo:** saída válida no fim em **≥ 28 dos 30** buckets **e** letra não latina em **≤ 1** bucket. Sem isso, os
reservados não se abrem.

Saída válida: JSON válido no fim, com pelo menos um tema, e nenhum tema com texto vazio, numérico ou `false`.

Piora em medida automática (IC 95% inteiro do lado ruim) é relatada, mas **não troca o candidato nem bloqueia**. A pergunta
r2 × r1 é dos reservados.

## Medidas

`válido` = bucket com saída válida. `bullet` = tema de saída válida.

| medida | por | pior se |
|---|---|---|
| quantidade (M1) **antes** da guarda: a primeira resposta crua que parseia | bullet | sobe |
| quantidade (M1) **depois** da guarda: o texto final | bullet | sobe |
| palavras fora do dicionário pt-BR | válido | sobe |
| buckets com letra não latina | bucket (todos) | sobe |
| JSON inválido na 1ª tentativa; saída inválida no fim | bucket (todos) | sobe |
| número de temas | válido | desce |
| temas duplicados | válido | sobe |
| aberturas com fórmula | bullet | sobe |
| anglicismos | válido | sobe |
| bullets sem apoio, juiz v2.2 congelado (só r1_q6 e r2_q6) | bullet julgado | sobe |
| tempo; RAM livre mínima | bucket (todos) | só descritivos |

- Aberturas, duplicados e anglicismos usam as definições de `rodada2_prompt.py`.
- As medidas de texto, inclusive a quantidade antes da guarda, usam **só saídas válidas**, no numerador e no denominador. A
  inválida conta em "saída inválida" e em "JSON inválido".
- Letra não latina é contada em todos os buckets: na saída válida, no texto final; na inválida, no que houver de texto final
  e no texto cru da última tentativa.
- Bullet `indeterminado` (par que não cabe na janela do juiz) é relatado e fica fora da taxa.

## Comparações

| comparação | papel |
|---|---|
| r1_q6 × r2_q6 | relatada; não decide |
| r2_q4 × r2_q6 | ablação de quantização, descritiva |

Pareadas por bucket. Diferença = r2_q6 menos o outro, com IC 95% por bootstrap de **filme inteiro** (10.000 reamostras, semente
20270102). São muitas medidas sem correção para comparações múltiplas: um resultado isolado é indício, não prova.

**Limite:** 10 filmes só detectam diferenças grandes. "Sem diferença demonstrada" não quer dizer que os modelos são iguais.
