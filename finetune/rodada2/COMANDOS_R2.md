# Comandos do Windows — rodada 2: limpeza, dev e reservados

Data: 2027-01-01. PowerShell 5.1 novo, **fora do Claude Code**. Cada bloco é um só: cole inteiro. Se parar por qualquer
motivo, **cole o mesmo bloco de novo**: ele refaz só o que falta. Todo bloco traz o bloco 0 dentro, e no fim devolve o `src` da
branch, faz commit só das pastas de saída e dá push, mesmo se a noite parar no meio.

Antes de cada noite: notebook na tomada, suspensão desligada, navegador e programas pesados fechados.

⏸ **PARE e avise** se aparecer uma linha que começa com `PARE`.

## 0. LIMPEZA

Julga os alvos novos com o juiz v2.2. ESTIMADO: **~17 h**, duas noites. Pode parar com Ctrl+C: nada do que foi julgado se
perde, e o commit e o push são feitos assim mesmo. Na noite seguinte, cole o mesmo bloco.

```powershell
& {
  Set-Location C:\espectro\espectro-24
  $py = '.\venv\Scripts\python.exe'
  $saidas = @('finetune/rodada2/alvos/limpeza')
  $msg = 'finetune(rodada2): limpeza dos alvos, vereditos do juiz v2.2 (Windows)'
  function Guardar {
    $script:guardou = $false
    git restore --staged --worktree scripts/finetune src
    foreach ($s in $saidas) {
      if (git status --porcelain -- $s) { git add -- $s; git commit -q -m $msg -- $s }
    }
    git pull --rebase --autostash
    if ($LASTEXITCODE -ne 0) { git rebase --abort; Write-Host 'PARE: o git pull falhou. As saidas estao salvas aqui.'; return }
    git push origin finetune
    if ($LASTEXITCODE -ne 0) { Write-Host 'PARE: o git push falhou. As saidas estao salvas aqui.'; return }
    $script:guardou = $true
  }
  if ((git branch --show-current) -ne 'finetune') { Write-Host 'PARE: a branch nao e finetune'; return }
  Guardar
  if (-not $script:guardou) { return }
  if (-not (Test-Path finetune\rodada2\alvos\limpeza\entrada.jsonl)) { Write-Host 'PARE: a entrada da limpeza ainda nao chegou do Mac'; return }
  try {
    Remove-Item Env:GEMINI_API_KEY, Env:GEMINI_API_KEY_PROD, Env:TMDB_API_KEY, Env:DEEPSEEK_API_KEY, Env:GOOGLE_API_KEY, Env:FEATHERLESS_API_KEY, Env:ESPECTRO24_OLLAMA_TEMPERATURE -ErrorAction SilentlyContinue
    & $py -m pytest -q tests/test_rodada2_alvos.py tests/test_reserva_avaliacao.py
    if ($LASTEXITCODE -ne 0) { Write-Host 'PARE: teste falhou'; return }
    & $py scripts\finetune\rodada2_alvos.py noite
    $resumo = 'finetune\rodada2\alvos\limpeza\resumo.json'
    if ((Test-Path $resumo) -and (Get-Content $resumo -Raw -Encoding UTF8 | ConvertFrom-Json).completo) { Write-Host 'LIMPEZA COMPLETA' } else { Write-Host 'FALTA PARTE: cole o mesmo bloco de novo para continuar' }
  } finally { Guardar }
}
```

Terminou com `LIMPEZA COMPLETA` e o push feito. O resto é no Mac.

## 1. DEV — importar o r2 e gerar os 3 braços

**Só depois** de o kernel de exportação do r2 terminar com `par_completo`. Baixa ~12 GB na primeira vez (ESTIMADO) e gera 90
saídas. ESTIMADO: **3,5 a 4 h** de geração (~2,3 a 2,7 min por bucket, MEDIDO no Q6 do piloto), mais o download.

