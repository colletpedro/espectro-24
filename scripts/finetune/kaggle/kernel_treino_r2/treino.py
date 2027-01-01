"""Treino do SFT-r2 (rodada 2) — a configuração de `finetune/rodada2/TREINO_CONFIG_R2.md`.

Parte do `kernel_treino/treino.py` da rodada 1. Configuração do treino IDÊNTICA (`HIPER`, `PROJECOES`, `REPO`,
`REVISAO`, `PACOTES_FIXOS`, template, máscara; um teste compara). O que muda:

- dataset r2, com exemplos de síntese e de condições (`tarefa`); a chave do exemplo é o `id`;
- sem llama.cpp e sem GGUF: a exportação é do `kernel_quant_r2`. Saem `adaptador_escolhido/` e `log.json`;
- a época é escolhida SÓ pela perda de validação da síntese (regra da rodada 1). A das condições é só registrada;
- checkpoint também a cada `PASSOS_CHECKPOINT` passos e parada limpa em `LIMITE_INTERNO_S`: o treino continua numa
  outra execução com a saída desta anexada (`kernel_sources`).

Aborta antes de instalar se sobrar marcador `PREENCHER` (o preparo é do `preparar_push_r2.py`) ou se o dataset não
for o de `DATASET_SHA256`.

Saída em `/kaggle/working/treino_r2/`: `resumo.json`, `checkpoints/` (com `identidade.json` e `ordem.jsonl`) e
`qwen3-8b-treinado-r2__12288/` (`log.json`, `curva.json`, `adaptador_escolhido/`). `log.json["estado"]` diz
"completo", "incompleto, retomar" ou "erro".
"""
from __future__ import annotations

import os

SCRIPT = os.path.abspath(__file__)        # antes do chdir abaixo
RASCUNHO = "/tmp/espectro24_treino_r2"
os.environ.setdefault("CUDA_VISIBLE_DEVICES", "0")
os.environ.setdefault("HF_HOME", f"{RASCUNHO}/hf")
os.environ.setdefault("HF_HUB_CACHE", f"{RASCUNHO}/hf/hub")
os.environ.setdefault("TRITON_CACHE_DIR", f"{RASCUNHO}/triton")

import argparse
import glob
import hashlib
import json
import math
import platform
import shutil
import subprocess
import sys
import time
import traceback
from pathlib import Path

NOME = "qwen3-8b-treinado-r2"
SEQ = 12288
RAIZ_SAIDA = Path("/kaggle/working/treino_r2")
SAIDA = RAIZ_SAIDA / f"{NOME}__{SEQ}"
CHECKPOINTS = RAIZ_SAIDA / "checkpoints"
ENTRADA_KAGGLE = "/kaggle/input"
# preenchidos por `preparar_push_r2.py treino`, a partir do `meta.json` do dataset
DATASET_SHA256 = "PREENCHER_DATASET_SHA256"
N_TREINO = "PREENCHER_N_TREINO"
N_VALIDACAO = "PREENCHER_N_VALIDACAO"
REPO = "unsloth/Qwen3-8B-unsloth-bnb-4bit"
REVISAO = "62efd7f9d748e394734a7adae2adf96e13a2abc8"     # a da rodada 1 e da base
PACOTES_FIXOS = ["unsloth==2026.10.7", "unsloth_zoo==2026.10.7"]
PROJECOES = ["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"]
PARTES = ("<|im_start|>user\n", "<|im_start|>assistant\n<think>\n\n</think>\n\n")
HIPER = {"seed": 3407, "r": 16, "lora_alpha": 16, "lora_dropout": 0, "learning_rate": 2e-4,
         "lr_scheduler_type": "cosine", "warmup_ratio": 0.05, "num_train_epochs": 3,
         "per_device_train_batch_size": 1, "gradient_accumulation_steps": 4,
         "optim": "adamw_8bit", "weight_decay": 0.0, "fp16": True, "bf16": False,
         "max_seq_length": SEQ, "use_gradient_checkpointing": "unsloth"}
CASAS_EMPATE = 4
TOL_REAVALIACAO = 1e-3
TAREFAS = ("sintese", "condicoes")
PERDA_QUE_DECIDE = "eval_sintese_loss"
PERDA_REGISTRADA = "eval_condicoes_loss"

