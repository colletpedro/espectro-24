# FASE 1 — rodada 2 (proposta e decisões do dono)

Data: 2026-12-30. Nada foi treinado. Gasto até agora: US$ 0,1638 (MEDIDO). Etiquetas: **MEDIDO** (contado nos arquivos),
**ESTIMADO** (conta sobre números medidos), **PROPOSTO** (espera o aval do dono).
Base das contagens: `origin/main` `71c023a` (225 publicados), reserva v2 e split da rodada 1.

## Decisões do dono (2026-12-30)

As recomendações deste documento foram aceitas, **exceto** a de gerar alvos pela API oficial da DeepSeek.

| | decisão |
|---|---|
| a | Recomendações aceitas, com a exceção acima. |
| b | **A API oficial da DeepSeek está excluída de tudo**, sem recarga. Nenhum script da rodada 2 pode chamá-la: só a chave do Featherless entra no ambiente, com teste. |
| c | Toda geração por API (alvos de SFT, lado API dos pares, lado API dos 40) usa o Featherless, sempre com o **mesmo modelo e revisão** do DeepSeek-V4.1-Flash. O id exato fica em cada saída. Se ele mudar ou sair do catálogo: PARE. |
| d | Elegível: pesos MIT, termos do Featherless sem cláusula contra treino, pesquisa acadêmica (TCC). Ressalva abaixo. |
| e | Teto da Fase 1: **US$ 3,00**, com o custo real registrado por estágio. |
| f | Refazer os 180 alvos da rodada 1 com o prompt atual, pelo Featherless. Os antigos (API oficial) ficam como registro do SFT-r1 e **não entram no SFT-r2**. |
| g | Texto local aprovado pelo dono pode ser o "escolhido" no DPO, só sem ressalva de spoiler ou de escrita. |
| h | Fora do treino: C22 e o gabarito dela, 40 reservados, dev, textos do Gemini, revisões manuais 141/366. Saída local nunca é alvo de SFT. |

