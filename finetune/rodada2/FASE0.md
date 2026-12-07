# FASE 0 — rodada 2 (inventário, licenças, reserva, testes baratos preparados)

Data: 2026-12-07. Etiquetas: **MEDIDO** (lido de arquivo ou calculado sobre o disco), **ESTIMADO** (conta sobre preço ou tamanho registrado), **PROPOSTO** (decisão a tomar no gate), **NÃO VERIFICADO** (não foi possível checar nesta fase).

Nada foi treinado. Nenhuma chamada paga foi feita (teto de US$ 1,00 não usado; os preços vêm do catálogo do Featherless de 2026-11-08 já salvo no repositório). Nada foi publicado.

Frente: este registro fica na worktree `espectro-24-finetune` (branch `finetune`). O checkout principal (`r2-resumo-de-trama`, importação manual) não foi tocado.

---

## 1. Reserva da avaliação (MEDIDO)

Arquivo: `finetune/rodada2/AVALIACAO_RESERVADA.json` (commit `93142cd`, em commit próprio). Gerado por `scripts/finetune/reserva_avaliacao.py --gerar`, semente **20261207**. Guarda: `recusar_reservados()`, ligada em `montar_dataset_treino.py`, `montar_dataset_smoke.py` e `montar_dataset_smoke_qwen3.py`. Testes: `tests/test_reserva_avaliacao.py`, 6 passando.

**Quem está fora do pool (MEDIDO):** qualquer filme que passou por treino, validação ou teste da rodada 1, pelo C22 (incluído ou excluído) ou pelo dev da guarda (`guarda/dev_pares.json`, 90 filmes). Sobram **51 publicados pela API** e **3 não publicados com corpus**.

**Reserva (23 filmes):**
- 20 publicados pela API, sorteados do pool de 51.
- 3 não publicados (forrest-gump, grave-of-the-fireflies, la-la-land), a gerar pelos dois lados no fim.
- Excluídos por cautela: `obsession-2025` e `obsession-2026` (família ABERTO C13) e `primetime-2026` (resultado não versionado no checkout principal). `la-la-land` foi retido pelo dono (commit `91fac11`); incluí-lo na reserva precisa de confirmação.

**Dev (10 filmes, MEDIDO):** não reservados e fora da rodada 1, para o quantização e o descompasso de prompt. Nunca entram em treino.

**Poder (ESTIMADO, `finetune/poder.md`):** ICC 0,023 medido na rodada 1; base de 2,2% sem apoio; 18 bullets por filme; α 0,05; poder 0,80. Com 23 filmes o menor aumento detectável fica perto de **+4,8 pp** (interpolação entre 20 filmes, +5,3 pp, e 25, +4,6 pp). Esse cálculo é para a taxa "sem apoio". A métrica principal proposta é a preferência cega do dono, que é binária e tem outro cálculo: **PROPOSTO** fazê-lo no gate.

**Estratificação (MEDIDO, com falha declarada):** recepção **não pôde ser usada**. Os 52 filmes do pool estão com perfil `etapa2` no consenso (recepção ainda não classificada); a reserva carrega `perfil_grupo = etapa2` ou `sem_perfil`. Estratifiquei só por tercil de tamanho de corpus (`n_reviews`). **PROPOSTO:** classificar a recepção desses filmes antes de congelar a reserva, ou aceitar a estratificação por tamanho e registrar.

**Regra:** filme reservado publicado pela API continua no site, mas não entra em treino. Publicar um reservado é permitido; ele só não pode virar exemplo de treino.

---

## 2. Inventário por fonte

### 2.1 Proveniência dos textos publicados (MEDIDO, contagem de `resultado/*.json` por `provider`)

| Estágio | Provedor / modelo | Filmes |
|---|---|---|
| síntese | Featherless, `DeepSeek-V4.1-Flash-1017` | 70 |
| síntese | modelo local, `espectro-qwen3-8b-treinado` | 12 |
| narrativa_selecao | Gemini, `gemini-3.7-flash` | 99 |
| veredito | Gemini, `gemini-3.7-flash` | 80 |
| condições | Gemini | 97 |
| condições | Featherless, DeepSeek V4.1-Flash-1017 | 82 |
| rotulagem | Featherless, DeepSeek V4.1-Flash-1017 | 82 |

Observações:
- Na pasta de publicados, o `provider` só marca Featherless para V4.1-Flash-1017. A época **V4-Flash** do `split.json` (31 filmes do catálogo-35) não tem provedor gravado no `resultado`. **NÃO VERIFICADO:** se foi API oficial da DeepSeek ou Featherless.
- O C22 tem 35 filmes (30 publicados). Só 12 arquivos de `resultado` marcam `provider: local`; o restante do C22 não tem o campo gravado. Contagem por bucket do C22 fica em `finetune/c22/`.