```powershell
& {
  Set-Location C:\espectro\espectro-24
  $py = '.\venv\Scripts\python.exe'
  $dev = 'finetune/rodada2/dev'
  $saidas = "$dev/kaggle_quant", "$dev/importacao", "$dev/sintese"
  $msg = 'finetune(rodada2): dev, importacao do r2 e sintese dos 3 bracos (Windows)'
  function Guardar {
    $script:guardou = $false
    git restore --staged --worktree scripts/finetune src
    foreach ($s in $saidas) {
      if (git status --porcelain -- $s) { git add -- $s; git commit -q -m $msg -- $s }
    }
    git pull --rebase --autostash
    if ($LASTEXITCODE -ne 0) { git rebase --abort; Write-Host 'PARE: o git pull falhou. As saidas estao salvas aqui.'; return }
    git push origin finetune
    if ($LASTEXITCODE -ne 0) { Write-Host 'PARE: o git push falhou. As saidas estao salvas aqui.'; return }
    $script:guardou = $true
  }
  if ((git branch --show-current) -ne 'finetune') { Write-Host 'PARE: a branch nao e finetune'; return }
  Guardar
  if (-not $script:guardou) { return }
  try {
    git checkout 71c023a -- src
    if ($LASTEXITCODE -ne 0) { Write-Host 'PARE: nao achei o src de 71c023a'; return }
    Remove-Item Env:GEMINI_API_KEY, Env:GEMINI_API_KEY_PROD, Env:TMDB_API_KEY, Env:DEEPSEEK_API_KEY, Env:GOOGLE_API_KEY, Env:FEATHERLESS_API_KEY, Env:ESPECTRO24_OLLAMA_TEMPERATURE -ErrorAction SilentlyContinue
    & $py -m pytest -q tests/test_rodada2_dev.py tests/test_rodada2_piloto.py tests/test_reserva_avaliacao.py
    if ($LASTEXITCODE -ne 0) { Write-Host 'PARE: teste falhou'; return }

    $prontos = 0
    foreach ($q in 'q6k', 'q4') {
      $j = "$dev/importacao/importar_espectro-qwen3-8b-treinado-r2-$q.json"
      if ((Test-Path $j) -and ((Get-Content $j -Raw | ConvertFrom-Json).create.rc -eq 0)) { $prontos++ }
    }
    if ($prontos -lt 2) {
      $pasta = "$HOME\espectro24-kaggle\qwen3\quant_r2"
      New-Item -ItemType Directory -Force $pasta, "$dev/kaggle_quant" | Out-Null
      $env:PYTHONUTF8 = '1'
      kaggle kernels output pedrocollet1/espectro24-finetune-quant-r2-qwen3 -p $pasta
      Remove-Item Env:PYTHONUTF8
      $log = "$pasta\quant_r2\log.json"
      $q6 = @(Get-ChildItem $pasta -Recurse -Filter *Q6_K.gguf)
      $q4 = @(Get-ChildItem $pasta -Recurse -Filter *Q4_K_M.gguf)
      if (-not (Test-Path $log) -or $q6.Count -ne 1 -or $q4.Count -ne 1) { Write-Host "PARE: a saida do kernel em $pasta nao tem log.json e um GGUF de cada"; return }
      Copy-Item $log, "$pasta\quant_r2\resumo.json" "$dev/kaggle_quant"
      & $py scripts\finetune\rodada2_dev.py importar --q6 $q6[0].FullName --q4 $q4[0].FullName
      if ($LASTEXITCODE -ne 0) { Write-Host "PARE: a importacao falhou. Se foi o sha256, apague $pasta e cole de novo"; return }
    }

    & $py scripts\finetune\rodada2_dev.py noite
    if ($LASTEXITCODE -eq 0) { Write-Host 'DEV COMPLETO' } else { Write-Host 'PARE: a noite parou antes do fim. Cole de novo para retomar' }
  } finally { Guardar }
}
```

Terminou com `DEV COMPLETO` e o push feito. Falta o Mac: `preparar-juiz`, commit e push.

## 2. DEV — juiz

**Só depois** de `dev/juiz/entrada.jsonl` chegar do Mac. Usa o `src` da própria branch, como a limpeza.

