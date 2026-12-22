# Comandos — rodada 2, Fase 0: testes baratos (a) quantização e (b) descompasso de prompt

Data: 2026-12-14 (revisto depois das decisões do dono: reserva v2 de 40, revisor até US$ 0,05). Quem roda é o dono. **Nada é treinado.** Etiquetas: **MEDIDO**, **ESTIMADO**.
Código: `scripts/finetune/rodada2_testes.py` e `scripts/finetune/kaggle/kernel_quant/` (branch `finetune`).
Testes: `tests/test_rodada2_testes.py` e `tests/test_reserva_avaliacao.py`, 20 testes (bloco do llama.cpp idêntico ao do `treino.py`, sha do adaptador e do Q4 = os
do `log.json` da rodada 1, plano só com `dev`, recusa de reservado, Modelfile só com o `FROM` trocado).

**O plano já está feito (MEDIDO, Mac, 2026-12-14):** `finetune/rodada2/testes/plano.json`
(sha256 `3685d5a3…`), 30 buckets dos 10 filmes `dev` da reserva (o dev não mudou na v2; o `gerar` confere), `num_ctx` de 7.168 a 16.384. As entradas
congeladas estão em `testes/entrada/` e são o que o Windows lê. Não refaça o plano.

Variantes (30 buckets cada; ESTIMADO ~7 h de Windows no total, ver §4):

| variante | GGUF | prompt | serve para |
|---|---|---|---|
| `q4_treino` | Q4_K_M da rodada 1 (`e488697e…`, já importado) | o do treino | (a) e (b) |
| `q6_treino` | Q6_K (kernel abaixo) | o do treino | (a) |
| `q8_treino` | Q8_0 (kernel abaixo) | o do treino | (a) |
| `q4_atual` | Q4_K_M da rodada 1 | o atual, com a régua (`725050c`) | (b) |

**Situação em 2026-12-22:** §1 FEITO (kernel versão 1, `COMPLETE`). `q4_reproduz` deu `False`; o dono aceitou o Q6_K e
o Q8_0 com a ressalva de `FASE0.md` §9.7. **Liberados: a importação (§3) e as 4 variantes (§4).** Não reenvie o kernel.

---

## 1. Kaggle — exportar Q4_K_M, Q6_K e Q8_0 do MESMO adaptador (Mac)

O kernel anexa a saída do kernel de treino (`kernel_sources`) e, ANTES de instalar qualquer coisa (bloco 0),
confere o sha256 dos 5 arquivos do `adaptador_escolhido/` contra o `log.json` da rodada 1. Ele compila o
llama.cpp `6d194531…` e reexporta o Q4_K_M só para provar que o caminho é o mesmo (`q4_reproduz`; o arquivo
não é copiado). Q6_K e Q8_0 vão para `/kaggle/working/quant/`, ~15,4 GB (ESTIMADO) dos 20 GB.

```bash
cd ~/Downloads/espectro-24-finetune && git pull --ff-only && rm -rf /tmp/kquant && mkdir /tmp/kquant && cp scripts/finetune/kaggle/kernel_quant/* /tmp/kquant/ && sed -i '' 's/USUARIO/pedrocollet1/g' /tmp/kquant/kernel-metadata.json && grep -c pedrocollet1 /tmp/kquant/kernel-metadata.json && ! grep -n USUARIO /tmp/kquant/kernel-metadata.json && kaggle kernels push -p /tmp/kquant
```

O `grep -c` tem de imprimir `2` (id e `kernel_sources`). Depois, até `complete`:

```bash
kaggle kernels status pedrocollet1/espectro24-finetune-quant-qwen3
```

ESTIMADO: 1 h a 1 h 20 (instalação e llama.cpp ~15 min; 3 exportações de ~14 min, a do Q4 levou 823 s na
rodada 1).

⏸ **PARE se** o status for `error`, ou se o `log.json` baixado (passo 2) tiver `erro`, `adaptador.ok` falso ou
`exportacoes.q6_k.gguf_ok` / `exportacoes.q8_0.gguf_ok` falsos. Se `q4_reproduz` for `false`, o caminho NÃO
reproduziu o Q4 da rodada 1: siga só depois de o dono decidir se Q6/Q8 servem assim (o log diz quanto difere).

## 2. Windows — bloco 0 (antes de CADA bloco abaixo)

PowerShell novo, FORA do Claude Code. A diferença para o bloco 0 da rodada 1: traz o `src` INTEIRO de
`origin/main`. O prompt atual, com a régua, só existe lá, e o `gerar` recusa se o system de `src` não for o
do plano.

```powershell
cd C:\espectro\espectro-24
git restore --staged --worktree scripts/finetune src
git pull
git checkout origin/main -- scripts/finetune src
Remove-Item Env:GEMINI_API_KEY, Env:GEMINI_API_KEY_PROD, Env:TMDB_API_KEY, Env:DEEPSEEK_API_KEY, Env:GOOGLE_API_KEY, Env:FEATHERLESS_API_KEY, Env:ESPECTRO24_OLLAMA_TEMPERATURE -ErrorAction SilentlyContinue
.\venv\Scripts\python.exe -m pytest -q tests/test_rodada2_testes.py tests/test_reserva_avaliacao.py
```

A última linha tem de terminar em `20 passed`. Se não, ⏸ PARE.

Fecho, depois de cada commit no Windows:

```powershell
git restore --staged --worktree scripts/finetune src
git pull --rebase
git push origin finetune
```

## 3. Windows — baixar a saída do kernel, versionar o log, importar Q6_K e Q8_0