### 2.2 Tabela de fontes com elegibilidade para treino

| Fonte | Filmes / unidades | Período | Gerado por | Licença / termos | Elegível para treino |
|---|---|---|---|---|---|
| Síntese DeepSeek V4.1-Flash (Featherless) | 70 filmes, ~210 buckets | 2026-09 a 2026-11 | DeepSeek via Featherless | pesos MIT (ver §3); termos do Featherless **NÃO VERIFICADO** | **Condicional**: ver §3 |
| Síntese da época V4-Flash | 31 filmes | 2026-07 a 2026-09 | DeepSeek (provedor **NÃO VERIFICADO**) | ToS DeepSeek API §4.2(3) (registro de 2026-10-20) | **Condicional**: depende do provedor |
| Síntese pelo modelo local (treinado) | 12 arquivos marcados `local` | 2026-11 | Qwen3-8B + LoRA (rodada 1) | licença do Qwen3 **NÃO VERIFICADO** | **Não** (sai do próprio ciclo; ver §4) |
| Narrativa, veredito e condições Gemini | 99 / 80 / 97 filmes | 2026-09 a 2026-11 | Gemini 3.7 Flash | Gemini API Additional Terms: proibido desenvolver modelo concorrente | **NÃO** |
| Condições Featherless (DeepSeek) | 82 filmes | 2026-09 a 2026-11 | DeepSeek via Featherless | como a síntese Featherless | **Condicional** |
| Revisão manual do dono, lote 141 (piloto-18) | 141 itens, 18 filmes | 2026-09-13 | Texto de partida do Gemini + revisão externa + correção do dono | os termos do Gemini incidem sobre o texto de partida | **Ver §5** |
| Revisão manual do dono, lote 366 (condicoes-44) | 366 itens, 44 filmes | 2026-09-16 | `provider: gemini`, `gemini-3.7-flash` (MEDIDO no JSON) + correção do dono | idem | **Ver §5** |
| Gabarito humano (dono) | 832 trechos: 594 bullets + 238 condições | 2026-11 | dono (leitura) | próprio | **Sim** (ver §5.3) |

### 2.3 Dados de preferência (MEDIDO, sobre os arquivos)

- **Gabarito 832 (`finetune/revisor/gabarito.jsonl`):** 279 S e 553 N de voto de filme; defeitos: nenhum 761, spoiler 29, escrita 21, condição invertida 7, outro 15. Partição: validação 253, calibração 579.
- **Pares de correção (antes/depois da guarda, `guarda/dev_pares.json`):** 1.525 pares, mas **não são pares de preferência**; são reescritas de quantidade. Por fonte: publicado_treino 570, treinado 434, publicado_teste 283, base 238.
- **Pares local × API:** **não contado nesta fase** (existe `finetune/dados_candidatos/featherless-2026-11-08/pares_candidatos_recuperados.jsonl`; contagem pendente).
- **Separação por tipo de defeito para pares DPO:** possível só com N e ressalvas; os 19 N da repescagem C22 e as 9 ressalvas de `RESSALVAS_LEITURA.md` dão a base inicial. **PROPOSTO:** montar os pares só depois da decisão sobre §5.

### 2.4 Reamostragem de reviews (MEDIDO sobre `dados/bruto` e `resultado/votacao-3`)

A amostra publicada usa cota de 40 por bucket, mínimo de 150 caracteres, sem spoiler, e é a população inteira que a síntese vê (sem sorteio).

Reviews classificadas no consenso e **ainda não usadas** na amostra publicada (≥150 caracteres, sem spoiler), somadas sobre os 210 filmes do bruto:

| Bucket | Disponíveis |
|---|---|
| positivas | 1.926 |
| medianas | 1.904 |
| negativas | 1.806 |

Por filme publicado, há ≥40 reviews novas por bucket em: positivas 38, medianas 39, negativas 34 (de 180 publicados). Há ainda ~114 mil reviews do bruto **sem classificação** (`sem_bucket`), que exigiriam classificação antes do uso (custo: **ESTIMADO** na Fase 1 da rodada, não nesta).

---

## 3. Licenças (o que o texto diz)

