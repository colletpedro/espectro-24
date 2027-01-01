"""Gera, FORA do versionado, as pastas prontas para o push da rodada 2. Não envia nada e não altera os kernels do git.

    dataset                                   o dataset r2 com o usuário no `dataset-metadata.json`
    treino                                    preenche sha256 e contagens do `meta.json` em `kernel_treino_r2/`
    treino --parte 2 --continuar-de <log>     continuação: outro kernel (`-p2`), com a saída da parte 1 anexada
    exportar --log <log> [--parte 2]          Q4 + Q6 do adaptador do `log.json` COMPLETO do treino r2

Cada pasta é conferida no fim: nenhum `PREENCHER` ou `USUARIO`, código que compila, constantes certas.
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
import re
import shutil
import sys
import tempfile
from pathlib import Path

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parents[2]
KERNEL_TREINO = AQUI / "kernel_treino_r2"
KERNEL_QUANT = AQUI / "kernel_quant_r2"
DATASET = RAIZ / "finetune" / "kaggle" / "treino_dataset_r2"
USUARIO = "pedrocollet1"
NOME = "qwen3-8b-treinado-r2"
SLUG_TREINO = "espectro24-finetune-treino-r2-qwen3"
ARQS_DATASET = ("treino.jsonl", "treino.sha256", "meta.json", "tensores_base.json", "dataset-metadata.json")
# os do `kernel_quant_r2`: o README.md é regravado pelo peft e não entra na conta
ARQS_ADAPTADOR = ("adapter_config.json", "adapter_model.safetensors", "chat_template.jinja", "tokenizer.json",
                  "tokenizer_config.json")
MARCADORES = ("PREENCHER", "USUARIO")
HEX64 = re.compile(r"[0-9a-f]{64}")


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for bloco in iter(lambda: f.read(1 << 20), b""):
            h.update(bloco)
    return h.hexdigest()


def ler(p: Path):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def constante(codigo: str, nome: str):
    """O valor literal de uma constante do módulo."""
    return ast.literal_eval(_atribuicao(codigo, nome).value)


def _atribuicao(codigo: str, nome: str) -> ast.Assign:
    achadas = [no for no in ast.parse(codigo).body if isinstance(no, ast.Assign)
               and [getattr(t, "id", None) for t in no.targets] == [nome]]
    if len(achadas) != 1:
        raise SystemExit(f"{len(achadas)} atribuições de {nome}, esperada 1")
    return achadas[0]


def trocar(codigo: str, nome: str, valor) -> str:
    """Troca só a atribuição `nome = ...` do topo do módulo."""
    no = _atribuicao(codigo, nome)
    linhas = codigo.splitlines(keepends=True)
    linhas[no.lineno - 1:no.end_lineno] = [f"{nome} = {valor!r}\n"]
    return "".join(linhas)


def conferir_pronto(pasta: Path) -> None:
    """Recusa pasta com marcador por preencher. É a última conferência antes de qualquer push."""
    for p in sorted(pasta.iterdir()):
        if p.name in ("treino.jsonl", "tensores_base.json") or p.suffix not in (".py", ".json"):
            continue
        t = p.read_text(encoding="utf-8")
        if p.suffix == ".py":                       # o código cita o marcador para recusá-lo; valem as constantes
            compile(t, str(p), "exec")
            t = "\n".join(ast.unparse(no) for no in ast.parse(t).body if isinstance(no, ast.Assign))
        achados = [m for m in MARCADORES if m in t]
        if achados:
            raise SystemExit(f"{p}: marcador por preencher {achados} — não enviar")


def conferir_dataset(pasta: Path) -> dict:
    """O `meta.json`, conferido contra o `treino.jsonl`."""
    faltam = [n for n in ARQS_DATASET if not (pasta / n).is_file()]
    if faltam:
        raise SystemExit(f"{pasta}: faltam {faltam}")
    meta, sha = ler(pasta / "meta.json"), sha256(pasta / "treino.jsonl")
    if not meta["treino_sha256"] == sha == (pasta / "treino.sha256").read_text(encoding="utf-8").split()[0]:
        raise SystemExit("treino.jsonl não bate com meta.json e treino.sha256")
    conj = [json.loads(l)["conjunto"] for l in (pasta / "treino.jsonl").read_text(encoding="utf-8").split("\n") if l.strip()]
    n = (conj.count("treino"), conj.count("validacao"))
    if n != (meta["n_treino"], meta["n_validacao"]) or sum(n) != len(conj) or not all(n):
        raise SystemExit(f"contagens do meta.json não batem com o treino.jsonl: {n}")
    if sha256(pasta / "tensores_base.json") != meta["base"]["tensores_sha256"]:
        raise SystemExit("tensores_base.json não é o do meta.json")
    return meta


def sufixo(parte: int) -> str:
    if parte < 1:
        raise SystemExit("--parte começa em 1")
    return "" if parte == 1 else f"-p{parte}"


def gravar_metadata(origem: Path, destino: Path, usuario: str, **trocas) -> None:
    m = json.loads((origem / "kernel-metadata.json").read_text(encoding="utf-8").replace("USUARIO", usuario))
    m.update(trocas)
    (destino / "kernel-metadata.json").write_text(json.dumps(m, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def preparar_dataset(destino: Path, dataset: Path = DATASET, usuario: str = USUARIO) -> None:
    conferir_dataset(dataset)
    for n in ARQS_DATASET:
        shutil.copy2(dataset / n, destino / n)
    arq = destino / "dataset-metadata.json"
    arq.write_text(arq.read_text(encoding="utf-8").replace("USUARIO", usuario), encoding="utf-8")
    conferir_pronto(destino)


def preparar_treino(destino: Path, dataset: Path = DATASET, usuario: str = USUARIO, parte: int = 1,
                    continuar_de: Path | None = None) -> None:
    meta = conferir_dataset(dataset)
    codigo = (KERNEL_TREINO / "treino.py").read_text(encoding="utf-8")
    for nome, valor in (("DATASET_SHA256", meta["treino_sha256"]), ("N_TREINO", meta["n_treino"]),
                        ("N_VALIDACAO", meta["n_validacao"])):
        codigo = trocar(codigo, nome, valor)
    trocas = {}
    if (parte > 1) != (continuar_de is not None):
        raise SystemExit("continuação pede os dois: --parte 2 (ou mais) e --continuar-de <log.json da parte anterior>")
    if continuar_de:
        log = ler(continuar_de)
        if log.get("estado") == "completo":
            raise SystemExit("o treino anterior está completo: nada a continuar")
        if log["dataset"]["sha256_lido"] != meta["treino_sha256"] \
                or log["hiperparametros"] != json.loads(json.dumps(_hiper(codigo))):
            raise SystemExit("o treino anterior é de outro dataset ou de outra configuração")
        slug = SLUG_TREINO + sufixo(parte)
        # kernel novo, e não outra versão do mesmo: assim a saída da parte anterior fica anexada e intacta
        trocas = {"id": f"{usuario}/{slug}", "title": slug.replace("-", " "),
                  "kernel_sources": [f"{usuario}/{SLUG_TREINO}{sufixo(parte - 1)}"]}
    (destino / "treino.py").write_text(codigo, encoding="utf-8")
    gravar_metadata(KERNEL_TREINO, destino, usuario, **trocas)
    conferir_pronto(destino)


def _hiper(codigo: str) -> dict:
    no = _atribuicao(codigo, "HIPER").value
    return {ast.literal_eval(k): constante(codigo, v.id) if isinstance(v, ast.Name) else ast.literal_eval(v)
            for k, v in zip(no.keys, no.values)}


def conferir_log_do_treino(log: dict, treino: str, quant: str, sha_dataset: str | None) -> dict[str, str]:
    """sha256 dos arquivos do adaptador. Recusa log incompleto ou que não case com os dois kernels."""
    ruins = []
    if log.get("estado") != "completo" or log.get("erro"):
        ruins.append(f"estado {log.get('estado')!r}")
    if not (log.get("reavaliacao") or {}).get("confere"):
        ruins.append("reavaliação da época escolhida não confere")
    if not (log.get("ordem") or {}).get("completa"):
        ruins.append("o registro não prova que cada época viu cada exemplo uma vez")
    if log.get("modelo") != NOME:
        ruins.append(f"modelo {log.get('modelo')!r}")
    if sha_dataset is not None and (log.get("dataset") or {}).get("sha256_lido") != sha_dataset:
        ruins.append("dataset diferente do montado")
    h = log.get("hiperparametros") or {}
    if h != json.loads(json.dumps(_hiper(treino))):
        ruins.append("hiperparâmetros diferentes dos do kernel de treino")
    lora = constante(quant, "LORA")
    if {k: h.get(k) for k in lora} != lora or h.get("max_seq_length") != constante(quant, "SEQ") \
            or log.get("projecoes") != constante(quant, "PROJECOES") or log.get("pacotes") != constante(quant, "PACOTES_FIXOS"):
        ruins.append("LoRA, comprimento, projeções ou pacotes diferentes dos do kernel de exportação")
    if (log.get("repo_confirmado") or {}) != {"id": constante(quant, "REPO"), "sha": constante(quant, "REVISAO")}:
        ruins.append("repositório ou revisão da base diferente")
    if log.get("llama_cpp_da_base") != constante(quant, "LLAMA_CPP_COMMIT"):
        ruins.append("llama.cpp da base não é o do kernel de exportação")
    shas = {x["nome"]: x["sha256"] for x in log.get("adaptador") or []}
    faltam = [n for n in ARQS_ADAPTADOR if not HEX64.fullmatch(shas.get(n) or "")]
    if faltam:
        ruins.append(f"adaptador sem sha256 de {faltam}")
    elif shas["adapter_model.safetensors"] == constante(quant, "ADAPTADOR_SHA256")["adapter_model.safetensors"]:
        ruins.append("é o adaptador da rodada 1")
    if ruins:
        raise SystemExit("log do treino r2 recusado: " + "; ".join(ruins))
    return {n: shas[n] for n in ARQS_ADAPTADOR}


def preparar_exportar(destino: Path, log: Path, usuario: str = USUARIO, parte: int = 1,
                      dataset: Path | None = DATASET) -> None:
    treino = (KERNEL_TREINO / "treino.py").read_text(encoding="utf-8")
    quant = (KERNEL_QUANT / "exportar_quant.py").read_text(encoding="utf-8")
    shas = conferir_log_do_treino(ler(log), treino, quant,
                                  conferir_dataset(dataset)["treino_sha256"] if dataset else None)
    codigo = trocar(trocar(quant, "NOME", NOME), "ADAPTADOR_SHA256", shas)
    # só informativa no kernel (`q4_igual_ao_da_rodada1`): o Q4 deste adaptador não tem com o que ser comparado
    codigo = trocar(codigo, "GGUF_Q4_RODADA1", None)
    velha = "o adaptador anexado não é o da rodada 1"
    if codigo.count(velha) != 1:
        raise SystemExit("a mensagem de aborto do kernel de exportação mudou: confira o preparo")
    codigo = codigo.replace(velha, "o adaptador anexado não é o do log do treino r2")
    (destino / "exportar_quant.py").write_text(codigo, encoding="utf-8")
    gravar_metadata(KERNEL_QUANT, destino, usuario, kernel_sources=[f"{usuario}/{SLUG_TREINO}{sufixo(parte)}"])
    conferir_pronto(destino)


def pasta_de_saida(saida: Path | None, cmd: str) -> Path:
    if saida is None:
        return Path(tempfile.mkdtemp(prefix=f"espectro24_r2_{cmd}_"))
    saida = saida.resolve()
    if saida == AQUI or AQUI in saida.parents:
        raise SystemExit("a saída não pode ficar na pasta dos kernels versionados")
    if saida.exists() and any(saida.iterdir()):
        raise SystemExit(f"{saida} não está vazia")
    saida.mkdir(parents=True, exist_ok=True)
    return saida


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for nome in ("dataset", "treino", "exportar"):
        s = sub.add_parser(nome)
        s.add_argument("--dataset", type=Path, default=DATASET)
        s.add_argument("--usuario", default=USUARIO)
        s.add_argument("--saida", type=Path, default=None, help="pasta vazia; sem ela, uma temporária")
        if nome != "dataset":
            s.add_argument("--parte", type=int, default=1, help="treino: a que vai rodar; exportar: a que terminou")
        if nome == "treino":
            s.add_argument("--continuar-de", type=Path, default=None, help="log.json da parte anterior")
        if nome == "exportar":
            s.add_argument("--log", type=Path, required=True, help="log.json do treino r2 completo")
    a = ap.parse_args(argv)
    destino = pasta_de_saida(a.saida, a.cmd)
    if a.cmd == "dataset":
        preparar_dataset(destino, a.dataset, a.usuario)
    elif a.cmd == "treino":
        preparar_treino(destino, a.dataset, a.usuario, a.parte, a.continuar_de)
    else:
        preparar_exportar(destino, a.log, a.usuario, a.parte, a.dataset)
    print(f"pronto para push (nada foi enviado): {destino}")
    for p in sorted(destino.iterdir()):
        print(f"  {p.name}  {sha256(p)}")


if __name__ == "__main__":
    sys.exit(main())
