# Comandos — rodada 2, Fase 1: piloto de preferência

Data: 2026-12-30. Código: `scripts/finetune/rodada2_piloto.py` (branch `finetune`). **Nada é treinado.** Etiquetas:
**MEDIDO**, **ESTIMADO**.

**Já feito no Mac:**

- Plano congelado: 8 filmes sorteados (semente 20261230) entre os **49 elegíveis nunca vistos** pela rodada 1, pela C22,
  pela reserva ou pelo dev; 24 buckets. `piloto/plano.json`, sha256 `a8bcd5cb…`. Não refaça.
- Regra que transforma resposta em par, escrita antes de gerar: `piloto/REGRA_PARES.md`.
- Lado API: 24 de 24 buckets, `deepseek-ai/DeepSeek-V4.1-Flash-1017`, 30 chamadas, US$ 0,0523 (MEDIDO).

Os dois lados usam a mesma amostra, o prompt atual e a mesma produção: retentativa de JSON, validadores, guarda de
quantidade e a chamada extra dela.

**Para a leitura continuar cega, não abra `finetune/rodada2/piloto/sintese/` nem `piloto/cego/`.**

## 1. Windows — bloco 0

PowerShell novo, FORA do Claude Code. O `src` vem do commit exato do plano.

```powershell
cd C:\espectro\espectro-24
git restore --staged --worktree scripts/finetune src
git pull
git checkout 71c023a -- src
Remove-Item Env:GEMINI_API_KEY, Env:GEMINI_API_KEY_PROD, Env:TMDB_API_KEY, Env:DEEPSEEK_API_KEY, Env:GOOGLE_API_KEY, Env:FEATHERLESS_API_KEY, Env:ESPECTRO24_OLLAMA_TEMPERATURE -ErrorAction SilentlyContinue
.\venv\Scripts\python.exe -m pytest -q tests/test_rodada2_piloto.py tests/test_rodada2_testes.py tests/test_reserva_avaliacao.py
ollama list | Select-String q6k
```

Esperado: `39 passed` e uma linha com `espectro-qwen3-8b-treinado-q6k`. ESTIMADO: 1 min.

⏸ **PARE se** algum teste falhar ou o modelo não aparecer.

## 2. Windows — gerar o lado local (Q6_K)

Partida limpa: feche navegador e programas pesados. O script espera até 5 min por 6 GB de RAM livre e, se não houver,
sai sem gerar nada.

```powershell
.\venv\Scripts\python.exe scripts\finetune\rodada2_piloto.py gerar
```

- ESTIMADO: **1 h a 1 h 20** (24 buckets a ~138 s, mais a chamada extra da guarda em parte deles).
- Imprime uma linha por bucket, de `[1/24]` a `[24/24]`, com `ok True`.
- **Retomável:** se parar por RAM, latência ou `ok False`, rode o MESMO comando. Ele refaz só o que falta.
- Terminou quando uma nova execução responde `24 feitos, 0 a fazer`.

⏸ **PARE se** o mesmo bucket der `ok False` duas vezes, ou se aparecer `o src deste checkout não tem o prompt do plano`.

## 3. Windows — commit e fecho

```powershell
git add finetune\rodada2\piloto\sintese\local
git commit -m "finetune(rodada2): piloto de preferencia, lado local Q6_K" -- finetune\rodada2\piloto\sintese\local
git restore --staged --worktree scripts/finetune src
git pull --rebase
git push origin finetune
```

⏸ **PARE e avise.** O documento cego é montado no Mac, em segundos, com `montar`.

## 4. Leitura (dono, ~1 h) — depois da montagem

Arquivos em `finetune/rodada2/piloto/leitura/`: `leitura_piloto.md`, `respostas.csv` e `tempos.csv`. A ordem dos filmes
já é a do sorteio. Anote início e fim de cada filme e pare quando der cerca de 1 h: o que ficou em branco não conta.
ESTIMADO: ~3 min por bucket, então cabem ~20 dos 24.

⏸ **PARE e avise.** O `avaliar` confere o hash do mapa, abre as origens e gera `piloto/resultado.json`.
