# FASE 0 — rodada 2 (inventário, licenças, reserva, testes baratos preparados)

Data: 2026-12-07; complemento em 2026-12-14 (§8), que fecha as pendências de §7 que não dependiam do dono. Etiquetas: **MEDIDO** (lido de arquivo ou calculado sobre o disco), **ESTIMADO** (conta sobre preço ou tamanho registrado), **PROPOSTO** (decisão a tomar no gate), **NÃO VERIFICADO** (não foi possível checar nesta fase).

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

**Atualizado em 2026-12-14 (§8.4):** os scripts, o kernel e os comandos estão escritos, e o plano está feito: `finetune/rodada2/COMANDOS_FASE0.md`. O texto abaixo é o de 07/12.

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

Situação de cada item em 2026-12-14: §8.8.

---

## 8. Complemento (2026-12-14)

Mesma frente, mesma worktree (`espectro-24-finetune`, branch `finetune`). A reserva v1 (`93142cd`) **não mudou**.
Nada foi treinado. Gasto: **US$ 0** (nenhuma chamada paga; as consultas foram a páginas públicas). Nada foi
publicado. Os arquivos da frente de lotes e da importação manual não foram tocados.

### 8.1 Reserva: conferências depois de 07/12 (MEDIDO)

- **Nenhum treino desde 07/12**, então nenhum reservado entrou em treino. A guarda `recusar_reservados` continua
  nos 3 montadores de dataset.
- **Registros candidatos de outras frentes com filme reservado ou dev** (`reserva_avaliacao.py --auditar`, saída
  em `finetune/rodada2/auditoria_candidatos.json`). São candidatos **não incorporados** ao treino: só leitura,
  nada editado.

  | registro | filmes | reservados | dev |
  |---|---|---|---|
  | `featherless-2026-11-08/pares_candidatos_recuperados.jsonl` (checkout principal, fora do git) | 76 | 12 | 6 |
  | `lotes-5-6-7-2026-12-01` | 12 | 6 | 2 |
  | `lotes-8-9-2026-12-06` (versionado em `d46ec07`) | 6 | 1 (`eternal-sunshine-of-the-spotless-mind`) | 1 (`the-incredibles`) |
  | `lotes-10-13-2026-12-07` (versionado em `d46ec07`) | 19 | 0 | 0 |

  Somando os quatro: 101 filmes distintos; 20 são reservados ou dev, 47 já foram vistos pela rodada 1 em algum
  papel (treino, validação, teste, C22 ou guarda) e 34 estão livres.
- **Furo de trava (MEDIDO, não corrigido aqui):** a trava da frente de lotes
  (`tests/test_dados_candidatos.py` → `gerar_candidatos_sintese_featherless.exclusoes()`) protege C22, split e
  avaliações auxiliares, mas **não lê `AVALIACAO_RESERVADA.json`**. Por isso o registro dos lotes 8-9 entrou no git
  com 1 reservado e 1 dev. Ainda não há dano: o montador do dataset recusaria. **PROPOSTO:** a frente de lotes
  inclui a reserva em `exclusoes()`. O código é dela; esta frente não mexe.
- **Recepção (MEDIDO por proxy):** o `perfil` do consenso continua `etapa2` nos 33 filmes de reserva + dev, e a
  estratificação por recepção segue impossível pelo consenso. Proxy: média das notas do `histograma_bruto` do
  Letterboxd. O pool inteiro fica entre **3,74 e 4,59 estrelas** (cortes de tercil 4,154 e 4,262). A reserva cai
  em 5 / 9 / 8 por tercil, mais 1 sem histograma (`grave-of-the-fireflies`); o dev em 5 / 2 / 3.
  **Limitação para o TCC:** a reserva não tem nenhum filme mal recebido. O resultado vale para clássicos bem
  avaliados, e qualquer generalização tem de dizer isso.
- **Amostra de entrada do teste:** o `plano` monta os buckets pelo `dados/bruto` **atual**. Parte dos brutos foi
  reimportada à mão depois da publicação (ex.: `the-matrix`, `ordenacao_origem: importacao_manual`). A amostra do
  teste pode não ser a publicada. Isso não afeta (a) nem (b), que comparam variantes locais entre si na MESMA
  entrada congelada. Não conferido filme a filme.