### 3.1 Pesos do DeepSeek-V4.1-Flash — **MEDIDO** (consulta de 2026-12-07)
- Fontes lidas: model card <https://huggingface.co/deepseek-ai/DeepSeek-V4.1-Flash> e `LICENSE` em <https://huggingface.co/deepseek-ai/DeepSeek-V4.1-Flash/raw/main/LICENSE> (HTTP 200).
- Licença: **MIT**. O model card diz: "This repository and the model weights are licensed under the MIT License."
- O `LICENSE` é o texto MIT padrão, com "Copyright (c) 2023 DeepSeek".
- **Nem o LICENSE nem o model card mencionam uso das saídas para treinar outros modelos.** Não há Use Policy nem restrição adicional nesses dois documentos.
- Limite: o model card lista provedores de inferência de terceiros, que podem ter termos próprios. Não verifiquei o relatório técnico.

**Resposta à pergunta "as saídas podem treinar outro modelo?":** pelo texto da licença dos pesos, nada proíbe. Pelo caminho Featherless, **NÃO VERIFICADO**: a página de termos (<https://featherless.ai/terms>) não carregou na consulta de hoje (erro de leitura do fetch, sem conteúdo). O trecho de busca que apareceu fala de "Model-Generated Content" mas não mostra a cláusula de titularidade nem a de treino. Sem essa leitura, não dá para dizer que a via Featherless está livre.

### 3.2 DeepSeek API oficial (registro de 2026-10-20, não reconsultado)
- ToS da DeepSeek Open Platform, §4.2(3): saídas podem ser usadas para "training other models (such as model distillation)". Vale só se a síntese veio da API oficial (ver §2.1: ainda não verificado).

### 3.3 Gemini — **NÃO elegível**
- Gemini API Additional Terms, "Use Restrictions": proibido usar os serviços para desenvolver modelos que concorram com eles. Registro de 2026-10-20.

### 3.4 Alternativas permissivas no catálogo Featherless (ESTIMADO, `resultado/featherless-etapa1-2026-11-08/catalogo.md`)

Modelos com tamanho viável para professor e licença **a confirmar na fonte** (não li os cartões nesta fase):

| Modelo (ID exato) | Contexto | US$/M entrada / saída | Licença esperada | Observação |
|---|---|---|---|---|
| `deepseek-ai/DeepSeek-V4.1-Flash` | 262144 | 0,30 / 1,20 | MIT (medido, §3.1) | já é a fonte atual |
| `deepseek-ai/DeepSeek-V4.1-Flash-1017` | 262144 | 0,225 / 0,90 | MIT (mesma família; **verificar** o cartão da versão -1017) | fonte atual da síntese |
| `openai/gpt-oss-20b` | 131072 | 0,04 / 0,15 | Apache-2.0 (**verificar**) | barato; qualidade em PT a medir |
| `Qwen/Qwen3-30B-A3B-Instruct-2507` | 262144 | 0,125 / 0,45 | Apache-2.0 (**verificar**) | MoE; PT razoável |
| `Qwen/Qwen3-32B` | 32768 | 0,102 / 0,493 | Apache-2.0 (**verificar**) | contexto 32k basta (síntese precisa ~7k) |

**Custo estimado de gerar síntese + condições** (ESTIMADO, contas abaixo; sem chamada feita):
- Síntese: 294 chamadas (98 filmes × 3 buckets), ~5.800 tokens de entrada e ~700 de saída por chamada.
- Condições: 98 chamadas, ~3.800 de entrada e ~300 de saída.

| Teacher | Síntese | Condições | Total |
|---|---|---|---|
| DeepSeek-V4.1-Flash-1017 (Featherless) | ~US$ 0,57 | ~US$ 0,11 | **~US$ 0,68** |
| Qwen3-32B | ~US$ 0,28 | ~US$ 0,05 | **~US$ 0,33** |
| gpt-oss-20b | ~US$ 0,10 | ~US$ 0,02 | **~US$ 0,12** |

Os valores são ordens de grandeza: não contam repetições, retentativas e os 3 filmes da reserva a gerar.

---

## 4. Testes baratos (preparados; o dono roda no Windows; **nada rodado**)

Os scripts e kernels ainda não foram escritos nesta fase. O que é necessário para cada um está abaixo; a escrita dos kernels fica para o próximo passo, depois do gate, para evitar código que mude com a decisão de §5 e §6.

### 4a. Quantização (Q4_K_M, Q6_K, Q8_0 do treinado da rodada 1)
- Pré-requisito: adaptador da rodada 1 (`kaggle/treino_saida_qwen3/treino/qwen3-8b-treinado__12288`, checkpoint-70), **mesmo caminho de exportação** do Q4_K_M que já foi usado: llama.cpp commit `6d194531…`, base `unsloth/Qwen3-8B-unsloth-bnb-4bit` revisão `62efd7f9…`.
- Só exportação em kernel Kaggle; sem treino.
- Medidas: erros de escrita (validador de alfabeto e dicionário, já existentes), quantidade antes da guarda, tempo por bucket, cabe no notebook (RAM livre).
- Entrada: os 10 filmes **dev** de `AVALIACAO_RESERVADA.json` (não reservados, fora da rodada 1).
- Bloco 0: conferir sha256 do adaptador e do commit do llama.cpp; abortar se diferir.

### 4b. Descompasso de prompt
- Mesmo modelo treinado, mesmos 10 filmes dev, dois prompts: o antigo (do treino) e o atual (com a régua de spoiler).
- Medidas: as de 4a, mais os trechos que o revisor LLM congelado marca como spoiler (**só como indicador**; o revisor foi negativo em todos os tipos na validação, `finetune/revisor/RELATORIO.md`).

### 4c. Viabilidade de modelo maior (~14B) em QLoRA na T4 (Kaggle T4×2)
- Não verificado nesta fase: a documentação do Unsloth e os números medidos com o Qwen3-8B (E1: pico 10,463 GiB a 14.336 tokens; E3: 27,06 s/passo) são a base da estimativa.
- Estimativa de tempo por bucket: **ESTIMADO** a partir do E3 do 8B, escalado pela proporção de parâmetros (~1,75×): ~47 s/passo, ~5,5 h para 140 × 3 passos. Estimativa grosseira; medir antes de decidir.
- Para o 14B em QLoRA na T4 de 16 GB, o pico do 8B (10,5 GiB) deixa pouca margem; **PROPOSTO:** tratar como não viável sem medida, e testar só com comprimento de 12.288 e batch 1.

---

## 5. Condições e revisões manuais (decisão do dono)

1. **Gemini** (97 condições, 99 narrativas, 80 vereditos): **não elegível**, pelos termos.
2. **Condições Featherless** (82 filmes): elegíveis só se §3.1 for resolvido para o Featherless.
3. **Revisões manuais (lote 141 e 366):** os dois partiram de textos do Gemini (lote 366 medido em `provider: gemini`; lote 141 pela revisão externa e pela correção do dono, em `docs/arquivo-de-estudos/revisao-condicoes/`). O dono revisou e corrigiu, mas a base é Gemini. **PROPOSTO:** duas opções para o dono decidir:
   - (a) tratar como dado do dono: as frases que o dono corrigiu ou aprovou ficam; o que sobrou do texto Gemini sai do treino;
   - (b) excluir os dois lotes do treino e usar só o gabarito.

   O dono decide. Nenhum dos dois foi feito.

---

## 6. Desenho da rodada 2 (PROPOSTA para o gate)

**Variantes da ablação:** base (Qwen3-8B sem ajuste), SFT da rodada 1 (já existe, reavaliar com prompt novo), SFT com mais dados (depende de §5 e da reamostragem de §2.4), SFT + DPO (depende dos pares de §2.3), quantizações Q4/Q6/Q8 do melhor, e um modelo maior **só se** §4c for viável.

**Tarefas:** síntese e condições.
- Síntese: validadores existentes (ortografia, quantidade, alfabeto).
- Condições: validadores existentes (R13, eixo livre, invertida) e leitura cega do dono, local × API, com o critério escrito antes (PROPOSTO: ganha quem o dono prefere, com empate permitido, por condição).

**Métrica principal (PROPOSTA):** preferência cega do dono por bucket ou condição, local × API, nos 23 filmes reservados.
**Secundárias:** erros de escrita, juiz de apoio (`gpt-oss:20b` v2.2, só registro), spoiler (indicador), quantidade.

**Orçamento (ESTIMADO):**
- Kaggle: quantização e exportação ~1–2 h por versão; treino do 8B ~3,7 h por rodada (medido na rodada 1).
- Windows: geração local de 23 filmes × 3 buckets ~2,3 h (168 s × 69 chamadas, mediana medida no C22).
- Featherless: US$ 0,12 a 0,68 por teacher para gerar (§3.4); US$ 0 até aqui.

---

## 7. Pendências antes do gate

1. Ler os termos do Featherless (fetch falhou com erro de cabeçalho; tentar pelo navegador ou pelo dono colar o texto).
2. Confirmar a licença das alternativas (§3.4) nos cartões dos modelos.
3. Confirmar o provedor da época V4-Flash (31 filmes).
4. Classificar a recepção dos 52 filmes do pool (para estratificar a reserva por recepção).
5. Decidir sobre `la-la-land` na reserva e sobre `obsession`, `primetime-2026`.
6. Decidir sobre os lotes 141 e 366 (§5).
7. Contar os pares local × API.
8. Escrever os kernels de quantização e prompt (§4a, §4b) depois do gate.

⏸ **PARE: o dono decide §5, o item 1 e o item 4 antes de qualquer código de teste.**
