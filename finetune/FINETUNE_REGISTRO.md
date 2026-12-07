# FINETUNE_REGISTRO — fase 0: inventário e desenho (2026-10-20)

**Objetivo.** Ajustar (LoRA/QLoRA) um modelo local que substitua o DeepSeek na
SÍNTESE (os bullets — `buckets[].temas` — por bucket). Esta fase não treinou,
não rodou modelo e não fez chamada paga: é inventário, reconstrução e desenho.

Cada número traz a etiqueta **MEDIDO** (contado/lido nesta sessão),
**ESTIMADO** (projeção) ou **PROPOSTO** (escolha a decidir).

Scripts (todos em `scripts/finetune/`, destino: `main`): `_guarda.py`,
`comum.py`, `inventario.py`, `reconstruir_sintese.py`, `_remontar_epoca.py`,
`dividir.py`, `poder.py`, `estimar_limpeza.py`, `viabilidade_ollama.py`,
`baixar_tokenizers.py`, e no fechamento do gate 0 `metricas.py`,
`limpar_treino.py`, `kaggle/montar_dataset_smoke.py`,
`kaggle/kernel/{smoke_treino.py,kernel-metadata.json}`. Dados (destino:
branch `finetune`, pasta `finetune/`): `inventario.{json,md}`,
`reconstrucao.{json,md}`, `split.{json,md}`, `poder.{json,md}`,
`limpeza.{json,md}`, `par_exemplo/`, `CRITERIO_ESCOLHA_BASE.md`,
`metricas/palavras_quantidade.txt`, `kaggle/smoke_dataset/`,
`limpeza/entrada{.jsonl,_meta.json}`.

Scripts novos de 2026-10-22 (`main` `d6456c87162b0699dffea48a87b7f97563db4822`; filtro de comprimento em `9e5692fcc3f0fb57270e2d06074bea9b293b820c`): `_latencia.py` (guarda de
latência do juiz), `conjunto_limpo.py`, `kaggle/montar_dataset_smoke_qwen3.py`,
`kaggle/kernel_qwen3/kernel-metadata.json`; revistos: `kaggle/kernel/smoke_treino.py`,
`viabilidade_ollama.py`, `limpar_treino.py`, `comum.py`, `baixar_tokenizers.py`.

## Invariantes

1. A unidade é o FILME. Nenhum filme de teste entra no treino em estágio
   nenhum, nem agora nem depois. Filme publicado depois deste split vai para o
   treino (PROPOSTO); o teste está congelado em `split.json`.
2. O teste contém os 5 da referência: anatomy-of-a-fall, incendies,
   mother-2017, napoleon-2023, the-substance.
3. `resultado/*.json` é só leitura (manifesto sha256 antes e depois, idêntico).
4. Nenhuma chamada a DeepSeek, Gemini, Anthropic ou TMDB: `_guarda.py` recusa
   rodar com chave no ambiente, troca `load_dotenv` por um erro e bloqueia todo
   socket que não seja loopback (MEDIDO: `detect_provider` → `ProviderError`,
   `deepseek_client_call` → `LLMError`, conexão externa → `RedeBloqueada`).
5. gpt-oss é proibido como base: o juiz é o gpt-oss:20b.
6. Nenhum bucket é "aparado": se o alvo de um bucket for rejeitado, sai o
   bucket inteiro — nunca um bullet (o número de bullets por grupo é parte do
   que se ensina).

## a) Inventário (MEDIDO, `inventario.md`)

100 JSONs publicados. Excluídos de TODOS os conjuntos (PROPOSTO):
`obsession-2025` (família obsession-*: o corpus começou como o do curta
`obsession-2026` e foi migrado em v1.9.50, ABERTO C13; o gabarito humano ainda
tem 6 reviews do curta) e `como-fazer-um-curta-metragem-…` (JSON de v1.1.3, os
3 buckets `sem_analise`, 0 chamadas de síntese, sem nenhum outro estágio).
Os 55 filmes C22 não têm `resultado/*.json`: zero exemplos.

Tokens com os tokenizers reais (revisões fixadas; o `tokenizer.json` do Gemma
4 E4B e do 12B é o MESMO arquivo, sha256 `cc8d3a0c…`, então as contagens são
iguais). Template montado à mão a partir do `chat_template.jinja` de cada repo,
raciocínio desligado. Alvo da síntese = publicado em JSON indent=2 (formato
PROPOSTO). Entrada/saída: mediana / p90 / p99 / máx.

| estágio | exemplos (filmes) | Qwen3.5-9B entrada | saída | Gemma 4 (E4B=12B) entrada | saída |
|---|---|---|---|---|---|
| síntese (bucket) | 293 (98) | 5820 / 7771 / 12437 / 21733 | 674 / 731 / 780 / 922 | 5855 / 7817 / 12585 / 21976 | 687 / 743 / 793 / 929 |
| narrativa | 98 (98) | 3334 / 3453 / 3648 / 3648 | 380 / 418 / 457 / 457 | 3358 / 3478 / 3682 / 3682 | 382 / 422 / 456 / 456 |
| veredito | 79 (79) | 1221 / 1237 / 1347 / 1347 | 66 / 76 / 78 / 78 | 1227 / 1244 / 1353 / 1353 | 66 / 76 / 79 / 79 |
| condições | 96 (96) | 3810 / 4051 / 4524 / 4524 | 278 / 328 / 397 / 397 (ESTIMADO) | 3858 / 4111 / 4564 / 4564 | 289 / 342 / 409 / 409 |
| classificação (consenso) | 12.976 reviews (98) | 1034 / 1211 / 1756 / 14509 | 31 / 43 / 56 / 66 | 1031 / 1208 / 1756 / 14700 | 31 / 45 / 57 / 69 |
| classificação (gabarito humano) | 94 de 100 (32) | 1017 / 1329 / 2213 / 2213 | 29 / 56 / 66 / 66 | 1012 / 1331 / 2149 / 2149 | 29 / 57 / 69 / 69 |

Os prompts de narrativa, veredito e condições são os do código ATUAL sobre o
publicado (capturados sem chamar modelo); os da época podem diferir (ESTIMADO).
A saída de condições é montada do publicado, que passou por leitura humana.

**Contexto necessário (síntese, PROPOSTO).** Uma review de 66.674 caracteres
faz de `500-days-of-summer/positivas` um outlier (21.976 tokens de entrada; o
segundo maior tem 13.159).
- Treino: `max_seq_length` **14.336** cobre os 180 exemplos de treino; 12.288
  derruba 2 (`pinocchio-2022/negativas`, `satantango/positivas`); 8.192
  derruba 26.
- Inferência (`num_ctx`): (entrada + teto de produção de 3.000) × 1,10 →
  **18.432** cobre 292/293 buckets; **27.648** cobre todos, inclusive o outlier
  — que caiu no TESTE.

**Filmes sem estágio** (fora os excluídos): 19 sem bloco `veredito`
(burning-2018, drive-my-car, force-majeure-2014, get-out-2017,
guillermo-del-toros-pinocchio, happy-hour-2015-1, hard-to-be-a-god,
memories-of-murder, neighboring-sounds, pinocchio-2022, satantango,
speak-no-evil-2022, the-cloud-capped-star, the-second-mother, the-turin-horse,
the-wailing, whiplash-2014, woman-of-fire, zama); 2 sem `condicoes`
(a-brighter-summer-day, woman-of-fire).

**Bullets.** `MAX_TEMAS = 6` em `src/espectro24/config.py:562` é TETO, não
número fixo: o prompt pede "no máximo" (`synthesize.py:113`) e o código corta
(`synthesize.py:2098`). Na prática: 292 buckets com 6 e 1 com 5; por filme,
96 com 18, 1 com 17, 1 com 12 (`a-brighter-summer-day`, cujo bucket Gemini sai).

**Lote e época** (commit em que os temas publicados apareceram, por `git log`
de cada JSON; o alias `deepseek-v4-flash` vai para o V4.1-Flash desde
2026-09-10 04:00 UTC, `preco.TABELA_VIGENTE_DESDE`):

| lote | commit | data | professor | filmes |
|---|---|---|---|---|
| republicacao-3 | d0dee5159 | 2026-08-16 | V4-Flash | 3 |
| catalogo-35 | 31c463528 | 2026-08-22 | V4-Flash | 31 |
| obsession-migracao | 0a777c3e2 | 2026-09-08 | V4-Flash | 1 (excluído) |
| expansao-53 | 1253eb73d | 2026-09-14 | V4.1-Flash | 19 |
| fallback-conteudo | 594786f55 | 2026-09-14 | V4.1-Flash (+1 bucket Gemini) | 1 |
| expansao-99 | 7d2fa09eb | 2026-09-17 | V4.1-Flash | 44 |
| demo-v1.1.3 | b3f3f732c | 2026-07-20 | nenhum | 1 (excluído) |

**Pendências de identidade/corpus.**
- `talk-to-me-2022`: identidade `validada` (tmdb 1008042, Philippou, 95 min).
  O erro de C1 era a FICHA; a síntese não lê a ficha. No corpus analisado,
  44/119 reviews têm termo do longa de 2022 e 0 do homônimo de 2007 (sinal, não
  prova). **Fica** (treino).
- 33 filmes (fora os excluídos) não têm bloco `identidade`: a guarda v1.9.49
  nunca rodou no artefato. Entre eles estão 4 dos 5 da referência. Excluí-los
  esvaziaria o teste; a pendência afeta a ficha (narrativa, veredito,
  condições), não a síntese. Ver decisão 3.
- `spider-man-across-the-spider-verse`: o bloco `eixos` não reconcilia com o
  consenso verificado de hoje numa célula (positivas/impacto_emocional: 16
  contado × 17 publicado). É da classificação (ABERTO C3), não da síntese.

## b) Reconstrução do par da síntese (MEDIDO, `reconstrucao.md`)

1. **Fonte primária: não existe.** 1.960 arquivos de texto varridos (árvore
   principal, `dados/lote`, logs, o worktree), 0 com o prompt ou o cabeçalho
   da mensagem. `synthesize_bucket` guarda só os temas pós-processados;
   `publicacao_log.jsonl` guarda o stdout renderizado e a telemetria de
   transporte, não o prompt nem a resposta crua.
2. **Reconstrução byte a byte: SIM, contra o código e o dado da época.**
   294/294 buckets (98 filmes) com `system` e `user` de sha256 idêntico entre o
   código atual e o `src/` exportado de cada commit de síntese (5 commits),
   com o bruto conferido blob a blob igual ao de HEAD (`reviews.jsonl` e
   `meta.json`), e a `coleta` que alimenta a seleção igual. O template
   (`build_system_prompt`, `build_user_message`, `MAX_TEMAS`) não muda desde
   2026-07-19. Seleção: n e composição iguais ao publicado em 294/294;
   o bloco `eixos` reconcilia célula a célula em 97/98 filmes (2.910 células).
   **Limite:** é igual ao que o código da época GERARIA; não há registro do que
   foi ENVIADO para comparar. E, se a retentativa de idioma/escopo disparou, o
   `system` enviado foi o prompt + `_REFORCO_VALIDACAO` — isso não foi gravado
   (frequência NÃO MEDIDA).
3. **O publicado NÃO é a saída crua.** Entre a resposta e o JSON:
   `_construir_temas` corta em 6, faz clamp de `mencoes_aproximadas` em [0, n],
   remove aspas mecanicamente (com a contrabarra de escape), sobrescreve
   `n_reviews_analisadas` com o n real e reordena por menções; uma retentativa
   com reforço se idioma/escopo falharem; `bucket` e o JSON são reserializados.
   Não há verificador, filtro nem best-of-N na síntese (1 amostra, temperatura
   padrão, modo JSON, raciocínio desligado). Medido nos 293 buckets: aspas
   removidas em 3 temas (2 buckets), clamp 0, `idioma_invalido` 0,
   `escopo_suspeito` 0. Lado a lado: `eighth-grade/negativas`, "Diálogos
   artificiais e repetitivos" — o cru tinha aspas em torno de palavras citadas;
   o publicado ficou "…muletas linguísticas como tipo e gucci…" (as posições
   das aspas não foram gravadas).