```powershell
& {
  Set-Location C:\espectro\espectro-24
  $py = '.\venv\Scripts\python.exe'
  $saidas = @('finetune/rodada2/dev/juiz')
  $msg = 'finetune(rodada2): dev, vereditos do juiz v2.2 (Windows)'
  function Guardar {
    $script:guardou = $false
    git restore --staged --worktree scripts/finetune src
    foreach ($s in $saidas) {
      if (git status --porcelain -- $s) { git add -- $s; git commit -q -m $msg -- $s }
    }
    git pull --rebase --autostash
    if ($LASTEXITCODE -ne 0) { git rebase --abort; Write-Host 'PARE: o git pull falhou. As saidas estao salvas aqui.'; return }
    git push origin finetune
    if ($LASTEXITCODE -ne 0) { Write-Host 'PARE: o git push falhou. As saidas estao salvas aqui.'; return }
    $script:guardou = $true
  }
  if ((git branch --show-current) -ne 'finetune') { Write-Host 'PARE: a branch nao e finetune'; return }
  Guardar
  if (-not $script:guardou) { return }
  if (-not (Test-Path finetune\rodada2\dev\juiz\entrada.jsonl)) { Write-Host 'PARE: a entrada do juiz ainda nao chegou do Mac'; return }
  try {
    Remove-Item Env:GEMINI_API_KEY, Env:GEMINI_API_KEY_PROD, Env:TMDB_API_KEY, Env:DEEPSEEK_API_KEY, Env:GOOGLE_API_KEY, Env:FEATHERLESS_API_KEY, Env:ESPECTRO24_OLLAMA_TEMPERATURE -ErrorAction SilentlyContinue
    & $py -m pytest -q tests/test_rodada2_dev.py tests/test_reserva_avaliacao.py
    if ($LASTEXITCODE -ne 0) { Write-Host 'PARE: teste falhou'; return }
    & $py scripts\finetune\rodada2_dev.py julgar
    if ($LASTEXITCODE -eq 0) { Write-Host 'JUIZ COMPLETO' } else { Write-Host 'PARE: o juiz parou antes do fim. Cole de novo para retomar' }
  } finally { Guardar }
}
```

Terminou com `JUIZ COMPLETO`. Falta o Mac: `medir`.

## 3. FINAL — os dois lados locais dos 40 reservados

**Só depois** de `final/plano.json` chegar do Mac. São até 240 saídas (2 lados × até 120 buckets). ESTIMADO: **9 a 11 h**; se
não couber numa noite, cole de novo na seguinte.

**Para a leitura continuar cega, não abra nada em `finetune/rodada2/final/`.** A tela não diz de que lado é cada saída.

```powershell
& {
  Set-Location C:\espectro\espectro-24
  $py = '.\venv\Scripts\python.exe'
  $saidas = @('finetune/rodada2/final/sintese')
  $msg = 'finetune(rodada2): reservados, lados locais (Windows)'
  function Guardar {
    $script:guardou = $false
    git restore --staged --worktree scripts/finetune src
    foreach ($s in $saidas) {
      if (git status --porcelain -- $s) { git add -- $s; git commit -q -m $msg -- $s }
    }
    git pull --rebase --autostash
    if ($LASTEXITCODE -ne 0) { git rebase --abort; Write-Host 'PARE: o git pull falhou. As saidas estao salvas aqui.'; return }
    git push origin finetune
    if ($LASTEXITCODE -ne 0) { Write-Host 'PARE: o git push falhou. As saidas estao salvas aqui.'; return }
    $script:guardou = $true
  }
  if ((git branch --show-current) -ne 'finetune') { Write-Host 'PARE: a branch nao e finetune'; return }
  Guardar
  if (-not $script:guardou) { return }
  if (-not (Test-Path finetune\rodada2\final\plano.json)) { Write-Host 'PARE: o plano final ainda nao chegou do Mac'; return }
  try {
    git checkout 71c023a -- src
    if ($LASTEXITCODE -ne 0) { Write-Host 'PARE: nao achei o src de 71c023a'; return }
    Remove-Item Env:GEMINI_API_KEY, Env:GEMINI_API_KEY_PROD, Env:TMDB_API_KEY, Env:DEEPSEEK_API_KEY, Env:GOOGLE_API_KEY, Env:FEATHERLESS_API_KEY, Env:ESPECTRO24_OLLAMA_TEMPERATURE -ErrorAction SilentlyContinue
    & $py -m pytest -q tests/test_rodada2_final.py tests/test_rodada2_dev.py tests/test_reserva_avaliacao.py
    if ($LASTEXITCODE -ne 0) { Write-Host 'PARE: teste falhou'; return }
    & $py scripts\finetune\rodada2_final.py noite
    if ($LASTEXITCODE -eq 0) { Write-Host 'FINAL COMPLETO' } else { Write-Host 'PARE: a noite parou antes do fim. Cole de novo para retomar' }
  } finally { Guardar }
}
```

Terminou com `FINAL COMPLETO`. Falta o Mac: lado API dos 20 filmes e `montar`.
