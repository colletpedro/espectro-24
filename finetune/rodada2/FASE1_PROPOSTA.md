# FASE 1 — rodada 2 (PROPOSTA)

Data: 2026-12-30. Nada rodou, nada foi treinado, US$ 0 gastos. Etiquetas: **MEDIDO** (contado nos arquivos),
**ESTIMADO** (conta sobre números medidos), **PROPOSTO** (espera o aval do dono).
Base das contagens: `origin/main` `71c023a` (225 publicados), reserva v2 e split da rodada 1.

## Resumo

- **Dá para treinar sem o Featherless.** Refazer os alvos pela API oficial da DeepSeek custa ~US$ 0,70 (fora de
  pico). Os dados do Featherless cobrem os mesmos filmes e poupariam ~US$ 0,20: o plano da conta deixa de travar a Fase 1.
- **Reamostrar rende pouco.** Só 27 buckets têm 40 reviews longas novas, e 47 têm entre 20 e 39.
- **SFT: ~314 exemplos de síntese** (eram 140) **e até 109 de condições** (era zero).
- **O gabarito de 832 trechos é inteiro da C22**, que está lacrada. Proponho não treinar com ele.
- **DPO é o braço mais frágil:** ~10 pares úteis por hora de leitura. Proponho decidir depois de um piloto de 1 h.
- **Leitura do dono: ~13 h; ~19 h** com SFT-r2 × SFT-r2+DPO.

## a) Dados de SFT

**Filmes que podem treinar (MEDIDO): 109** = 60 do treino da rodada 1 + 49 livres. Fora: 40 reservados, 10 dev, 55 da
C22, 30 de teste e 8 de validação da rodada 1 (a validação continua validação) e `obsession-2025` (excluído do split).

### Síntese, por fonte

| fonte | buckets | elegível? | uso proposto |
|---|---|---|---|
| alvos da rodada 1, API oficial (60 filmes) | 180; 140 limpos | sim | refazer com o prompt atual |
| 49 livres, amostra original | 147 | entrada sim; o alvo publicado é Featherless | gerar o alvo pela API oficial |
| reamostra sem repetição (40 novas, ≥150 caracteres) | 27, em 14 filmes | sim | gerar |
| reamostra com sobreposição (20 a 39 novas + originais) | 47 | sim | gerar, com a sobreposição registrada |
| **total sem Featherless** | **401 → ~314 depois da limpeza** | | |
| pares Featherless já prontos dos livres | 135 (11 com item regerado) | **bloqueado** | mesmos 147 buckets: não somam |
| pares Featherless do treino da rodada 1 | 27 (21 já no conjunto limpo) | **bloqueado** | não somam |

- A limpeza é a da rodada 1 (juiz v2.2; sai o bucket com bullet sem apoio). Lá ficaram 141 de 180 (78%, MEDIDO);
  aplico a mesma taxa.
- **Por que refazer os 180:** os alvos da rodada 1 saíram do prompt sem a régua. Juntar o prompt atual a eles ensinaria
  a ignorar a régua. Custa ~US$ 0,24.
- **Guarda de quantidade nos alvos (PROPOSTO):** 536 de 953 exemplos da rodada 1 têm palavra de quantidade (56,2%);
  passando pela guarda de produção, 38 (4,0%). Nos pares recentes, que já passaram por ela, 11 de 972 (1,1%). O modelo
  amplificou esse vício na rodada 1 (C3). A correção é por código, nunca à mão.
- **Reamostras, por bucket:** no máximo **uma**. Nenhum bucket tem 80 reviews longas novas. Custo por alvo: US$ 0,0013
  fora de pico, US$ 0,0027 no pico; as 74 custam US$ 0,10 a 0,20.
- **Correção da Fase 0:** §2.4 falava em ≥40 novas em 34 a 39 filmes por bucket. Contando só ≥150 caracteres nos 109
  filmes, são 5 / 10 / 12 (negativas / medianas / positivas). Com ≥50 caracteres seriam 308 buckets, mas a produção só
  usa texto curto quando falta longo em um nível de nota: não proponho.

