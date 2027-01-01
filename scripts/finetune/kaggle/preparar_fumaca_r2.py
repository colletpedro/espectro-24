"""Teste de fumaça do kernel de treino r2: dados da RODADA 1 (já no Kaggle), 10 + 4 exemplos. Não envia nada.

    a      treino inteiro, sem interrupção
    b      o mesmo, com prazo de 60 s: para no passo 1, no meio da época
    b-p2   continua o `b` (a saída dele anexada)

O que se quer ver: as três execuções terminam, o `b-p2` mantém a ordem dos dados e chega à mesma curva do `a`.
O modelo daqui não serve para nada e não é avaliado. `tarefa` é só um rótulo: todos os exemplos são de síntese."""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import preparar_push_r2 as P  # noqa: E402

R1 = P.RAIZ / "finetune" / "kaggle" / "treino_dataset_qwen3"
DADOS = "espectro24-fumaca-r2-dados"
TROCAS = {"a": {"PASSOS_CHECKPOINT": 2}, "b": {"PASSOS_CHECKPOINT": 2, "LIMITE_INTERNO_S": 60},
          "b-p2": {"PASSOS_CHECKPOINT": 2}}


def dataset(destino: Path) -> dict:
    linhas = [json.loads(l) for l in (R1 / "treino.jsonl").read_text(encoding="utf-8").split("\n") if l.strip()]
    meta = P.ler(R1 / "meta.json")
    treino = [l for l in linhas if l["conjunto"] == "treino"][:10]
    usados = {l["slug"] for l in treino}
    val = [l for l in linhas if l["conjunto"] == "validacao" and l["slug"] not in usados][:4]
    escolhidas = []
    for grupo in (treino, val):
        for i, l in enumerate(grupo):
            escolhidas.append({**l, "id": f"{l['slug']}__{l['bucket']}__fumaca", "tarefa": "condicoes" if i % 4 == 3 else "sintese"})
    destino.mkdir(parents=True)
    (destino / "treino.jsonl").write_text("".join(json.dumps(l, ensure_ascii=False) + "\n" for l in escolhidas), encoding="utf-8")
    sha = P.sha256(destino / "treino.jsonl")
    (destino / "treino.sha256").write_text(f"{sha}  treino.jsonl\n", encoding="utf-8")
    shutil.copy2(R1 / "tensores_base.json", destino / "tensores_base.json")
    novo = {"treino_sha256": sha, "n_treino": len(treino), "n_validacao": len(val), "fumaca": True,
            "base": meta["base"], "llama_cpp_commit": meta.get("llama_cpp_commit"),
            "filmes": {"treino": sorted(usados), "validacao": sorted({l["slug"] for l in val}), "proibidos": []}}
    (destino / "meta.json").write_text(json.dumps(novo, ensure_ascii=False, indent=1), encoding="utf-8")
    (destino / "dataset-metadata.json").write_text(json.dumps(
        {"title": "espectro24 fumaca r2 dados", "id": f"{P.USUARIO}/{DADOS}", "licenses": [{"name": "other"}]}), encoding="utf-8")
    return novo


def main() -> None:
    saida = Path(sys.argv[1]).resolve()
    dataset(saida / "dados")
    for nome, trocas in TROCAS.items():
        pasta = saida / nome
        pasta.mkdir()
        P.preparar_treino(pasta, saida / "dados")
        codigo = (pasta / "treino.py").read_text(encoding="utf-8")
        for k, v in trocas.items():
            codigo = P.trocar(codigo, k, v)
        (pasta / "treino.py").write_text(codigo, encoding="utf-8")
        slug = f"espectro24-fumaca-r2-{nome}"
        P.gravar_metadata(P.KERNEL_TREINO, pasta, P.USUARIO, id=f"{P.USUARIO}/{slug}", title=slug.replace("-", " "),
                          dataset_sources=[f"{P.USUARIO}/{DADOS}"],
                          kernel_sources=[f"{P.USUARIO}/espectro24-fumaca-r2-b"] if nome == "b-p2" else [])
        P.conferir_pronto(pasta)
    print(saida)


if __name__ == "__main__":
    main()
