# Critério final da rodada 2

**Aprovado pelo dono em 2027-01-01**, antes de gerar os alvos, de treinar e de abrir os reservados. Escrito em 2026-12-31. **A meta foi definida depois do piloto e antes de abrir os 40 reservados.** O piloto já tinha mostrado a
API preferida em 22 de 24 buckets contra o r1. Este texto substitui o rascunho de 2026-12-30, cuja meta era r2 × API.
Mudança daqui em diante só com aval do dono, datada, e nunca depois de abrir os reservados.

Números **ESTIMADOS** por simulação (`CRITERIO_FINAL_sim.py`): 3 buckets de síntese por filme, 4.000 repetições, IC
95% por bootstrap de filme inteiro.

## O critério

| | pergunta | medida | regra |
|---|---|---|---|
| **Primário** | o r2 é melhor que o r1? | preferência cega por bucket; empate vale meio ponto | passa se o limite inferior do IC 95% por filme for **> 50%** |
| **Secundário** | o r2 é publicável? | taxa de publicáveis, r2 ÷ API, nos mesmos filmes | passa se for **≥ 85%** |
| **Descritivo** | quanto falta para a API? | preferência r2 × API, com IC | sem aprovação; comparada com os 92% do piloto |

| primário | secundário | conclusão |
|---|---|---|
| passa | passa | a rodada 2 melhorou o modelo e o texto é publicável |
| passa | não passa | melhorou, mas não o bastante para publicar |
| não passa | passa | publicável, sem melhora demonstrada sobre o r1 |
| não passa | não passa | resultado negativo, reportado como é |

"Não passa" no primário quer dizer melhora **não demonstrada**, não que o r2 seja igual ou pior.

## O que cada lado roda

Mesmas reviews congeladas, Q6_K nos dois modelos locais, mesma produção (validadores, guarda, chamada extra).

| lado | modelo | prompt |
|---|---|---|
| r1 | checkpoint-70 da rodada 1 | **o atual de produção, com a régua** |
| r2 | candidato final da rodada 2 | o mesmo: o ajuste de prompt foi testado e não passou |
| API | DeepSeek-V4.1-Flash-1017 | o mesmo |

**Por que o r1 usa o prompt atual de produção:**

1. É o que o r1 rodaria hoje no site, e foi a configuração do piloto.
2. O prompt do treino do r1 não tem a régua de spoiler. Usá-lo daria ao r2 uma vantagem só de instrução.
3. Os três lados ficam com o mesmo prompt na inferência. A comparação não mistura instruções diferentes.
4. Custo conhecido: o r1 também não treinou com a régua. Na Fase 0, trocar o prompt do treino pelo atual não mudou as
   medidas automáticas (quantidade antes da guarda +1,7 pp, IC −7,2 a +10,6). Foi medido em Q4, e a preferência não foi testada.

**Comparação com os 92% do piloto:** mesmo prompt e mesmo modelo da API, mas outros filmes e outro modelo local. Vale como
referência, não como teste.

## O que o primário não separa

**r2 × r1 muda volume, prompt e provedor ao mesmo tempo:**

- volume: de 140 para ~314 exemplos de síntese;
- prompt **de treino**: o da rodada 1, sem a régua, contra o atual; na inferência, os dois usam o atual;
- provedor dos alvos: API oficial da DeepSeek contra Featherless, com outra versão do modelo professor.

Mudam junto a guarda de quantidade nos alvos e a entrada de exemplos de condições. Se o r2 vencer, venceu o **pacote**;
não dá para dizer qual parte ajudou.

**Risco para a cegueira:** o dono já leu 24 textos do r1 no piloto e pode reconhecer os vícios dele. O sorteio A/B não resolve
isso; fica declarado como limite.

## Poder

Chance de o primário passar, sem empates e com correlação de 0,1 entre buckets do mesmo filme:

| r2 preferido, na verdade, em | 20 filmes | 30 filmes | 40 filmes |
|---|---|---|---|
| 50% (sem melhora; é o erro) | 3% | 3% | 3% |
| 60% | 29% | 40% | 51% |
| **65%** | 57% | 73% | **84%** |
| 70% | 81% | 94% | 98% |
| 75% | 95% | 99% | 100% |