### Condições, por fonte

| fonte | filmes | elegível? |
|---|---|---|
| Gemini (treino da rodada 1) | 60 | não |
| Featherless (livres) | 49 | **bloqueado** |
| lotes 141 e 366 | 62 | não (só referência, §d) |
| **a gerar pela API oficial** | **109**, um exemplo por filme | sim |

Hoje **não existe nenhuma condição elegível**; sem Featherless, todas são geradas (~US$ 0,10). A entrada é a síntese
elegível do mesmo filme. Entra só a saída que passa em todos os validadores, então 109 é o teto.

### Com e sem Featherless

| | sem | com |
|---|---|---|
| síntese (candidatos → limpos) | 401 → ~314 | 401 → ~314 |
| condições | até 109 | até 109 |
| geração evitada | — | até 114 sínteses com o prompt atual e sem item regerado, e 49 condições: ~US$ 0,20 |
| professor | um só | dois caminhos misturados |

**Recomendo o caminho sem Featherless mesmo que o plano permita.** Antes de gerar, falta conferir: saldo e chave da API
oficial (do dono), o modelo servido, os termos (lidos em 20/10) e o preço (tabela de 18/09, validade de 30 dias vencida).

## b) Pares de preferência

### O que já existe (MEDIDO)

| fonte | tamanho | serve? |
|---|---|---|
| gabarito | 832 trechos, 73 rótulos de defeito | só o lado ruim, e tudo da C22 |
| local × API, mesma entrada | 54 pares de bucket | C22, sem preferência marcada |
| regeração dos 8 N | até 4 pares | C22 |
| N e ressalvas | 19 N, 9 ressalvas | C22 |
| condições retiradas por regra | 12 invertidas, 2 de eixo livre | só o lado ruim; origem por filme não conferida |

**Proposta: zero pares da C22.** Usá-los abriria um conjunto lacrado. O gabarito serve só para a lista de tipos e para
estimar taxas. Se o dono quiser abrir a C22 para treino, ela deixa de valer como avaliação.

### Rodada de leitura nova

- **Filmes:** só os 109, com a trava `recusar_reservados` e a recusa de dev, C22 e teste.
- **Lados:** SFT-r2 local × API oficial, mesma entrada, os dois depois da guarda e dos validadores, A/B sorteado.
- **Unidade:** o bucket inteiro (síntese) ou o conjunto de condições do filme. É a resposta completa do modelo; montar
  par por bullet exigiria editar a saída, o que é proibido.
- **Lote de 10 pares**, um CSV por lote:

```
par_id;tarefa;lado_com_problema;tipo;onde;minutos
L01-03;sintese;B;spoiler;tema 4;
```

  `lado_com_problema`: A, B, nenhum ou ambos. `tipo`: spoiler, escrita, condicao_invertida, outro (os do gabarito).
- **Vira par** só com A ou B: o lado sem problema é o "escolhido". Nenhum e ambos ficam contados, fora do DPO.

**Rendimento (ESTIMADO; a velocidade de leitura do dono nunca foi medida):**

| | texto por par (mediana) | tempo | lidos/h | um lado só com defeito | **pares/h** |
|---|---|---|---|---|---|
| síntese | ~340 palavras | ~2,5 min | ~24 | 30 a 45% | **7 a 11** |
| condições | ~165 palavras | ~1,75 min | ~34 | 40 a 53% | **14 a 18** |

O teto da faixa vem do gabarito, supondo lados independentes: buckets com defeito, 25 de 69 na API e 9 de 30 no local;
condições por filme, 15 de 23 e 4 de 10. O piso é um desconto meu, porque aqueles filmes incluíam repescagem.

**Plano:** piloto de 2 lotes (~1 h), que mede tempo e rendimento. Depois, até 12 lotes no total (80 de síntese, 40 de
condições): ~4,5 h e **~40 a 57 pares**. Chegar a 100 pares pede ~8 a 11 h.