**Modalidade do Featherless (registrada em 2026-12-31): "Request Pricing"**, como a API mostra. A documentação dá esse nome
ao plano Pay-As-You-Go: "Organizations on request pricing (the Pay-As-You-Go plan)"
(<https://featherless.ai/docs/api-reference-credits>).

**Termos relidos em 2026-12-31** (<https://featherless.ai/terms>, atualizados em 10/06/2024; HTML lido inteiro):

- **Treino:** nenhuma cláusula restringe usar as saídas para treinar outro modelo. A §5 deixa com o usuário a titularidade
  delas. **Não há motivo para PARE.**
- **Cláusula de uso (§3):** "Individual plans are for interactive use or proto-typing and experimentation by the
  purchaser." Ela se refere a "Individual plans" e isenta os "Scale plans". Os termos **não citam** Pay-As-You-Go nem Request
  Pricing, então o texto não decide sozinho.
- **Leitura (INFERIDA):** a cláusula provavelmente não vale para a nossa modalidade. A página de planos, editada em
  02/12/2026, destina o Pay-As-You-Go a "automated workflows, application backends, and agent workloads" e reserva o uso
  interativo e humano ao plano Chat (<https://featherless.ai/docs/plans>).
- **Ressalva que fica:** os termos são mais antigos que os planos atuais. Só o Featherless pode confirmar por escrito. Isto
  não é parecer jurídico.

**Modelo (MEDIDO no catálogo, 2026-12-30):** `deepseek-ai/DeepSeek-V4.1-Flash-1017`, US$ 0,225 por milhão de tokens de
entrada e US$ 0,90 de saída, igual a `preco.py`. É o da produção. O catálogo também tem `-1214` (0,10 / 0,60) e o nome
sem sufixo (0,30 / 1,20): por (c), não são usados.

**Como o código garante (b), (c) e (e)** — `scripts/finetune/rodada2_api.py`, única porta paga da rodada 2: tira do
processo toda outra chave de API, recusa qualquer host que não seja `api.featherless.ai`, para se o id sair do catálogo,
se o preço mudar ou se a resposta declarar outro id, e reserva o pior caso contra o teto. Testes em
`tests/test_rodada2_piloto.py`.

**Kernel Q4 + Q6: preparado, não rodado.** `scripts/finetune/kaggle/kernel_quant_r2/` exporta e guarda Q4_K_M e Q6_K na
mesma execução, sem Q8, com sha256 dos arquivos e dos tensores. Aponta para o adaptador da rodada 1; as três trocas para
o candidato final estão no cabeçalho dele.

**Piloto:** `COMANDOS_PILOTO.md` e `piloto/REGRA_PARES.md`.

## Resumo

- **Alvos pelo Featherless, por decisão do dono.** A Fase 1 inteira deve custar ~US$ 1,90 (~2,20 com 15% de repetições).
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
| buckets da rodada 1 (60 filmes) | 180 | entrada sim; os alvos antigos, não | refazer o alvo com o prompt atual |
| 49 livres, amostra original | 147 | sim | gerar o alvo pelo Featherless |
| reamostra sem repetição (40 novas, ≥150 caracteres) | 27, em 14 filmes | sim | gerar |
| reamostra com sobreposição (20 a 39 novas + originais) | 47 | sim | gerar, com a sobreposição registrada |
| **total** | **401 → ~314 depois da limpeza** | | |
| pares Featherless já publicados, dos livres | 135 (11 com item regerado) | não usar | mesmos 147 buckets: não somam |
| pares Featherless do treino da rodada 1 | 27 (21 já no conjunto limpo) | não usar | não somam |

- A limpeza é a da rodada 1 (juiz v2.2; sai o bucket com bullet sem apoio). Lá ficaram 141 de 180 (78%, MEDIDO);
  aplico a mesma taxa.
- **Por que refazer os 180:** os alvos da rodada 1 saíram do prompt sem a régua. Juntar o prompt atual a eles ensinaria
  a ignorar a régua. Custa ~US$ 0,39.
- **Guarda de quantidade nos alvos (PROPOSTO):** 536 de 953 exemplos da rodada 1 têm palavra de quantidade (56,2%);
  passando pela guarda de produção, 38 (4,0%). Nos pares recentes, que já passaram por ela, 11 de 972 (1,1%). O modelo
  amplificou esse vício na rodada 1 (C3). A correção é por código, nunca à mão.
- **Reamostras, por bucket:** no máximo **uma**. Nenhum bucket tem 80 reviews longas novas. Custo por alvo:
  US$ 0,0022, com a chamada extra da guarda (MEDIDO no piloto); as 74 custam ~US$ 0,16.
- **Correção da Fase 0:** §2.4 falava em ≥40 novas em 34 a 39 filmes por bucket. Contando só ≥150 caracteres nos 109
  filmes, são 5 / 10 / 12 (negativas / medianas / positivas). Com ≥50 caracteres seriam 308 buckets, mas a produção só
  usa texto curto quando falta longo em um nível de nota: não proponho.

### Condições, por fonte

| fonte | filmes | elegível? |
|---|---|---|
| Gemini (treino da rodada 1) | 60 | não |
| Featherless já publicadas (livres) | 49 | não usar: geradas sobre outra síntese |
| lotes 141 e 366 | 62 | não (só referência, §d) |
| **a gerar pelo Featherless** | **109**, um exemplo por filme | sim |

Hoje **não existe nenhuma condição elegível**; todas são geradas (~US$ 0,45). A entrada é a síntese
elegível do mesmo filme. Entra só a saída que passa em todos os validadores, então 109 é o teto.

### Um professor só

A proposta original comparava gerar com e sem o Featherless e recomendava a API oficial. **Superado pelas decisões (b) e
(c).** Todos os alvos são gerados de novo, com um id só. Os textos já publicados não são reaproveitados: parte deles saiu
de outro prompt ou teve item regerado. As 24 saídas da API no piloto usam o id, o prompt e a amostra dos alvos: podem
servir como alvo de SFT desses buckets (PROPOSTO), se passarem na mesma limpeza.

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
- **Lados:** SFT-r2 local × API (Featherless), mesma entrada, os dois depois da guarda e dos validadores, A/B sorteado.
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

**Plano:** o piloto de ~1 h segue `COMANDOS_PILOTO.md` (formato e regra novos, decididos em 2026-12-30: preferência A/B
e publicável por lado; substituem o CSV acima). Ele mede tempo e rendimento. Depois, até 12 lotes no total (80 de síntese, 40 de
condições): ~4,5 h e **~40 a 57 pares**. Chegar a 100 pares pede ~8 a 11 h.

**Decidido (g):** o lado local pode ser o "escolhido", só sem ressalva de spoiler ou de escrita.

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
compará-lo com o local cru favoreceria a API, e o dono já o leu. Via Featherless, ~US$ 0,43; é avaliação, não treino.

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

| etapa | Kaggle (h) | Windows (h) | US$ (Featherless `-1017`) |
|---|---|---|---|
| gerar alvos: 401 + 24 de validação | — | — | 0,93 |
| gerar condições: 109 + 8 de validação | — | — | 0,49 |
| piloto, lado API (24 buckets) | — | — | **0,0523 (MEDIDO)** |
| limpeza com o juiz (425 buckets) | — | 17,5 | 0 |
| teste de memória do DPO | 1 | — | 0 |
| treino SFT-r2, 3 épocas | ~10,3 | — | 0 |
| exportar SFT-r2 e base em Q6 | 1 | — | 0 |
| lados locais dos 120 pares | — | ~7 | 0 |
| treino DPO | 3 a 10 | — | 0 |
| exportar o final, Q4 + Q6 | 0,6 | — | 0 |
| dev, 5 braços | — | ~22 | 0 |
| reservados, 5 braços | — | ~90 | 0 |
| lado API dos 40 | — | — | 0,43 |
| **total** | **16 a 23** | **~137** | **~1,90**; ~2,20 com 15% de repetições |

- **Teto: US$ 3,00** (decisão e), com parada no código. Saldo depois do piloto: US$ 15,5433 (MEDIDO).
- **Base da conta:** síntese a US$ 0,00218 por bucket, com a chamada extra da guarda (MEDIDO no piloto: 30 chamadas em 24
  buckets). Condições a ~3,7 chamadas de US$ 0,00112 por filme (ESTIMADO).

| custo real por estágio (MEDIDO) | chamadas pagas | US$ |
|---|---|---|
| `piloto_sintese_api` | 30 | 0,0523 |
| `teste_prompt_v1` | 39 | 0,0684 |
| `teste_prompt_v2` | 27 | 0,0431 |
| **total** | **96** | **0,1638 de 3,00** |

A 1ª tentativa do piloto falhou antes de sair da máquina (uma trava de rede minha): 3 tentativas, US$ 0 no saldo. O
livro-caixa mantém a reserva delas, ~US$ 0,19, contra o teto por segurança.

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
da rodada 1, Gemini, 141/366, saída local e alvos da API oficial; configuração completa (a da rodada 1: LoRA r 16, 3 épocas,
época de menor perda na validação); kernel de exportação com Q4 + Q6 e sem Q8.

**Antes da leitura dos pares:** formato do CSV, sorteio A/B, regra de quem vira par, uso do lado local como "escolhido".

**Antes de treinar o DPO:** sha256 dos pares; mínimo de pares para o braço existir; hiperparâmetros, sem busca.

**Antes de avaliar no dev:** medidas, comparações, bootstrap (semente, 10.000 reamostras) e regra do candidato.

**Antes de abrir os reservados:** candidato final e sha256 dos GGUF; entradas congeladas; saídas da API geradas; mapa
cego; tratamento de empate; critérios de sucesso; plano de análise. Uma execução só, sem repetição.

## O que ainda falta decidir

| decisão | quando |
|---|---|
| nome do plano do Featherless | **fechado (2026-12-31):** "Request Pricing" (Pay-As-You-Go) |
| se o braço DPO existe e o mínimo de pares | **adiado pelo dono (2026-12-31)** para depois do SFT-r2; ver `piloto/RESULTADO_PILOTO.md` |
| ajustar ou não o prompt contra fórmulas repetidas, tópicos duplicados e anglicismos | **fechado (2026-12-31): fica o prompt atual.** As duas versões testadas não passaram (`prompt/RESULTADO_PROMPT.md`) |
| conferir tipo dos campos e número de temas nas respostas da API | **fechado (2026-12-31):** aprovado pelo dono. Menos de 6 temas ou campo que não é texto: recusa e refaz uma vez; se repetir, o bucket fica sem alvo. `rodada2_api.cliente_conferido`, só na rodada 2 |
| critério de sucesso de final × API | antes de abrir os reservados |

As outras decisões da proposta estão fechadas na tabela do início.
