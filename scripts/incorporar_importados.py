"""Incorpora à árvore de trabalho filmes IMPORTADOS à mão e já gerados por `importacao_ponta_a_ponta.py`
(nada é commitado, nada é publicado).

    python scripts/incorporar_importados.py --out execucoes/lote-2026-11-29 [--dry-run] SLUG [SLUG ...]

Para cada slug (que NÃO pode ter linhas no consenso nem `resultado/<slug>.json`):
  1. acrescenta as linhas do filme a `resultado/votacao-3/consenso.jsonl` e `consenso_verificado.jsonl`
     (a guarda C14.8 exige que a amostra analisada seja a classificada) e registra sha256 e n_linhas em
     `verificador_manifesto.json` (chave `incorporacao_importacao_<nome da pasta>`);
  2. grava `resultado/<slug>.json` = o documento gerado + as condições PUBLICÁVEIS (R13).
Com `--so-resultado` (slug JÁ incorporado, p.ex. depois de `regenerar_item.py`): só regrava
`resultado/<slug>.json` a partir da pasta de execução, conferindo que as linhas dos dois consensos
batem byte a byte com as da classificação da execução.
É a mesma incorporação que `aplicar_regeneracao_r2.py --incluir-novos` fez para boogie-nights e
primetime-2026. Os filmes continuam FORA de `dados/publicados.json`.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RAIZ / "src"), str(RAIZ / "scripts")]

import aplicar_regeneracao_r2 as A  # noqa: E402


def incorporar(out: Path, slugs: list[str], dry_run: bool) -> dict:
    from espectro24 import eixos as E
    from espectro24 import pipeline as P

    A.OUT = out
    votacao = A.VOTACAO
    docs = {s: A.montar_documento(s) for s in slugs}
    for s in slugs:
        assert not (RAIZ / "resultado" / f"{s}.json").exists(), f"{s}: já tem resultado/{s}.json"
        cons_novo = out / s / "classificacao" / "consenso_verificado.jsonl"
        am = P.ids_analisados_do_bruto(s)
        E.checar_amostra_classificada(E.carregar_classificacao(cons_novo)[s], am)
    rel = {"slugs": slugs, "dry_run": dry_run, "filmes": {}}
    atuais_por_arq = {n: A.linhas(votacao / n) for n in ("consenso.jsonl", "consenso_verificado.jsonl")}
    for n, atuais in atuais_por_arq.items():
        presentes = {l["slug"] for l in atuais} & set(slugs)
        assert not presentes, f"{n}: já tem linhas de {sorted(presentes)}"
    if dry_run:
        return rel
    manifesto_p = votacao / "verificador_manifesto.json"
    manifesto = A.ler(manifesto_p)
    inc = {"descricao": (f"Filmes importados à mão ({out.name}), classificados por filme com DeepSeek-V4.1-Flash-1017 "
                         "via Featherless (3 passadas + verificador); linhas ACRESCENTADAS aos dois consensos."),
           "filmes": []}
    for n, atuais in atuais_por_arq.items():
        novas = {s: A.linhas(out / s / "classificacao" / n) for s in slugs}
        saida = atuais + [l for s in slugs for l in novas[s]]
        (votacao / n).write_text("".join(json.dumps(l, ensure_ascii=False) + "\n" for l in saida), encoding="utf-8")
        for s in slugs:
            rel["filmes"].setdefault(s, {})[n] = len(novas[s])
            if n == "consenso_verificado.jsonl":
                inc["filmes"].append({
                    "origem": "importacao_manual", "slug": s,
                    "consenso": str((out / s / "classificacao" / "consenso.jsonl").relative_to(RAIZ)),
                    "consenso_sha256": A.sha(out / s / "classificacao" / "consenso.jsonl"),
                    "consenso_verificado": str((out / s / "classificacao" / n).relative_to(RAIZ)),
                    "consenso_verificado_sha256": A.sha(out / s / "classificacao" / n),
                    "n_linhas": len(novas[s]), "n_removidas": 0})
        if n == "consenso_verificado.jsonl":
            manifesto["fonte_n_linhas"] = len(saida)
    manifesto[f"incorporacao_importacao_{out.name}"] = inc
    manifesto_p.write_text(json.dumps(manifesto, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    for s in slugs:
        (RAIZ / "resultado" / f"{s}.json").write_text(
            json.dumps(docs[s], ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return rel


def regravar_resultado(out: Path, slugs: list[str], dry_run: bool) -> dict:
    """Refaz `resultado/<slug>.json` de filmes já incorporados (os consensos NÃO são tocados)."""
    A.OUT = out
    rel = {"slugs": slugs, "dry_run": dry_run, "filmes": {}}
    for s in slugs:
        for n in ("consenso.jsonl", "consenso_verificado.jsonl"):
            no_consenso = [l for l in A.linhas(A.VOTACAO / n) if l["slug"] == s]
            da_execucao = A.linhas(out / s / "classificacao" / n)
            assert no_consenso and no_consenso == da_execucao, f"{s}: {n} não bate com a execução"
        doc = A.montar_documento(s)
        rel["filmes"][s] = {"escrito": not dry_run}
        if not dry_run:
            (RAIZ / "resultado" / f"{s}.json").write_text(
                json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return rel


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--so-resultado", action="store_true", help="slug já incorporado: só regrava resultado/<slug>.json")
    ap.add_argument("slugs", nargs="+")
    a = ap.parse_args()
    out = Path(a.out) if Path(a.out).is_absolute() else RAIZ / a.out
    f = regravar_resultado if a.so_resultado else incorporar
    print(json.dumps(f(out, a.slugs, a.dry_run), ensure_ascii=False, indent=2))