**Decisão do dono:** quando o lado local é o sem problema, ele pode ser o "escolhido"? A exclusão de saída local foi
escrita para alvo de SFT. Recomendo **sim**, porque o dono aprovou o texto. Com "não", sobra cerca de metade dos pares,
e o DPO passa a ensinar "imite a API".

## c) Ablação

Todos com o prompt atual, as mesmas entradas congeladas e Q6_K, menos o braço de quantização.

| braço | o que é | falta |
|---|---|---|
| base | Qwen3-8B sem ajuste | exportar em Q6 |
| SFT-r1 | checkpoint-70 | Q6 existe |
| SFT-r2 | ~314 de síntese + até 109 de condições | treinar |
| SFT-r2+DPO | SFT-r2 + pares de (b) | treinar, se o piloto justificar |
| final em Q4 | o candidato final | mesma execução do Q6 |

| comparação | medida que decide | apoio |
|---|---|---|
| base × SFT-r1 | bullets sem apoio (juiz v2.2) | M1, validadores |
| SFT-r1 × SFT-r2 | **M1 antes da guarda** | sem apoio, escrita |
| SFT-r2 × SFT-r2+DPO | **preferência cega do dono**, se couber | validadores, escrita |
| Q4 × Q6 (final) | M1 antes da guarda e palavras fora do dicionário | tempo, RAM |
| **final × API** | **preferência cega do dono, 40 reservados** | spoiler e tipo marcados na leitura |

- **Ordem:** todos os braços passam primeiro nos 10 dev. O candidato final é escolhido e commitado ali; só então os
  reservados são abertos, uma vez.
- **Escolha do candidato (PROPOSTO):** SFT-r2+DPO só se não piorar nenhuma medida automática no dev; senão, SFT-r2.
  "Piorar" = IC 95% por filme inteiro do lado ruim.
- **Limite do desenho:** o SFT-r2 muda quatro coisas (mais dados, prompt, guarda nos alvos, condições). A comparação diz
  se o pacote melhorou, não qual parte. Separar custaria ~10 h de Kaggle por braço.
- **Poder:** 40 filmes detectam ±14 a ±16 pp na síntese e ±9 a ±13 pp nas condições. Com 10 dev, só diferenças grandes.

**O lado da API tem de ser gerado de novo nos 40.** O texto publicado passou pela leitura do dono e teve itens regerados:
compará-lo com o local cru favoreceria a API, e o dono já o leu. Via Featherless, ~US$ 0,42; é avaliação, não treino.

**Leitura do dono (ESTIMADO):**

| leitura | tamanho | horas |
|---|---|---|
| pares de treino (com piloto) | 120 pares | 4,5 |
| final × API, síntese | 120 pares de bucket | 5,0 |
| final × API, condições | ~280 pares, 40 s cada | 3,1 |
| repetidos para consistência | 10% dos dois acima | 0,8 |
| **subtotal** | | **~13,4** |
| SFT-r2 × SFT-r2+DPO, só síntese | 120 pares + 10% | 5,5 |
| **total** | | **~19** |

## d) Avaliação das condições

| instrumento | como entra |
|---|---|
| **validadores existentes** (R13, eixo livre, invertida, âncora) | todos os braços; taxa de aprovação na 1ª tentativa e depois da retentativa. Filtram, não decidem qualidade |
| **lotes 141 e 366** (62 filmes) | medem os **validadores**: quantos erros que o dono corrigiu eles pegam. Também listam os tipos de erro. Não são texto-alvo nem nota por semelhança |
| **leitura cega** | decide. As duas pontas recebem a MESMA síntese (a da API), e o par é por tema de origem |

- Dos 62 filmes, **40 são de treino**. Qualquer número do modelo treinado sobre a referência usa só os **22** restantes
  (17 de teste e 5 de validação da rodada 1).
- Os lotes estão fora do git, no checkout principal: congelar o sha256 antes de usar.
- Com a síntese igual nas duas pontas, a leitura mede só a etapa de condições, não a cadeia local inteira.

## e) Orçamento (ESTIMADO)