PASSOS_CHECKPOINT = 35                    # ~73 min a 31,4 s por exemplo
MANTER_DE_PASSO = 2                       # os de época nunca são apagados
LIMITE_INTERNO_S = 38_000                 # 10 h 33 min desde o início do kernel: para num passo e salva
LIMITE_DURO_S = 11 * 3600                 # o orquestrador mata o subprocesso
COMPLETO, INCOMPLETO, ERRO = "completo", "incompleto, retomar", "erro"
MAX_REFAZER = 2                           # depois de falha, e só com checkpoint novo desde a tentativa anterior
MIN_PARA_REFAZER_S = 30 * 60              # o que tem de sobrar até LIMITE_INTERNO_S
RC_ORDEM = 42                             # a retomada no meio da época não manteve a ordem dos dados
ARQUIVOS_CHECKPOINT = ("adapter_model.safetensors", "optimizer.pt", "scheduler.pt", "rng_state.pth",
                       "trainer_state.json")


class OrdemErrada(RuntimeError):
    pass


def _json(p: Path, obj) -> None:
    """Grava num temporário e troca: uma morte no meio não deixa JSON pela metade."""
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + ".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(json.dumps(obj, ensure_ascii=False, indent=1, default=str))
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, p)


def _ler(p: Path):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def _sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for bloco in iter(lambda: f.read(1 << 22), b""):
            h.update(bloco)
    return h.hexdigest()


def _rodar(cmd: list[str], **kw) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", **kw)


def _agora() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _versoes() -> dict:
    import importlib.metadata as md
    v = {"python": platform.python_version()}
    for pkg in ("unsloth", "unsloth_zoo", "transformers", "trl", "torch", "peft",
                "bitsandbytes", "accelerate", "datasets", "safetensors", "huggingface_hub"):
        try:
            v[pkg] = md.version(pkg)
        except md.PackageNotFoundError:
            v[pkg] = None
    v["imagem_kaggle"] = os.environ.get("KAGGLE_DOCKER_IMAGE") or os.environ.get("KAGGLE_IMAGE")
    return v


# ---------------------------------------------------------------------------
# dataset (conferido ANTES de instalar ou treinar)
# ---------------------------------------------------------------------------

def conferir_marcadores() -> None:
    ruins = [n for n, v, tipo in (("DATASET_SHA256", DATASET_SHA256, str), ("N_TREINO", N_TREINO, int),
                                  ("N_VALIDACAO", N_VALIDACAO, int))
             if not isinstance(v, tipo) or "PREENCHER" in str(v)]
    if ruins:
        raise SystemExit(f"constantes por preencher: {ruins} (preparar_push_r2.py treino) — abortado")


def _arquivo_dataset() -> Path:
    achados = glob.glob(f"{ENTRADA_KAGGLE}/**/treino.jsonl", recursive=True)
    if len(achados) != 1:
        raise SystemExit(f"esperava 1 treino.jsonl em {ENTRADA_KAGGLE}, achei {achados}")
    return Path(achados[0])


def conferir_dataset() -> tuple[list[dict], dict, dict]:
    conferir_marcadores()
    arq = _arquivo_dataset()
    meta = _ler(arq.with_name("meta.json"))
    lido = _sha256(arq)
    conf = {"arquivo": str(arq), "sha256_lido": lido, "sha256_meta": meta.get("treino_sha256"),
            "sha256_config": DATASET_SHA256}
    print(f"[dataset] treino.jsonl {lido} / meta {conf['sha256_meta']} / config {DATASET_SHA256}", flush=True)
    if not (lido == conf["sha256_meta"] == DATASET_SHA256):
        raise SystemExit("treino.jsonl não é o do meta.json e do TREINO_CONFIG_R2 — abortado")
    linhas = [json.loads(l) for l in arq.read_text(encoding="utf-8").split("\n") if l.strip()]
    filmes = {c: set(meta["filmes"][c]) for c in ("treino", "validacao")}
    proibidos = set(meta["filmes"]["proibidos"])
    if filmes["treino"] & filmes["validacao"] or (filmes["treino"] | filmes["validacao"]) & proibidos:
        raise SystemExit("meta.json: filme em treino e validação, ou proibido — abortado")
    for l in linhas:
        c = l.get("conjunto")
        if c not in filmes or l["slug"] not in filmes[c] or l["slug"] in proibidos:
            raise SystemExit(f"{l.get('id')}: filme fora de treino/validação — abortado")
        if l.get("tarefa") not in TAREFAS:
            raise SystemExit(f"{l.get('id')}: tarefa {l.get('tarefa')!r} — abortado")
    if len({l["id"] for l in linhas}) != len(linhas):
        raise SystemExit("id repetido no treino.jsonl — abortado")
    n = {c: sum(l["conjunto"] == c for l in linhas) for c in ("treino", "validacao")}
    if (n["treino"], n["validacao"]) != (N_TREINO, N_VALIDACAO):
        raise SystemExit(f"{n} exemplos (esperados {N_TREINO} + {N_VALIDACAO}) — abortado")
    conf["n"] = n
    conf["n_por_tarefa"] = {c: {t: sum(l["conjunto"] == c and l["tarefa"] == t for l in linhas) for t in TAREFAS}
                            for c in n}
    if not conf["n_por_tarefa"]["validacao"]["sintese"]:
        raise SystemExit("sem exemplo de síntese na validação: não há como escolher a época — abortado")
    return linhas, meta, conf