```powershell
$Q="$HOME\espectro24-kaggle\qwen3\quant"
kaggle kernels output pedrocollet1/espectro24-finetune-quant-qwen3 -p $Q
New-Item -ItemType Directory -Force finetune\rodada2\testes\kaggle_quant | Out-Null
Copy-Item $Q\quant\log.json, $Q\quant\resumo.json finetune\rodada2\testes\kaggle_quant\
.\venv\Scripts\python.exe -c "import json; d=json.load(open('finetune/rodada2/testes/kaggle_quant/log.json',encoding='utf-8')); e=d['exportacoes']; print(d['adaptador']['ok'], d.get('q4_reproduz'), e['q6_k'].get('gguf_ok'), e['q8_0'].get('gguf_ok'), 'erro' in d)"
```

Tem de imprimir `True False True True False`: é a saída da versão 1 do kernel, aceita pelo dono em 2026-12-22 com a
ressalva de `FASE0.md` §9.7 (o `False` do meio é o `q4_reproduz`). Qualquer outra saída: ⏸ PARE e mande o log.

```powershell
git add finetune\rodada2\testes\kaggle_quant
git commit -m "finetune(rodada2): log do kernel de quantizacao (Q6_K, Q8_0)" -- finetune\rodada2\testes\kaggle_quant
.\venv\Scripts\python.exe scripts\finetune\rodada2_testes.py importar --quant q6_k --gguf (Get-ChildItem -Recurse $Q -Filter *Q6_K*.gguf).FullName
.\venv\Scripts\python.exe scripts\finetune\rodada2_testes.py importar --quant q8_0 --gguf (Get-ChildItem -Recurse $Q -Filter *Q8_0*.gguf).FullName
ollama list | Select-String espectro-qwen3-8b-treinado
git add finetune\rodada2\testes\importacao
git commit -m "finetune(rodada2): importacao Q6_K e Q8_0 no Ollama" -- finetune\rodada2\testes\importacao
```

O `importar` recusa se o sha256 do arquivo não for o do log do kernel. A lista final tem de mostrar 3 nomes:
`espectro-qwen3-8b-treinado`, `-q6k` e `-q80`. Fecho.

## 4. Windows — gerar as 4 variantes (de madrugada; retomável)

Uma variante por execução. Se parar (RAM, latência), rode o MESMO comando de novo: ele retoma. Bucket que a
guarda de RAM (livre < 2 GB) derrubar duas vezes fica `fora_por_memoria`, e isso é medida, não falha: é a
resposta de "cabe no notebook".

```powershell
.\venv\Scripts\python.exe scripts\finetune\rodada2_testes.py gerar --variante q4_treino
.\venv\Scripts\python.exe scripts\finetune\rodada2_testes.py gerar --variante q4_atual
.\venv\Scripts\python.exe scripts\finetune\rodada2_testes.py gerar --variante q6_treino
.\venv\Scripts\python.exe scripts\finetune\rodada2_testes.py gerar --variante q8_treino
```

ESTIMADO (mediana do C22, 168 s/bucket no Q4, escalada pelo tamanho do arquivo nos outros): `q4_*` ~1,4 h
cada, `q6_treino` ~1,9 h, `q8_treino` ~2,4 h. RAM livre mínima (Q4 medido: 5,68 GB a 18k de contexto): Q6
~4,0 GB e Q8 ~2,0 GB, no limite da guarda. **É provável que o Q8 caia nos buckets de 15–16k tokens.**

Depois de cada variante:

```powershell
git add finetune\rodada2\testes\sintese
git commit -m "finetune(rodada2): sintese dos testes baratos (variante)" -- finetune\rodada2\testes\sintese
```

(fecho). ⏸ **PARE** depois das 4 e avise. A medição é no Mac.

## 5. Mac — medir (US$ 0)

```bash
cd ~/Downloads/espectro-24-finetune && git pull --ff-only && env -u DEEPSEEK_API_KEY -u GEMINI_API_KEY -u GEMINI_API_KEY_PROD -u GOOGLE_API_KEY -u TMDB_API_KEY -u FEATHERLESS_API_KEY PYTHONPATH=$HOME/.espectro24-pylib ~/Downloads/espectro-24/venv/bin/python scripts/finetune/rodada2_testes.py medir --src-main ~/Downloads/espectro-24/src --main ~/Downloads/espectro-24
```

Saída: `finetune/rodada2/testes/medicoes.json`. Por variante: buckets ok, JSON na 1ª tentativa, buckets com
letra não latina (reprova), palavras fora do dicionário pt-BR (não reprova; nomes do filme e da ficha não
contam), M1 antes e depois da guarda, buckets com pendente, tempo por bucket (mediana, p90, máximo) e RAM
livre mínima.

## 6. Mac — revisor LLM só como indicador de spoiler (PAGO; só com aval no chat)

Revisor congelado v2 (`finetune/revisor/congelado.json`; o script confere o sha do prompt), só nos bullets
de `q4_treino` e `q4_atual` (20 chamadas + até 20 retentativas de formato). **ESTIMADO US$ 0,015–0,03**
(57 chamadas custaram US$ 0,0401 em 01/12). Teto no código: **US$ 0,05** (aval do dono, 2026-12-14). Lembrete: na validação o revisor foi
NEGATIVO para spoiler (recall 0,50, precisão 0,75; n = 6). O número serve só como indicador, nunca como gate.

```bash
cd ~/Downloads/espectro-24-finetune && ~/Downloads/espectro-24/venv/bin/python scripts/finetune/rodada2_testes.py revisor --main ~/Downloads/espectro-24 --aval-do-dono
```

Livro-caixa em `execucoes/rodada2-testes-revisor/` (fora do git); respostas em `testes/revisor/`.

⏸ **PARE: os números voltam para o gate da rodada 2.**
