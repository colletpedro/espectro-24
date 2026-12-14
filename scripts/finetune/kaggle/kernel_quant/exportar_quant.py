"""Rodada 2, teste barato (a): Q4_K_M, Q6_K e Q8_0 do treinado da rodada 1, pelo MESMO caminho.

Só exportação: nada é treinado. O adaptador é o `adaptador_escolhido/` (checkpoint-70) da saída do
kernel `espectro24-finetune-treino-qwen3`, anexada como entrada (`kernel_sources`). O caminho é o do
`treino.py`: base `REPO`@`REVISAO` em 4-bit fp16, `get_peft_model` com os mesmos hiperparâmetros de
LoRA, o estado do adaptador carregado por `set_peft_model_state_dict`, `get_chat_template(qwen3)` e
`save_pretrained_gguf(..., quantization_method=q)` com o llama.cpp no commit FIXO `LLAMA_CPP_COMMIT`
(bloco idêntico ao do `treino.py`; `tests/test_rodada2_testes.py` confere).

Bloco 0 (aborta ANTES de instalar o Unsloth ou carregar o modelo):
- acha exatamente 1 `adaptador_escolhido/` em /kaggle/input e confere o sha256 de cada arquivo
  contra o `log.json` da rodada 1 (`ADAPTADOR_SHA256`, abaixo);
- confere a revisão do repo da base no Hugging Face.

Saída (`/kaggle/working/quant/`): `log.json` (sempre), e para Q6_K e Q8_0 a pasta
`qwen3-8b-treinado-<q>__12288/` com o `.gguf`, o `Modelfile` e o `tensores.json`.
O Q4_K_M é exportado de novo SÓ para conferir a reprodutibilidade do caminho: o sha256 dele vai para
o log (comparado com `GGUF_Q4_RODADA1`) e o arquivo NÃO é copiado (o da rodada 1 já está no
Windows; os 3 juntos passam dos 20 GB de /kaggle/working). Se o Q4_K_M novo não for byte a byte o da
rodada 1, o log marca `q4_reproduz: false` e os outros dois ficam com `mesmo_caminho_provado: false`
(o dono decide se servem; o kernel não esconde).
"""
from __future__ import annotations

import os

SCRIPT = os.path.abspath(__file__)
RASCUNHO = "/tmp/espectro24_quant"
os.environ.setdefault("CUDA_VISIBLE_DEVICES", "0")
os.environ.setdefault("HF_HOME", f"{RASCUNHO}/hf")
os.environ.setdefault("HF_HUB_CACHE", f"{RASCUNHO}/hf/hub")
os.environ.setdefault("TRITON_CACHE_DIR", f"{RASCUNHO}/triton")
os.makedirs(RASCUNHO, exist_ok=True)
os.chdir(RASCUNHO)

import argparse
import glob
import hashlib
import json
import platform
import shutil
import subprocess
import sys
import time
import traceback
from pathlib import Path

NOME = "qwen3-8b-treinado"
SEQ = 12288
RAIZ_SAIDA = Path("/kaggle/working/quant")
LOG = RAIZ_SAIDA / "log.json"
TMP = Path(RASCUNHO)
REPO = "unsloth/Qwen3-8B-unsloth-bnb-4bit"
REVISAO = "62efd7f9d748e394734a7adae2adf96e13a2abc8"
PACOTES_FIXOS = ["unsloth==2026.10.7", "unsloth_zoo==2026.10.7"]
PROJECOES = ["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"]
LORA = {"r": 16, "lora_alpha": 16, "lora_dropout": 0, "seed": 3407}
QUANTS = ["q4_k_m", "q6_k", "q8_0"]
COPIAR = {"q6_k", "q8_0"}
# finetune/kaggle/treino_saida_qwen3/treino/qwen3-8b-treinado__12288/log.json -> adaptador
ADAPTADOR_SHA256 = {
    "adapter_config.json": "1cd24792292fabeca65fca258bc8164b45eabb638d318c6c36e7c4a1cf793789",
    "adapter_model.safetensors": "18e0e68877cc6849a720970d7b350a91d3358f8844e7ae03310b90cbc10036d4",
    "chat_template.jinja": "f2e03cfdf930fb26e7c88ca83abc3a0c1e7c5b1fe68ee43ba81d0c47c8460ceb",
    "tokenizer.json": "476870a1f2fb6f6a2759a6ede2383bf9d5d738f17844563b65c91965b722ae09",
    "tokenizer_config.json": "d1c413325be7b54aff47239f0177e2527ddf1e6af4f50780fba274a66302f8e0",
}
GGUF_Q4_RODADA1 = "e488697e7215f12c35c7fdfe9206a5af4438bfe47512a91a8698ad98cdcd6eac"