- **Pool novo (MEDIDO):** os lotes 10-13 (`4be0914`) publicaram 19 filmes pela API que nenhum modelo local viu.
  Somados aos 21 `livres_nao_reservados`, há 40 candidatos para aumentar a reserva (§8.2).

### 8.2 Poder da métrica principal (ESTIMADO)

O cálculo de 07/12 era para a taxa "sem apoio". A preferência cega local × API é outra métrica: teste do sinal
sobre os não-empates, efeito de desenho por filme (DEFF = 1 + (m − 1)·ICC), 20% de empates suposto, α 0,05
bilateral, poder 0,80. O ICC da preferência **não foi medido** (o 0,023 é do "sem apoio"), então mostro uma faixa.
Condições: mediana de **7 por filme** (MEDIDO em 197 resultados publicados; mín. 4, máx. 11).

Menor desvio detectável em torno de 50% de preferência:

| filmes | síntese (3 buckets/filme), ICC 0 → 0,2 | condições (7/filme), ICC 0 → 0,2 |
|---|---|---|
| 23 (reserva atual) | ±18,9 → ±21,3 pp | ±12,3 → ±17,1 pp |
| 30 | ±16,5 → ±18,7 pp | ±10,8 → ±15,0 pp |
| 40 | ±14,3 → ±16,2 pp | ±9,4 → ±13,0 pp |

**Leitura:** com 23 filmes, a preferência por bucket só separa algo como 50% × 70%. Para o TCC isso é grosso.
**PROPOSTO (decisão do dono):** reserva v2 com +17 filmes (para 40), sorteados com a mesma semente e regra entre
os 40 candidatos de §8.1, gravada como versão nova em commit próprio, antes de qualquer treino. Custo: esses
filmes saem do pool de treino da rodada 2, incluindo 17 dos 19 do registro dos lotes 10-13. Alternativa: manter
os 23 e declarar o limite de poder.

### 8.3 Licenças e termos (MEDIDO; consulta de 2026-12-14; sem parecer jurídico)