4. **Validadores mecânicos atuais**: o publicado passa em 293/293 (idioma,
   escopo, sem aspas, menções em [0, n], ≤ 6 temas, ordem decrescente,
   `n_reviews_analisadas` = n, campos não vazios, regra 3 do prompt "sem tema
   de menção única", flags publicadas). A resposta crua passaria em 291/293
   (as aspas de `eighth-grade/negativas` e `wicked-2024/positivas`).
5. **Proposta (decisão 4):** alvo = **publicado** (passa em todas as regras de
   hoje; o cru ensinaria aspas em 2 buckets, e o cru exato nem existe);
   prompt = **template atual**, que é byte a byte o da época. O que se perde:
   o modelo não aprende o caminho do reforço (que fica no código, como hoje).

Par completo para leitura (filme de TREINO, fora os 5):
`finetune/par_exemplo/whiplash-2014__negativas.{md,json}`.

## c) Divisão por filme (`split.json`, PROPOSTO)

Semente 20261020; estratos = época do professor (V4/V4.1) × tercil de tokens
de entrada da síntese × perfil (`aclamado` × demais: o equilíbrio entre os
buckets). Proporcional, os 5 fixos descontados.

| conjunto | filmes | exemplos | bullets |
|---|---|---|---|
| treino | 60 | 180 | 1.079 |
| validação | 8 | 24 | 144 |
| teste | 30 | 89 | 534 |

**Tamanho do teste: 30, não 20** (`poder.md`, ESTIMADO). Base 2/90 = 2,2% sem
apoio, 18 bullets por filme, α 0,05 bilateral, poder 0,80, filme como cluster.
ICC medido na referência (ANOVA, 10 clusters, 9 eventos): 0,023.

| filmes de teste | menor aumento detectável, analítico com ICC 0,023 (DEFF 1,39) | simulado, bootstrap por filme, r = 0 | horas de juiz (3 lados) | reaproveitando o publicado dos 5 |
|---|---|---|---|---|
| 20 | +5,3 pp | +4,2 pp | 24,0 h | 22,0 h |
| 25 | +4,6 pp | +3,8 pp | 30,0 h | 28,0 h |
| 30 | +4,0 pp | +3,3 pp | 36,0 h | 34,0 h |

A diferença qwen3:14b − publicado foi +4,4 pp: só 30 filmes a detectam no
cálculo conservador. O teste simulado tem erro tipo I de 5–9% (anti-
conservador). O teste sorteado tem 534 bullets → 35,6 h (3 lados), 33,6 h
reaproveitando o publicado dos 5. Parar no 2º "sim" (preserva "apoio ≥ 1" e
"apoio ≥ 2") economiza 36% (MEDIDO na referência) → ~22,8 h.

**Reaproveitar a medição do publicado nos 5:** pode, se (i) o
`config_sha256` for `44606cf1…` (MEDIDO: é) e (ii) a entrada do juiz for a
mesma — os mesmos bullets publicados (sim, `resultado/` não muda) e o mesmo
top-5 da recuperação, que é centrada nos bullets publicados do catálogo fora
do C22: publicar filme novo fora do C22 muda a referência e o top-5. Conferir
pelo sha256 das 450 linhas de `juiz_entrada.jsonl` antes de reaproveitar.

Atenção: o teste tem o outlier (`500-days-of-summer`, exige `num_ctx` 27.648) e
`a-brighter-summer-day` (o bucket Gemini não tem lado "publicado DeepSeek").
30 reviews do gabarito humano estão em filmes de teste (lista em `split.json`):
nunca treinar classificação nelas.

## d) Modelo base (consultado em 2026-10-20)

| | Qwen3.5-9B | Gemma 4 12B | Gemma 4 E4B |
|---|---|---|---|
| repo | `Qwen/Qwen3.5-9B` (`qwen3_5`, 9,65 B com visão, `lm_head` não amarrado) | `google/gemma-4-12B-it` (`gemma4_unified`, 11,96 B) | `google/gemma-4-E4B-it` (`gemma4`, 8,0 B com PLE) |
| licença | Apache 2.0, sem gate | Apache 2.0, sem gate | Apache 2.0, sem gate |
| Unsloth em T4 | **o guia desaconselha QLoRA 4-bit no Qwen3.5, denso inclusive**; bf16 LoRA do 9B = 22 GB (> 16 GB da T4, que nem tem bf16); exige transformers v5; kernels Triton/Mamba lentos de compilar, "especialmente em T4" | listado como treinável; **sem número de VRAM nem notebook** | QLoRA recomendado ("E4B QLoRA rather than E2B LoRA"); 10 GB (intro) × 17 GB LoRA (quickstart), conflito no próprio guia; bug fp16/T4 só no áudio; bug `use_cache=False` em E2B/E4B dado como corrigido |
| VRAM QLoRA a 14k (ESTIMADO) | ~11–13 GB (pesos 4-bit ~4 GB + embedding e `lm_head` 16-bit ~4 GB + ativações) — mas contra a recomendação | ~11–13 GB (pesos ~5,5 GB + embedding 2 GB + ativações ~3 GB): marginal em 15 GB | ~12 GB (âncora do Unsloth + ativações) |
| GGUF Q4_K_M (Unsloth) | 5,68 GB | 7,12 GB | 4,98 GB |
| Ollama | tag `qwen3.5:9b` existe; import de GGUF `qwen35` do HF: relatos (sem data) de `unknown model architecture` e erro 500 — **não confirmado** | tag `gemma4:12b-it-q4_K_M` (8,0 GB); `hf.co/unsloth/gemma-4-12B-it-qat-GGUF` documentado | tag `gemma4:e4b-it-q4_K_M` (6,6 GB); a falha de GGUF ajustado do E4B no Ollama **não foi achada** em fonte primária (o changelog do Unsloth registra re-upload dos GGUF do Gemma 4 por correções do llama.cpp) |
| raciocínio desligado | treino: `enable_thinking=False` (bloco `<think>\n\n</think>\n\n` vazio); Ollama: `think: false` | padrão do template já é desligado (sem `<|think|>`); Unsloth: template `gemma-4` (não `gemma-4-thinking`); Ollama: `think: false` | idem 12B |

Fontes: unsloth.ai/docs/models/qwen3.5/fine-tune, unsloth.ai/docs/models/gemma-4/train,
unsloth.ai/docs/new/changelog, ollama.com/library/gemma4/tags, ollama.com/library/qwen3.5,
huggingface.co/api/models/* (2026-10-20), huggingface.co/unsloth/Qwen3.5-9B-GGUF/discussions/4.

**Teste de viabilidade no Windows** (`viabilidade_ollama.py`, preparado, NÃO
rodado): carrega `hf.co/unsloth/<repo>-GGUF:Q4_K_M` (tag da biblioteca só com
`--fallback-biblioteca`), manda o prompt de `do-the-right-thing/negativas`
(treino, 7.770–7.817 tokens = p90) com `num_ctx` 18.432 (e 27.648 com
`--tambem-ctx-maximo`), `num_predict` 3.000, `think=false`; mede tempo,
tokens/s, pico de RAM/VRAM/working set do Ollama, se o JSON parseia; reinicia
o Ollama entre candidatos; aborta com RAM livre < 2 GB; recusa filme que não
seja de treino e recusa rodar dentro do Claude Code. Disco: ~18 GB (os 3
GGUF) + ~21 GB se usar as tags de fallback.

## e) Limpeza do treino com o juiz v2.2 (`limpeza.md`, ESTIMADO)

- Juiz completo nos 60 filmes de treino: 1.079 bullets × 5 pares × 16 s =
  **24,0 h**.
- **Parar no 1º "sim" na ordem de similaridade dá a MESMA decisão "sem
  apoio"** (lido no código): sem apoio = `n_apoio == 0`
  (`checagem_bullets.apoio_por_bullet`/`resumo`); cada par é uma chamada
  independente, com seed fixa e sem estado (`juiz_bullets_v2.rodar`), e
  `vereditos` recalcula o apoio de cada par só do trecho e do texto dele.
  REGISTRO (gate-local): "sem apoio quer dizer sem apoio nas 5 mais
  parecidas". Bullet sem apoio é julgado nos 5 pares nas duas variantes.
  Ressalva NÃO MEDIDA: a ordem das chamadas muda o reaproveitamento de
  prefixo no KV do Ollama, o que pode mexer na numérica do servidor; isso
  afeta o juiz completo do mesmo jeito.
- Economia, MEDIDA na referência (lado publicado): 1º "sim" na posição
  1: 64, 2: 17, 3: 5, 4: 2, nenhum: 2 → 131 de 450 pares (−71%) → **7,0 h**.
- Regra do bucket inteiro: na referência, 2 de 15 buckets publicados têm algum
  bullet sem apoio (13%, IC95 3,7–37,9%) → **~24 de 180 exemplos** saem
  (faixa 7–68).

| opção | horas de Windows | exemplos perdidos |
|---|---|---|
| filtrar tudo (60 filmes) | 7,0 h (24 h sem parada) | ~24 (7–68) |
| filtrar parte: só a época V4-Flash (20 filmes; recorte PROPOSTO) | 2,3 h | ~8 |
| não filtrar | 0 h | 0 (~24 bullets sem apoio ficam no alvo) |

Antes do juiz, a recuperação (top-5 por e5, no Mac) dos 1.079 bullets —
tempo NÃO MEDIDO.

**Risco declarado:** limpar com o juiz e avaliar com o mesmo juiz pode ensinar
as preferências dele (o modelo aprende a escrever bullets que o gpt-oss:20b
aprova). Os filmes são diferentes, então não há vazamento de dado; é viés a
declarar ao ler o resultado do teste.

## f) Plataforma (PROPOSTO: Kaggle Notebooks; Colab de fallback)

Documentação do Kaggle (kaggle.com/docs/notebooks, 2026-10-20): 12 h por
sessão de CPU/GPU (9 h TPU); "Save & Run All" roda em segundo plano e precisa
terminar em 12 h; T4 ×2 ou P100, 4 CPUs e **29 GB de RAM**; 20 GB salvos em
`/kaggle/working` mais disco de rascunho não salvo. A cota semanal de GPU não
está na página (aparece nas configurações da conta). A T4 e a P100 não têm
bf16: treino em fp16.

Risco de disco: o merge 16-bit do 12B tem ~24 GB (do 9B, ~19 GB) — tem de ir
para o disco de rascunho, salvando só o GGUF (5–7 GB) em `/kaggle/working`.

**Privacidade:** o dataset do Kaggle terá reviews de terceiros do Letterboxd →
dataset e notebook PRIVADOS. Nota: o repositório `colletpedro/espectro-24` é
PÚBLICO (MEDIDO, `gh repo view`), e `dados/bruto` já tem essas reviews; o
`par_exemplo/` as repete.

## Termos de uso (registro para o dono, que já decidiu; sem parecer jurídico)

Textos arquivados em `docs/arquivo-de-estudos/finetune-fase0/termos/` (fora do
git), consultados em 2026-10-20:
- **DeepSeek Open Platform Terms of Service** (cdn.deepseek.com/policies/en-US/
  deepseek-open-platform-terms-of-service.html; HTML sha256 `2b433c53…`):
  "Release date: April 22, 2026", "Effective date: April 29, 2026" — é a
  versão que a URL serve hoje. §4.2(3): pode-se aplicar Inputs e Outputs a
  usos que incluem "training other models (such as model distillation)".
- **Gemini API Additional Terms of Service** (ai.google.dev/gemini-api/terms;
  HTML sha256 `f36a70fe…`; "Last updated 2026-04-28 UTC"), seção "Use
  Restrictions": não se pode usar os Serviços para desenvolver modelos que
  concorram com eles.
- Dependência por estágio: **síntese = DeepSeek**; narrativa, veredito e
  condições = Gemini; condições revisadas = dado do dono. Também Gemini, e
  fora do alvo da síntese: o bucket `fallback_conteudo` de
  `a-brighter-summer-day`, e a classificação dos 55 C22.

## Decisões do gate 0 (20/10/2026)

Tomadas pelo dono depois do relatório da fase 0; substituem a lista de
"decisões pendentes" daquele relatório.

1. **Teste = 30 filmes**, split com semente 20261020 (`split.json`).
2. **Exclusões.** `obsession-2025` e `como-fazer-…` ficam fora de todos os
   conjuntos (já estavam fora do pool do sorteio: o split não mudou de
   composição). O bucket `a-brighter-summer-day/positivas`, sintetizado pelo
   Gemini (`fallback_conteudo`), fica fora do treino e de TODA avaliação, em
   todos os lados (publicado, base, treinado); o filme (teste) é avaliado só
   nos 2 buckets do DeepSeek. A marca está em `split.json`
   (`buckets_excluidos` e `filmes[...].buckets_excluidos`); sha256 do
   `split.json` depois da marca: `3232b2ad48178aaf19c4825aff6e17aa53a5de2ef4b15c2d19a574c0180be423`
   (antes: `579020025d64…`; treino, validação e teste idênticos).
3. **Os 33 filmes sem bloco `identidade` ficam.** Limitação registrada: a
   guarda de identidade v1.9.49 nunca rodou nesses artefatos; a síntese não
   lê a ficha, mas narrativa, veredito e condições leem.
4. **Alvo de treino = síntese publicada. Prompt = template atual** (byte a
   byte o da época, ver b).
5. **Formato do alvo.** A regra do dono é JSON compacto, salvo se o template
   do prompt mostrar ao modelo um exemplo de saída indentado — e ele mostra:
   o "Formato de saída (JSON puro)" de `build_system_prompt`
   (`synthesize.py:126-138`) é um esqueleto indentado com 2 espaços. **Vale a
   exceção: alvo indentado com 2 espaços** (`comum.serializar_alvo`, como já
   estava).
6. **Contexto.** Treino: `max_seq_length` 14.336; 12.288 se o critério de VRAM
   (E1 de `CRITERIO_ESCOLHA_BASE.md`) reprovar 14.336. Inferência: `num_ctx`
   calculado pelo código POR CHAMADA = tokens do prompt + teto de saída +
   margem, arredondado para cima ao múltiplo de 1.024. Só a regra fica
   registrada aqui; a implementação é da Fase 2.
7. **Candidatos ao modelo base:** Gemma 4 12B, Gemma 4 E4B e Qwen3-8B
   (reserva). O Qwen3.5-9B sai: o guia do Unsloth desaconselha QLoRA nele e o
   LoRA em 16 bits do 9B não cabe na T4. A escolha segue a regra
   pré-registrada em `CRITERIO_ESCOLHA_BASE.md` (commit próprio, antes de
   qualquer resultado de Kaggle ou de Windows).
8. **Limpeza:** filtrar treino E validação inteiros, parando no 1º "sim"; um
   bucket com qualquer bullet sem apoio sai inteiro. O teste NUNCA é filtrado.
   Script: `scripts/finetune/limpar_treino.py`.
9. **Avaliação parando no 2º "sim": aprovada.** O publicado dos 5 filmes da
   referência só é reaproveitado se o sha256 das 450 linhas de entrada do
   juiz (lado publicado) bater; senão, mede-se de novo.
10. **Publicação.** O branch `finetune` pode ser publicado (o conteúdo já é
    público em `dados/bruto` e `resultado/`). Dataset e notebooks do Kaggle
    são PRIVADOS.
11. **`.gitignore`.** `git ls-files docs/arquivo-de-estudos` lista 48 arquivos
    versionados, então só a subpasta `docs/arquivo-de-estudos/finetune-fase0/`
    é ignorada (a pasta inteira, não).

**Reconciliação (2c).** A reconstrução conta 294 buckets (98 filmes × 3,
inclusive o do Gemini, porque o prompt é o mesmo seja quem for o modelo); o
inventário conta 293 exemplos utilizáveis (294 − o bucket
`a-brighter-summer-day/positivas`).

## Limitação conhecida: `mencoes_aproximadas` (gate 0)

**O fato (MEDIDO por leitura do código).** O código só LIMITA
`mencoes_aproximadas` a [0, n] (`synthesize.py:2100-2103`): isso barra o
impossível, mas dentro da faixa o número é o do modelo, e ele chega ao
produto em 4 lugares:

1. **Barra e `aria-label` do bullet:** `frontend/js/filme.js:1754-1755`
   (fração x/n), `:1774` ("Mencionado em cerca de X de N reviews") e `:1776`
   (largura da barra).
2. **Quantificador e fração da narrativa**, via `fracao_pct`:
   `briefing.py:383` (ordem por menções), `:387` (`fracao_pct`), `:392`
   (número, quando o piso permite) e `:395` (faixa do quantificador).
3. **Ordem dos bullets e legendas dos eixos:** `synthesize.py:2118` (ordem por
   menções), `rotulagem.py:153` e `:167` (o tema mais "mencionado" vira a
   legenda da célula do eixo) e `frontend/js/filme.js:1605-1612` (a ordem na
   tela parte dessa ordem).
4. **`rotulo_forca` das condições:** `condicoes.py:111` e `:122` (no JSON
   publicado; fora da tela desde a v1.9.46).

Os demais campos de quantidade: `n_reviews_analisadas` é SOBRESCRITO pelo n
real (`synthesize.py:2112`); `bucket` é IGNORADO (o código usa o nome do
bucket); o número de temas é LIMITADO a 6 (`synthesize.py:2098`).

**O texto.** 863 de 1.757 `exemplo_parafraseado` (49%, todos os filmes fora
os excluídos, com o léxico de `checagem_bullets.quantificador_do_texto`) têm
palavra de quantidade, e nenhum validador da síntese olha isso; o texto
aparece no "Aprofundar" do bullet. Com a lista congelada desta fase, só no
treino: 591/1.079 (54,8%).

**A escala.** Nas 1.436 células de eixo que têm tema, o número do modelo e a
contagem do eixo divergem em ≥ 5 reviews em 765, e caem em rótulo de força
diferente em 828. **Isto NÃO prova erro do modelo:** o eixo é mais largo que o
tema e não separa elogio de crítica — são medidas diferentes.

**A contradição com o README** ("Cada número na tela é contagem de código…
nenhuma frequência é estimada… por um LLM"): é o comportamento ATUAL do
DeepSeek em produção, não algo introduzido pelo fine-tuning.

**A decisão (dono, opção A).** O alvo mantém `mencoes_aproximadas`, para que o
modelo local substitua o DeepSeek sem mudar o pipeline. Isso não cria
dependência: se o código passar a contar por tema, o campo será sobrescrito ou
ignorado sem retreino.

**Pendência de produto, FORA desta frente e decisão do dono:** opção B
(contagem por tema feita por código) e opção C (tratamento das palavras de
quantidade). Esta frente não toca README, SPEC, frontend nem código de
produto.

## Duas métricas definidas no gate 0 (limites ficam para o pré-registro da Fase 2)

Nenhuma das duas foi calculada em validação ou teste nesta fase.

**M1 — taxa de `exemplo_parafraseado` com palavra de quantidade.**
- Lista CONGELADA: `finetune/metricas/palavras_quantidade.txt`, 56
  expressões, sha256 `a7fcd5a5663c3ebdc0112b27bd8821c839d47de86673ef4ebdea83c0524c14af`.
  Montada SÓ com os 60 filmes de treino.
- Casamento: sem caixa; palavra inteira (nem letra, nem dígito, nem "_"
  antes ou depois); acento como escrito; só as flexões listadas. Formas
  ambíguas ("metade", "parte", "certos/certas") só em expressão explícita.
- M1 = (exemplos com ≥ 1 expressão) / (exemplos), por lado.
- Medida na Fase 2 e na Fase 4 no publicado, na base e no treinado, nos
  filmes de teste (`scripts/finetune/metricas.py`; hoje o script só aceita
  `--conjunto treino`).
- Referência MEDIDA só no treino (publicado): 591/1.079 = 54,8%.

**M2 — concordância de `mencoes_aproximadas`, treinado × publicado**, nos
buckets de teste (fora o excluído):
- Pareamento por bucket: cosseno e5 (`query: tema. exemplo`) entre os temas
  dos dois lados; atribuição um a um que maximiza a soma (húngaro); só pares
  com cosseno ≥ τ (τ é parâmetro da Fase 2, fixado antes de medir).
- Por bucket, com P pares (iᵏ, jᵏ): DAM = (1/P) Σₖ |m_T(iᵏ) − m_P(jᵏ)|, em
  reviews e dividida por n; τ_b = tau-b de Kendall entre (m_T(iᵏ)) e
  (m_P(jᵏ)), definido só com P ≥ 3 e variação nos dois lados.
- Agregado: média de DAM e de τ_b sobre os buckets em que são definidos, com
  a fração de temas pareados e de buckets com τ_b definido, e IC por
  bootstrap por FILME.
- **Mede a imitação do professor, NÃO o acerto da contagem:** o publicado não
  é gabarito de contagem.

## Medições preparadas no fechamento do gate 0 (quem roda é o dono)

Nada abaixo rodou nesta sessão, exceto o preparo da limpeza no Mac (recuperação
e5, sem juiz) e a montagem do dataset de fumaça. O critério que decide as
medições está commitado antes delas: `CRITERIO_ESCOLHA_BASE.md`, commit
`0466cead8e9d138ef071ca9da682ba9caff050b8` (push em `origin/finetune`).

**Kaggle — teste de fumaça (E1–E4)**: `scripts/finetune/kaggle/`.
- `montar_dataset_smoke.py` → `finetune/kaggle/smoke_dataset/smoke.jsonl`
  (sha256 `0652119bd04671eb3a74efd3dd8a73a912c1143df01b7be3ea9f5221d19ecc11`),
  só TREINO, com assert contra o split: `mais_longo` satantango/positivas
  (13.857 tokens), `mais_longo_12k` the-turin-horse/negativas (11.357),
  `mediano_1..4` cure/negativas, the-wailing/negativas, prisoners/negativas,
  pinocchio-2022/medianas (6.592–6.606; mediana do treino 6.592,5). Cada
  linha leva o texto de chat ESPERADO (`comum.chat`) para conferir o template
  no Kaggle.
- `kernel/smoke_treino.py` (code_file do kernel): Gemma 4 12B
  (`unsloth/gemma-4-12b-it`, quantizado na carga: o Unsloth não publica
  bnb-4bit do 12B) e Gemma 4 E4B (`unsloth/gemma-4-E4B-it-unsloth-bnb-4bit`),
  cada um num subprocesso; Qwen3-8B (`unsloth/Qwen3-8B-unsloth-bnb-4bit`) só
  com `ESPECTRO24_INCLUIR_QWEN=1`, se nenhum Gemma passar. QLoRA 4-bit, r=16
  em q/k/v/o/gate/up/down, gradient checkpointing "unsloth", fp16, batch 1,
  seed 3407, só nas respostas (`<|turn>model\n` / `<|im_start|>assistant\n`),
  template sem raciocínio; 10 passos no mais longo a 14.336 (OOM → tudo de
  novo a 12.288 com o mais longo que cabe), 5 passos nos medianos; pico de
  `max_memory_reserved`, s/passo, perdas; fusão + GGUF Q4_K_M em `/tmp`
  (fora dos 20 GB de `/kaggle/working`), com tempo, pico de RAM, tamanho,
  sha256 e Modelfile; versões de unsloth/transformers/trl/torch/peft e o
  ambiente `KAGGLE_*` (sem segredos) em `log.json`.
- `kernel/kernel-metadata.json`: `is_private: true`, `enable_gpu: true`,
  `enable_internet: true` (pip, Hugging Face, build do llama.cpp),
  `machine_shape: "NvidiaTeslaT4"`. O CLI atual só oferece T4 ×2 com esse
  valor (kaggle-api `docs/kernels_metadata.md` e `docs/kernels.md`,
  2026-10-20): a "T4 única" do E1 é imposta por `CUDA_VISIBLE_DEVICES=0`.
- Cota estimada (ESTIMADO, nada medido): instalação ~10 min; 12B (download de
  ~24 GB + quantização na carga) ~20 min; 10 passos a 13,9 mil tokens numa
  T4 ~10–30 min; medianos ~5 min; llama.cpp + fusão + Q4_K_M ~30–50 min; o
  E4B em cerca de metade disso → **~2–4 h de GPU** (a sessão inteira conta,
  inclusive a parte de CPU). A cota semanal não está na página de docs
  (aparece em Settings da conta) — NÃO CONFIRMADA em 20/10; MEDIDA em 22/10
  com `kaggle quota`: GPU **30,00 h/semana**, 0,36 h usadas, 29,64 h restantes,
  renova em 2026-10-24 00:00.

**Windows — viabilidade (E4, E5)**: `scripts/finetune/viabilidade_ollama.py`.
Candidatos `hf.co/unsloth/gemma-4-12b-it-GGUF:Q4_K_M` (7,12 GB),
`hf.co/unsloth/gemma-4-E4B-it-GGUF:Q4_K_M` (4,98 GB),
`hf.co/unsloth/Qwen3-8B-GGUF:Q4_K_M` (5,03 GB); fallback na biblioteca
(`gemma4:12b-it-q4_K_M`, `gemma4:e4b-it-q4_K_M`, `qwen3:8b`). `medir`: o prompt
p90 de treino a 18.432 (registra `E5_ate_20_min`) e o probe de memória a
27.648 (`num_predict` 16; não eliminatório). `importar`: confere o TEMPLATE do
Modelfile do Unsloth contra o canônico (o template do HF sem raciocínio, em Go
template), corrige e registra o diff se não reproduzir, `ollama create`,
compara o `prompt_eval_count` via template × texto cru esperado, e mede como
em `medir` (registra `E4_importa_e_gera`). Mantidos: recusa de filme de
teste/validação, reinício do Ollama entre candidatos, guarda de RAM livre
≥ 2 GB, recusa dentro do Claude Code.

**Windows — limpeza (decisão 8)**: `scripts/finetune/limpar_treino.py`.
`preparar` (Mac, rodado), `medir-contexto`, `julgar`, `resumir` (Windows).
Confere `config_sha256` = `44606cf1…` ao iniciar e usa `J.rodar` sem
alteração (retomável por par). A lógica de parada foi conferida na medição de
referência: com as 900 respostas reais do juiz, o estado "sem apoio" sai
igual ao do juiz completo em 180/180 bullets (MEDIDO). Reinício do Ollama a
cada 10 filmes se o working set cresceu > 25% (justificativa no script).
- `preparar` rodou no Mac (MEDIDO, 1.928 s): 68 filmes (60 treino + 8
  validação), 1.223 bullets, 6.115 pares em `finetune/limpeza/entrada.jsonl`
  (sha256 `11b5d44ff6d4601c6971a0555d3c53fd7bc79f441f1a9d3c0789934f1642744b`);
  centragem pelos 1.780 bullets publicados do catálogo menos os do próprio
  filme (a regra da referência, que excluiu os 5 filmes medidos); e5
  `d1287505…`, pesos `a18a44fa…`.
- **24 pares (23 bullets) não cabem** na janela congelada do juiz pela cota
  de 0,35 token/caractere (ESTIMADO): são pulados; o bullet segue para o
  próximo posto, e só fica `indeterminado` se nenhum par julgável der "sim".
  PROPOSTO: bucket com bullet indeterminado também sai
  (`resumir --indeterminado-fica` muda).
- Custo ESTIMADO no Windows: 1.223 × 1,456 pares/bullet × 16 s ≈ **7,9 h**
  (mais ~10 min de `medir-contexto`).

## Pré-voo do Kaggle (2026-10-20)

**Documentação** (kaggle.com/docs/notebooks, consultada em 2026-10-20):
`/kaggle/working` = 20 GB salvos ("auto-saved disk space"); o disco
temporário é só "Additional scratchpad disk space (outside /kaggle/working)
that will not be saved", **sem tamanho declarado** (nenhuma fonte oficial dá o
número; o script mede com `df -h`); máquina T4 ×2 = 2 × T4, 4 CPUs, **29 GB de
RAM**; sessão de 12 h.

**Pesos sem token (MEDIDO):** `unsloth/gemma-4-12b-it` (sha `55cdba07…`),
`unsloth/gemma-4-E4B-it-unsloth-bnb-4bit` (`6f10b2aa…`) e
`unsloth/Qwen3-8B-unsloth-bnb-4bit` (`62efd7f9…`): `gated: False`,
Apache 2.0, `config.json` baixa sem token (HTTP 200). `kernel-metadata.json`:
`is_private: true`, `enable_internet: true`.

**`smoke_treino.py` revisado** (`main` `621977e4…`, KAGGLE LIBERADO): E4B antes
do 12B, cada um no seu try/except; cache do HF, `cwd` (llama.cpp e cache de
compilação do Unsloth), fusão 16-bit e GGUF intermediário em
`/tmp/espectro24_smoke`; em `/kaggle/working` só Q4_K_M, Modelfile, adaptador
LoRA e logs; E1–E3 gravados com fsync antes de exportar; adaptador salvo antes
da fusão; linha do tempo de RAM/disco por fase (carga, treino, fusão,
conversão) a cada 2 s e `df -h` em cada troca. A exportação é sempre tentada
(a estimativa de disco é só registro), para que uma falha deixe a causa
demonstrada no log.

**Adendo ao critério** (`CRITERIO_ESCOLHA_BASE_ADENDO.md`, commit próprio
`f49c21350cc2a1b287b859207074a712937fdbf6`): E4 pelo caminho alternativo
(adaptador do Kaggle, fusão e Q4_K_M no Mac com llama.cpp) se a exportação
cair por limite da plataforma. MEDIDO no Mac: 16,0 GiB de RAM, **5,5 GiB de
disco livre**, sem llama.cpp — a fusão em memória do 12B não cabe e a
tensor a tensor precisa de ~60 GB de disco: o caminho alternativo é inviável
no Mac até liberar disco.

## Fase 1 — medida de especificidade (desenho e calibração)

**Objetivo.** Separar, por código e sem LLM, bullet GENÉRICO de ESPECÍFICO, para
funcionar nas saídas de modelo local (a régua de fidelidade não pega bullet
genérico). Unidade: o título. Definição: GENÉRICO = o título caberia, sem
mudança, em bullets de muitos filmes diferentes; ESPECÍFICO = só faz sentido
para este filme ou para poucos.

**Pré-registro.** `finetune/especificidade/PROTOCOLO.md`, commit próprio
`fe7d7a02f271729913eef1886a8298edaa5f165d` (sha256 do arquivo `3568d4ef…`),
ANTES do documento de rotulagem. Código: `scripts/finetune/especificidade.py`
(sha256 `7d40e620…`, `main` `a3807be4…`).

**Referência congelada.** `finetune/especificidade/referencia.jsonl`, sha256
`92e4f2f0e98c63ee62c6310338181ec66921fcde6b08112e05bcd190156fcb44`: 1.223
títulos publicados de 68 filmes (1.079 treino, 144 validação), sem o bucket do
Gemini e sem os filmes excluídos. Sem teste, sem saída de modelo; toda medida
sem o próprio filme do item.

**Medidas.** M-disp (e5 com `query:` dos dois lados e a correção de viés do
juiz; média dos 10 maiores máximos por OUTRO filme; alto = genérico) — a forma
"média dos k maiores" foi escolhida contra a contagem acima de τ porque τ seria
um segundo parâmetro livre ajustado nos mesmos rótulos. M-anc (máximo, nas
palavras de conteúdo do título, de presente nas reviews analisadas do próprio
filme × idf entre os outros filmes; alto = específico). M-comb (logística
ponderada com as duas). Fórmulas completas no protocolo.

**Calibração preparada.** 80 títulos de TREINO, 20 por quartil de M-disp no
pool de treino (quartis 270/270/270/269 → pesos 13,5/13,5/13,5/13,45), semente
20261021, mais 10 repetidos a ≥ 41 posições do original: **90 itens**.
Documento cego `docs/arquivo-de-estudos/finetune-fase1/rotulagem_calibracao.md`
(fora do git; só id e título), respostas em branco em `rotulos_calibracao.csv`
(mesma pasta), mapa em `finetune/especificidade/mapa/calibracao_mapa.json`
(selo `2bcbf74376ad28c1d41b9de50e5a8dd6777a52cbe34a01d01f92050bb2fdf3a2`,
impresso no fim do documento; só o quartil, nenhum valor de medida). Nenhuma
medida foi calculada sobre os itens sorteados (o M-anc não rodou em nada real).

**Depois da escolha do modelo base.** Seletor rodado: os 5 filmes de TREINO da
geração são fight-club, hereditary, pinocchio-2022, soul-2020, the-wailing
(`validacao_filmes.json`, semente 20261022). A geração
(`scripts/finetune/gerar_titulos_base.py --modelo <escolhido>`, Windows) e o
sorteio dos 60 + 6 itens da validação ficam para depois.

**Ordem combinada no Windows** (PowerShell novo, FORA do Claude Code):
1. viabilidade agora (`viabilidade_ollama.py baixar` + `medir`);
2. limpeza de madrugada (`limpar_treino.py medir-contexto` + `julgar` +
   `resumir`);
3. import do Kaggle quando a saída existir — baixada direto no Windows pelo
   Kaggle CLI (`kaggle kernels output …`) e importada com
   `viabilidade_ollama.py importar`.

## Smoke do Kaggle (20/10): diagnóstico do OOM e aplicação do critério (2026-10-22)

Insumos: `finetune/kaggle/smoke_saida/` (4 rodadas + `resumo.json` + log do kernel,
MEDIDO em 2026-10-20 20:04–20:25 UTC) e o código instalado na rodada, lido em
2026-10-22 (`unsloth 2026.10.7` e `unsloth_zoo 2026.10.7`, as mesmas versões do
`log.json`, baixadas só para leitura; nada foi executado). Ambiente MEDIDO no
log: 1 GPU (`CUDA_VISIBLE_DEVICES=0`, `dispositivos_cuda` 1), Tesla T4,
`bf16_suportado` False, torch 2.11.0+cu128, transformers 5.16.1, trl 1.15.0,
peft 0.20.0, bitsandbytes 0.50.2, xformers 0.0.35, Python 3.13.15. LoRA em
q/k/v/o/gate/up/down nas 4 rodadas (`projecoes_faltando` vazio).

**O que as 4 rodadas mediram (MEDIDO):** todas caíram por OOM de VRAM na fase
`treino_longo`. Nenhuma chegou aos medianos, ao adaptador nem à exportação:
E2, E3 e E4 desses candidatos NÃO foram medidos. O log não tem VRAM por fase
(só RAM, que ficou em 8,7–9,5 GiB de 31,35 GiB), nem o passo em que cada uma
caiu.

### Tabela do diagnóstico (MEDIDO, `log.json` → `erro`)

| rodada | exemplo (Gemma, tokens) | tentou alocar | em uso no processo | livre / total | ponto do traceback |
|---|---|---|---|---|---|
| E4B @ 14.336 | satantango/positivas, 13.857 | **5,72 GiB** | 9,91 GiB (9,58 PyTorch + 0,21 reservado-livre) | 4,65 / 14,56 GiB | **forward**, dentro do gradient checkpointing: `modeling_gemma4.py:1402 self_attn` → `unsloth_zoo/temporary_patches/gemma4_float32.py:507 scaled_dot_product_attention` |
| E4B @ 12.288 | the-turin-horse/negativas, 11.357 | **3,84 GiB** | 12,54 GiB (12,30 + 0,12) | 2,02 / 14,56 GiB | o mesmo ponto (`gemma4_float32.py:507`) |
| 12B @ 14.336 | 13.857 | 408,00 MiB | 14,37 GiB (14,03 + 0,19) | 178,81 MiB / 14,56 GiB | **backward**: `loss.backward()` → `unsloth_zoo/gradient_checkpointing.py:1635 backward` → AOT autograd `_backward_impl` → kernel do inductor `empty_strided_cuda((s27, 15360), (15360, 1), torch.float16)` |
| 12B @ 12.288 | 11.357 | 334,00 MiB | 14,30 GiB (13,69 + 0,47) | 254,81 MiB / 14,56 GiB | o mesmo; o processo ainda saiu com `rc` −11 (SIGSEGV) depois da exceção |

Tempo na fase `treino_longo` até o erro (linha do tempo de RAM): 59 s, 22 s,
124 s, 385 s. O buffer (`s27`, 15.360) em fp16 do 12B é o intermediário do MLP
(`intermediate_size` 15.360): 408 MiB ↔ 13.926 tokens e 334 MiB ↔ 11.401, 0,5%
e 0,4% acima dos 13.857/11.357 contados no Mac (diferença NÃO explicada;
possível preenchimento do shape compilado).

### A hipótese do tech lead, contra os números

Hipótese: na T4 (sem bf16) o Unsloth roda a atenção do Gemma 4 em fp32; o SDPA
cai no backend matemático, que materializa L×L; a memória cresce com L².

**Confirmada para o E4B, com exatidão (MEDIDO + conta).** Cabeças de atenção do
E4B: 8 (`num_attention_heads` 8, `num_key_value_heads` 2, `head_dim` 256,
`global_head_dim` 512; config da revisão carregada). Matriz de pontuação em
fp32, batch 1: `cabeças × L² × 4 B`.

| | L (tokens) | 8 × L² × 4 B | falhou ao alocar |
|---|---|---|---|
| E4B @ 14.336 | 13.857 | **5,723 GiB** | 5,72 GiB |
| E4B @ 12.288 | 11.357 | **3,844 GiB** | 3,84 GiB |

Alternativas descartadas pela mesma conta: fp16 daria 2,861 e 1,922 GiB; a
máscara aditiva fp32 L×L daria 0,715 e 0,480 GiB. Só 8 × L² × 4 B bate, nos
dois comprimentos (razão 5,723/3,844 = 1,489 = (13.857/11.357)², como L² manda).

**Backend de SDPA usado: matemático (INFERIDO da alocação; o log não registra o
backend).** Um kernel mem-efficient ou flash nunca aloca L×L; alocar
`cabeças × L² × 4 B` é o que o backend matemático faz. Por que o seletor cai
nele (LIDO no código, não observado em execução):

1. **dtype:** `gemma4_float32.py` converte q, k e v para fp32 explicitamente
   (linhas 397, 406–407, 418, 422) e a máscara para fp32 (linha 486). O flash
   do PyTorch exige sm ≥ 80 e não aceita fp32 (`sdp_utils.cpp` v2.11.0:
   `check_flash_attention_hardware_support`, `check_dtypes_flash_attention`); a
   T4 é sm75. Fora o flash, sobra o mem-efficient.
2. **GQA:** a chamada passa `enable_gqa = num_key_value_groups != 1`
   (linha 515) e o E4B tem 8 cabeças de query para 2 de key/value. O
   mem-efficient não suporta GQA (`check_batch_size_and_num_heads_dense<false /*
   supports_grouped_query_attention */>` no mesmo arquivo); o `unsloth_zoo` diz o
   mesmo num comentário (`gemma4_banded_attention.py`: "enable_gqa would put
   fp32 on the math kernel"). Resultado: math.
3. **Máscara:** aditiva fp32, `is_causal` False quando há máscara (linha 487);
   por si só não tira o mem-efficient. **Softcapping de atenção:** o Gemma 4 não
   tem (`attn_logit_softcapping` ausente do `text_config`; só
   `final_logit_softcapping` 30, aplicado no `lm_head`). Não entra.
4. **O que ligou o fp32:** `loader.py` (linhas 2745–2757) põe
   `UNSLOTH_FORCE_FLOAT32=1` se o `model_type` contém `gemma4` e
   (`dtype == float16` **ou** `not SUPPORTS_BFLOAT16`). Na T4 a segunda condição
   é verdadeira sozinha: o fp32 viria mesmo sem o `fp16` do critério.
5. **Por que as camadas deslizantes também pagam L²:** o `unsloth_zoo` tem um
   roteador O(S·janela) para as camadas de janela deslizante
   (`gemma4_flash_sliding.py`, registrado em `ALL_ATTENTION_FUNCTIONS["sdpa"]`).
   O forward fp32 de `gemma4_float32.py` só usa essa tabela se `attn_impl` não
   for `sdpa`/`eager` (linhas 437–445); com `sdpa` cai no ramo SDPA cru (linhas
   483–516) e **contorna o roteador**. No E4B são 35 de 42 camadas deslizantes
   (janela 512) pagando L² sem precisar.

**NÃO confirmada para o 12B (MEDIDO).** Com 16 cabeças de query
(`num_attention_heads` 16, `num_key_value_heads` 8), a mesma conta daria
**11,445 GiB** a 14.336 e **7,688 GiB** a 12.288 numa única chamada de SDPA. O
12B não caiu aí: o forward inteiro terminou e a falha veio no backward, num
buffer de 408/334 MiB, com 14 GiB já alocados. A hipótese, estendida ao 12B,
prevê um OOM que o log não mostra. O 12B é `gemma4_unified`
(`Gemma4UnifiedForConditionalGeneration`, `num_kv_shared_layers` 0), e o log
não diz por qual caminho de atenção ele passou (a hipótese mais simples é que o
patch fp32 não tenha sido aplicado à classe unificada e ele tenha usado o
roteador padrão; NÃO verificada). O que o log do 12B prova é só: memória
esgotada no backward do MLP com ~14 GiB em uso, nos dois comprimentos.

**Observação do 12B, fora do OOM (MEDIDO):** `template_confere` deu 0/6 nas duas
rodadas do 12B (6/6 no E4B). A diferença é um canal de raciocínio vazio,
`<|channel>thought\n<channel|>`, que o template do 12B escreve antes da resposta
(+28 caracteres em 55.601) e `comum.chat('gemma')` não escreve. Não explica o
OOM; deixa de importar com o Gemma fora, mas fica registrado: o `comum.chat`
não reproduz o template do Gemma 4 12B.

### Classificação da causa

- **E4B: (a)** — propriedade do modelo nesta plataforma, sob a configuração
  fixada pelo critério. Demonstrada: a conta bate a 3 algarismos nos dois
  comprimentos e o código instalado explica cada passo (dtype fp32 forçado pela
  falta de bf16, GQA → math, roteador contornado). Nada no script o causa:
  `smoke_treino.py` não fixa `attn_implementation`, não chama `sdpa_kernel` e
  não define variável de ambiente de atenção; só pede `dtype=torch.float16`, o
  que o critério manda.
- **12B: não é (b) — não achei, no script nem na configuração, nada fora do
  critério que o explique** (QLoRA 4-bit, r=16 nas 7 projeções, checkpointing
  "unsloth", fp16, batch 1, `max_seq_length` 14.336 e 12.288, seed 3407). **Mas
  a causa (a) não está demonstrada**: o mecanismo da hipótese não foi o que
  falhou. O E1 reprova por medição, sem depender da causa: o processo esgotou
  os 14,56 GiB da T4 (14,37 em uso a 14.336) e o critério pede pico ≤ 14,0
  GiB.
- Reprodutibilidade (ressalva do script, não causa): `pip install --upgrade
  unsloth unsloth_zoo` sem versão. A rodada usou 2026.10.7; o próximo smoke
  fixa essas versões.

### Aplicação do critério (CRITERIO_ESCOLHA_BASE.md, sem alteração)

- **Gemma 4 12B reprova no E1** a 14.336 e a 12.288 (OOM; 14,37 e 14,30 GiB em
  uso de 14,56). **Gemma 4 E4B reprova no E1** a 14.336 e a 12.288 (OOM no
  SDPA; 5,72 e 3,84 GiB pedidos). A causa está demonstrada para o E4B e NÃO
  para o 12B (acima).
- Regra pré-registrada: nenhum Gemma aprovado → entra o **Qwen3-8B** (o
  critério já o nomeia como reserva e o `smoke_treino.py` o roda só nesse caso).
- **Achado:** o Gemma 4 E4B não é treinável na T4 gratuita do Kaggle com o
  Unsloth 2026.10.7, em fp16, nos nossos comprimentos (12.288 e 14.336); o 12B
  também não coube. Reabrir exige dado novo: uma correção no Unsloth (por
  exemplo o forward fp32 passar a respeitar o roteador deslizante e o GQA fora
  do math) ou uma GPU com bf16.
- **Não foi feito:** nenhum ajuste de comprimento, dtype, backend ou
  configuração para "salvar" o Gemma. Mudar qualquer um depois de ver o
  resultado mudaria o critério.

## Limpeza do treino com o juiz v2.2 (resultado, 2026-10-20/21)

Fonte: `finetune/limpeza/` (`resumo.json`, `resumo.md`, `saida_v2.2.jsonl`,
`contexto_medido.json`). Juiz `44606cf1…` (congelado). Substitui a ESTIMATIVA da
seção e).

- **Pares:** 1.863 julgados de 6.115 (parada no 1º "sim"), todos `ok`. Janela:
  20/10 22:59 → 21/10 07:22 UTC = 8,4 h de parede (16,2 s/par); latência por
  chamada: mediana 14,73 s, p90 24,86 s, máx 52,58 s. ESTIMADO era 7,9 h.
- **Bullets (1.223, 68 filmes):** `com_apoio` 1.176 · `sem_apoio` 45 ·
  `indeterminado` 2.
- **Buckets removidos: 44 de 204** — treino **39 de 180** (21,7%; a
  estimativa era ~24, faixa 7–68), validação **5 de 24**. Por época do
  professor (treino): V4-Flash 17 de 60 (28,3%), V4.1-Flash 22 de 120
  (18,3%); validação: V4-Flash 3 de 9, V4.1-Flash 2 de 15. Por bucket
  (treino): medianas 16, negativas 12, positivas 11 (de 60 cada).
- **Por filme:** 33 dos 68 filmes perdem ao menos um bucket (treino 29 de 60:
  V4-Flash 11, V4.1-Flash 18; validação 4 de 8). 23 filmes perdem 1 bucket, 9
  perdem 2, 1 perde 3 (`wonka`).
- **Pares fora da janela do juiz (24 pares, 23 bullets, cota de 0,35
  token/caractere):** 21 dos 23 bullets receberam "sim" em outro posto
  (`com_apoio`); 2 ficaram `indeterminado` e por regra conservadora o bucket
  sai: `cidade-de-deus/negativas` e `pinocchio-2022/negativas` (os dois de
  treino). Esses 2 buckets são os únicos removidos por causa dos 24 pares;
  nenhum `sem_apoio` tem par não julgável. ESTIMADO, sem medir: dos 24 pares,
  10 caberiam na janela com a pior razão medida (0,28 token/caractere,
  `contexto_medido.json`) e 18 com a menor (0,232); o par de posto 1 do
  `cidade-de-deus` tem 10.428 caracteres (caberia, pelo 0,28), o de posto 4 do
  `pinocchio-2022` tem 37.728 (não caberia). `resumir --indeterminado-fica`
  devolveria os 2 buckets ao treino (143).
- **Sobram: 141 exemplos de treino e 19 de validação** (180 − 39 e 24 − 5);
  **140 de treino** depois de tirar o `satantango/positivas` por comprimento
  (seção do Qwen3-8B).
- **RISCO CONHECIDO para a fase de treino (não bloqueio):** a limpeza removeu
  **21,7% do treino** (39 de 180), contra os **~13% ESTIMADOS** na referência
  (IC 95% 3,7–37,9%: o valor real cai dentro do intervalo, mas acima do ponto
  central). Restam 141 exemplos (140 com o filtro de comprimento) de uma base
  que já era pequena: menos dados que o planejado, e a perda não é uniforme
  (treino: V4-Flash 28,3%, V4.1-Flash 18,3%; medianas 16 de 60, negativas 12,
  positivas 11). Risco registrado para o dimensionamento do treino (épocas,
  regularização, poder da avaliação); `resumir --indeterminado-fica` devolveria
  2 buckets se for preciso (143 → 142 sem o outlier).
- **Conjunto limpo:** `finetune/limpeza/conjunto_limpo.json`
  (`scripts/finetune/conjunto_limpo.py`; a limpeza pelo juiz + o filtro por
  comprimento). `sha256_ids` =
  `ecdd5558b5881f4104ce922c1ba3dd8775184b0d5c997f5af72a60f503395438`
  (hash das linhas `conjunto|slug|bucket` dos 159 exemplos que ficam: 140 de
  treino + 19 de validação, em ordem; prende QUAIS exemplos ficaram). Sem o
  filtro de comprimento (só a limpeza, 141 de treino) o hash era
  `52debafa445935e9f4485241e4929c4b2af93c5014e791e5f9e3383e6604f2c8`.
  `sha256_conteudo` do treino (140 linhas
  `treino|slug|bucket|sha256(texto de chat do Qwen)`; prende prompt e alvo) =
  `983dd01bd611899b4153a1d1b2926c59efcd19ba101bfc8d3875d63bfaed6d4a`.
  `split.json` `3232b2ad…`, `resumo.json` `0afc947d…`.
- **A rodada correu com a guarda de RAM desligada
  (`--ram-livre-min-gb 0`), e por quê:** com o gpt-oss:20b carregado a RAM livre
  fica perto de 0,3 GB por construção, então o limite de 2 GB pararia a rodada
  inteira sem haver problema. Que não houve paginação lê-se no tempo por par:
  14,73 s de latência mediana, 16,2 s de parede por par contra a referência de
  ~16 s, e nenhuma chamada fora do padrão (simulei a nova guarda de latência
  sobre as 1.863 chamadas em ordem de `ts`: 0 disparos; a mais lenta, 52,58 s,
  é 3,6× a mediana). O que NÃO foi medido: a RAM durante a rodada (a guarda
  estava desligada e nada mais a registrou).
- **Guarda trocada** (`scripts/finetune/_latencia.py`, usada por
  `limpar_treino.py julgar`): pausa e avisa (código 3, retomável) se UMA chamada
  passar de 4× a mediana das últimas 20 chamadas. Vale com ≥ 10 chamadas na
  janela; a chamada lenta é gravada e a SEGUINTE é barrada; a anômala não entra
  na janela; a 1ª chamada depois de reiniciar o Ollama não é medida. A guarda de
  RAM saiu de `julgar`; continua no `viabilidade_ollama.py`, que mede
  memória (e não usa o juiz) e no `gerar_titulos_base.py` (Fase 1, em espera,
  modelo base — não é o juiz).

## Windows: a 1ª viabilidade (20/10) e por que o E5 do Qwen3-8B é refeito

`finetune/viabilidade/viabilidade_20261020_170533.json` (Ollama 0.40.5, RAM
15,19 GB, prompt `do-the-right-thing/negativas`):

| candidato | medição @ 18.432 (E5) | probe @ 27.648 |
|---|---|---|
| Gemma 4 12B | ok, 248,3 s (≤ 20 min), 7.821 tokens de prompt, 652 de saída; RAM livre mín. 3,58 GB; 3,88 tok/s de geração | **abortada pela guarda de RAM** (livre mín. 1,05 GB < 2,0): o `ConnectionResetError` é o servidor derrubado pelo próprio script |
| Gemma 4 E4B | ok, 100,4 s, 676 tokens de saída; livre mín. 4,92 GB; 10,89 tok/s | abortada pela guarda (livre mín. 2,00 GB) |
| Qwen3-8B | **não medido**: abortada em 5,7 s pela guarda (livre mín. 1,97 GB < 2,0) | recusada (servidor já derrubado) |

O Qwen3-8B começou sem memória livre porque o candidato anterior ainda estava
carregado (pico de RAM usada de 13,22 GB nos 5,7 s da tentativa): a medição está contaminada e não
conta. As sondas de 27.648 dos dois Gemma também morreram pela guarda, não por
falha do Ollama; são não eliminatórias e não ficam como "falhou". E4 (importar o
GGUF do Kaggle) ainda não foi medido para nenhum candidato.

`viabilidade_ollama.py` agora faz **partida limpa** antes de cada medição:
`ollama stop` em todo modelo de `ollama ps`, confirma `ollama ps` vazio, mata o
servidor, espera a RAM livre voltar a `--ram-partida-min-gb` (PROPOSTO: 6 GB,
até 90 s) e grava `partida` (RAM livre, working set, VRAM de partida). Se a RAM
não voltar, a medição NÃO roda (`partida_contaminada`, `E5_ate_20_min` nulo, não
reprovado). Novos: `--so-probe` e `importar-pasta` (acha as pastas do Kaggle
pelo `.gguf` Q4_K_M + `Modelfile`, sem supor o nome).

**Regras da repetição (decisão do dono, 2026-10-22).** Sonda de 27.648 SEM guarda
de memória: não. Se a guarda derrubar a sonda do Qwen3-8B, para-se e reportam-se
os números (`partida`, `memoria`, `abortado_por_memoria`); a guarda não é
desligada. No Windows todo Python é `.\venv\Scripts\python.exe` (o `python` do
sistema não tem os pacotes) e o repositório é `C:\espectro\espectro-24`.

## Smoke do Qwen3-8B (preparado em 2026-10-22; quem roda é o dono)

Critério e configuração iguais (QLoRA 4-bit, r=16 em todas as projeções, checkpointing
"unsloth", fp16, batch 1, seed 3407, 10 passos no mais longo a 14.336 e, em
OOM, a 12.288; 5 passos nos medianos; GGUF Q4_K_M e Modelfile; mesmo disco e
flush do pré-voo). `unsloth` e `unsloth_zoo` FIXADOS em 2026.10.7.

- **Repositório:** `unsloth/Qwen3-8B-unsloth-bnb-4bit`, revisão
  `62efd7f9d748e394734a7adae2adf96e13a2abc8` (a do pré-voo). Tokenizer baixado
  nessa revisão (`tokenizer.json` `aeb13307…`).
- **Template:** `enable_thinking=False`. Conferido renderizando com jinja2 o
  `chat_template.jinja` oficial e o `qwen3_template` do Unsloth: os dois dão o
  mesmo texto, e `comum.chat('qwen')` bate com ele (treino e prompt de inferência).
  **[Corrigido em 30/10: não bate para o prompt de síntese real, que termina em
  `\n`; ver "Smoke do Qwen3-8B, versão 4".]**
  O turno do assistente abre com `<think>\n\n</think>\n\n` **vazio**; o alvo
  (o JSON) não tem `<think>` nem `</think>` em nenhum dos 141 exemplos limpos (nem nos 140 finais)
  (conferido na montagem). Como o bloco vazio é PROMPT na inferência, a parte
  de resposta da máscara é `<|im_start|>assistant\n<think>\n\n</think>\n\n`: o
  bloco fica mascarado e o `log.json` grava os tokens treinados decodificados
  (`mascara`: começo, fim, `tem_bloco_think`, `comeca_em_chave`); o kernel
  levanta erro se a máscara sair vazia ou o alvo tiver `<think>`.
- **Mais longo e mediano, com o tokenizer do Qwen3-8B.** O tokenizer gera mais
  tokens que o do Gemma: `satantango/positivas` tem **15.414** tokens e só o
  prompt dele (14.690) passa de 14.336 — truncado, o alvo cairia fora inteiro e
  o exemplo não teria token treinável. **Decisão do dono (2026-10-22): filtrar
  do treino, não subir o `max_seq_length` por um exemplo.** Motivo: único
  exemplo acima de 14.336 e de 12.288. **RESSALVA:** é o exemplo mais longo e
  denso do treino; sem ele o modelo nunca vê o caso extremo de comprimento (o
  maior que sobra tem 12.014). Implementado em
  `conjunto_limpo.FORA_POR_COMPRIMENTO` e gravado em `conjunto_limpo.json` e no
  `meta.json`. **Tamanho final do treino: 140 exemplos** (180 − 39 da limpeza −
  1 por comprimento); validação 19. Com 140: mediana 6.855,5, p90 9.156, p99
  11.947, máx 12.014. O E1 mede o maior que cabe, agora o MAIOR do conjunto:
  `the-turin-horse/negativas`, **12.014** tokens, nos cortes de 14.336 e de
  12.288 (é o MESMO exemplo: um OOM a 14.336 se repete a 12.288, e o kernel roda
  as duas por fidelidade à letra do critério). **Limitação:** o E1 mede 12.014
  tokens, não ~14 mil; como nenhum exemplo do treino passa de 12.014, o E1
  cobre o pior caso do treino que existirá, mas passar não prova 14.336.
  Medianos (6.843–6.865): `happy-hour-2015-1/negativas`, `inception/positivas`,
  `inglourious-basterds/negativas`, `bones-and-all/medianas`. Dataset
  `smoke_dataset_qwen3/`, `smoke.jsonl` sha256
  `ae74737defb435017b763f11e13e0f82bdf5bcdc1f136f2366d2765cd81ac14f`
  (substitui o `136d4450…` da primeira montagem, com 141).
- **Atenção:** o kernel grava `atencao` no `log.json`: configuração, flags do
  Unsloth, classe/forward da atenção, dtype visto na camada 0 e, num passo curto
  (1.024 tokens) sob `torch.profiler`, os operadores do ATen e os kernels CUDA
  que rodaram (mem-efficient/cutlass, flash, xformers, math; o nome do kernel
  traz f16/f32). A leitura do código dá o esperado (NÃO medido): o `model_type`
  `qwen3` não está em `FORCE_FLOAT32` (só `qwen3_moe` e `qwen3_5` estão), então
  a atenção fica em fp16 no caminho rápido do Unsloth.
- **E3:** `s/passo (mediano) × 140 × 3 / 3600 ≤ 20` passa se o s/passo for
  **≤ 171,4 s** (era 170,2 s com 141). O kernel já grava `e3`
  com o s/passo medido nos medianos e o nº de exemplos do `meta.json`.
  Substitui a conta com 156 do critério ("180 − 24", ESTIMADO).
- **Pastas de saída previsíveis:** `<modelo>__<seq>` (`qwen3-8b__14336`,
  `qwen3-8b__12288`), com ou sem erro; `viabilidade_ollama.py importar-pasta`
  acha as que têm `.gguf`.

## Fase 1 — títulos arquivados e troca da unidade (2026-10-30)

**Achado (informado pelo dono).** O dono rotulou pessoalmente os 90 títulos da
calibração v1: **77 G e 13 E (85,6% G)**. Isso sugere que o título sozinho, sem
filme e sem contexto, não carrega a especificidade que a premissa atribui ao
publicado. O arquivo de rótulos não foi aberto. Nenhuma medida (M-disp, M-anc,
M-comb), AUC, limiar ou consistência foi calculada sobre ele, e nunca será. Ele
não entra em calibração nem em validação. Rótulos e documento arquivados, fora
do git, em `docs/arquivo-de-estudos/finetune-fase1/titulos_arquivado/`
(`rotulos_calibracao.csv` sha256 `9064da6a…`; `rotulagem_calibracao.md`
`66cfdce2…`).

**Desvio.** `especificidade/DESVIO_01.md` (commit próprio `2440345`): a unidade
passa a ser o BULLET COMPLETO. O bloco do bullet no frontend só mostra o título
e a barra (`frontend/js/filme.js:1781`, `1768`, `1785–1793`); o único texto
além do título é o `exemplo_parafraseado` ("Aprofundar", `filme.js:1819–1837`;
schema `src/espectro24/models.py:93–97`). A leitura cega anterior mostrava
"tema — exemplo". Decisão do dono: **bullet completo = `tema` + " — " +
`exemplo_parafraseado`**, sem contagens nem nome do bucket.

**Pré-registro v2.** `especificidade/PROTOCOLO_v2.md`, commit próprio `b9649e7`
(sha256 `2716b42e…`), ANTES do documento. Código
`scripts/finetune/especificidade_bullet.py` (sha256 `ff71747e…`, `main`
`50522eb6…`; copiado sem alteração para este branch), que importa sem
alteração as medidas de `especificidade.py` (`7d40e620…`).

**Referência v2.** `especificidade/referencia_bullets.jsonl`, sha256
`da8723a62ebf8de16b8344e1e73a0891cc64bb4c76505a7046ddcd963de54522`: os mesmos
1.223 bullets (68 filmes; 1.079 treino, 144 validação), com o exemplo. Os
`tema` e `exemplo_parafraseado` são idênticos em `resultado/` de `main` e deste
branch (MEDIDO: 0 divergências). e5 com `query:`: **0 truncados** (máx. 97
tokens, mediana 49; limite 512).

**Calibração v2 preparada.** Pool elegível de TREINO = 1.079 − 133 = **946**
(80 pelo id da amostra v1 + 53 com o mesmo título normalizado). Limitação: a
exclusão por título tira títulos recorrentes, que tendem ao genérico. 20 por
quartil de M-disp no pool (237/236/237/236 → pesos 11,85/11,8/11,85/11,8),
semente 20261030, mais 10 repetidos a ≥ 40 posições: **90 itens**, 47 filmes
distintos, 0 colisões com a amostra v1. Documento cego
`docs/arquivo-de-estudos/finetune-fase1/rotulagem_calibracao_v2.md` (fora do
git; sha256 `beb743e5…`; 3.501 palavras), respostas em branco
`rotulos_calibracao_v2.csv` (`62d3aa51…`), mapa
`especificidade/mapa/calibracao_v2_mapa.json` (selo
`1dc2dc09888a19b1e011cf220a2f72ce733c11a24d2256b20cf4c070cc6d9c16`; só o
quartil, nenhum valor de medida). Em 16 linhas do documento (13 bullets distintos;
3 deles aparecem também como repetidos), o próprio exemplo publicado cita o grupo ("reviews
negativas", "medianas"…). O texto não foi alterado, porque é o bullet como está
escrito. Contingência pré-registrada: se houver < 15 E distintos,
`especificidade_bullet.py lote-extra` (40 itens, quartis de M-anc 5/5/10/20,
semente 20261031) antes de `medir`.

**Calibração v2 (MEDIDO, 2026-10-30).** Rótulos do dono:
`docs/arquivo-de-estudos/finetune-fase1/rotulos_calibracao_v2.csv` (fora do
git; sha256 `a210d475…`), com 90 itens e todos válidos. Entre os 80 distintos,
**63 G e 17 E**. Como 17 ≥ 15, pela regra pré-registrada a calibração TEM
poder e **não houve lote extra** (a contagem de E foi a única conta feita antes
de `medir`). Consistência do dono nos 10 repetidos: **10/10 (1,00)**. e5: 0
truncados (máx. 86 tokens). Limiares congelados em
`especificidade/limiares_v2.json` (sha256 `dbe0b135…`, escrito uma vez pelo
`especificidade_bullet.py medir`, código `ff71747e…`).

| medida | AUC calib. (pond.) | limiar (G se score ≥) | TPR (G) | TNR (E) | acur. bal. |
|---|---|---|---|---|---|
| M-disp | **0,861** | 0,02643 | 0,794 | 0,882 | **0,838** |
| M-anc (score = −M-anc) | 0,616 | −1,7346 | 0,397 | 0,941 | 0,669 |
| M-comb | 0,862 | prob. 0,7975 | 0,794 | 0,882 | 0,838 |

- A AUC de calibração é otimista por construção, porque limiar e M-comb foram
  ajustados nos mesmos 80. O que decide é a VALIDAÇÃO, ainda não montada.
- Matriz da M-disp no limiar: os pesos dos quartis são quase iguais
  (11,8–11,85), então as taxas ponderadas correspondem às contagens
  **G→G 50, G→E 13, E→E 15, E→G 2** (50/63 = 0,794; 15/17 = 0,882). Essas
  contagens são DERIVADAS das taxas, não recontadas.
- A M-comb dá peso quase nulo à M-anc (coeficientes padronizados: M-disp 1,60;
  M-anc 0,05) e cai no mesmo ponto de Youden da M-disp. Pela regra da mais
  simples, se as duas passarem na validação, fica a M-disp.
- Nada foi revisto depois dos rótulos: fórmula, k, orientação e pesos são os
  do PROTOCOLO_v2.

**Próximo (não feito):** a validação (60 + 6), depois da escolha do modelo
base, com `gerar_titulos_base.py` adaptado para gravar o exemplo.

## Kaggle — correção do registro e invalidação das versões 2 e 3 (2026-10-30)

- **Correção:** o relatório anterior citava o sha256 `136d4450…` como o do
  dataset do smoke do Qwen3-8B. Esse é o da primeira montagem, com 141
  exemplos, de ANTES da saída do `satantango/positivas`. O correto é
  `ae74737defb435017b763f11e13e0f82bdf5bcdc1f136f2366d2765cd81ac14f` (140).
- **Versões 2 e 3 do kernel qwen3:** rodaram ANTES de o dataset ser versionado
  no Kaggle, sobre uma versão antiga cujo conteúdo não foi possível verificar
  (o download deu 404). Por isso foram **canceladas e invalidadas**: nenhum
  número delas entra em critério nenhum.
- **Versão 4:** enviada DEPOIS da versão nova do dataset (`ae74737d…`). Os
  logs chegaram em 30/10; ver "Smoke do Qwen3-8B, versão 4".
- **Conferência pronta:** `scripts/finetune/kaggle/conferir_saida_smoke.py
  --saida <pasta baixada>` (em `main`) compara os logs com os 6 exemplos do
  `smoke_dataset_qwen3/smoke.jsonl`. Ela confere o sha do dataset local, o
  `meta_dataset.smoke_sha256` lido no Kaggle, o `template_confere` dos 6 papéis
  e, no longo e no 1º mediano, slug/bucket, `tokens_entrada` = `tokens.total` e
  `tokens_treinados` = `tokens.saida`, em igualdade exata, com código de saída
  1 se algo divergir. Limitação: o log só conta tokens do 1º lote de cada
  treino; os medianos 2–4 ficam conferidos pelo texto renderizado.
- **Kernel (`main`):** `smoke_treino.py` calcula o sha256 do `smoke.jsonl` lido
  ao iniciar (orquestrador e cada subprocesso), grava o sha em
  `resumo.json`/`log.json` (`dataset`) e no stdout, e ABORTA se ele divergir de
  `meta.json["smoke_sha256"]` ou se o `meta.json` não trouxer o sha. Regra para
  todo kernel de treino futuro. Nada foi reenviado ao Kaggle.

## Smoke do Qwen3-8B, versão 4: os dados que de fato treinou (2026-10-30)

Insumo: `finetune/kaggle/smoke_saida_qwen3/` (commit `423ec30`), a única versão
válida. A v4 rodou com o kernel ANTERIOR à conferência de sha. Conferência:
`scripts/finetune/kaggle/conferir_saida_smoke.py` (`main` `7e2ace9`), saída em
`finetune/kaggle/conferencia_v4_qwen3.json` (sha256 `8df17964…`). **Todas as
conferências que contam: OK (código de saída 0).**

- Dataset: o `smoke.jsonl` local tem o sha `ae74737d…`, que é o do `meta.json`
  local e o `meta_dataset.smoke_sha256` que o kernel leu no Kaggle. O
  `dataset.sha256_lido` não existe nesse log (kernel antigo).
- 1ª passada (MEDIDO): os ids batiam (longo = `the-turin-horse/negativas`;
  1º mediano = `happy-hour-2015-1/negativas`), mas as contagens diferiam do
  campo `tokens` gravado no dataset em 1 token, e o `template_confere` deu
  `igual: false` nos 6 papéis:

  | | log (Kaggle) | campo gravado no dataset |
  |---|---|---|
  | longo: entrada / treinados | 12.014 / 996 | 12.014 / 997 |
  | mediano_1: entrada / treinados | 6.855 / 659 | 6.854 / 660 |

- Causa (MEDIDO): o `comum.chat` aparava o conteúdo do usuário, e o template
  do Qwen3 não apara. O prompt de síntese termina em `\n`, e o Kaggle renderizou
  `…wiatr.\n<|im_end|>` onde o `chat_esperado` tinha `…wiatr.<|im_end|>`. A
  máscara treina `alvo + <|im_end|>`, e o `tokens.saida` gravado contava também
  o `\n` depois do fim de turno. Remontando sem aparar: o comprimento (46.359,
  25.893, 24.625, 24.601, 23.617), a janela de 160 caracteres em volta da 1ª
  diferença e as contagens (12.014/996 e 6.855/659) batem com o log nos 6
  exemplos. Confirmação independente: no par do E5, o prompt sem aparar dá
  8.019 tokens, o mesmo `prompt_eval_count` do Ollama; aparado, dá 8.018.
- **Decisão do dono (2026-10-30): bate, os dados estão certos.** A diferença
  é de convenção do texto esperado, não de dados. A v4 é válida.
- Corrigido em `main` `7e2ace9`: `comum.chat("qwen")` não apara mais; a
  conferência remonta o texto pelo template real e reconta os tokens, com os
  campos gravados mantidos como informativos (`conta: false`).
- **Correção do registro de 22/10:** "`comum.chat('qwen')` bate com ele" (seção
  do smoke do Qwen3-8B) estava errado para o prompt de síntese real, que termina
  em `\n`. O dataset `ae74737d…` NÃO foi remontado: o `chat_esperado` e o
  `tokens` dele ficam como estão (convenção antiga). Os números de tokens do
  inventário, da limpeza e do `meta.json` vieram do `comum.chat` antigo e podem
  estar 1 token abaixo por exemplo; o máximo do treino (12.014) não muda, e o
  `satantango/positivas` continua fora.
- Limite: quando o log não deu `igual`, ele guarda só o comprimento e a janela
  da 1ª diferença. A igualdade do resto do texto é sustentada pelo comprimento e
  pela contagem de tokens do exemplo inteiro, não por comparação byte a byte. Os
  medianos 2–4 ficam conferidos só pelo texto (o log não conta os tokens deles).

## Windows: o import do GGUF caiu no script (E4 não medido, 2026-10-30)

- O `importar-pasta` caiu antes de medir. Primeiro veio o UnicodeDecodeError
  'charmap' (cp1252, byte 0x8f) na thread que lia a saída do `ollama create`;
  depois, o TypeError em `viabilidade_ollama.py:508` (`c.stderr[-2000:]` com
  `stderr` None). A linha "TEMPLATE CORRIGIDO: False" saiu na tela, mas o JSON
  não foi gravado. Só o `Modelfile.espectro-qwen3-8b` chegou ao commit `fc0d4e4`.
- **É falha do script, não do modelo.** Não conta como reprovação.
- Corrigido em `main` `7e2ace9`:
  - toda leitura de texto de subprocesso em `scripts/finetune` passa por
    `comum.rodar_texto` (UTF-8, `errors="replace"`, `stdout`/`stderr` nunca
    None); o kernel declara o mesmo à mão;
  - o import faz `ollama rm` antes do `create` quando o modelo já existe e aborta
    se ele continuar existindo, para a medição não herdar o modelo criado na
    tentativa que caiu (`recriado_do_zero` no registro);
  - se o script cair no meio do import, o JSON sai gravado com
    `E4_importa_e_gera: null` e `erro_do_script`;
  - teste com bytes fora do cp1252 e teste que impede `text=True` sem
    `encoding`.
- O GGUF existe (MEDIDO, `log.json`): `gguf_ok` true, 831,5 s,
  `Qwen3-8B.Q4_K_M.gguf` com 5.027.784.288 bytes, sha256 `3f6ea31b…`. A
  exportação no Kaggle NÃO falhou, então o adendo (caminho alternativo no Mac)
  não se aplica.

## Aplicação do critério ao Qwen3-8B (2026-10-30) — E4 PENDENTE, modelo NÃO escolhido

`CRITERIO_ESCOLHA_BASE.md` + adendo, sem alteração. Fontes: `log.json` da v4
(`qwen3-8b__14336`) e `viabilidade_20261030_165236.json`.

| | critério | medido | veredito |
|---|---|---|---|
| **E1** | pico `max_memory_reserved` ≤ 14,0 GiB no mais longo, a 14.336 (ou 12.288 se falhar) | a 14.336: **10,463 GiB** reservado (9,626 alocado), em `the-turin-horse/negativas`, 12.014 tokens; 12.288: não rodado (a regra só o pede se 14.336 falhar; seria o mesmo exemplo) | **passa** |
| **E2** | perda finita nos passos do smoke, fp16 | longo, 10 passos: 0,936 → 0,127; mediano, 5 passos: 0,757–1,001; todas finitas | **passa** |
| **E3** | ≤ 20 h = s/passo mediano × 140 × 3 / 3600; equivale a ≤ 171,4 s/passo | **27,06 s/passo** (mediana sem o 1º) → **3,16 h** | **passa** |
| **E4** | GGUF Q4_K_M do Kaggle importa no Ollama do Windows e gera texto | GGUF gerado no Kaggle; import caiu por falha do script | **PENDENTE** (não é reprovação) |
| **E5** | p90 de treino com `num_ctx` 18.432 em ≤ 20 min | **231,1 s**, partida limpa (9,7 GB livres), 8.019 tokens de prompt, 717 de saída, JSON válido com 6 temas | **passa** |

- **E1 mediu o comprimento real do maior exemplo de treino (12.014 tokens), não
  14.336 tokens de fato.** Isso basta porque o `satantango/positivas` (15.414
  tokens) saiu do treino por decisão do dono (2026-10-22), e nenhum dos 140
  exemplos passa de 12.014. O E1 cobre o pior caso do treino que vai existir.
  Passar não prova que 14.336 tokens cabem.
- **Backend e dtype (MEDIDO, `atencao`):** `attn_implementation` sdpa; forward
  `unsloth.models.qwen3.Qwen3Attention_fast_forward`; kernels
  `aten::_efficient_attention_forward` e `fmha_cutlassF_f16…sm75` (SDPA
  mem-efficient, cutlass), sem kernel math. Entrada e saída da camada 0 em
  float16. Tesla T4, `bf16_suportado` false, treino em fp16, 1 GPU visível.
  **O Qwen3 escapou do problema L×L dos Gemma:** nenhum kernel materializa a
  matriz L×L: nenhum kernel math aparece. As 26 chamadas de softmax não indicam
  atenção, porque o kernel as conta à parte, fora dos operadores de atenção. O
  pico de 10,46 GiB a 12.014 tokens é coerente com memória O(L).
- **Template e máscara (MEDIDO):** texto renderizado pelo template real do
  Qwen3 com `enable_thinking=False`, com o turno do assistente aberto por
  `<think>\n\n</think>\n\n` vazio, que fica no PROMPT. Tokens treinados
  decodificados: começam em `{` e terminam em `}<|im_end|>`; `tem_bloco_think`
  false e `comeca_em_chave` true no longo e no mediano. **O `<think>` está
  mascarado e nenhum alvo tem `<think>`.** LoRA nas 7 projeções, nenhuma
  faltando.
- **Decisão pela regra:** E1, E2, E3 e E5 passam. O **E4 está PENDENTE** por
  falha do script, e o modelo base **NÃO é declarado escolhido**. A seção
  "Modelo base escolhido" só é escrita depois do E4.

## Fase 1 — geração do modelo base para a validação (preparada, CONDICIONAL ao E4, 2026-10-30)

Não rodada. `scripts/finetune/gerar_titulos_base.py` (`main` `7e2ace9`):

- grava o BULLET COMPLETO da unidade v2 (`tema`, `exemplo_parafraseado` e o
  texto `tema — exemplo`, o mesmo do `especificidade_bullet.texto_do_bullet`),
  sem as contagens;
- modelo: Qwen3-8B SEM treino, `hf.co/unsloth/Qwen3-8B-GGUF:Q4_K_M` (o mesmo
  caminho do E5), `think` false, JSON livre, `num_predict` 3.000;
- prompt: o da síntese de produção (`comum.prompt_sintese`);
- `num_ctx` por chamada pela regra do gate 0, com os tokens do prompt EXATOS
  (tokenizer do Qwen3-8B, `comum.chat` corrigido), contados no Mac em
  `finetune/especificidade/geracao_base/plano.json` (sha256 `7b2f60c5…`). No
  Windows, o script remonta o prompt e recusa se o sha256 do system ou do user
  não bater. A cota de 0,35 token/caractere saiu;
- filmes: os 5 de TREINO de `validacao_filmes.json` (fight-club, hereditary,
  pinocchio-2022, soul-2020, the-wailing), nos 3 buckets: 15 pares. Recusa se a
  lista mudar ou se algum for de validação, de teste ou da referência;
- só roda com um `importar_espectro-qwen3-8b_*.json` com
  `E4_importa_e_gera: true` em `finetune/viabilidade/`;
- partida limpa do Ollama antes da série; guarda de LATÊNCIA (4× a mediana das
  últimas 20, com mínimo de 10; a 1ª chamada, que paga a carga, não entra);
  retomável (refaz só o que não tem `ok: true`); saída em
  `finetune/especificidade/geracao_base/<slug>__<bucket>.json`, com
  `manifesto.json` (sha256 de cada arquivo) reescrito a cada par.

`num_ctx` dos 15 pares (tokens do prompt): de 8.192 (soul-2020/negativas, 4.202)
a 19.456 (pinocchio-2022/negativas, 14.267); 97.893 tokens de prompt no total.

**Tempo (ESTIMADO pelo E5):**
- leitura: 97.893 / 307 tok/s ≈ 5 min;
- geração: 15 × 717 / 4,07 tok/s ≈ 44 min, supondo a saída do tamanho da do E5;
- carga: ≈ 10 × 26,5 s ≈ 4 min, porque o `num_ctx` muda 9 vezes entre pares
  seguidos e o Ollama recarrega a cada mudança.

Total: **≈ 55 min**, até ~1 h 15 se as saídas forem mais longas ou se a geração
ficar mais lenta com contexto maior. O documento de validação NÃO é montado
agora: é montado depois da geração, pelo seletor pré-registrado.

Probe de 27.648 (não eliminatório, para dimensionar o outlier do teste na
Fase 2): comando separado, `viabilidade_ollama.py medir --candidato Qwen3-8B
--so-probe` (16 tokens de saída; ESTIMADO 1–3 min com a partida limpa). O
`importar-pasta` também roda um probe, no modelo IMPORTADO.

## E4 do Qwen3-8B (MEDIDO, 2026-10-31)

Fonte: `viabilidade/importar_espectro-qwen3-8b_20261031_140521.json` (commit
`7f73375`), `viabilidade_ollama.py importar-pasta` corrigido (`main` `7e2ace9`).
Ollama 0.40.13, RAM 15,19 GB, par `do-the-right-thing/negativas` (system
`0f86c667…`, user `bcf51de7…`, os mesmos do E5).

- GGUF do smoke v4: `Qwen3-8B.Q4_K_M.gguf`, 5.027.784.288 bytes, sha256
  `3f6ea31b02659578ca7e591c82df69b006443bfdeb21b0de8ddb15c96b090331` (o do
  `log.json` do Kaggle). `ollama rm` antes (o modelo da tentativa de 30/10
  existia e foi removido, `rm_rc` 0); `ollama create` rc 0 em 24,0 s.
- Medição a 18.432 (partida limpa, 9,26 GB livres): **250,2 s** de parede,
  `prompt_eval_count` **8.019**, 922 tokens de saída, `finish_reason` stop,
  3,97 tok/s de geração, 661,7 tok/s de leitura, JSON válido com 6 temas;
  RAM livre mín. 4,69 GB, VRAM 2,39 GB; sem aborto por memória.
- **`E4_importa_e_gera`: true.**

## Template treino × inferência (MEDIDO, 2026-10-31)

- **Contagem.** O prompt do E4, renderizado no Mac pelo `chat_template.jinja`
  oficial do HF (jinja2 3.1.6, `add_generation_prompt`, `enable_thinking=False`,
  SEM aparar; template `96fd16d3…`, tokenizer `aeb13307…`) dá **8.019**
  tokens; o Ollama mediu `prompt_eval_count` **8.019** no modelo importado (e
  8.019 também no texto cru do `comum.chat` via `raw`). **Bate.** Aparado, o
  mesmo prompt daria 8.018. O render do HF é byte a byte o `comum.chat("qwen")`
  no Mac (`<|im_start|>assistant\n<think>\n\n</think>\n\n` no fim).
- **A comparação é por CONTAGEM de tokens, não byte a byte:** o Ollama não
  devolve o texto que montou.
- **O Modelfile PRECISOU de correção (e foi corrigido pelo script).** O import
  gravou `template_reproduz_hf: false`: o TEMPLATE que o Unsloth escreveu no
  `Modelfile` do Kaggle é o template genérico de chat do Qwen3 no Ollama (ramos
  de tools, `.System`/`.Prompt`) e NÃO abre o turno do assistente com o bloco
  `<think>\n\n</think>\n\n` vazio. O `importar` o trocou pelo canônico
  (`viabilidade_ollama.TEMPLATES["qwen"]`, só `stop "<|im_end|>"`), com o diff
  no registro (`importacao.correcao`) e o arquivo usado em
  `viabilidade/Modelfile.espectro-qwen3-8b`. **O 8.019 = 8.019 vale para o
  Modelfile CORRIGIDO.** Consequência: todo GGUF da Fase 2 (base e treinado)
  entra pelo mesmo `importar-pasta`, que aplica a mesma troca.

## Modelo base escolhido: Qwen3-8B (2026-10-31)

`CRITERIO_ESCOLHA_BASE.md` + adendo, sem alteração. E1–E5 aprovados:

| | critério | medido | veredito |
|---|---|---|---|
| **E1** | pico `max_memory_reserved` ≤ 14,0 GiB no mais longo, a 14.336 | **10,463 GiB** (9,626 alocado), `the-turin-horse/negativas`, **12.014 tokens** | passa |
| **E2** | perda finita, fp16 | longo 0,936 → 0,127 (10 passos); mediano 0,757–1,001 (5) | passa |
| **E3** | s/passo × 140 × 3 / 3600 ≤ 20 h | **27,06 s/passo → 3,16 h** | passa |
| **E4** | GGUF Q4_K_M do Kaggle importa no Ollama do Windows e gera | create rc 0 (24,0 s); 250,2 s, 922 tokens, JSON válido, 6 temas | passa |
| **E5** | p90 de treino com `num_ctx` 18.432 em ≤ 20 min | **231,1 s** (8.019 de prompt, 717 de saída; GGUF da biblioteca, 30/10) | passa |

- **Backend de atenção (MEDIDO, smoke v4):** SDPA **mem-efficient** (cutlass,
  `fmha_cutlassF_f16…sm75`), **fp16**, sem kernel math; Tesla T4, sem bf16.
- **O E1 mediu 12.014 tokens, o maior exemplo de treino** (o
  `satantango/positivas`, 15.414, saiu por decisão do dono em 22/10). Cobre o
  pior caso do treino que existe; não prova que 14.336 tokens cabem.

## Probe de 27.648 (MEDIDO, 2026-10-31)

| modelo | arquivo | parede | RAM livre mín. | VRAM | resultado |
|---|---|---|---|---|---|
| `hf.co/unsloth/Qwen3-8B-GGUF:Q4_K_M` (biblioteca) | `viabilidade_20261031_144910.json` | 21,3 s | 4,00 GB | 2,56 GB | ok, sem aborto |
| `espectro-qwen3-8b` (importado do Kaggle) | `importar_espectro-qwen3-8b_20261031_140521.json` | 21,4 s | 4,37 GB | 2,48 GB | ok, sem aborto |

**Passou na memória nos dois.** Mas os dois usaram o prompt **p90 (8.019
tokens)** com a janela de 27.648 e 16 tokens de saída: a janela foi
alocada, o prompt longo não. **O tempo e a memória com o prompt REAL do
outlier do teste (`500-days-of-summer/positivas`, ~22–25 mil tokens com o
tokenizer do Qwen3, ESTIMADO) NÃO foram medidos**; serão medidos na Fase 2.
ESTIMADO pelo inventário (tokenizer do Qwen3.5 × 1,032–1,147, a razão medida
nos 15 pares da Fase 1): pela regra, o `num_ctx` dele fica entre **28.672 e
31.744**, ACIMA dos 27.648 do probe.

## Fase 1 — geração do modelo base (MEDIDO, 2026-10-31)

Fonte: `especificidade/geracao_base/` (commit `b65cfc4`),
`gerar_titulos_base.py gerar` (`main` `7e2ace9`), modelo
`hf.co/unsloth/Qwen3-8B-GGUF:Q4_K_M` (o caminho do E5, como pré-registrado).

- **Manifesto conferido:** o sha256 de cada um dos 16 arquivos (15 pares +
  `plano.json`) bate com `manifesto.json`.
- **15 buckets, 6 bullets em cada (90)**, todos `ok`, JSON válido,
  `finish_reason` stop, todos completos (tema e exemplo); `prompt_eval_count` =
  tokens do plano nos 15 (a contagem exata do Mac); nenhuma pausa da guarda de
  latência; partida limpa (8,72 GB livres).
- **Tempos:** 17:09–17:45 UTC; soma de parede **39,3 min**; por bucket
  mediana **150,7 s** (121,4–266,4 s; o maior é `pinocchio-2022/negativas`,
  14.267 tokens de prompt); saída mediana 629 tokens, 4,43 tok/s de geração.
  ESTIMADO era ≈ 55 min.
- **Os 5 filmes são de TREINO** (fight-club, hereditary, pinocchio-2022,
  soul-2020, the-wailing): todos em `split.treino`, nenhum em validação, teste
  ou referência.
- Formato (contado nas fontes inteiras): o modelo base escreve 90/90 temas com
  minúscula inicial (o publicado, 18/1.223) e 6/90 exemplos sem ponto final e
  com minúscula inicial (um bucket inteiro; o publicado, 0/1.223 sem ponto).

## Fase 1 — documento de validação (montado, 2026-10-31; SEM medida)

`scripts/finetune/especificidade_validacao.py amostrar` (`main` `b7c8b78`,
sha256 `92bbffb3…`), que importa SEM alteração `especificidade_bullet.py`
(`ff71747e…`) e `especificidade.py` (`7d40e620…`). Pelo `PROTOCOLO_v2`,
seção "Validação":

- **60 + 6 itens**, semente **20261022**, um único `random.Random`: 15 dos 144
  bullets de VALIDAÇÃO; 15 dos **866** de TREINO elegíveis (946 do pool da
  calibração v2 − os 80 da calibração v2; o pool já exclui a amostra de títulos
  arquivada pelo id e pelo título normalizado); 30 dos 90 da geração base
  (fight-club 9, the-wailing 6, hereditary 6, soul-2020 5, pinocchio-2022 4);
  shuffle dos 60; 6 repetidos (3 publicados, 3 base), a ≥ 30 posições do
  original. 23 filmes distintos. Nenhum item da calibração v2 nem da amostra
  arquivada; nenhum filme de teste.
- **Não pré-registrado, fixado aqui:** a distância mínima dos repetidos
  (30 de 66, a mesma proporção de 40 de 90) e a ordem do sorteio acima.
- **Documento cego**
  `docs/arquivo-de-estudos/finetune-fase1/rotulagem_validacao_v2.md` (fora do
  git; sha256 `c5baeb6e…`; 2.510 palavras): só id (`V01…V66`) e bullet
  (**tema** — exemplo), no formato da calibração v2. Respostas em branco em
  `rotulos_validacao_v2.csv` (`28b6040e…`). Mapa
  `especificidade/mapa/validacao_v2_mapa.json`, selo
  `695b20b4941cc7c0020c4d89da37f3206aee6d5fc7aed68f30ce0872cfc183fe` (impresso
  no fim do documento; fonte, conjunto, filme, bucket; nenhum valor de medida).
- **Formato igual nas duas fontes, com uma diferença inevitável registrada.** O
  texto MEDIDO é o do protocolo (`texto`, sem mudança). O texto EXIBIDO passa,
  nas duas fontes, pela mesma regra: 1ª letra do tema e do exemplo em
  maiúscula; ponto final no exemplo que não termina em pontuação. Mudou a
  exibição de 30 itens (todos do base: a minúscula inicial do tema); nenhum
  publicado mudou. Logo, o rótulo é dado sobre um texto que difere do medido só
  na caixa da 1ª letra (e, em até 1 bucket do base, num ponto final).
- **Limitação: a fonte pode vazar.** O rótulo pede especificidade, não fonte,
  mas erros de português, o estilo do modelo base (temas mais curtos: mediana
  22,5 caracteres contra 31 no publicado) e 5 linhas de publicados que citam o
  grupo ("reviews negativas"…) podem denunciar a origem.
- **Nenhuma medida foi calculada sobre os itens.** A avaliação (AUC ≥ 0,80 com
  IC por filme; acurácia balanceada ≥ 0,75 no limiar de `limiares_v2.json`,
  sha `dbe0b135…` gravado no mapa; |publicados − locais| ≤ 0,15) só roda depois
  de os rótulos voltarem.

## Fase 2 — preparo (2026-10-31; NADA rodado)

**a) Base pelo mesmo caminho do treinado.** `scripts/finetune/kaggle/kernel_base/`
(`exportar_base.py`, sha256 `ee4bef33…`, e `kernel-metadata.json`, privado,
T4, sem dataset; `main` `b7c8b78`). Mesma pilha (unsloth 2026.10.7), mesmo
repositório e revisão (`62efd7f9…`, aborta se o HF mudar), mesma carga
(14.336, 4-bit, fp16), mesmo `get_peft_model` (r 16, as 7 projeções, seed
3407), mesmo `get_chat_template("qwen3")` e mesma `save_pretrained_gguf(...,
"q4_k_m")`, sem treino. O adaptador recém-criado tem `lora_B` = 0 (padrão do
PEFT): o kernel prova `max|lora_B|` = 0, compara perda e logits com e sem
adaptador num texto fixo, e confere a FUSÃO tensor a tensor contra os shards
16-bit originais que o Unsloth baixa para fundir (no smoke v4: "Preparing
safetensor model files" 4/4, revisão `946bc9ac…` no cache). Grava o sha256 e o
tipo de cada tensor do GGUF (`tensores.json`) e o commit do llama.cpp.
- **O sha do GGUF da base NÃO existe ainda** (o kernel não rodou); sai em
  `log.json` → `gguf_arquivos`.
- **GGUF da biblioteca × kernel: sem evidência de quantização idêntica**, então
  a base sai do kernel. Motivos: o arquivo do `hf.co/unsloth/Qwen3-8B-GGUF` não
  tem procedência registrada (commit do llama.cpp, imatrix ou não, de qual
  16-bit), e o caminho do treinado parte do repositório bnb-4bit com fusão no
  16-bit e um llama.cpp clonado na hora. O kernel baixa o Q4_K_M da biblioteca
  e compara tensor a tensor (`biblioteca` no `log.json`): é registro, não muda
  a regra.
- **Requisito para a Fase 3 (PROPOSTO):** o GGUF treinado tem de sair com o
  MESMO commit do llama.cpp da base (o Unsloth clona na hora); o
  `gerar_sintese_teste.py` recusa se diferirem. Se diferirem, reexporta-se a
  base no mesmo kernel do treino. Com os dois `tensores.json`, todo tensor fora
  das 7 projeções tem de ser idêntico.

**b) Geração nos 30 filmes de teste.** `scripts/finetune/gerar_sintese_teste.py`
(sha256 `df8b802d…`; `plano` no Mac, `gerar --lado base|treinado` no
Windows): 89 pares (o Gemini fora), recusa filme fora do teste, `num_ctx` pela
regra com os tokens exatos, ordem por `num_ctx` (outlier por último), partida
limpa, guarda de latência e guarda de RAM ≥ 2 GB com o pico por chamada,
retomável, manifesto. Só aceita o GGUF cujo sha está no `log.json` do kernel e
que passou no import (E4 true); na base exige as provas do adaptador e da
fusão. NÃO rodado, nem o `plano` (nenhum filme de teste nesta rodada).
Tempo ESTIMADO por lado: ~3,7–4,5 h.

**c) `PROPOSTA_FASE2.md`** (sha256 `99c9b127…`): métricas, margens, critérios e
custo, para revisão. NÃO é o pré-registro.

## Fase 1 — validação (MEDIDO, 2026-10-31): RESULTADO NEGATIVO

`scripts/finetune/especificidade_validacao.py avaliar` (sha256 `5793250b…`,
`main`), que aplica os limiares CONGELADOS de `limiares_v2.json` (`dbe0b135…`,
conferido contra o mapa) às medidas de `especificidade.py` e
`especificidade_bullet.py`, sem alteração. Nenhum limiar, fórmula ou seleção
foi revisto. Saída: `especificidade/validacao_v2_resultado.json` (sha256
`b569e53e…`, com o score de cada item; sem os rótulos), escrita UMA vez.

- **Rótulos.** O dono entregou `Validation Labels v2.csv` (sha256
  `d5cb9e25…`), copiado sem alteração para
  `docs/arquivo-de-estudos/finetune-fase1/rotulos_validacao_v2.csv` (fora do
  git, como os da calibração). Conferido: 66 linhas, só G ou E, os ids e a ordem
  do mapa (selo `695b20b4…`). **60 distintos: 54 G e 6 E.**
- **e5:** 0 dos 60 textos truncados (máximo 63 tokens).
- **Não pré-registrado, fixado aqui:** a semente do bootstrap (20261022, a da
  validação); a AUC da validação é SEM peso (a amostra é uniforme dentro de cada
  fonte); reamostras sem as duas classes ficam fora e são contadas; IC pelo
  percentil 2,5 / 97,5. A unidade da reamostragem é o filme (23 filmes).

**Medidas (MEDIDO; acurácia balanceada = AB, no limiar congelado):**

| medida | AUC | IC 95% (filme) | reamostras sem as 2 classes | AB total | AB publicado | AB local | diferença | passa? |
|---|---|---|---|---|---|---|---|---|
| M-disp | 0,623 | 0,212–0,879 | 36 / 10.000 | 0,722 | 0,667 | indefinida | indefinida | não (AUC, AB) |
| M-anc | 0,560 | 0,310–0,843 | 45 / 10.000 | 0,528 | 0,542 | indefinida | indefinida | não (AUC, AB) |
| M-comb | 0,627 | 0,194–0,885 | 32 / 10.000 | 0,722 | 0,667 | indefinida | indefinida | não (AUC, AB) |

- **AB local indefinida:** o dono rotulou os 30 bullets do modelo base como G;
  sem E no subconjunto, a TNR local não existe, e o critério 3 (diferença
  ≤ 0,15) não tem como ser cumprido. Não muda o veredito: as três medidas já
  reprovam nos critérios 1 e 2.
- **Consistência do dono: 6 / 6 = 1,00** (teto ≥ 0,80: o critério não está
  acima do alcançável). Limitação: os 6 repetidos são todos G, então ela não
  diz nada sobre a estabilidade do E.
- **Veredito pelo critério pré-registrado: NENHUMA medida passa. Resultado
  NEGATIVO.** Não há "mais simples entre as aprovadas". Pela regra do
  protocolo (e da `PROPOSTA_FASE2.md`, métrica 2), a M-disp SAI da Fase 2 e a
  **especificidade fica coberta só pela leitura cega da Fase 4.** Um juiz LLM
  de especificidade, só numa rodada própria, por decisão do dono.

**Matriz de confusão da M-disp (nenhuma passou), limiar 0,02643; linhas = rótulo
do dono, colunas = predição:**

| subconjunto | G→G | G→E | E→G | E→E | TPR | TNR |
|---|---|---|---|---|---|---|
| publicado (30) | 16 | 8 | 2 | 4 | 0,667 | 0,667 |
| local (30) | 26 | 4 | 0 | 0 | 0,867 | — |
| total (60) | 42 | 12 | 2 | 4 | 0,778 | 0,667 |

(A M-comb dá a mesma matriz no total e por subconjunto.)

**Proporção de E por subconjunto (MEDIDO, descritiva):**

- publicado: **6 / 30 = 20%** (validação 4/15, treino 2/15). Os 6 E vêm de 5
  filmes: perfect-days-2023 (2), longlegs, zama, 12-angry-men e
  memories-of-murder. Na calibração v2 (publicados de treino) foi 17/80 = 21%.
- local (Qwen3-8B base, sem treino): **0 / 30 = 0%**.
- Leitura (ESTIMADO, não testado): é o primeiro sinal de que o modelo base é
  mais genérico que o publicado, no julgamento do dono. Duas ressalvas: com 6 E
  no total, a diferença tem pouco poder; e a fonte pode ter vazado pelo estilo
  (limitação registrada na montagem), então o 0/30 pode refletir em parte o
  estilo e não só a especificidade.
- Por que as medidas falham (ESTIMADO): com 6 E em 60, a AUC tem IC de
  ~0,2 a ~0,88; o limiar de calibração (AUC otimista de 0,861 nos mesmos itens)
  não generalizou. A M-disp marca como E 4 bullets do base que o dono chamou de
  G, e erra 8 dos 24 G publicados.

## Fase 2a — exportação da base, versão 1: FALHOU antes da exportação (MEDIDO, 2026-10-31)

O kernel `exportar_base` versão 1 (`main` `b7c8b78`, imagem
`9a6bcfda…`, 20:50–20:53 UTC) terminou COMPLETE, mas sem GGUF. Os logs que o
dono commitou em `ecf232d` foram movidos para
`finetune/kaggle/base_saida_qwen3_v1_falhou/`: `log.json`, `resumo.json` e o
log do kernel.

**Onde parou e por quê** (MEDIDO pelos logs):
- o subprocesso saiu com `rc` 1 aos 138,5 s; o kernel fica COMPLETE porque o
  orquestrador só registra o `rc`;
- instalação ok, revisão do HF ok (`62efd7f9…`), carga em 52 s, as 7
  projeções com LoRA;
- caiu em `prova_adaptador_identidade`, ao ler `com.logits`:
  `NotImplementedError: Unsloth: Logits are empty from 2024.11 onwards`. Com
  `labels`, o Unsloth funde a perda e devolve logits vazios, a não ser que
  `UNSLOTH_RETURN_LOGITS=1`;
- **não houve `gguf_erro`:** a exportação nem começou (sem `gguf_tempo_s`,
  sem `llama_cpp`).

**Classificação:** SCRIPT. Não é infraestrutura: disco, RAM, compilação do
llama.cpp e download nem chegaram a ser exercitados.

**O que mudou em relação ao smoke v4** (que exportou 5,03 GB em 831,5 s pelo
mesmo `save_pretrained_gguf`):
- a **prova do adaptador** é nova: o smoke nunca chamou `model(...)` fora do
  trainer para ler logits;
- a imagem do Kaggle mudou (`2757e0c7…` no smoke, `9a6bcfda…` agora). As
  versões das bibliotecas são as mesmas: torch 2.11.0+cu128, transformers
  5.16.1, unsloth 2026.10.7;
- **o llama.cpp do smoke v4 não está no log** (`llama_cpp` ausente; o smoke
  não o gravava). Lido no `unsloth_zoo` 2026.10.7: sem `~/.unsloth/llama.cpp`,
  o Unsloth baixa o pré-compilado mais novo da fork `unslothai/llama.cpp`, e
  a pasta que os kernels compilavam no cwd só seria usada por compatibilidade.
  A herança "commit que a base gravou" não garantia o mesmo commit.

**Correção** (`main` `dd25292`; o princípio fica: base e treinado diferem SÓ
pelo adaptador):
- `UNSLOTH_RETURN_LOGITS=1`, só no kernel da base. Muda o que o forward
  devolve, não os pesos. No treino materializaria os logits de 12 mil tokens.
  Logits vazios agora abortam com mensagem;
- llama.cpp em commit FIXO nos dois kernels: `ggml-org/llama.cpp`
  `6d194531e1e5876d5d1a0641ce3ca7dae23f94ad` (tag b11985). Os motivos e as
  conferências estão no `TREINO_CONFIG.md`, DESVIO T01. O llama.cpp é
  compilado antes do modelo e conferido (HEAD, `build-info.cpp`, binário)
  antes e depois da exportação. Se não bater, o GGUF não é copiado. Isso
  substitui a herança e elimina o risco 1 do relatório anterior;
- `exportar_base.py` sha256 `de6f0a27…`; `treino.py` sha256 `d9430e12…`. Um
  teste confere que o bloco do llama.cpp é idêntico nos dois.

**Entradas da medição de um commit fixo** (`comum.entradas_do_commit`):
- `plano`, `gerar`, `preparar`, `calcular`, `fixar-delta2` e os passos da
  Fase 4 leem os publicados, o bruto dos 30 filmes de teste e o
  `consenso_verificado.jsonl` (+ `amostra.json`) de `main`
  `742cfe3c7d443decd7cfd395e32dce080011bd45` (`git archive`), nunca da árvore
  de trabalho;
- conjunto: 162 arquivos, sha256 `f2a7a0ba…`, com o sha de cada arquivo
  gravado. As mudanças não commitadas de outras sessões em
  `resultado/votacao-3/` não foram tocadas;
- o `consenso_verificado.jsonl` de `742cfe3` é idêntico ao de `91397da`, de
  onde saiu a entrada antiga do juiz.

**Reaproveitamento dos 5 de referência** (MEDIDO, só o hash, `avaliar_c1_c4.py
conferir-reuso`): as 450 linhas montadas agora dão sha256 `059f3825…`, e o
esperado é `a68a6c9b…`. **NÃO bate:** o publicado é julgado inteiro, cerca de
1,3 h a mais de juiz (ESTIMADO). A causa não foi investigada (pedido: só o
hash).

## Fase 2a — exportação da base, versão 2: `prova_fusao` FALSA (2026-11-02; import SUSPENSO)

O kernel `exportar_base` v2 (`exportar_base.py` `de6f0a27…`, unsloth/zoo
2026.10.7, llama.cpp `6d194531…` antes e depois) gerou o GGUF: sha256
`c9f3c701…`, 5.027.784.288 bytes, igual no Windows. Conferência:
`llama_cpp_preparo` ok, `llama_cpp_depois` ok, `B_zero` true, perda e logits
com e sem adaptador idênticos, **`prova_fusao` false**. Logs em
`finetune/kaggle/base_saida_qwen3/`. Nada importado, treino não começou.

**O que a prova compara** (lido no kernel): cada tensor dos 4 shards fundidos
contra o shard original de `unsloth/Qwen3-8B` na revisão que o Unsloth baixou,
com `torch.equal` (dtype, forma e bits iguais). **Sem tolerância.**

**Resultado** (MEDIDO, `log.json`):
- 398 de 399 tensores iguais. Diferente só `model.embed_tokens.weight`, bf16
  nos dois lados, max_abs 0,029541015625. O log não grava média nem linhas;
- shard 1 com sha diferente; shards 2, 3 e 4 idênticos byte a byte;
- os 4 shards baixados para a fusão e o comparado são da revisão
  `946bc9ac…` de `unsloth/Qwen3-8B`. A `62efd7f9…` é a do repositório 4-bit
  da carga, que é outro repositório.

**Hipóteses:**
- (a) bf16 → fp16: DESCARTADA. bf16 nos dois lados, e só 1 tensor mudou;
- (b) revisão diferente: DESCARTADA. `946bc9ac…` nos 4 metadados e na
  comparação;
- (c) a fusão alterou pesos (dequantização do 4-bit): DESCARTADA. As 252
  projeções com LoRA ficaram idênticas;
- (d) prova mal implementada: DESCARTADA. A igualdade é exata e achou uma
  diferença real;
- (e) o Unsloth alterou a embedding na carga: **CONFIRMADA** pelo código e
  pela magnitude.

**Mecanismo** (lido no código dos wheels do PyPI, `unsloth` sha256
`3ffd1dc0…`, `unsloth_zoo` `4161df8e…`):
1. `FastQwen3Model.from_pretrained` chama `FastLlamaModel.from_pretrained`,
   que chama `zero_pad_embedding_rows(model, tokenizer)`
   (`unsloth/models/llama.py:4201–4203`). Essa função
   (`unsloth/tokenizer_utils.py:173–195`) zera a linha do `pad_token_id` em
   todo `nn.Embedding` cujo `padding_idx` é o pad. As exceções são pad = EOS,
   pad adicionado a toda entrada, e embedding amarrada ao `lm_head`;
2. no repositório da carga, o pad é `<|vision_pad|>`, id **151654**
   (`config.json` `pad_token_id`, `tokenizer_config.json`). O EOS é 151645 e
   `tie_word_embeddings` é false. Nenhuma exceção se aplica, e a linha 151654
   fica zero em memória;
3. na fusão, a embedding e o `lm_head` sem LoRA entram como "vocab overrides"
   (`unsloth_zoo/saving_utils.py:1015–1056`, chamada em `:1137` e `:1362`).
   `_with_live_vocab_rows` (`:525–541`) copia para o shard só as linhas em
   que o peso vivo difere do original convertido ao dtype vivo (fp16). Linhas
   intactas não mudam, por isso não há arredondamento bf16 → fp16 no resto.
   A linha zerada é gravada como zero.

**Conta local** (MEDIDO; só leitura por HTTP Range do shard 1 original
`946bc9ac…`, 2 × 8.192 bytes, sem Kaggle):
- linha 151654 original: max_abs **0,029541015625**, igual ao do log, até o
  último bit. Média absoluta 0,00697, norma L2 0,562, 30 de 4.096 entradas
  já eram zero. Com a linha zerada, a divergência é a própria linha:
  max_abs 0,0295, média absoluta 0,00697, relativa 100%;
- referência: a linha 151643 (`<|endoftext|>`) tem max_abs 0,111.

**Quantas linhas mudaram:** 1 (INFERIDO). Pelo código, `zero_pad` só toca o
`padding_idx`, e `_with_live_vocab_rows` só grava linhas que diferem; o
max_abs bate exato com essa linha. O log não grava a diferença por linha, e
o shard fundido ficou no `/tmp` do Kaggle. Para MEDIR sem Kaggle:
dequantizar no Windows (gguf-py do llama.cpp `6d194531`) a linha 151654 do
`token_embd.weight` do GGUF. Se ela der zero, o mecanismo fica confirmado. O
Q4_K quantiza por blocos de 256 dentro da linha. Provar que as outras
151.935 linhas não mudaram exigiria reconverter o shard original pelo mesmo
llama.cpp e comparar bloco a bloco. Isso é proposta, não foi feito.

**Uso do token 151654** (MEDIDO, grep do texto):
- 0 ocorrências de `<|vision_pad|>` no `chat_template.jinja` da carga, no
  `Modelfile` exportado e no `treino.jsonl` (140 de treino + 19 de
  validação). O teste não foi aberto;
- o template usa `<|im_start|>` 151644, `<|im_end|>` 151645, `<think>`
  151667, `</think>` 151668 e quebras de linha. Nenhum deles é 151654;
- o treino tem batch 1 e `packing=False`, então o SFT não insere o pad. Na
  geração, o Ollama não alimenta o pad.

**`lm_head`** (não amarrado no Qwen3-8B): fica no shard 4 (`index.json` de
`946bc9ac…`), e o shard 4 é idêntico byte a byte. Não mudou. Por isso não
aparece na lista: a prova lista só os tensores diferentes. `zero_pad` toca
só `nn.Embedding`, e o `lm_head` é `Linear`. O `tensores.json` (do GGUF) tem
`output.weight` Q6_K e `token_embd.weight` Q4_K só com sha por tensor, sem
nada por linha.

**Consequência para "base e treinado diferem SÓ pelo adaptador"**:
- `treino.py` (`d9430e12…`) carrega pela MESMA chamada (mesmo repositório e
  revisão, 4-bit, fp16). A carga passa pela mesma `zero_pad_embedding_rows` e
  a exportação pela mesma `save_pretrained_gguf` e pelo mesmo override de
  vocabulário. O treinado sai com a mesma linha 151654 zerada (INFERIDO do
  código);
- o treino acrescenta `fix_untrained_tokens` e `fix_zero_training_loss`, que
  o SFTTrainer do Unsloth injeta. Com `embed_tokens` e `lm_head` congelados,
  `fix_untrained_tokens` só retorna ou levanta erro (`tokenizer_utils.py` do
  zoo, ramo `bad_not_trainable`); a escrita na média só roda se forem
  treináveis. O pad é excluído explicitamente. `fix_zero_training_loss` só
  lê os `labels`. Nenhum dos dois escreve pesos;
- a base NÃO é inválida: a alteração é do caminho, não dos pesos de origem, e
  é a mesma nos dois. A diferença de `max_seq_length` (14.336 na base, 12.288
  no treino) não toca nos pesos.

**Propostas** (PROPOSTO, nada decidido):
1. **Usar este GGUF**, com a causa registrada aqui. A prova continua como
   está: falsa, com a explicação. A igualdade de caminho já vale.
   Recomendado;
2. reexportar sem a alteração (por exemplo, restaurando a linha antes de
   `save_pretrained_gguf`). Isso quebraria a igualdade, a menos que o treino
   faça o mesmo. Não traz ganho, porque o token não é usado;
3. treino: nenhuma mudança é necessária para a igualdade de caminho. Para
   MEDIR a igualdade em vez de inferi-la: (i) conferir que o sha256 do
   `token_embd.weight` e do `output.weight` no `tensores.json` do treinado é
   igual ao da base (`70a40c46…` e `05d7a76c…`; já é a regra "fora das 7
   projeções, idênticos"); (ii) opcional, gravar no treino a diferença POR
   LINHA da embedding contra o original (ids das linhas e max_abs de cada
   uma), sem mudar o critério da prova da base;
4. antes do import: dequantizar a linha 151654 do GGUF no Windows, que custa
   segundos e é local.

## Fase 3 — treino do Qwen3-8B (MEDIDO, 2026-11-03)

Kernel `pedrocollet1/espectro24-finetune-treino-qwen3`, versão 2
(a versão 1 abortou em `conferir_dataset` por causa do `meta.json` antigo; o
dataset foi refeito em `65cef1a`). Logs em
`finetune/kaggle/treino_saida_qwen3/`, import em `finetune/viabilidade/`
(`9cacb4b`).

**Entradas (MEDIDO, no log):** `treino.jsonl` `36f81ac1…`, com o mesmo valor
lido, no meta e na config; 140 de treino e 19 de validação. Repo
`unsloth/Qwen3-8B-unsloth-bnb-4bit` revisão `62efd7f9…`, Unsloth 2026.10.7,
T4, fp16. llama.cpp `6d194531…` antes e depois, com o mesmo binário da base
(`llama_cpp_igual_ao_da_base` true; `conversion/base.py` aparece alterado,
igual na base). `template_confere` true, nenhum exemplo acima de 12.288
tokens, máscara começando na chave e sem `<think>`.

**Treino (MEDIDO):** 105 passos (3 épocas × 35), 13.176,5 s (3,66 h), kernel
inteiro 14.660 s (4,07 h, dentro do ESTIMADO de 3,7–4,5 h). `train_loss`
médio 0,5427.

| época | passo | eval_loss |
|---|---|---|
| 1 | 35 | 0,5769 |
| 2 | 70 | **0,5492** |
| 3 | 105 | 0,5567 |

Escolhido o checkpoint-70 (época 2, menor eval_loss); a reavaliação desse
checkpoint confere (0,5492). A época 3 subiu 0,0075, sinal de começo de
sobreajuste nos 19 de validação. A diferença é pequena e foi medida numa
amostra só de 19, então não serve para concluir nada.

**Igualdade base × treinado (MEDIDO):**
- no kernel: `comparacao_com_base` dá os mesmos nomes; as 252 projeções
  mudaram; nenhum dos 147 tensores fora delas mudou;
- no Mac, pelo `tensores.json` dos dois GGUF: 399 tensores com os mesmos nomes
  e tipos; diferem exatamente os 252 `attn_q/k/v/output` e `ffn_gate/up/down`
  (36 de cada); `token_embd`, `output`, `output_norm` e as normas são
  idênticos;
- `embed_contra_original` (DESVIO_P02): **1 linha** difere do original 16-bit
  (`unsloth/Qwen3-8B` `946bc9ac…`), a **151654**, com max_abs
  0,029541015625. A inferência do DESVIO_P02 agora está MEDIDA para o
  treinado. Na base ela segue inferida, mas a base tem o mesmo sha de
  `token_embd`;
- o `importar-pasta` conferiu os sha `70a40c46…` e `05d7a76c…` antes de
  importar.

**GGUF e import (MEDIDO):** `Qwen3-8B.Q4_K_M.gguf` `e488697e…`, 5.027.784.288
bytes (o mesmo tamanho da base); a exportação levou 823 s. No Windows virou
`espectro-qwen3-8b-treinado` (id `1fe5f6bf49ed`). O Modelfile é igual ao da
base, só muda o `FROM`.

| | base (02/11) | treinado (03/11) |
|---|---|---|
| E5, num_ctx 18.432 | 213,5 s | 231,3 s |
| geração tokens/s | 3,50 | 3,46 |
| probe 27.648 | ok, 21,4 s | ok, 23,9 s |
| RAM livre mínima | 5,17 GB | 5,68 GB |

O treinado NÃO foi gerado nem medido no teste: isso é a Fase 4.

## Gate da Fase 2 — aprovado pelo dono (2026-11-04)

- O `GATE_FASE2.md` (commit `275ca16`, sha256 `ef2f6621…`) foi **aprovado
  pelo dono em 04/11/2026**. O arquivo não muda: a guarda do
  `gerar_sintese_teste.py --lado treinado` lê os sha256 dele.
- Nota de produto (decisão do dono, sem efeito na avaliação): a prosa
  (narrativa e veredito) sai do produto. A Fase 4 avalia só a síntese, como
  já estava no pré-registro (C6: "Narrativa, veredito e condições NÃO entram").

## DESVIO_P03 — τ do M2 fixado só com treino (MEDIDO, 2026-11-04)

- Critério commitado ANTES da conta (`a8b849f`, `DESVIO_P03.md`, sha256
  `c836844b…`): percentil 95 (posto mais próximo) da distribuição nula D₀
  (base da Fase 1 × publicado de OUTRO filme de treino, mesmo bucket,
  atribuição húngara do `metricas.parear`), arredondado para cima na 3ª casa.
- Script `scripts/finetune/tau_m2.py fixar` (`main`, sha256 `c23efe68…`),
  saída `finetune/fase4/tau_m2.json`. Entradas: commit `742cfe3`, 112
  arquivos; e5 `intfloat/multilingual-e5-base`, snapshot `d1287505…`.
- **τ = 0,963** (percentil 95 bruto 0,9626; D₀: 360 cossenos de 60
  atribuições, mediana 0,941). D₁ (mesmo filme, 15 atribuições, 90
  cossenos, mediana 0,949): **18,9% dos pares atribuídos ficam ≥ τ**.
- Leitura (descritiva): os cossenos do e5 são comprimidos (D₀ e D₁ se
  sobrepõem quase inteiros); com este τ o M2 da Fase 4 vai parear poucos
  temas por bucket. O critério não é revisto por isso: o M2 é só descritivo.
- Nada do teste foi lido; o treinado ainda não foi gerado.

## Fase 4 — avaliação final do treinado (MEDIDO, 2026-11-05): NÃO PUBLICÁVEL

- Relatório completo em `RESULTADO_FASE4.md`. C2, C4, C5 e C6 passam; **C1 falha**
  (IC sup. 0,26 pp acima do limite) e **C3 falha** (M1 +25,7 pp, limite < +10).
- Desvios da fase: `DESVIO_P03` (τ do M2), `DESVIO_P04` (estrutura impossível de `temas`).

## Guarda de quantidade e C22 — estado até 2026-11-05 (MEDIDO, registrado em 2026-11-23)

Registro de fatos que já estavam nos commits e não neste arquivo. Nada foi reescrito.

- **Guarda de quantidade:** `src/espectro24/guarda_quantidade.py` (`main`, commit `55704e2`; sha256
  `61da0b7d…`), lista congelada do M1 `a7fcd5a5…`. Reescrita determinística em `exemplo_parafraseado`,
  dentro de `_construir_temas`; nunca introduz número nem mexe em bullet. Medição no DESENVOLVIMENTO
  (`finetune/guarda/dev_medicao.md`, commit `e6c6cab`): M1 antes → depois — treinado 82,4% → 2,1%
  (81,3% dos bullets alterados), base 46,0% → 0,9%, publicado-teste 56,7% → 5,8%, publicado-treino
  54,8% → 3,6%; temas com a palavra da lista: 0/534, 0/526, 1/534, 0/1079; invariantes violados: 0.
- **Fluência (critério ≥ 27/30, fixado antes de mostrar; semente 20261106):** o dono respondeu **28/30 S**
  (commit `e37e3bd`, `finetune/guarda/fluencia_resultado.json`, respostas sha256 `9a61b9a7…`). Passa.
- **C22:** `PREREGISTRO_C22.md` (commit `82136d7`) para 35 filmes / 105 buckets; geração do treinado com a
  guarda 105/105 (`5b48d7d`), entrada do juiz (`c7385c8`), juiz (`4e48fc3`), cálculo (`496384e`). **Os
  números do C22 (C1–C4, juiz) NÃO foram lidos nesta sessão**: a cegueira do dono até o C6 segue de pé, e
  o C6 do C22 (`c6_mapa.json`, sem commit) não foi lido. A nova política abaixo tira o juiz do gate, mas
  não abre a cegueira por conta própria.

## Decisão de produto (dono, 2026-11-23): síntese local em produção

- O veredito da Fase 4 continua registrado como está: **"não publicável pelos critérios pré-registrados"
  (C1 e C3)**. Nada é reescrito, e esta decisão NÃO é uma aprovação retroativa.
- **Política nova:** a síntese gerada pelo modelo local (`espectro-qwen3-8b-treinado`, GGUF sha256
  `e488697e7215f12c35c7fdfe9206a5af4438bfe47512a91a8698ad98cdcd6eac`) pode ser publicada pelo MESMO gate
  dos filmes da Featherless (decisão de 08/11: o juiz fica fora do gate de publicação). O gate é:
  **validadores mecânicos + guarda de quantidade em código + leitura do dono** ("publico? S/N", só os
  bullets). O juiz pode rodar depois sobre os pilotos, sem gate, só para registro do portfólio.
- **Implementação** (commit em `main`; SPEC §[D] "Síntese local em produção"): provider `local`
  (`src/espectro24/sintese_local.py`), só por pedido explícito, padrão do projeto inalterado; modelo
  escolhido pelo sha do GGUF; amostragem do DESVIO_P01 em cada chamada; `num_ctx` pela regra do gate 0
  (MEDIDO: a função reproduz o `num_ctx` dos 105 pares do plano do C22); prompt, retentativa de produção e
  validadores são os de `synthesize_bucket`.
- **Fallback da guarda** (era PROPOSTO, agora implementado): o bucket com expressão de quantidade que a
  guarda não resolveu ganha UMA nova chamada com reforço; aceita só se mantiver o mesmo número de temas, não
  piorar idioma/escopo e reduzir os pendentes; o desfecho fica em `quantidade_fallback`. Só testado com
  cliente falso: **nenhuma chamada real foi feita**. ESTIMADO: dispara em até 12% dos buckets do treinado
  (11/89 com pendente no desenvolvimento) e em 19–27% dos do publicado (34/180, 24/89) — o custo extra só
  pesa nas fontes pagas. `c22.py` passa `fallback_quantidade=False`: o regime pré-registrado do C22
  (guarda sem fallback) não muda.
- **Estrutura impossível de `temas`** (DESVIO_P04) agora é JSON inválido também na produção
  (`_parse_sintese`).
- Não aplicado aos `resultado/*.json` já publicados. Piloto (5 filmes) e documento de leitura do dono:
  PREPARAR, o dono roda; nada publicado.

## C22 — resultado (MEDIDO, 2026-11-24): C1, C2, C3, C4 e C6 PASSAM

- Relatório completo em `RESULTADO_C22.md`. C1 4,45% (IC 2,54–6,68; limites ≤ 5,6 e < 7,6); C2 83,15%
  (limite inferior 80,16 > 77,8); C3 3,02% (limite superior 4,30 < 15); C4 104/105 (≥ 102); C6 5 de 5 S
  (≥ 4). Números abertos só depois da resposta do C6, como o pré-registro manda.
- C6: mapa commitado antes da leitura (`00392cc`); a resposta do dono veio **pelo chat** e foi o Claude que
  preencheu o CSV (`6158c8d`, origem em `docs/arquivo-de-estudos/finetune-c22/leitura_c6_origem.md`).
- M1 antes → depois da guarda: 494/629 (78,5%) → 19/629 (3,0%). Buckets com `quantidade_pendente`:
  16/105 (15,2%; acima do ESTIMADO de 12%). O fallback ainda não rodou nestes buckets.
- O veredito da Fase 4 não muda. O do C22 é registro de portfólio; a publicação segue a política de
  23/11 (validadores + guarda + leitura do dono). Não medido: ver o fim de `RESULTADO_C22.md`.

## Preparação da publicação do C22 (2026-11-24; NADA rodado no modelo, NADA publicado)

- Decisão do dono: as sínteses do C22 (treinado, com guarda, sem fallback) são a saída de produção; só os 16
  buckets com `quantidade_pendente` ganham o fallback. Ferramentas (commits `262c594`, `bf82d6e` e o refactor
  `aadbe1c`): `scripts/finetune/c22_fallback.py` (`listar` conta 16/105 buckets e 19 bullets — MEDIDO;
  `rodar` faz UMA chamada com reforço por bucket pelo adaptador de produção, sem regerar a 1ª; `aplicar` monta
  `finetune/c22/producao/`) e `scripts/finetune/c22_leitura.py` (3 lotes de 10 + re-leitura dos buckets do C6
  que o fallback trocar). Testes com cliente falso; nenhuma chamada real ao Ollama ainda.
- Lista de comandos Mac/Windows com ⏸ PARE: `docs/PUBLICACAO_C22_COMANDOS.md` (em `main`).
- Pendência de desenho: o `resultado/<slug>.json` dos filmes C22 não pode ser montado pelo CLI sem as páginas do
  Letterboxd (offline falha por falta de cache); proposta de um montador offline no documento acima.

## Fallback rodado e saída de produção do C22 (2026-11-30; NADA publicado)

- **Fallback (MEDIDO, rodado pelo dono no Windows, `9dc47f8`):** dos 16 buckets com `quantidade_pendente`, 13 foram
  aceitos (11 zeraram; `detachment/medianas` e `saving-private-ryan/positivas` ficaram com 1 pendente cada) e 3 foram
  recusados sem ganho (`harry-potter-and-the-deathly-hallows-part-1/medianas`, `kill-bill-vol-2/positivas`,
  `the-simpsons-movie/positivas`). A nova geração de `harry-potter-and-the-deathly-hallows-part-1/positivas` (reprovada
  no C4) passou nos validadores e na guarda: o filme volta para os lotes.
- **`c22_fallback.py aplicar` (MEDIDO, Mac):** 105 buckets, todos `ok`: 88 `c22_sem_fallback`, 13 `c22_fallback_aceito`,
  3 `c22_fallback_recusado_sem_ganho`, 1 `c22_regerado`; **5 bullets seguem com `quantidade_pendente`** (manifesto em
  `finetune/c22/producao/manifesto.json`).
- **Os 5 bullets residuais (decisão do dono, 2026-11-30: NÃO bloqueiam a publicação):** vão para a leitura do dono com a
  palavra de quantidade destacada, e ele decide caso a caso. Se reprovar o bullet, o filme não publica nesta rodada;
  **nenhuma edição manual do texto**.

  | Filme | Bucket | Tema | Palavra que ficou |
  |---|---|---|---|
  | detachment | medianas | Crítica à educação e à sociedade | recorrente |
  | harry-potter-and-the-deathly-hallows-part-1 | medianas | Falta de ação e avanço na trama | muitos |
  | kill-bill-vol-2 | positivas | Final e resolução da trama | maioria |
  | saving-private-ryan | positivas | Duração e ritmo | maioria |
  | the-simpsons-movie | positivas | Ritmo e duração | maioria |

- **C6:** `american-sniper/positivas` foi trocado pelo fallback (aceito), então entra na re-leitura (o dono aprovou o
  texto antigo). `the-simpsons-movie/positivas` não mudou e não precisa de re-leitura; o bullet residual dele vai
  destacado no documento mesmo assim.
- **Montagem dos 35 (MEDIDO):** `scripts/montar_resultado_c22.py` (montador offline validado em 29/29, síntese injetada
  da produção; nenhuma chamada ao modelo local). As guardas passam nos 35; a amostra que o montador seleciona é IGUAL,
  por `viewing_id` e em ordem, à `finetune/c22/entrada` que o modelo viu nos 105 buckets (a R2 da seleção não mudou
  nenhuma amostra do C22).
- **Custo real (MEDIDO; teto desta rodada US$ 0,50 NO TOTAL, livro-caixa novo):** rotulagem US$ 0,0330 (105 chamadas,
  nenhuma retentativa) + condições US$ 0,0516 (130 chamadas) = **US$ 0,0846**; o débito do saldo da conta (18,6187 →
  18,5341) bate com o livro-caixa (US$ 0,084601). ESTIMADO antes: US$ 0,0845 pela média dos 29 de 08/11 (rotulagem +
  condições), pior caso US$ 0,103; o filme-piloto (1917) custou 0,0033. Síntese, TMDB e fallback: US$ 0.
- **Validadores de publicação (MEDIDO):** 35/35 passam (síntese por bucket, identidade TMDB × Letterboxd, `paises`,
  eixos com verificador, condições pela trava de `publicar_condicoes`, R13). R13 retirou 2 condições
  (full-metal-jacket, project-x-2012); 2 filmes têm `sem_condicao_publicavel` (kill-bill-vol-2, men-in-black).
  `resultado/*.json` e `dados/publicados.json` inalterados (sha256 conferido). Os documentos de leitura do dono (bullets +
  condições, sem prosa) estão em `docs/arquivo-de-estudos/finetune-c22/leitura_publicacao_c22_*` (ramo `finetune`; o gerador é
  `scripts/leitura_publicacao_c22.py`, no repositório principal).
- **Decisões do dono (2026-11-30):** (1) a leitura passa a cobrir também a TRAMA: o topo de cada documento traz o critério do
  `LEITURA_TRAMA.md` (⚑ TRAMA reprova; ◐ borda é decisão do dono; juízo sobre o final não conta) e a pergunta é "publico? S/N
  (S = bom E sem spoiler de trama)"; as condições dos 5 do C6 ficam no documento deles. (2) **`SPEC_VERSION` NÃO sobe (fica
  1.9.51):** `quantidade_fallback` já existe sob a 1.9.51 (`casablanca`, `platoon`, `rear-window` e `seven-samurai` já o
  carregam), então a publicação do C22 não introduz chave nem mudança de contrato; os documentos montados já saem com
  `spec_version` 1.9.51. (3) O commit de publicação só sai com a suíte completa verde, ou com cada falha restante explicada,
  sem afrouxar asserção.
- **Não medido / pendente:** a leitura do dono (nada foi lido por ele); a leitura de trama (agora do dono, junto do S/N).
  Nenhuma leitura de trama foi feita por mim nos 35.

- **Leitura do dono dos 5 do C6 (2026-11-30/12-01, critério de trama incluído):** `full-metal-jacket` S, `american-sniper` S
  (re-leitura de positivas incluída), `the-simpsons-movie` S (o bullet residual "Ritmo e duração" foi lido destacado e aprovado),
  `eyes-wide-shut` S, `perfect-blue` **N** (sem motivo dado; sem edição de texto; fica fora desta rodada). Respostas em
  `docs/arquivo-de-estudos/finetune-c22/leitura_publicacao_c22_respostas.csv`.
- **Publicado (commit `834e8b6` no repositório principal, 136 filmes):** os 4 com S. `SPEC_VERSION` não subiu (1.9.51).
  Suíte completa: 3121 passaram, 3 puladas. Os 30 filmes dos 3 lotes aguardam a leitura do dono.

- **Lote 1 (2026-12-01):** S em 7 (blackkklansman, detachment, for-a-few-dollars-more, ford-v-ferrari, a-fistful-of-dollars,
  aladdin-2019, green-book); N em 3 (1917: ator em caracteres chineses; conclave: condição NEG-D quebrada; dallas-buyers-club:
  spoiler de arco). **Publicados 6** (commit `e8fd0d4`, 142 filmes); **a-fistful-of-dollars ficou retido por teste**:
  `test_briefing_nao_tem_algarismo_proibido_em_nenhum_filme` reprova (o exemplo de "Ritmo lento e duração excessiva" diz "100
  minutos"; o briefing das condições carrega "100"): sem exceção aprovada para duração, nenhum texto editado e nenhum teste
  afrouxado. **Decisão do dono pendente.** Ressalvas e defeitos dos N em `finetune/RESSALVAS_LEITURA.md`.
- **Validadores de escrita (2026-12-01; `src/espectro24/validacao_escrita.py`):** (a) script não latino REPROVA (bucket ou condição):
  MEDIDO 1 ocorrência nos 35 do C22 (1917) e **0** nos 144 `resultado/*.json` (inclui os 10 já publicados do C22 e todo o
  catálogo no ar). (b) ortografia só DESTACA (marcador `⟪palavra⟫`, distinto do `⟦quantidade⟧`): hunspell pt-BR do projeto VERO
  (LibreOffice/dictionaries, commit `5cf23af`, 2021-11-12; sha256 do `.aff` e do `.dic` conferidos em código) lido por `spylls`
  0.1.7. Censo dos 35 filmes (29.391 palavras): 45 palavras distintas sinalizadas (56 ocorrências), das quais 13 distintas (17
  ocorrências) são falso positivo (anglicismos correntes e derivações válidas que o dicionário não tem): **taxa de falso
  positivo 28,9% das palavras sinalizadas, 30,4% das ocorrências, 0,058% das palavras do texto** (rótulos de Claude, não do
  dono). Recall nos defeitos já conhecidos: 5 de 7 (Genio, doator, Stereótipo, iconica, montre pegos; "plagio" e "convolvida" são
  palavras válidas no dicionário e não são pegas). Dados: `resultado/c22-publicacao/ortografia_medicao.json`.
- **Repescagem (PREPARADA, nada rodou):** `docs/arquivo-de-estudos/finetune-c22/repescagem_plano.md` (1917, conclave,
  dallas-buyers-club). Regeração local de bucket com o defeito no reforço: `c22_fallback.py regerar --defeito` (grava em
  `finetune/c22/repescagem/`; script não latino reprova); condição no Featherless, dentro do teto restante (US$ 0,4154;
  ESTIMADO ≤ US$ 0,03).


- **Lotes 2 e 3 + repescagem pela API (2026-12-01; decisão do dono: 1917 e dallas-buyers-club NÃO são regerados localmente).**
  `scripts/c22_api.py` (repositório principal; saída em `execucoes/c22-api-2026-12-01/`, fora do git). Síntese pelo caminho de
  produção (`synthesize_bucket`: prompt, retentativa com reforço, guarda e fallback), DeepSeek-V4.1-Flash-1017 na Featherless,
  sobre a MESMA amostra do C22 (conferida por `viewing_id`, em ordem, contra `finetune/c22/entrada`, antes de cada chamada);
  consenso do C22 reaproveitado; rotulagem e condições refeitas. Proveniência gravada por filme (`provider: featherless`,
  `origem: api`). A síntese local fica preservada (nada sobrescrito). Só `FEATHERLESS_*` no ambiente do processo.
  - **Diagnóstico da síntese LOCAL dos 20 (MEDIDO, validadores automáticos):** `finetune/c22/diagnostico_local_lotes23.json`:
    0 script não latino; 23 palavras sinalizadas pelo dicionário em 10 filmes (ex.: "entretentimento", "mizéria",
    "misinogia", "acção", "cómicos"); 3 bullets com quantidade residual; 11 buckets passaram pelo fallback de quantidade.
  - **Custo (ESTIMADO antes: US$ 0,19 média / 0,42 pior caso; teto US$ 2,00). MEDIDO:** síntese US$ 0,1501 (78 chamadas),
    rotulagem US$ 0,0210 (66), condições US$ 0,0319 (85, inclui a NEG-D do conclave) = **US$ 0,2030**; o débito do saldo
    (18,5341 → 18,3310) bate. `resultado/*.json` e `dados/publicados.json` inalterados (manifesto início = fim).
  - **Validadores de publicação (MEDIDO):** 20 de 23 passam. **Bloqueados (3):** moneyball POS-C, scarface-1983 POS-C,
    the-dark-knight POS-B: a rotulagem deu `livre` ao tema da condição, e a R13 bloqueia tema sem eixo (decisão humana,
    `ABERTO.md`). 0 script não latino na versão da API. Quantidade residual: snatch (medianas "Humor") e toy-story-3
    (medianas "Final emocionante porém divisivo").
  - **Achados da minha leitura (não substituem a do dono):** dallas-buyers-club pela API volta a descrever o arco do
    protagonista; a NEG-D nova do conclave expressa aceitação ("aceita…, mesmo que…"). Os dois vão sinalizados no documento.
  - **Documentos (só versão da API; os `leitura_publicacao_c22_lote_{2,3}.md` da versão local ficam como diagnóstico):**
    `docs/arquivo-de-estudos/finetune-c22/leitura_api_c22_{repescagem,lote_2,lote_3}.md` + `_respostas.csv` (filme, publico,
    ressalva) e `leitura_api_c22_fora.json`.
  - **Eixo `livre` (decisão do dono, 2026-12-01, registrada como fechada no `ABERTO.md`):** condição cujo tema ficou no eixo
    `livre` é RETIRADA, como na R13. Reaplicada sem nova chamada (US$ 0): moneyball POS-C, scarface-1983 POS-C e
    the-dark-knight POS-B saem; os 3 passam (23 de 23) e vão para `leitura_api_c22_lote_4.md` (+ `_respostas.csv`), com a
    condição retirada à vista. scarface-1983 tem 1 bullet com quantidade residual (medianas).
  - **Medição de grafia do eixo (aprovada; MEDIDO, NEGATIVA):** nas respostas cruas da rotulagem, API 414 rótulos e C22
    local 630 rótulos, **0** fora da taxonomia e **0** que a normalização (acento, caixa, separador) casaria com um eixo; os
    4 temas sem eixo de cada rodada são `livre` explícito do modelo. Casamento normalizado NÃO implementado; nenhuma
    condição volta (detalhe no `ABERTO.md`, 2026-12-01). Suíte completa: 3157 coletados = 3154 passaram + 3 pulados.
  - **Leitura do dono (2026-12-01): 4 S, 19 N de 23.** S: men-in-black (lote 2); the-good-the-bad-and-the-ugly,
    the-pursuit-of-happyness, transformers (lote 3). N: os 3 da repescagem, 8 do lote 2, 5 do lote 3 e os 3 do lote 4.
    Motivos e ressalvas em `RESSALVAS_LEITURA.md`; respostas nos `leitura_api_c22_*_respostas.csv`. O dono registrou que,
    pelo critério de um leitor comum, 9 dos 19 N passariam (13 S): NÃO aplicado.
  - **Publicado (repositório principal):** `f3362e1` lote 2 (144 filmes) e `afad59b` lote 3 (147 filmes); repescagem e lote 4
    sem S, sem commit. Suíte completa verde antes de cada push (3154 + 3 pulados). Verificado no site ao vivo:
    `/data/<slug>.json` 200 nos 4 e `indice.js` com 147. Manifesto de `resultado/*.json`: mudaram só os 4 publicados e
    `dados/publicados.json`.
  - **Achado:** a troca da síntese local pela API NÃO resolveu o spoiler de trama (10 dos 19 N); condição invertida em
    "Talvez evite" apareceu em 5 filmes (estágio de condições). Ver os padrões em `RESSALVAS_LEITURA.md`.

## Gate revisado e reclassificação dos 19 N (2026-12-01 e 2026-12-02)

- **Regra do gate (2026-12-01):** REPROVA × RESSALVA em `docs/LEITURA_TRAMA.md` e no SPEC (repositório principal,
  `a9c145c`); o cabeçalho dos documentos de leitura a copia.
- **Revisor de defeitos (MEDIDO, 2026-12-01):** NEGATIVO em todos os tipos na validação (`finetune/revisor/RELATORIO.md`);
  a leitura do dono continua sendo o único gate. US$ 0,0401.
- **Reclassificação (2026-12-02):** proposta 6 S / 13 N; voto do dono 11 S / 8 N (`reclassificacao_19.md`). Três publicam
  contra a própria regra, por decisão confirmada do dono: vertigo (spoiler), conclave e poor-things-2023 (condição
  invertida). Ressalvas em `RESSALVAS_LEITURA.md`.
- **Publicado (repositório principal):** commit `6ae3df6` (refeito sobre os lotes 5-7 da outra sessão, `b386981`),
  170 filmes; suíte completa verde (3115 passaram + 23 pulados). `rango` e `snatch` entraram na lista nomeada do hero com
  aval do dono (pHash 0 e 8, limiar 14). Verificado no site ao vivo: `indice.js` com 170 e `/data/<slug>.json` 200 nos 11.
  Em `resultado/`, só os 11 arquivos novos.

## Fechamento do C22 (2026-12-06)

- **Correção na origem (2026-12-03, repositório principal `725050c`, `0f4be7e`):** régua de spoiler do dono no prompt de
  síntese; `condicao_invertida` vira flag de trava das condições.
- **Regeração dos 8 N pela API (MEDIDO):** `execucoes/c22-regeracao-2026-12-03`, US$ 0,082202, conciliado com o saldo
  (17,7648 → 17,6826). Leitura do dono: 4 S / 4 N (`leitura_regeracao_c22_respostas.csv`, commit `8269693`).
- **Publicado (repositório principal):** commit `1e55ce9`, sobre os lotes 8-9 da outra sessão (`91fac11`), 180 filmes.
  Entram `harry-potter-and-the-deathly-hallows-part-1`, `project-x-2012`, `punch-drunk-love` e `the-dark-knight`. Em
  `resultado/`, só os 4 arquivos novos, byte a byte os lidos pelo dono. Hero em gêmeo perceptual com aval do dono:
  `project-x-2012`, `punch-drunk-love`, `the-dark-knight` (pHash 0, 10, 14; limiar 14). Suíte completa verde (3194
  passaram + 3 pulados). Verificado no site ao vivo: os 4 `/data/<slug>.json`, `data.js`, `data_en.js`,
  `data_en_home.js` e `indice.js` idênticos ao build; os 4 N fora do índice.
- **Conta final (MEDIDO contra `finetune/c22/escopo.json` × `dados/publicados.json` de `main`): 30 dos 35 publicados;
  5 N.**

  | filme | onde caiu | motivo do dono |
  |---|---|---|
  | `perfect-blue` | leitura do C6 (2026-11-30) | N **sem motivo dado** (registrado assim na seção do fallback; não reconstruído aqui) |
  | `how-to-train-your-dragon` | regeração (2026-12-06) | spoiler: "esconde um segredo e depois enfrenta a reação da família" antecipa que a família descobre e reage |
  | `saving-private-ryan` | regeração (2026-12-06) | spoiler: "o tradutor que se torna assassino" revela uma ação concreta posterior à premissa |
  | `toy-story-3` | regeração (2026-12-06) | spoiler: o título "Vilão marcante (Lotso)" entrega a identidade do antagonista |
  | `scarface-1983` | regeração (2026-12-06) | spoiler: "ascensão e queda do protagonista" entrega a queda; "leva à destruição" e "caminha para a destruição" reforçam |

- **Condições no ar depois do C22:** 11 invertidas retiradas pela regra (`e0aa516`; shrek NEG-B é falso positivo do
  dono) e 2 de eixo `livre` (`77e6098`). O bloco no ar é ponto fixo da regra.

## O que NÃO foi medido

- O que foi ENVIADO ao DeepSeek e o que ele devolveu (não gravado); quantos
  buckets passaram pela retentativa com reforço.
- O formato exato (espaços, ordem de chaves) da resposta crua.
- Os prompts de narrativa/veredito/condições DA ÉPOCA (contados com o código
  atual).
- VRAM do QLoRA, velocidade de treino, tempo de merge/exportação no Kaggle.
- Se o Ollama atual importa os GGUF `qwen35` e `gemma4_unified` do HF (o teste
  de viabilidade decide).
- Tempo da recuperação (e5) dos bullets de treino; determinismo do juiz sob
  outra ordem de chamadas.
- (resolvido em 22/10) A cota semanal de GPU do Kaggle desta conta: 30 h
  (`kaggle quota`).
- (fechamento do gate 0) O teste de fumaça no Kaggle, a viabilidade e o
  import no Windows, e o juiz da limpeza: preparados, não rodados. A
  cota de GPU (~2–4 h) e as ~7,9 h de juiz são ESTIMATIVAS.
- (resolvido em 30/10) Se o template que o Unsloth aplica no Kaggle é idêntico
  ao `comum.chat`: não era (o `\n` final do usuário); corrigido o `comum.chat`.
- Se a cota de 0,35 token/caractere separa bem os pares que cabem na janela
  do juiz (`medir-contexto` confere os 10 maiores julgáveis no servidor).
- (fase 1) A validação da medida de especificidade: só a calibração v2 rodou
  (AUC de calibração, otimista); os rótulos de títulos foram arquivados sem
  conta (DESVIO_01); a validação nem foi montada.
- O tamanho do disco temporário do Kaggle (a documentação não declara).
- (22/10) O backend de SDPA do E4B foi INFERIDO da alocação e do código; o
  smoke de 20/10 não o registrou. O mecanismo do OOM do 12B não está nos logs
  (sem VRAM por fase, sem o passo da falha). Nem E2, E3 nem E4 de nenhum Gemma.
- (22/10) A RAM durante a limpeza (guarda desligada). Se os 24 pares fora da
  janela caberiam (`medir-contexto` só mediu os 10 maiores julgáveis).
- (22/10) E5 e E4 do Qwen3-8B; o E1 do Qwen3-8B a ~14 mil tokens (só 12.014).
  Em 30/10: E5 medido (231 s); E4 PENDENTE (o script de import caiu); o E1
  continua medido só a 12.014 tokens.
- (30/10) O E4 do Qwen3-8B; o probe de 27.648 do Qwen3-8B base; a geração do
  modelo base para a validação da Fase 1 (preparada, condicional ao E4).
- (30/10) A igualdade byte a byte do texto treinado na v4 além da janela da 1ª
  diferença (sustentada pelo comprimento e pela contagem de tokens).
- (31/10) Resolvidos: E4 (true), probe de 27.648 (passou, nos dois GGUF) e a
  geração base da Fase 1. Continuam sem medida: o tempo e a memória com o
  prompt real do outlier do teste (~22–25 mil tokens, `num_ctx` 28.672–31.744
  pela regra); o texto que o Ollama monta pelo TEMPLATE (só a contagem bate);
  o GGUF da base pelo caminho do treinado (kernel preparado, não rodado) e se ele
  é idêntico ao da biblioteca; o commit do llama.cpp do smoke v4 (o log não o
  gravou).
- (31/10, validação) Resolvida: a validação da especificidade (NEGATIVA,
  nenhuma medida passa). Não medido: a estabilidade do rótulo E do dono (os 6
  repetidos são todos G); quanto do 0/30 de E no base vem do estilo e não da
  especificidade.
- (31/10) Se o llama.cpp `6d194531…` compila na imagem do Kaggle do dia e se o
  Unsloth 2026.10.7 aceita a pasta indicada (lido no código, não rodado). Por
  que o sha do reaproveitamento dos 5 não bate.
- (02/11) Quantas linhas da embedding o shard fundido da base mudou: 1
  (151654) é INFERIDO do código e do max_abs exato; o log não grava a
  diferença por linha e o shard fundido não existe mais. Não foi medido que a
  linha 151654 do `token_embd` do GGUF é zero nem que o treinado sai com a
  mesma linha zerada (inferido do código do Unsloth 2026.10.7).
- (03/11) Resolvido para o treinado: só a linha 151654 da embedding difere
  do original (`embed_contra_original`). Continua sem medida: a linha 151654
  dequantizada de algum dos dois GGUF; se o eval_loss da época 2 contra o da
  3 indica alguma diferença real de qualidade (19 exemplos); qualquer medida
  do treinado no teste (Fase 4).