def _json(p: Path, obj) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        f.write(json.dumps(obj, ensure_ascii=False, indent=1, default=str))
        f.flush()
        os.fsync(f.fileno())


def _sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for bloco in iter(lambda: f.read(1 << 22), b""):
            h.update(bloco)
    return h.hexdigest()


def _rodar(cmd: list[str], **kw) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", **kw)


def _versoes() -> dict:
    import importlib.metadata as md
    v = {"python": platform.python_version()}
    for pkg in ("unsloth", "unsloth_zoo", "transformers", "torch", "peft", "bitsandbytes",
                "safetensors", "huggingface_hub"):
        try:
            v[pkg] = md.version(pkg)
        except md.PackageNotFoundError:
            v[pkg] = None
    return v


# ---------------------------------------------------------------------------
# bloco 0: adaptador (antes de instalar ou carregar qualquer coisa)
# ---------------------------------------------------------------------------

def achar_adaptador() -> Path:
    achados = sorted({Path(p).parent for p in glob.glob("/kaggle/input/**/adaptador_escolhido/adapter_model.safetensors",
                                                         recursive=True)})
    if len(achados) != 1:
        raise SystemExit(f"esperava 1 adaptador_escolhido/ em /kaggle/input, achei {achados} — "
                         f"anexe a saída do kernel de treino (kernel_sources)")
    return achados[0]


def conferir_adaptador(d: Path) -> dict:
    lidos = {n: (_sha256(d / n) if (d / n).exists() else None) for n in ADAPTADOR_SHA256}
    difere = {n: lidos[n] for n in ADAPTADOR_SHA256 if lidos[n] != ADAPTADOR_SHA256[n]}
    fora = {"pasta": str(d), "sha256_lidos": lidos, "difere": difere, "ok": not difere}
    print(f"[bloco 0] adaptador {d}: {'OK' if not difere else 'DIFERE ' + str(difere)}", flush=True)
    if difere:
        raise SystemExit(f"o adaptador anexado não é o da rodada 1: {difere} — abortado")
    return fora


# >>> llama.cpp fixo — bloco IDÊNTICO em exportar_base.py e treino.py (o teste confere)
# ggml-org/llama.cpp, tag b11985 (commit de 2026-10-29): a base upstream da release
# `b11985-mix-c116c32` da fork unslothai/llama.cpp, a mais nova quando o smoke v4
# rodou (2026-10-30). O kernel compila ESTE commit do código-fonte e aponta o
# Unsloth para ele: quantizador e gguf-py (`UNSLOTH_LLAMA_CPP_PATH`) e conversor
# (`UNSLOTH_LLAMA_CPP_SCRIPTS_DIR`). Com `UNSLOTH_AUTO_INSTALL=0`, se o Unsloth não
# aceitar a pasta, a exportação falha em vez de baixar um pré-compilado.
LLAMA_CPP_URL = "https://github.com/ggml-org/llama.cpp"
LLAMA_CPP_COMMIT = "6d194531e1e5876d5d1a0641ce3ca7dae23f94ad"
LLAMA_CPP_DIR = Path(RASCUNHO) / "llama.cpp"
ALVOS_LLAMA = ["llama-quantize", "llama-gguf-split"]
# do que o `install_llama_cpp` do Unsloth instalaria para o conversor, só o que o
# Qwen3 pode usar, e só se faltar (o gguf vem do gguf-py do checkout; o
# mistral_common é só para modelos Mistral)
DEPS_CONVERSOR = {"sentencepiece": "sentencepiece", "google.protobuf": "protobuf"}