| etapa | Kaggle (h) | Windows (h) | US$ fora de pico / pico |
|---|---|---|---|
| gerar alvos: 401 + 24 de validação | — | — | 0,57 / 1,14 |
| gerar condições: 109 + 8 de validação | — | — | 0,10 / 0,21 |
| limpeza com o juiz (425 buckets) | — | 17,5 | 0 |
| teste de memória do DPO | 1 | — | 0 |
| treino SFT-r2, 3 épocas | ~10,3 | — | 0 |
| exportar SFT-r2 e base em Q6 | 1 | — | 0 |
| lados locais dos 120 pares | — | ~7 | 0 |
| treino DPO | 3 a 10 | — | 0 |
| exportar o final, Q4 + Q6 | 0,6 | — | 0 |
| dev, 5 braços | — | ~22 | 0 |
| reservados, 5 braços | — | ~90 | 0 |
| lado API dos 40 | — | — | 0,42 |
| **total** | **16 a 23** | **~137** | **~1,10 / ~1,80** |

- **Teto proposto: US$ 3,00** no total, com parada no código; cobre retentativas e preço desatualizado.
- **Kaggle:** a cota é 30 h por semana (MEDIDO em outubro). Cabe em uma, mas a leitura do dono fica entre o SFT e o DPO:
  conte duas. O SFT-r2 fica perto do corte de 11 h do orquestrador: a exportação vai em outro kernel, e o treino retoma
  do checkpoint por época.
- **Windows é o gargalo:** ~14 noites de 10 h. Nos reservados, julgar só SFT-r2 e o final corta ~29 h.
- **Risco do DPO:** ele carrega dois textos por passo. A T4 chegou a 10,46 GiB de 14,56 com um só, então pode não caber
  no comprimento atual. Por isso o teste de memória vem antes da leitura dos pares além do piloto.
- Tempos de condições no Windows (~6 min por filme) e do DPO não têm medida anterior.

## f) Pré-registro

**Antes de gerar os alvos:** decisões deste documento; lista dos 109 filmes e exclusões, com sha256; semente e regra das
reamostras; prompt por sha256; modelo, preço e teto de gasto.

**Antes de treinar o SFT-r2:** sha256 do dataset, com a origem de cada exemplo; teste que recusa reservado, dev, C22, teste
da rodada 1, Gemini, 141/366, saída local e Featherless; configuração completa (a da rodada 1: LoRA r 16, 3 épocas,
época de menor perda na validação); kernel de exportação com Q4 + Q6 e sem Q8.

**Antes da leitura dos pares:** formato do CSV, sorteio A/B, regra de quem vira par, uso do lado local como "escolhido".

**Antes de treinar o DPO:** sha256 dos pares; mínimo de pares para o braço existir; hiperparâmetros, sem busca.

**Antes de avaliar no dev:** medidas, comparações, bootstrap (semente, 10.000 reamostras) e regra do candidato.

**Antes de abrir os reservados:** candidato final e sha256 dos GGUF; entradas congeladas; saídas da API geradas; mapa
cego; tratamento de empate; critérios de sucesso; plano de análise. Uma execução só, sem repetição.

## Decisões que preciso do dono

| # | decisão | recomendação |
|---|---|---|
| 1 | alvos pela API oficial, sem dados do Featherless | sim |
| 2 | refazer os 180 alvos da rodada 1 com o prompt atual | sim |
| 3 | guarda de quantidade nos alvos | sim |
| 4 | reamostra com sobreposição (47 buckets) | sim |
| 5 | C22 fora também dos pares | sim |
| 6 | lado local aprovado na leitura pode ser "escolhido" | sim |
| 7 | mínimo de pares para treinar o DPO | decidir depois do piloto; não tenho medida para propor número |
| 8 | juiz nos reservados só em SFT-r2 e final (−29 h) | sim |
| 9 | teto de US$ 3,00 | sim |
| 10 | critério de sucesso de final × API | o dono define antes de abrir os reservados |

⏸ **PARE: nada roda antes do aval.**