**Featherless, termos de serviço** (<https://featherless.ai/terms>, HTTP 200, "Last updated: Monday June 10th, 2024").
- §5: as saídas ("Model-Generated Content") contam como "Your Content", e o usuário mantém a titularidade delas.
- §3: a Featherless não licencia os modelos ao usuário. Quem usa é "solely responsible for complying with the
  terms of all models you use".
- **Não há cláusula que restrinja usar saídas para treinar outro modelo** (nem destilação, nem "modelo
  concorrente"). As cláusulas mais próximas proíbem fazer engenharia reversa dos modelos e extrair dados da
  plataforma por raspagem; nenhuma das duas fala de saída como dado de treino.
- §3 também diz: "Individual plans are for interactive use or proto-typing and experimentation by the purchaser."
  **Pergunta ao dono:** qual é o plano da conta? Gerar dado de treino em lote cabe em "experimentation" num TCC,
  mas o texto não diz isso de forma expressa.
- Limite: li a página como texto extraído pelo fetch, não o HTML bruto. Para citar no TCC, conferir a página ao vivo.

**Cartões no Hugging Face** (todos HTTP 200; LICENSE lido em cada um):

| modelo | licença | observação |
|---|---|---|
| `deepseek-ai/DeepSeek-V4.1-Flash-1017` | MIT ("This repository and the model weights are licensed under the MIT License.") | é o professor atual da síntese e das condições pelo Featherless |
| `deepseek-ai/DeepSeek-V4.1-Flash` | MIT (mesmo texto) | |
| `openai/gpt-oss-20b` | Apache-2.0; `USAGE_POLICY` só pede cumprir a lei | 21B total / 3,6B ativos |
| `Qwen/Qwen3-32B` | Apache-2.0 | "100+ languages" |
| `Qwen/Qwen3-30B-A3B-Instruct-2507` | Apache-2.0 | MoE 30,5B / 3,3B ativos |
| `Qwen/Qwen3-8B` (o aluno) | Apache-2.0 | o modelo ajustado herda Apache-2.0 |
| `Qwen/Qwen3-14B` (aluno maior) | Apache-2.0 | |

Nenhum cartão e nenhum LICENSE fala de usar saídas para treinar outro modelo. Nenhum cita o português pelo nome.

**Resposta à pergunta da fase:** pelo texto, **as saídas do DeepSeek-V4.1-Flash via Featherless podem treinar
outro modelo**. A licença MIT dos pesos não restringe as saídas, e os termos do Featherless dão a titularidade
delas ao usuário, sem restrição de treino. Fica uma ressalva: o plano individual (pergunta acima). Como a
licença não proíbe nem é ambígua, a lista de professores alternativos de §3.4 vira só plano B. Agora as
licenças dela estão confirmadas (Apache-2.0).

**Provedor da época V4-Flash (MEDIDO pelo código dos commits que publicaram):** em `31c4635` (catalogo-35),
`1253eb7` (expansao-53) e `7d2fa09` (expansao-99), `synthesize.py` só chama `https://api.deepseek.com`. O cliente
do Featherless só entra em `b3b33e8` (2026-11-24). Então **toda a síntese-alvo da rodada 1 veio da API oficial da
DeepSeek**, e vale o §4.2(3) dos termos da DeepSeek Open Platform (registro de 2026-10-20, **não reconsultado
hoje**): "training other models (such as model distillation)". Limite: isso é o caminho do código, não um log
por chamada. Os 70 filmes que hoje marcam `provider: featherless` são regerações posteriores.

**Elegibilidade atualizada (PROPOSTO, decide o dono):**

| fonte | elegível? |
|---|---|
| síntese DeepSeek, API oficial (época V4 e V4.1 até 2026-09) | **sim** (§4.2(3)) |
| síntese e condições DeepSeek via Featherless | **sim pelo texto**, com a ressalva do plano |
| Gemini (narrativa, veredito, condições) | **não** |
| revisões manuais 141 e 366 (base Gemini) | decisão do dono (§5) |
| gabarito, N, ressalvas (leitura do dono) | sim |

### 8.4 Testes baratos (a) e (b): preparados; o plano está feito (MEDIDO)

- `scripts/finetune/rodada2_testes.py`: `plano` (Mac), `importar` e `gerar` (Windows), `medir` e `revisor`
  (Mac). O `revisor` é pago e só roda com `--aval-do-dono`.
- `scripts/finetune/kaggle/kernel_quant/`: reexporta Q4_K_M, Q6_K e Q8_0 a partir do `adaptador_escolhido/`
  (checkpoint-70) pelo caminho do `treino.py`, com o llama.cpp `6d194531…` em bloco idêntico (testado).
  O bloco 0 confere o sha256 dos 5 arquivos do adaptador antes de instalar qualquer coisa. O Q4 reexportado
  serve só de prova de reprodutibilidade (`q4_reproduz`), porque os três juntos não cabem nos 20 GB de saída.
- **Plano feito no Mac** (`finetune/rodada2/testes/plano.json`, sha256 `3685d5a3…`): 30 buckets dos 10 filmes
  `dev`, de 23 a 40 reviews por bucket, prompt de 3.018 a 10.824 tokens (treino) e de 3.318 a 11.124 (atual,
  +300 da régua), `num_ctx` de 7.168 a 16.384. O system do treino foi tirado do `treino.jsonl` e é único por
  bucket. O de `negativas` tem o mesmo sha (`0f86c667…`) do par do E5 da viabilidade, o que confirma que é o
  prompt com que o modelo treinou.
- Guardas: o plano recusa filme fora do `dev` e filme reservado. O `gerar` recusa se o `src` não reproduzir o
  system atual do plano, se a entrada ou a mensagem do usuário mudarem, ou se o GGUF não for o do log do kernel.
- `tests/test_rodada2_testes.py` e `tests/test_reserva_avaliacao.py`: **16 passando**.
- Comandos com bloco 0, guardas e ⏸ PARE: `finetune/rodada2/COMANDOS_FASE0.md`.
- **Cabe no notebook? (ESTIMADO; Windows com 15,19 GB de RAM):** com o Q4_K_M (5,03 GB) a RAM livre mínima
  medida foi 5,68 GB a 18k de contexto. O Q6_K (~6,7 GB) deve deixar ~4,0 GB livres; o Q8_0 (~8,7 GB), ~2,0 GB,
  que é o limite da guarda. O Q8 provavelmente cai nos buckets de 15–16k; o `gerar` registra isso como
  `fora_por_memoria`, e esse registro é a resposta.
- **Tempo (ESTIMADO):** Kaggle 1 h a 1 h 20. Windows ~7 h ao todo: Q4 ~1,4 h por variante (mediana do C22,
  168 s/bucket), Q6 ~1,9 h, Q8 ~2,4 h (escala pelo tamanho do arquivo, sem medida).
- **Revisor (indicador de spoiler em (b)):** ESTIMADO US$ 0,015–0,03, teto de US$ 0,10 no código. Precisa do aval.

### 8.5 Modelo de ~14B em QLoRA na T4 (fontes de 2026-12-14 + números da rodada 1)

**Fontes (MEDIDO, Unsloth Docs, redirecionadas para `unsloth.ai/docs/…`; o blog `unsloth.ai/blog/qwen3` deu 403):**
- Requirements: QLoRA 4-bit, **8B: 6 GB; 14B: 8,5 GB**, "these numbers are the absolute minimum". A tabela não
  diz o comprimento de contexto.
- Qwen3: "Qwen3 (14B) fits comfortably in a Google Colab 16GB VRAM Tesla T4 GPU", com `max_seq_length = 2048`
  como padrão recomendado "for testing".
- Benchmarks: há contexto por VRAM só para o Llama 3.1 8B (16 GB → 40.724 tokens). Não há linha de 14B.
- Multi-GPU: "currently supports multi-GPU setups through libraries like Accelerate and DeepSpeed"; o suporte
  oficial está "soon". A divisão do modelo é por `device_map = "balanced"`. Nada cita o Kaggle T4×2.

**Conta (ESTIMADO) contra o medido da rodada 1:**
- Qwen3-8B, QLoRA a 12.288 numa T4: coube. O pico medido do smoke foi 10,46 GiB a 14.336, de 14,56 GiB utilizáveis.
- Qwen3-14B: pesos 4-bit ~+3,3 GB; embedding e `lm_head` 16-bit ~+0,6 GB; ativações ~×1,3 (hidden 5.120 × 4.096,
  40 × 36 camadas). Pico estimado de **~15–16 GiB a 12.288, acima dos 14,56 GiB**: **não cabe numa T4 com o
  comprimento da rodada 1** (o maior exemplo do treino tem 12.014 tokens). Para caber, seria preciso cortar
  exemplos longos (muda o dataset) ou dividir o modelo nas 2 T4 (caminho sem suporte oficial, não testado).
  Referência: o Gemma 4 12B caiu por OOM a 12.288 na T4 (14,30 GiB, MEDIDO em 22/10).
- Tempo de treino, se coubesse: rodada 1 com 125,5 s/passo (13.176,5 s / 105 passos, MEDIDO). 14B a ~1,8× isso
  dá ~226 s/passo, **~6,6 h** para 3 épocas. Fica dentro das 12 h do Kaggle; dividido nas 2 T4, mais lento.
- Notebook: o Q4_K_M do 14B tem ~9,0 GB. A RAM livre cairia para ~1,7 GB, abaixo da guarda de 2 GB: **não cabe
  no regime atual de inferência**. Com contexto menor, talvez. A geração cairia de 3,46 para ~1,9 tok/s, uns
  **~400 s por bucket** (2,4× o 8B).
- **PROPOSTO:** o 14B fica fora da ablação principal. Se o dono quiser a variante, o primeiro passo é um E1 de
  memória no Kaggle (~1 h, US$ 0) a 12.288 e a 8.192, antes de qualquer outro gasto.

### 8.6 Dados de preferência (MEDIDO)

- **Gabarito (832 trechos; um trecho pode ter mais de um rótulo):** lado API 571 trechos e lado local (lote 1)
  261. Defeitos: spoiler 29 (API 20, local 9), escrita 22 (13, 9), condição invertida 7 (5, 2), outro 15 (15, 0).
  São 73 rótulos de defeito. Cada um é um **"rejeitado" sem "escolhido"**: para virar par, precisa de uma
  versão corrigida (regeração aprovada pelo dono, ou correção manual dele).
- **Pares local × API na MESMA entrada (C22, `c22/producao` × `c22-api-2026-12-01`):** 18 filmes publicados pela
  API têm também a síntese local da mesma amostra, ou seja **54 pares de bucket**. Eles **não têm rótulo de
  preferência**: o dono leu os dois lados só em 3 filmes (1917, conclave, dallas-buyers-club). Mais 5 filmes do
  C22 não publicados podem ter os dois lados em `execucoes/` (não contado).
- **Regeração dos 8 N** (`1e55ce9`): 4 viraram S. Original reprovado contra regerado aprovado no mesmo filme dá
  até 4 pares naturais, todos do tipo spoiler.
- **Condições:** 12 invertidas e 2 de eixo livre saíram do ar pela regra (`e0aa516`, `77e6098`), e a R13 retém
  pares (+3 em `4be0914`). São "rejeitados" rotulados por regra. A contagem fina por tipo fica para a Fase 1.
- **PROPOSTO:** DPO só com pares em que o "escolhido" passou pela leitura do dono. O resto fica fora do
  DPO.

### 8.7 Reamostragem

Os números de §2.4 são de 07/12 e **não foram recontados**. Desde então, lotes 10-13 e reimportações mudaram
`dados/bruto`. Recontar na Fase 1, antes de qualquer uso.

### 8.8 Situação das pendências de §7

| # | pendência | estado |
|---|---|---|
| 1 | termos do Featherless | **fechado** (§8.3); fica a pergunta do plano individual |
| 2 | licenças das alternativas | **fechado** (§8.3; todas Apache-2.0) |
| 3 | provedor da época V4-Flash | **fechado**: API oficial da DeepSeek (§8.3) |
| 4 | recepção da reserva | **proxy medido** (§8.1); o consenso segue `etapa2`. Dono decide se basta |
| 5 | `la-la-land`, `obsession`, `primetime-2026` | **dono** |
| 6 | lotes 141 e 366 | **dono** (§5) |
| 7 | pares local × API | **fechado**: 54 pares de bucket sem rótulo, 3 filmes lidos dos dois lados (§8.6) |
| 8 | kernels e comandos de (a) e (b) | **fechado** (§8.4); falta o dono rodar |
| novo | furo da trava dos candidatos | **PROPOSTO** à frente de lotes (§8.1) |
| novo | tamanho da reserva (23 × 40) | **dono** (§8.2) |
| novo | 14B | **PROPOSTO** fora da ablação; E1 opcional (§8.5) |

⏸ **PARE: o dono decide §5, §8.2 (tamanho da reserva), o plano do Featherless (§8.3) e se roda os testes (a)/(b)
(`COMANDOS_FASE0.md`) antes do gate da rodada 2.**

---

## 9. Decisões do dono sobre a Fase 0 (2026-12-14)

### 9.1 Reserva v2: 40 filmes (FEITO, commit próprio `7116351`)

- Leitura da decisão: a reserva **total** passa a 40. Os 23 da v1 e os 10 do dev ficam. Os **17 novos** foram
  sorteados entre os **40 candidatos** que a decisão nomeia: os 19 dos lotes 10-13 e os 21 livres da v1.
- Mesma semente (**20261207**) e mesma estratificação (perfil do consenso × tercil de `n_reviews`, tercis
  calculados entre os candidatos, alocação pelo maior resto). Todos os candidatos estão `etapa2`, então o estrato
  é só o tercil: 6 / 5 / 6.
- Dados: árvore de `origin/main` `5e3c3b9`, extraída por `git archive`. Os brutos dos lotes 10-13 não estão no
  checkout principal (`9a05baf`).
- Sorteados: avengers-infinity-war, back-to-the-future, die-hard, hotel-rwanda, jurassic-park,
  leon-the-professional, no-country-for-old-men, one-flew-over-the-cuckoos-nest, shrek-2, star-wars, the-batman,
  the-intouchables, the-pianist, the-seventh-seal, the-sixth-sense, the-terminator, up. Dos 17, 7 são dos lotes 10-13.
- O arquivo agora tem `reservado_desde` (a data de cada filme: 2026-12-07 ou 2026-12-14). Nenhum dos 50
  (reserva + dev) foi visto por modelo local (testado). O plano dos testes baratos continua válido: o dev não mudou.
- **Poder com 40 (ESTIMADO, §8.2):** a preferência cega detecta desvio de ±14,3 a ±16,2 pp em torno de 50% na
  síntese (3 buckets por filme, ICC de 0 a 0,2) e de ±9,4 a ±13,0 pp nas condições (7 por filme).
- **Limitação de recepção, declarada no TCC (MEDIDO, média do `histograma_bruto` do Letterboxd):** o pool de
  candidatos (v1 + lotes 10-13, 73 filmes) vai de **3,73** (`the-conjuring`) a **4,59** estrelas. Os 40
  reservados vão de **3,76 a 4,54**; 35 estão em ≥ 4,0 e 4 abaixo de 4,0, e `grave-of-the-fireflies` não tem
  histograma. **A faixa de 3,74–4,59 de §8.1 era só o pool v1**; com os lotes 10-13 o mínimo do pool cai para
  3,73. A reserva não tem filme mal recebido, e o resultado vale para filmes bem avaliados.

### 9.2 Lotes revisados à mão (141 e 366): fora do treino (DECISÃO)

- **Não entram em treino em nenhum papel**: nem como alvo de SFT, nem como lado "escolhido" de par de
  preferência, porque derivam de texto do Gemini.
- **Entram como referência de avaliação das condições** (`docs/arquivo-de-estudos/revisao-condicoes/`), ao lado
  do gabarito.
- PROPOSTO para a Fase 1: o montador do dataset da rodada 2 recusa qualquer texto desses lotes (pelo id do item),
  como já recusa reservado. Hoje nenhum montador os lê.

### 9.3 Trava da frente de lotes (FEITO em main `47adb6e`; suíte 3179 passed; autorizado pelo dono)

- `scripts/gerar_candidatos_sintese_featherless.py` ganhou `reserva_avaliacao()`, que lê
  `finetune/rodada2/AVALIACAO_RESERVADA.json` da árvore irmã (reservados e dev, com `reservado_desde`), e
  `violacoes_reserva()`.
- `tests/test_dados_candidatos.py` ganhou dois testes. Um reprova registro feito **no dia da reserva ou depois**
  que contenha o filme, e também par de reservado marcado como incorporado ao treino. O outro, sintético, prova que
  a trava pega os dois casos. `exclusoes()` não mudou, e os dados não foram tocados.
- **`eternal-sunshine-of-the-spotless-mind` e `the-incredibles` continuam onde estão** (registro
  `lotes-8-9-2026-12-06`). O registro foi feito em **2026-12-06** e os dois foram reservados em **2026-12-07**:
  quando o registro nasceu, a reserva não existia. Editar o registro mudaria dado versionado, o que a decisão
  proíbe. Eles não podem virar treino por duas barreiras: `incorporado_ao_treino: false` (testado) e
  `recusar_reservados` no montador. Pelo mesmo motivo ficam:
  - 8 filmes da v1 (6 reservados e 2 dev) e 2 da v2 no registro dos lotes 5-7 (2026-12-02);
  - 1 da v2 (`no-country-for-old-men`) no registro dos lotes 8-9;
  - 7 da v2 no registro dos lotes 10-13 (2026-12-13).
  Qualquer registro novo com filme reservado agora reprova.
- Limite: o montador da rodada 1 (`montar_dataset_treino.py`) recusa reservado só no split de treino e
  validação, que é congelado. O montador da rodada 2 tem de chamar `recusar_reservados` sobre TODO slug que
  ler, inclusive os dos registros candidatos (PROPOSTO, Fase 1).

### 9.4 14B: fora da ablação (DECISÃO)

Restrição de hardware registrada (conta em §8.5): o pico estimado é de ~15–16 GiB a 12.288 tokens, contra
14,56 GiB utilizáveis numa T4. No notebook, o Q4_K_M de ~9,0 GB deixaria ~1,7 GB de RAM livre, abaixo da guarda
de 2 GB. Sem E1 de memória: a decisão dispensa.

### 9.5 Testes baratos: rodam antes do gate (DECISÃO)

O roteiro é `COMANDOS_FASE0.md`. O revisor de spoiler está autorizado até **US$ 0,05**: é o teto no código
(`TETO_REVISOR_USD`), e o ESTIMADO é US$ 0,015–0,03.

### 9.6 Featherless: plano da conta (PENDENTE)

A mensagem do dono veio com o campo em branco (`[PREENCHER com o plano do dono]`). Até a resposta, a
elegibilidade das saídas via Featherless segue "sim pelo texto, com a ressalva do plano" (§8.3). Isso não bloqueia
os testes baratos: eles não usam saída do Featherless em treino.

### 9.7 Q6_K e Q8_0 do kernel de quantização: aceitos com ressalva (DECISÃO, 2026-12-22)

O kernel `pedrocollet1/espectro24-finetune-quant-qwen3` (versão 1, 2026-12-22, 17:05–17:47 UTC) terminou sem erro.
A conferência do `log.json` deu `True False True True False`, e o ⏸ PARE de `q4_reproduz` disparou. O dono aceitou
o Q6_K e o Q8_0 para o teste de quantização e liberou a importação e as 4 variantes.

**Ressalva (MEDIDO): `q4_reproduz = False`.** O Q4_K_M reexportado não é byte a byte o da rodada 1.

| | rodada 1 | kernel de 2026-12-22 |
|---|---|---|
| sha256 do Q4_K_M | `e488697e…` | `0818e599…` |
| tamanho (bytes) | 5.027.784.288 | 5.027.784.288 |
| `bitsandbytes` | 0.50.2 | 0.51.0 |
| sha256 do `llama-quantize` compilado | `edc6220b…` | `1d01070a…` |

Iguais nos dois: sha256 do adaptador, commit do llama.cpp (`6d194531…`), `unsloth`, `transformers`, `torch`, `peft`
e GPU. Sha256 dos aceitos: Q6_K `c6aa89e2…`, Q8_0 `74b1b349…`.

**Evidência (MEDIDO, sha256 por tensor nos `tensores.json`).** O Q4_K_M guarda parte dos tensores em Q6_K e F32, os
mesmos formatos do arquivo Q6_K. Dos 399 tensores, 182 são comparáveis:

| comparação | Q6_K | F32 |
|---|---|---|
| Q6 novo × Q4 da rodada 1 | **37 de 37 iguais** | 145 de 145 iguais |
| controle: Q6 novo × Q4 da base sem treino | 36 de 37 diferem | 145 de 145 iguais |

O controle mostra que os tensores em Q6_K enxergam o treino; os F32 são iguais também na base e não distinguem nada.

**Limites:** os outros 217 tensores têm formatos diferentes nos dois arquivos e não foram comparados. O Q8_0 não foi
comparado diretamente (só vem da mesma execução). O Q4 novo não foi guardado, então a causa da diferença
(`bitsandbytes`, `llama-quantize` recompilado ou metadados) não está provada.

**Regra para a rodada 2 (DECISÃO):** toda ablação de quantização usa artefatos exportados na MESMA execução do kernel,
incluindo o Q4. O teste atual é anterior à regra e a exceção é esta: `q4_treino` e `q4_atual` usam o Q4 da rodada 1, e
o Q6 e o Q8 vêm do kernel de 2026-12-22. A comparação (a) leva a ressalva; a (b) usa o mesmo Q4 dos dois lados e não é
afetada. Para cumprir a regra, o kernel terá de guardar também o Q4: os três somam 20,46 GB, acima dos 20 GB de
saída, e isso precisa ser resolvido antes da próxima ablação.

### 9.8 Resultado dos testes baratos (MEDIDO, 2026-12-28) e spoiler INCONCLUSIVO (DECISÃO do dono, 2026-12-28)

120 gerações no Windows (`64a3037`), medidas no Mac em `testes/medicoes.json`: 30 buckets de 10 filmes `dev` por
variante, uma geração por bucket.

| | `q4_treino` | `q6_treino` | `q8_treino` | `q4_atual` |
|---|---|---|---|---|
| buckets ok | 30 | 30 | 30 | 30 |
| JSON na 1ª tentativa | 30 | 30 | 29 | 30 |
| buckets com letra não latina | 0 | 0 | 0 | 0 |
| palavras fora do dicionário | 17 | 9 | 11 | 18 |
| M1 antes da guarda | 143/180 (79,4%) | 126/177 (71,2%) | 131/180 (72,8%) | 146/180 (81,1%) |
| M1 depois da guarda | 6/180 | 5/177 | 5/180 | 9/180 |
| buckets com pendente | 6 | 5 | 5 | 7 |
| tempo total (h) | 0,89 | 1,15 | 1,76 | 0,84 |
| RAM livre mínima, buckets concluídos (GB) | 3,09 | 2,21 | 2,21 | 2,82 |
| paradas pela guarda de RAM | 0 | 1 | 4 | 0 |
| `fora_por_memoria` | 0 | 0 | 0 | 0 |

**(a) Quantização.** Diferença do M1 antes da guarda, com bootstrap por filme (10.000 reamostragens; análise fora do
roteiro, exploratória): Q4 → Q6 −8,3 pp, IC 95% [−14,9; −1,7]; Q4 → Q8 −6,7 pp [−14,4; +1,1]; Q6 → Q8 +1,6 pp
[−2,2; +4,8]. Depois da guarda as três quase empatam. Vale a ressalva de §9.7: o Q4 é de outra execução do kernel.

**Memória.** Os 5 buckets derrubados passaram na segunda tentativa, com o Ollama reiniciado. A RAM livre cai ~0,5 GB
por bucket no mesmo `num_ctx` e volta quando ele muda ou o servidor reinicia: as paradas parecem acúmulo na fila, não o
tamanho do modelo (causa não provada). O Q6 e o Q8 cabem no notebook, com reinícios.

**(b) Prompt atual (régua).** Nenhuma medida automática melhorou: M1 antes da guarda +1,7 pp [−7,2; +10,6]. O efeito em
spoiler, o alvo da régua, fica **sem resposta**.

**Revisor de spoiler: INCONCLUSIVO.** 36 chamadas, US$ 0,0085. Só 7 das 20 unidades tiveram avaliação válida:
`q4_treino` 5 de 10 filmes (0 marcações em 90 bullets), `q4_atual` 1 de 10 (1 em 18). Só um filme foi avaliado nas duas
(0/18 contra 1/18). Em 29 chamadas a resposta veio quase vazia (9 tokens em 28, 16 em uma) e nenhum dos 18 trechos foi
avaliado; em 01/12 isso ocorreu em 1 de 57. Causa desconhecida. O script não guarda o texto das tentativas que falham. A
lista vazia NÃO foi contada como "sem defeito", e nada foi repetido além da retentativa prevista. Os totais de
`testes/revisor/resumo.json` não são comparáveis entre as variantes.

**Mudança no `revisor` do `rodada2_testes.py`** (aval do dono, 2026-12-28): o livro-caixa reserva US$ 0,0644 por chamada
(janela inteira), então o teto de US$ 0,05 recusava até a primeira. A trava técnica foi para US$ 0,10, com parada
quando o gasto real ou incerto chega a US$ 0,05. Entrou também o preparo que faltava (`plano.json` da conta).

### 9.9 Gate da Fase 0: FECHADO (DECISÕES do dono, 2026-12-30)

1. **Quantização padrão da rodada 2: Q6_K.** O Q8_0 sai da ablação: sem ganho sobre o Q6 (+1,6 pp no M1,
   IC [−2,2; +4,8]), ~50% mais lento (1,76 h contra 1,15 h) e mais paradas de RAM (4 contra 1). A ablação fica
   **Q4_K_M × Q6_K**, os dois exportados na MESMA execução do kernel (§9.7).
   **Cabe (MEDIDO):** 5.027.784.288 + 6.725.899.872 = 11.753.684.160 bytes, **11,75 GB** dos 20 GB de saída.
   Falta no código: `kernel_quant/exportar_quant.py` ainda exporta o Q8 e descarta o Q4 (`QUANTS`, `COPIAR`).
2. **Prompt de treino da rodada 2: o prompt ATUAL de produção**, com a régua de spoiler. O teste automático não
   mostrou efeito (§9.8); spoiler será medido só pela leitura do dono.
3. **O revisor LLM não mede spoiler na rodada 2**: dois resultados negativos ou inconclusivos (01/12 e 28/12).
4. **Plano do Featherless: ainda não informado** (a mensagem veio com `[o dono informa]`; §9.6 segue pendente). Até
   lá, **nenhum dado via Featherless entra em treino**. A Fase 1 é desenhada com e sem eles.

Próximo passo: `FASE1_PROPOSTA.md`. Ela reconta a reamostragem e **corrige §2.4 e §8.7**: sobra muito menos review
longa do que parecia.