def _tem_modulo(nome: str) -> bool:
    import importlib.util
    try:
        return importlib.util.find_spec(nome) is not None
    except ModuleNotFoundError:
        return False
os.environ["UNSLOTH_LLAMA_CPP_PATH"] = str(LLAMA_CPP_DIR)
os.environ["UNSLOTH_LLAMA_CPP_SCRIPTS_DIR"] = str(LLAMA_CPP_DIR)
os.environ["UNSLOTH_AUTO_INSTALL"] = "0"


def _commit_compilado(d: Path) -> str | None:
    """O commit que o CMake gravou no build-info do llama.cpp compilado."""
    for p in (d / "build").rglob("build-info.cpp"):
        for linha in p.read_text(encoding="utf-8", errors="replace").splitlines():
            if "LLAMA_COMMIT" in linha and '"' in linha:
                return linha.split('"')[1]
    return None


def _confere_commit(d: Path) -> dict:
    head = _rodar(["git", "-C", str(d), "rev-parse", "HEAD"]).stdout.strip()
    curto = _commit_compilado(d)
    q = d / "llama-quantize"
    r = _rodar([str(q), "--help"], timeout=60) if q.exists() else None
    saida = ((r.stdout + r.stderr) if r else "")
    no_binario = q.exists() and (curto or "?").encode() in q.read_bytes()
    fora = {"commit_pedido": LLAMA_CPP_COMMIT, "commit_clonado": head, "commit_compilado": curto,
            "commit_no_binario": no_binario,
            "llama_quantize_sha256": _sha256(q) if q.exists() else None,
            "llama_quantize_versao": next((l for l in saida.splitlines() if l.startswith("version:")), None)}
    fora["ok"] = bool(head == LLAMA_CPP_COMMIT and curto and LLAMA_CPP_COMMIT.startswith(curto)
                      and len(curto) >= 7 and no_binario)
    return fora


def preparar_llama_cpp() -> dict:
    """Clona e compila o llama.cpp em LLAMA_CPP_COMMIT, ANTES de carregar o modelo.
    Aborta se o que compilou não for exatamente esse commit."""
    d = LLAMA_CPP_DIR
    shutil.rmtree(d, ignore_errors=True)
    t0 = time.time()
    passos = [["git", "init", "-q", str(d)],
              ["git", "-C", str(d), "remote", "add", "origin", LLAMA_CPP_URL],
              ["git", "-C", str(d), "fetch", "-q", "--depth", "1", "origin", LLAMA_CPP_COMMIT],
              ["git", "-C", str(d), "checkout", "-q", "--detach", "FETCH_HEAD"],
              ["cmake", "-S", str(d), "-B", str(d / "build"), "-DCMAKE_BUILD_TYPE=Release",
               "-DGGML_CUDA=OFF", "-DLLAMA_OPENSSL=OFF", "-DBUILD_SHARED_LIBS=OFF",
               "-DLLAMA_BUILD_TESTS=OFF", "-DLLAMA_BUILD_EXAMPLES=OFF", "-DLLAMA_BUILD_SERVER=OFF"],
              ["cmake", "--build", str(d / "build"), "--config", "Release", "-j",
               str(os.cpu_count() or 4), "--target", *ALVOS_LLAMA]]
    for p in passos:
        r = _rodar(p, timeout=3600)
        if r.returncode != 0:
            raise SystemExit(f"llama.cpp: `{' '.join(p)}` falhou: {(r.stdout + r.stderr)[-1500:]}")
    for alvo in ALVOS_LLAMA:                       # o Unsloth procura na raiz da pasta
        shutil.copy2(d / "build" / "bin" / alvo, d / alvo)
    faltando = [pip for mod, pip in DEPS_CONVERSOR.items() if not _tem_modulo(mod)]
    if faltando:
        r = _rodar([sys.executable, "-m", "pip", "install", "-q", *faltando])
        if r.returncode != 0:
            raise SystemExit(f"pip install {faltando} falhou: {r.stderr[-1500:]}")
    fora = _confere_commit(d)
    fora.update({"s": round(time.time() - t0, 1), "deps_instaladas": faltando,
                 "cmake": passos[4][5:]})
    print(f"[llama.cpp] {json.dumps(fora, ensure_ascii=False)}", flush=True)
    if not fora["ok"]:
        raise SystemExit(f"llama.cpp compilado não é {LLAMA_CPP_COMMIT}: {fora} — abortado")
    return fora