Com 20% de empates, 65% cai para 50 / 65 / 78%. Com correlação 0,2 e sem empates, para 49 / 68 / 79%.

| secundário: taxa real do r2 / da API | razão | 20 filmes | 30 filmes | 40 filmes |
|---|---|---|---|---|
| 96% / 100% (o r1 no piloto) | 0,96 | 100% | 100% | 100% |
| 90% / 97% | 0,93 | 94% | 97% | 98% |
| 80% / 97% (não deveria passar) | 0,82 | 34% | 33% | 29% |
| 70% / 97% (não deveria passar) | 0,72 | 3% | 1% | 0% |

O secundário distingue bem 0,72 de 0,93 e mal 0,82 de 0,85. Mais filmes quase não ajudam nisso.

| descritivo: preferência real pelo r2 contra a API | margem do IC com 20 | com 30 | com 40 |
|---|---|---|---|
| 8% (como no piloto) | ±7 pp | ±6 pp | ±5 pp |
| 25% | ±11 pp | ±9 pp | ±8 pp |
| 50% | ±13 pp | ±11 pp | ±10 pp |

## Horas de leitura

O tempo por bucket **não foi medido** no piloto. Uso 3 min por bucket, com faixa de 2 a 4.

| filmes por comparação | horas a 3 min | faixa (2 a 4 min) |
|---|---|---|
| 20 | 3,0 | 2,0 a 4,0 |
| 30 | 4,5 | 3,0 a 6,0 |
| 40 | 6,0 | 4,0 a 8,0 |

| divisão | total a 3 min | faixa | primário com r2 em 65% | r2 × API |
|---|---|---|---|---|
| **40 em r2 × r1 e 20 em r2 × API (APROVADA)** | **9 h** | 6 a 12 h | **84%** | ±7 a ±13 pp |
| 30 e 30 | 9 h | 6 a 12 h | 73% | ±6 a ±11 pp |
| 20 e 40 | 9 h | 6 a 12 h | 57% | ±5 a ±10 pp |
| 40 e 40 | 12 h | 8 a 16 h | 84% | não cabe em 10 h |

**Divisão aprovada: 40 e 20.** O primário decide o resultado e é o que mais ganha com filmes. O secundário e o descritivo já funcionam com
20.

- **Ordem:** o primário inteiro primeiro. Depois, r2 × API nos 20 filmes sorteados entre os 40, em ordem sorteada.
- **Se o tempo acabar** (a 4 min por bucket seriam 12 h): o r2 × API para no fim de um filme, e o resultado usa só os
  filmes lidos. O primário não é cortado.
- **Custo da divisão:** nesses 20 filmes o texto do r2 é lido duas vezes, e pode ser reconhecido na segunda. Por isso o
  primário vem antes, e o ideal é separar as leituras por alguns dias.

## Regras de execução

- Uma execução só. Entradas, GGUF, prompts, saídas e mapa congelados por sha256 antes da leitura.
- O r2 é escolhido no dev e commitado antes de abrir os reservados.
- Publicável pela regra REPROVA × RESSALVA do piloto. A taxa do secundário sai só do documento r2 × API.
- Sem saída válida, o bucket conta contra o lado que falhou, a API inclusive. Do r2, conta como **não publicável e não preferido**; não sai da conta. Sem saída válida do r1, a
  preferência vai para o r2; se os dois falharem, empate.

## Fora deste critério

- **Condições:** o rascunho anterior as incluía; esta meta é só de síntese, por bucket. Elas ficam nos validadores, com 0
  condição invertida no ar, e sem leitura cega nas ~10 h.
- Escrita, caractere não latino e quantidade viram descritivos, medidos por código.

## Decisões do dono (2027-01-01)

1. Divisão de 40 filmes em r2 × r1 e 20 em r2 × API.
2. Prompt atual de produção nos três lados.
3. Condições fora do critério.
4. Bucket sem saída válida contado contra o lado que falhou.