# ---------------------------------------------------------------------------
# escolha do checkpoint (funções puras)
# ---------------------------------------------------------------------------

def passos_por_epoca(n_treino: int) -> int:
    return math.ceil(n_treino / (HIPER["per_device_train_batch_size"] * HIPER["gradient_accumulation_steps"]))


def curva_de_validacao(log_history: list[dict], ppe: int) -> list[dict]:
    """Uma linha por época COMPLETA. Cada conjunto de validação gera o seu registro no `log_history`; os dois são
    juntados pelo passo. `eval_loss` é a da síntese, a que decide."""
    por: dict[int, dict] = {}
    for h in log_history:
        if not h["step"] or h["step"] % ppe or not (PERDA_QUE_DECIDE in h or PERDA_REGISTRADA in h):
            continue
        x = por.setdefault(h["step"], {"epoca": h["step"] // ppe, "passo": h["step"]})
        if PERDA_QUE_DECIDE in h:
            x["eval_loss"] = h[PERDA_QUE_DECIDE]
        if PERDA_REGISTRADA in h:
            x["eval_loss_condicoes"] = h[PERDA_REGISTRADA]
    return [por[k] for k in sorted(por) if "eval_loss" in por[k]]


def escolher(curva: list[dict]) -> dict:
    """Menor perda na validação da SÍNTESE (arredondada na 4ª casa); empate → menos épocas."""
    return min(curva, key=lambda c: (round(c["eval_loss"], CASAS_EMPATE), c["epoca"]))


# ---------------------------------------------------------------------------
# checkpoints e retomada
# ---------------------------------------------------------------------------

def identidade() -> dict:
    """O que tem de ser igual para um checkpoint poder continuar este treino."""
    return {"dataset_sha256": DATASET_SHA256, "n_treino": N_TREINO, "n_validacao": N_VALIDACAO,
            "hiperparametros": HIPER, "projecoes": PROJECOES, "repo": REPO, "revisao": REVISAO,
            "pacotes": PACOTES_FIXOS}


def _passo(p: Path) -> int:
    return int(p.name.split("-")[1])


def checkpoint_inteiro(p: Path) -> bool:
    if not all((p / n).is_file() and (p / n).stat().st_size for n in ARQUIVOS_CHECKPOINT):
        return False
    try:
        return _ler(p / "trainer_state.json")["global_step"] == _passo(p)
    except (ValueError, KeyError):
        return False


def _checkpoints_em(pasta: Path) -> dict[int, Path]:
    return {_passo(p): p for p in pasta.glob("checkpoint-*") if p.name.split("-")[1].isdigit()}


def podar(pasta: Path, ppe: int, manter: int = MANTER_DE_PASSO) -> list[str]:
    """Apaga os checkpoints de passo mais antigos. Os de época ficam todos."""
    de_passo = sorted(s for s in _checkpoints_em(pasta) if s % ppe)
    fora = de_passo[:-manter] if manter else de_passo
    for s in fora:
        shutil.rmtree(pasta / f"checkpoint-{s}", ignore_errors=True)
    return [f"checkpoint-{s}" for s in fora]


def preparar_retomada(ppe: int, so_epoca: bool = False, pasta: Path | None = None,
                      entrada: str | None = None) -> dict:
    """Junta em `pasta` o que já existe (aqui ou na saída anterior anexada) e diz de onde continuar.

    O maior passo inteiro ganha. Todos os checkpoints de ÉPOCA anteriores vêm junto, porque a época escolhida pode
    ser uma delas. Saída de outro treino (`identidade.json` diferente) aborta."""
    pasta, entrada = pasta or CHECKPOINTS, entrada or ENTRADA_KAGGLE
    pastas = [pasta] + sorted({Path(p).parent for p in glob.glob(f"{entrada}/**/checkpoints/identidade.json",
                                                                  recursive=True)})
    soltos = [p for p in glob.glob(f"{entrada}/**/checkpoint-*", recursive=True)
              if Path(p).is_dir() and Path(p).parent not in pastas]
    if soltos:
        raise SystemExit(f"checkpoint anexado sem identidade.json: {soltos[:3]} — abortado")
    achados: dict[int, Path] = {}
    quebrados = []
    for d in pastas:
        if not (d / "identidade.json").exists():
            continue
        if _ler(d / "identidade.json") != json.loads(json.dumps(identidade())):
            raise SystemExit(f"{d}: checkpoints de outro treino (identidade.json diferente) — abortado")
        for s, p in _checkpoints_em(d).items():
            if checkpoint_inteiro(p):
                achados.setdefault(s, p)
            else:
                quebrados.append(str(p))
    info = {"retomado_de": None, "passo": 0, "origem": None, "so_epoca": so_epoca, "quebrados": quebrados}
    pasta.mkdir(parents=True, exist_ok=True)
    candidatos = [s for s in achados if not (so_epoca and s % ppe)]
    passo = max(candidatos, default=0)
    linhas_ordem: list[str] = []
    if passo:
        epocas = [e * ppe for e in range(1, passo // ppe + 1)]
        faltam = [s for s in epocas if s not in achados]
        if faltam:
            raise SystemExit(f"faltam os checkpoints de época {faltam} para continuar do passo {passo} — abortado")
        info.update({"passo": passo, "origem": str(achados[passo])})
        ordem = achados[passo].parent / "ordem.jsonl"
        for l in ordem.read_text(encoding="utf-8").split("\n") if ordem.exists() else []:
            try:
                if l.strip() and json.loads(l)["passo"] < passo:
                    linhas_ordem.append(l)
            except ValueError:                   # a última linha de uma execução morta pode estar cortada
                continue
        for s in sorted({*epocas, passo}):
            destino = pasta / f"checkpoint-{s}"
            if achados[s] != destino:
                shutil.rmtree(destino, ignore_errors=True)
                shutil.copytree(achados[s], destino)
        info["retomado_de"] = str(pasta / f"checkpoint-{passo}")
    for s in _checkpoints_em(pasta):             # adiante do ponto de retomada, ou quebrado: será refeito
        if s > passo:
            shutil.rmtree(pasta / f"checkpoint-{s}", ignore_errors=True)
    _json(pasta / "identidade.json", identidade())
    (pasta / "ordem.jsonl").write_text("".join(l + "\n" for l in linhas_ordem), encoding="utf-8")
    return info


class Ordem:
    """Registra qual exemplo entrou em cada micropasso e para se um se repetir na mesma época: é a prova de que a
    retomada no meio da época continuou a MESMA permutação (o `accelerate` tem de reaplicar a época ao sampler
    depois de pular os lotes já vistos; não há como testar isso fora do Kaggle)."""

    def __init__(self, arq: Path, ppe: int):
        self.arq, self.ppe, self.vistos = arq, ppe, {}
        for l in arq.read_text(encoding="utf-8").split("\n") if arq.exists() else []:
            if l.strip():
                x = json.loads(l)
                self.vistos.setdefault(x["passo"] // ppe, []).append(x["exemplo"])

    def registrar(self, passo: int, exemplo: str) -> None:
        epoca = self.vistos.setdefault(passo // self.ppe, [])
        if exemplo in epoca:
            raise OrdemErrada(f"passo {passo}: exemplo {exemplo} repetido na mesma época")
        epoca.append(exemplo)
        with open(self.arq, "a", encoding="utf-8") as f:
            f.write(json.dumps({"passo": passo, "exemplo": exemplo}) + "\n")

    def resumo(self, n_treino: int) -> dict:
        por = {e + 1: len(v) for e, v in sorted(self.vistos.items())}
        return {"exemplos_por_epoca": por,
                "completa": list(por.values()) == [n_treino] * HIPER["num_train_epochs"]}


def fabricar_controle(base, ppe: int, prazo: float, pasta: Path, relogio=time.time):
    """Callback: checkpoint extra por passos e parada no prazo. Só liga `should_save` e `should_training_stop`; salvar
    não consome número aleatório nem dado. Entra depois do `DefaultFlowCallback`, que decide avaliação e checkpoint
    no fim da época."""
    class Controle(base):
        interrompido = False

        def on_train_begin(self, args, state, control, **kw):
            if state.max_steps != ppe * HIPER["num_train_epochs"]:
                raise SystemExit(f"{state.max_steps} passos, esperados {ppe * HIPER['num_train_epochs']} — abortado")
            return control

        def on_step_end(self, args, state, control, **kw):
            fim_de_epoca = state.global_step % ppe == 0      # este o Trainer salva, DEPOIS de avaliar
            if not fim_de_epoca and state.global_step % PASSOS_CHECKPOINT == 0:
                control.should_save = True
            if relogio() >= prazo and state.global_step < state.max_steps:
                self.interrompido = True
                control.should_training_stop = True
                if not fim_de_epoca:
                    control.should_save = True
            return control

        def on_epoch_end(self, args, state, control, **kw):
            # o Trainer também chama isto quando para no meio da época: não avalia nem salva de novo
            if self.interrompido and state.global_step % ppe:
                control.should_evaluate = control.should_save = control.should_log = False
            return control

        def on_save(self, args, state, control, **kw):
            podar(pasta, ppe)
            return control
    return Controle()


# ---------------------------------------------------------------------------
# treino (subprocesso)
# ---------------------------------------------------------------------------

def execucoes_anteriores() -> list[dict]:
    """O `log.json` das partes anteriores anexadas, para a história do treino não se perder."""
    fora = []
    for p in sorted(glob.glob(f"{ENTRADA_KAGGLE}/**/{SAIDA.name}/log.json", recursive=True)):
        d = _ler(Path(p))
        fora += d.get("execucoes_anteriores") or []
        fora.append({k: d.get(k) for k in ("estado", "inicio", "fim", "treino_s", "retomada", "passo_final",
                                           "versoes", "gpu", "erro", "perda_inicial", "tentativas_anteriores")})
    return fora


def _rng(torch, np) -> dict:
    import random
    return {"python": random.getstate(), "numpy": np.random.get_state(), "torch": torch.get_rng_state(),
            "cuda": torch.cuda.get_rng_state_all()}


def _repor_rng(torch, np, e: dict) -> None:
    import random
    random.setstate(e["python"])
    np.random.set_state(e["numpy"])
    torch.set_rng_state(e["torch"])
    torch.cuda.set_rng_state_all(e["cuda"])


def avaliar_antes(tr, esperadas: list[str], torch, np) -> dict:
    """Perda nos dois conjuntos ANTES do primeiro passo: se a avaliação quebra, quebra aqui e não depois de horas.

    Não muda o treino. O estado aleatório é reposto (o DataLoader sorteia uma semente ao ser percorrido); a ordem dos
    dados sai de `data_seed` e da época, num sampler que só nasce em `train()`; e `train()` começa com um `TrainerState`
    novo, então estas perdas não entram no `log_history`."""
    estado = _rng(torch, np)
    try:
        m = tr.evaluate()
    finally:
        _repor_rng(torch, np, estado)
    ruins = [k for k in esperadas if not isinstance(m.get(k), float) or not math.isfinite(m[k])]
    if ruins:
        raise SystemExit(f"avaliação inicial sem perda válida em {ruins}: {m} — abortado")
    return {k: m[k] for k in esperadas}


def treinar(so_epoca: bool, inicio: float) -> dict:
    SAIDA.mkdir(parents=True, exist_ok=True)
    log = SAIDA / "log.json"
    linhas, meta, conf = conferir_dataset()
    ppe = passos_por_epoca(N_TREINO)
    reg = {"modelo": NOME, "estado": INCOMPLETO, "inicio": _agora(), "repo": REPO, "revisao_esperada": REVISAO,
           "hiperparametros": HIPER, "projecoes": PROJECOES, "pacotes": PACOTES_FIXOS, "dataset": conf,
           "base": meta.get("base"), "llama_cpp_da_base": meta.get("llama_cpp_commit"), "rascunho": RASCUNHO,
           "passos_por_epoca": ppe, "passos_checkpoint": PASSOS_CHECKPOINT, "limite_interno_s": LIMITE_INTERNO_S,
           "regra_da_epoca": f"menor {PERDA_QUE_DECIDE} ({CASAS_EMPATE} casas); empate: menos épocas"}
    try:
        reg["execucoes_anteriores"] = execucoes_anteriores()
        resumo = RAIZ_SAIDA / "resumo.json"
        reg["tentativas_anteriores"] = _ler(resumo).get("tentativas", []) if resumo.exists() else []
        reg["retomada"] = preparar_retomada(ppe, so_epoca)        # antes do modelo: falha cedo
        _json(log, reg)
        import numpy as np
        import torch
        from datasets import Dataset
        from huggingface_hub import HfApi
        import unsloth  # noqa: F401 — tem de vir antes de transformers/trl
        from unsloth import FastLanguageModel
        from unsloth.chat_templates import get_chat_template, train_on_responses_only
        from transformers import TrainerCallback
        from trl import SFTConfig, SFTTrainer

        reg.update({"gpu": torch.cuda.get_device_name(0) if torch.cuda.is_available() else None,
                    "versoes": _versoes()})
        info = HfApi().model_info(REPO)
        reg["repo_confirmado"] = {"id": info.id, "sha": info.sha}
        if info.sha != REVISAO:
            raise SystemExit(f"{REPO} está em {info.sha}, não em {REVISAO} — abortado")
        t0 = time.time()
        model, tok = FastLanguageModel.from_pretrained(model_name=REPO, max_seq_length=SEQ,
                                                       load_in_4bit=True, dtype=torch.float16)
        reg["carga_s"] = round(time.time() - t0, 1)
        model = FastLanguageModel.get_peft_model(
            model, r=HIPER["r"], lora_alpha=HIPER["lora_alpha"], lora_dropout=HIPER["lora_dropout"],
            bias="none", target_modules=PROJECOES,
            use_gradient_checkpointing=HIPER["use_gradient_checkpointing"], random_state=HIPER["seed"])
        reg["modulos_lora"] = sorted({n.split(".")[-1] for n, m in model.named_modules()
                                      if hasattr(m, "lora_A")})
        if [p for p in PROJECOES if p not in reg["modulos_lora"]]:
            raise SystemExit(f"projeções sem LoRA: {reg['modulos_lora']}")
        tok = get_chat_template(tok, chat_template="qwen3")
        base_tok = getattr(tok, "tokenizer", tok)
        textos, falsos, longos = {}, [], []
        for l in linhas:
            t = base_tok.apply_chat_template(l["messages"], tokenize=False,
                                             add_generation_prompt=False, enable_thinking=False)
            textos[l["id"]] = t.removeprefix("<bos>")
            if textos[l["id"]] != l["chat_esperado"]["qwen"].removeprefix("<bos>"):
                falsos.append(l["id"])
            n_tok = len(base_tok(textos[l["id"]], add_special_tokens=False).input_ids)
            if n_tok > SEQ:
                longos.append((l["id"], n_tok))
        reg["template_confere"] = {"todos": not falsos, "falsos": sorted(falsos)}
        reg["acima_de_max_seq"] = longos
        _json(log, reg)
        if falsos:
            raise SystemExit(f"template_confere falso em {falsos[:5]} — abortado")
        if longos:
            raise SystemExit(f"exemplos acima de {SEQ} tokens: {longos[:5]} — abortado (sem truncar)")

        def conjunto(nome, tarefa=None):
            return Dataset.from_list([{"text": textos[l["id"]]} for l in linhas if l["conjunto"] == nome
                                      and tarefa in (None, l["tarefa"])])
        ds_t = conjunto("treino")
        ds_v = {t: conjunto("validacao", t) for t in TAREFAS if conf["n_por_tarefa"]["validacao"][t]}
        params = SFTConfig.__init__.__code__.co_varnames
        kw = dict(dataset_text_field="text", per_device_train_batch_size=1,
                  per_device_eval_batch_size=1,
                  gradient_accumulation_steps=HIPER["gradient_accumulation_steps"],
                  num_train_epochs=HIPER["num_train_epochs"], learning_rate=HIPER["learning_rate"],
                  lr_scheduler_type=HIPER["lr_scheduler_type"], warmup_ratio=HIPER["warmup_ratio"],
                  logging_steps=1, optim=HIPER["optim"], weight_decay=HIPER["weight_decay"],
                  seed=HIPER["seed"], data_seed=HIPER["seed"], fp16=True, bf16=False,
                  output_dir=str(CHECKPOINTS), report_to="none", save_strategy="epoch",
                  save_total_limit=None, save_only_model=False, packing=False, dataset_num_proc=1)
        kw["eval_strategy" if "eval_strategy" in params else "evaluation_strategy"] = "epoch"
        kw["max_length" if "max_length" in params else "max_seq_length"] = SEQ
        tr = SFTTrainer(model=model, tokenizer=base_tok, train_dataset=ds_t, eval_dataset=ds_v,
                        args=SFTConfig(**kw))
        tr = train_on_responses_only(tr, instruction_part=PARTES[0], response_part=PARTES[1])
        reg["mascara"] = {}
        for nome, ds, n in [("treino", tr.train_dataset, N_TREINO)] \
                + [(f"validacao_{t}", tr.eval_dataset[t], len(ds_v[t])) for t in ds_v]:
            if len(ds) != n or "labels" not in ds.column_names:
                raise SystemExit(f"{nome}: {len(ds)} exemplos depois da máscara (esperados {n}), colunas "
                                 f"{ds.column_names} — abortado")
            ruins = []
            for i in range(n):
                x = ds[i]
                rot = [a for a, y in zip(x["input_ids"], x["labels"]) if y != -100]
                txt = base_tok.decode(rot)
                if not rot or len(rot) == len(x["input_ids"]) or not txt.lstrip().startswith("{") \
                        or "<think>" in txt:
                    ruins.append(i)
                if i == 0:
                    reg["mascara"][nome] = {"n": n, "tokens": len(x["input_ids"]), "treinados": len(rot)}
            if ruins:
                raise SystemExit(f"máscara de {nome} fora do esperado nos exemplos {ruins[:5]}")
        _json(log, reg)

        if not reg["retomada"]["passo"]:
            t0 = time.time()
            reg["perda_inicial"] = avaliar_antes(
                tr, [PERDA_QUE_DECIDE] + [PERDA_REGISTRADA] * ("condicoes" in ds_v), torch, np)
            reg["perda_inicial_s"] = round(time.time() - t0, 1)
            _json(log, reg)

        ordem = Ordem(CHECKPOINTS / "ordem.jsonl", ppe)
        passo_original = tr.training_step

        def training_step(modelo, entradas, *a, **k):              # só observa; o passo é o do Trainer
            ids = entradas["input_ids"][0].tolist()
            ordem.registrar(tr.state.global_step, hashlib.sha256(json.dumps(ids).encode()).hexdigest()[:16])
            return passo_original(modelo, entradas, *a, **k)
        tr.training_step = training_step
        controle = fabricar_controle(TrainerCallback, ppe, inicio + LIMITE_INTERNO_S, CHECKPOINTS)
        tr.add_callback(controle)
        t0 = time.time()
        res = tr.train(resume_from_checkpoint=reg["retomada"]["retomado_de"])
        reg["treino_s"] = round(time.time() - t0, 1)
        reg["train_metrics"] = res.metrics
        reg["passo_final"] = tr.state.global_step
        reg["ordem"] = ordem.resumo(N_TREINO)
        curva = {"treino": [{"passo": h["step"], "epoca": h["epoch"], "loss": h["loss"],
                             "lr": h.get("learning_rate")} for h in tr.state.log_history if "loss" in h],
                 "validacao": curva_de_validacao(tr.state.log_history, ppe)}
        _json(SAIDA / "curva.json", curva)
        reg["curva_validacao"] = curva["validacao"]
        if controle.interrompido:
            print(f"[treino] {INCOMPLETO}: parou no passo {tr.state.global_step} pelo prazo", flush=True)
            return reg
        if len(curva["validacao"]) != HIPER["num_train_epochs"]:
            raise SystemExit(f"perda na validação em {len(curva['validacao'])} épocas, esperadas "
                             f"{HIPER['num_train_epochs']}")
        if not reg["ordem"]["completa"]:       # não derruba 10 h de treino: o preparo da exportação é que recusa
            print(f"[ordem] registro incompleto: {reg['ordem']}", flush=True)
        escolhida = escolher(curva["validacao"])
        reg["escolhida"] = escolhida
        _json(log, reg)

        # ---- carrega o checkpoint escolhido e confere a perda ----
        from peft import set_peft_model_state_dict
        from safetensors.torch import load_file
        ck = CHECKPOINTS / f"checkpoint-{escolhida['passo']}"
        set_peft_model_state_dict(model, load_file(str(ck / "adapter_model.safetensors")))
        reav = tr.evaluate()
        reg["reavaliacao"] = {"checkpoint": ck.name, "eval_loss": reav[PERDA_QUE_DECIDE],
                              "eval_loss_condicoes": reav.get(PERDA_REGISTRADA),
                              "confere": abs(reav[PERDA_QUE_DECIDE] - escolhida["eval_loss"]) <= TOL_REAVALIACAO}
        _json(log, reg)
        if not reg["reavaliacao"]["confere"]:
            raise SystemExit(f"o checkpoint carregado dá {reav[PERDA_QUE_DECIDE]}, a curva diz "
                             f"{escolhida['eval_loss']}")
        ad = SAIDA / "adaptador_escolhido"
        shutil.rmtree(ad, ignore_errors=True)
        model.save_pretrained(str(ad))
        base_tok.save_pretrained(str(ad))
        reg["adaptador"] = [{"nome": p.name, "bytes": p.stat().st_size, "sha256": _sha256(p)}
                            for p in sorted(ad.iterdir()) if p.is_file()]
        reg["estado"] = COMPLETO                 # só aqui: o preparo da exportação exige
        return reg
    except BaseException:
        reg["erro"], reg["estado"] = traceback.format_exc()[-6000:], ERRO
        raise
    finally:
        reg["fim"] = _agora()
        _json(log, reg)


def instalar() -> dict:
    t0 = time.time()
    r = _rodar([sys.executable, "-m", "pip", "install", "-q", "--upgrade", *PACOTES_FIXOS])
    return {"rc": r.returncode, "s": round(time.time() - t0, 1), "pacotes": PACOTES_FIXOS,
            "stderr_fim": (r.stderr or "")[-2000:]}


def _fim(x, n: int) -> str:
    return (x.decode("utf-8", "replace") if isinstance(x, bytes) else x or "")[-n:]


def checkpoint_novo(log: dict, so_epoca: bool) -> int | None:
    """O passo do maior checkpoint inteiro feito nesta tentativa (adiante de onde ela partiu), ou None."""
    partiu = (log.get("retomada") or {}).get("passo")
    if partiu is None:
        return None
    ppe = passos_por_epoca(N_TREINO)
    passos = [s for s, p in _checkpoints_em(CHECKPOINTS).items()
              if s > partiu and not (so_epoca and s % ppe) and checkpoint_inteiro(p)]
    return max(passos, default=None)


def orquestrar() -> None:
    """Nunca levanta depois do dataset conferido: o kernel termina e o Kaggle guarda a saída.

    Refaz em dois casos. `RC_ORDEM`: uma vez, só de checkpoint de época, e daí em diante só deles. Outra falha: até
    `MAX_REFAZER` vezes, se a tentativa deixou checkpoint novo e ainda há tempo; sem checkpoint novo, repetir daria
    no mesmo."""
    inicio = time.time()
    RAIZ_SAIDA.mkdir(parents=True, exist_ok=True)
    _, _, conf = conferir_dataset()                 # antes de instalar ou treinar
    resumo = {"inicio": _agora(), "dataset": conf, "instalacao": instalar(), "tentativas": []}
    _json(RAIZ_SAIDA / "resumo.json", resumo)
    log = SAIDA / "log.json"
    so_epoca, refeitas = False, 0
    while True:
        log.unlink(missing_ok=True)                 # o da tentativa anterior já está em `tentativas`
        t0 = time.time()
        extra = ["--so-epoca"] if so_epoca else []
        try:
            r = _rodar([sys.executable, SCRIPT, "--treinar", "--inicio", str(inicio), *extra],
                       timeout=max(1, LIMITE_DURO_S - (time.time() - inicio)))
            rc, saida = r.returncode, _fim(r.stdout, 4000) + "\n" + _fim(r.stderr, 6000)
        except subprocess.TimeoutExpired as e:
            rc, saida = "timeout", _fim(e.stdout, 4000) + "\n" + _fim(e.stderr, 6000)
        d = _ler(log) if log.exists() else {}
        novo = checkpoint_novo(d, so_epoca)
        t = {"args": extra, "rc": rc, "s": round(time.time() - t0, 1), "estado": d.get("estado"),
             "partiu_do_passo": (d.get("retomada") or {}).get("passo"), "checkpoint_novo": novo,
             "perda_inicial": d.get("perda_inicial"), "erro": d.get("erro"), "saida_fim": saida}
        resumo["tentativas"].append(t)
        if rc == RC_ORDEM and not so_epoca:
            so_epoca, t["decisao"] = True, "refazer do último checkpoint de época"
        elif rc in (0, "timeout", RC_ORDEM):
            t["decisao"] = "encerrar"
        elif novo is None:
            t["decisao"] = "encerrar: falhou sem checkpoint novo"
        elif refeitas >= MAX_REFAZER:
            t["decisao"] = f"encerrar: já refeito {MAX_REFAZER} vezes"
        elif LIMITE_INTERNO_S - (time.time() - inicio) < MIN_PARA_REFAZER_S:
            t["decisao"] = "encerrar: sem tempo"
        else:
            refeitas += 1
            t["decisao"] = f"refazer do passo {novo}"
        print(f"[tentativa {len(resumo['tentativas'])}] rc {rc} · {t['decisao']}", flush=True)
        _json(RAIZ_SAIDA / "resumo.json", resumo)
        if not t["decisao"].startswith("refazer"):
            break
    resumo["rc"] = resumo["tentativas"][-1]["rc"]
    resumo["estado"] = d.get("estado") or INCOMPLETO
    resumo["checkpoints"] = sorted(p.name for p in _checkpoints_em(CHECKPOINTS).values())
    resumo["s"] = round(time.time() - inicio, 1)
    resumo["fim"] = _agora()
    _json(RAIZ_SAIDA / "resumo.json", resumo)
    print(f"[fim] {resumo['estado']} · rc {resumo['rc']} · {resumo['checkpoints']}", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--treinar", action="store_true", help="(subprocesso) treina")
    ap.add_argument("--inicio", type=float, default=None, help="(subprocesso) início do kernel, em segundos")
    ap.add_argument("--so-epoca", action="store_true", help="(subprocesso) retoma só de checkpoint de época")
    a, _ = ap.parse_known_args()
    os.makedirs(RASCUNHO, exist_ok=True)
    os.chdir(RASCUNHO)                              # unsloth_compiled_cache nasce no cwd
    if not a.treinar:
        orquestrar()
        return
    try:
        treinar(a.so_epoca, a.inicio or time.time())
    except OrdemErrada as e:
        print(f"[ordem] {e}", flush=True)
        sys.exit(RC_ORDEM)


if __name__ == "__main__":
    main()