def conferir_llama_cpp_depois(preparo: dict) -> dict:
    """Depois do `save_pretrained_gguf`: o mesmo checkout, o mesmo binário e nenhum
    llama.cpp baixado pelo Unsloth no lugar padrão."""
    fora = _confere_commit(LLAMA_CPP_DIR)
    padrao = Path.home() / ".unsloth" / "llama.cpp"
    fora["llama_cpp_padrao_do_unsloth_existe"] = padrao.exists()
    fora["mesmo_binario_do_preparo"] = fora["llama_quantize_sha256"] == preparo["llama_quantize_sha256"]
    fora["arvore_alterada"] = _rodar(["git", "-C", str(LLAMA_CPP_DIR), "status", "--porcelain",
                                      "--untracked-files=no"]
                                     ).stdout.splitlines()[:50]
    fora["ok"] = bool(fora["ok"] and fora["mesmo_binario_do_preparo"]
                      and not fora["llama_cpp_padrao_do_unsloth_existe"])
    return fora
# <<< llama.cpp fixo


def llama_cpp() -> dict:
    d = LLAMA_CPP_DIR
    if not d.exists():
        return {"existe": False}
    return {"existe": True,
            "commit": _rodar(["git", "-C", str(d), "rev-parse", "HEAD"]).stdout.strip(),
            "describe": _rodar(["git", "-C", str(d), "describe", "--tags", "--always"]).stdout.strip()}


def tensores_gguf(gguf: Path) -> dict:
    sys.path.insert(0, str(LLAMA_CPP_DIR / "gguf-py"))
    from gguf import GGUFReader
    rd = GGUFReader(str(gguf))
    tens = [{"nome": t.name, "tipo": t.tensor_type.name, "forma": [int(x) for x in t.shape],
             "sha256": hashlib.sha256(t.data.tobytes()).hexdigest()} for t in rd.tensors]
    return {"n_tensores": len(tens), "tensores": tens}


# ---------------------------------------------------------------------------
# exportação
# ---------------------------------------------------------------------------

def exportar() -> dict:
    RAIZ_SAIDA.mkdir(parents=True, exist_ok=True)
    reg = {"modelo": NOME, "repo": REPO, "revisao_esperada": REVISAO, "lora": LORA, "quants": QUANTS,
           "llama_cpp_esperado": LLAMA_CPP_COMMIT, "gguf_q4_rodada1": GGUF_Q4_RODADA1,
           "inicio": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    try:
        reg["adaptador"] = conferir_adaptador(achar_adaptador())          # bloco 0
        _json(LOG, reg)
        reg["llama_cpp_preparo"] = preparar_llama_cpp()
        _json(LOG, reg)
        import torch
        from huggingface_hub import HfApi
        import unsloth  # noqa: F401
        from unsloth import FastLanguageModel
        from unsloth.chat_templates import get_chat_template
        from peft import set_peft_model_state_dict
        from safetensors.torch import load_file

        reg.update({"gpu": torch.cuda.get_device_name(0) if torch.cuda.is_available() else None,
                    "versoes": _versoes()})
        info = HfApi().model_info(REPO)
        reg["repo_confirmado"] = {"id": info.id, "sha": info.sha}
        if info.sha != REVISAO:
            raise SystemExit(f"{REPO} está em {info.sha}, não em {REVISAO} — abortado")
        model, tok = FastLanguageModel.from_pretrained(model_name=REPO, max_seq_length=SEQ,
                                                       load_in_4bit=True, dtype=torch.float16)
        model = FastLanguageModel.get_peft_model(
            model, r=LORA["r"], lora_alpha=LORA["lora_alpha"], lora_dropout=LORA["lora_dropout"],
            bias="none", target_modules=PROJECOES, use_gradient_checkpointing="unsloth",
            random_state=LORA["seed"])
        tok = get_chat_template(tok, chat_template="qwen3")
        sd = load_file(str(Path(reg["adaptador"]["pasta"]) / "adapter_model.safetensors"))
        res = set_peft_model_state_dict(model, sd)
        inesperadas = list(getattr(res, "unexpected_keys", []) or [])
        reg["carga_adaptador"] = {"chaves": len(sd), "inesperadas": inesperadas[:20]}
        if inesperadas:
            raise SystemExit(f"chaves inesperadas no adaptador: {inesperadas[:5]} — abortado")
        _json(LOG, reg)
        reg["exportacoes"] = {}
        for q in QUANTS:
            dst = TMP / NOME / q
            shutil.rmtree(TMP / NOME, ignore_errors=True)
            t0 = time.time()
            model.save_pretrained_gguf(str(dst), tok, quantization_method=q)
            ex = {"tempo_s": round(time.time() - t0, 1),
                  "llama_cpp_depois": conferir_llama_cpp_depois(reg["llama_cpp_preparo"])}
            ggufs = [p for p in (TMP / NOME).rglob("*.gguf") if q.upper() in p.name.upper()]
            if len(ggufs) != 1:
                ex["erro"] = f"esperava 1 GGUF {q.upper()}, achei {[g.name for g in ggufs]}"
                reg["exportacoes"][q] = ex
                shutil.rmtree(TMP / NOME, ignore_errors=True)
                _json(LOG, reg)
                continue
            g = ggufs[0]
            ex.update({"nome": g.name, "bytes": g.stat().st_size, "sha256": _sha256(g)})
            ex["gguf_ok"] = bool(ex["llama_cpp_depois"]["ok"])
            if q == "q4_k_m":
                reg["q4_reproduz"] = ex["sha256"] == GGUF_Q4_RODADA1
            elif ex["gguf_ok"]:
                pasta = RAIZ_SAIDA / f"{NOME}-{q.replace('_', '')}__{SEQ}"
                pasta.mkdir(parents=True, exist_ok=True)
                _json(pasta / "tensores.json", tensores_gguf(g))
                shutil.copy2(g, pasta / g.name)
                mf = next(iter((TMP / NOME).rglob("Modelfile")), None)
                if mf:
                    shutil.copy2(mf, pasta / "Modelfile")
                ex["copiado_sha256"] = _sha256(pasta / g.name)
                ex["pasta"] = str(pasta)
            reg["exportacoes"][q] = ex
            shutil.rmtree(TMP / NOME, ignore_errors=True)   # disco de rascunho: uma exportação por vez
            _json(LOG, reg)
        reg["llama_cpp"] = llama_cpp()
        reg["mesmo_caminho_provado"] = bool(reg.get("q4_reproduz"))
        reg["fim"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        return reg
    except BaseException:
        reg["erro"] = traceback.format_exc()[-6000:]
        raise
    finally:
        _json(LOG, reg)


def instalar() -> dict:
    t0 = time.time()
    r = _rodar([sys.executable, "-m", "pip", "install", "-q", "--upgrade", *PACOTES_FIXOS])
    return {"rc": r.returncode, "s": round(time.time() - t0, 1), "pacotes": PACOTES_FIXOS,
            "stderr_fim": (r.stderr or "")[-2000:]}


def orquestrar() -> None:
    RAIZ_SAIDA.mkdir(parents=True, exist_ok=True)
    resumo = {"inicio": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
              "adaptador": conferir_adaptador(achar_adaptador())}       # bloco 0, antes de instalar
    resumo["instalacao"] = instalar()
    _json(RAIZ_SAIDA / "resumo.json", resumo)
    t0 = time.time()
    try:
        r = _rodar([sys.executable, SCRIPT, "--exportar"], timeout=6 * 3600)
        resumo.update({"rc": r.returncode, "saida_fim": (r.stdout or "")[-4000:] + "\n"
                       + (r.stderr or "")[-6000:]})
    except subprocess.TimeoutExpired:
        resumo["rc"] = "timeout"
    resumo["s"] = round(time.time() - t0, 1)
    resumo["fim"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    _json(RAIZ_SAIDA / "resumo.json", resumo)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--exportar", action="store_true", help="(subprocesso) carrega e exporta")
    a, _ = ap.parse_known_args()
    if a.exportar:
        exportar()
    else:
        orquestrar()


if __name__ == "__main__":
    main()
