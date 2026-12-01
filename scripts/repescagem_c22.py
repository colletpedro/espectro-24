#!/usr/bin/env python3
"""Repescagem do C22: os filmes que o dono reprovou (N) na leitura, o defeito de cada um e o conserto PROPOSTO.

PREPARAÇÃO (nada roda aqui que custe dinheiro ou chame modelo). Rodar só no fim dos 3 lotes.

    listar     grava `docs/arquivo-de-estudos/finetune-c22/repescagem_plano.{json,md}` (ramo `finetune`)
    documento  compara o estado ANTERIOR (`_antes_repescagem/<slug>/`) com o `final/<slug>.json` novo e grava o documento
               de leitura SÓ com o que mudou (bullets e condições), com os mesmos marcadores dos lotes

Regra: nenhuma edição manual de texto. O conserto é sempre REGERAÇÃO:
  * bucket   -> local, no Windows, pela retentativa de produção, com o defeito citado no reforço
                (`c22_fallback.py regerar --defeito "…" <slug>/<bucket>` -> `finetune/c22/repescagem/`), depois, no Mac,
                `montar_resultado_c22.py repescagem <slug>` (rotulagem + condições do filme, Featherless) e `validar`;
  * condição -> Featherless, uma condição (`montar_resultado_c22.py condicao <slug> <TEMA_ID> --problema "…"`).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

import leitura_publicacao_c22 as LP  # noqa: E402

OUT = LP.OUT
DOC_DIR = LP.DOC_DIR
ARQ_PLANO = DOC_DIR / "repescagem_plano.json"

# O que o dono apontou (lote 1) e o conserto proposto. `alvo`: o que é regerado.
DEFEITOS = {
    "1917": {
        "categoria": "script não latino",
        "defeito": "medianas, exemplo de \"Atuações e desenvolvimento de personagens\": o nome de um ator saiu em caracteres chineses "
                   "(\"裘德·洛\" no lugar de \"Jude Law\")",
        "alvo": [{"tipo": "bucket", "bucket": "medianas",
                  "reforco": "um nome de pessoa saiu em caracteres chineses; escreva TODO o texto só com o alfabeto latino e cite "
                             "pessoas pelo nome como aparece nas reviews, sem traduzir nem transliterar para outro alfabeto"}],
    },
    "conclave": {
        "categoria": "condição quebrada",
        "defeito": "`talvez_evite` NEG-D: \"se belos contrastes e boa ambientação não bastam para justificar o ritmo\" "
                   "(frase que não completa \"Talvez evite se você…\")",
        "alvo": [{"tipo": "condicao", "tema_id": "NEG-D",
                  "problema": "A condição anterior não completa a frase \"Talvez evite se você…\": reescreva como verbo no presente, "
                              "3ª pessoa, começando pelo verbo (ex.: \"se incomoda com…\", \"evita…\"), sem sujeito e sem ponto final."}],
    },
    "dallas-buyers-club": {
        "categoria": "spoiler de arco",
        "defeito": "positivas, \"Arco de personagem e desenvolvimento emocional\" (\"se transforma e aprofunda sua empatia\") e "
                   "`vale_a_pena` POS-C; negativas, \"Tomada de poder e narrativa do resgatador branco\" (\"salva a comunidade LGBTQ+\") "
                   "e `talvez_evite` NEG-A",
        "alvo": [{"tipo": "bucket", "bucket": "positivas",
                  "reforco": "o texto anterior revelou o arco do protagonista (o que acontece com ele ao longo do filme); descreva só o "
                             "que as reviews AVALIAM (atuação, tom, ritmo), nunca o que o personagem faz, vira ou conquista"},
                 {"tipo": "bucket", "bucket": "negativas",
                  "reforco": "o texto anterior revelou o desfecho/papel do protagonista (\"salva a comunidade\"); critique a abordagem "
                             "sem dizer o que acontece na história"}],
    },
}
# custo por filme (MEDIDO nos 35 do C22, `custo.json`): rotulagem 0,00094 e condições 0,00147 em média; máx 0,0033 (1917)
CUSTO_FILME_MAX_USD = 0.0033


def saldo_do_teto() -> dict:
    cx = json.loads((OUT / "custo.json").read_text(encoding="utf-8")) if (OUT / "custo.json").exists() else {}
    gasto = (cx.get("sessao") or {}).get("custo_usd", 0.0)
    return {"teto_usd": 0.50, "gasto_usd": gasto, "restante_usd": round(0.50 - gasto, 4)}


def plano() -> dict:
    n_filmes = len(DEFEITOS)
    custo_bucket = sum(1 for d in DEFEITOS.values() if any(a["tipo"] == "bucket" for a in d["alvo"]))
    return {"filmes": DEFEITOS, "teto": saldo_do_teto(),
            "estimativa_featherless_usd": round(n_filmes * CUSTO_FILME_MAX_USD * 3, 4),
            "estimativa_base": f"ESTIMADO: {n_filmes} filmes × US$ {CUSTO_FILME_MAX_USD} (máximo MEDIDO por filme) × 3 "
                               "(uma segunda tentativa e margem); a regeração local de bucket não custa nada",
            "buckets_a_regerar_no_windows": [f"{s}/{a['bucket']}" for s, d in DEFEITOS.items() for a in d["alvo"]
                                             if a["tipo"] == "bucket"],
            "filmes_com_bucket": custo_bucket}


def cmd_snapshot(a) -> None:
    """Guarda o estado de hoje (antes de qualquer conserto) em `_antes_repescagem/<slug>/`; é a base do documento."""
    import shutil
    for s in DEFEITOS:
        ant = OUT / "_antes_repescagem" / s
        if ant.exists():
            print(s, "já tem snapshot")
            continue
        ant.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(OUT / s, ant)
        if (OUT / "final" / f"{s}.json").exists():
            shutil.copy(OUT / "final" / f"{s}.json", ant / "final.json")
        print(s, "snapshot gravado")


def cmd_listar(a) -> None:
    p = plano()
    DOC_DIR.mkdir(parents=True, exist_ok=True)
    ARQ_PLANO.write_text(json.dumps(p, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    L = ["# Repescagem do C22 — plano (NADA rodou)", "",
         "Nenhuma edição manual de texto. Rodar só no fim dos 3 lotes. Etiquetas: MEDIDO / ESTIMADO / PROPOSTO.", "",
         f"Teto restante do livro-caixa: US$ {p['teto']['restante_usd']} de {p['teto']['teto_usd']} (MEDIDO). "
         f"Custo do Featherless na repescagem: **ESTIMADO ≤ US$ {p['estimativa_featherless_usd']}**.", ""]
    for s, d in DEFEITOS.items():
        L += [f"## {s}  ·  {d['categoria']}", "", f"- **Defeito:** {d['defeito']}", "- **Conserto PROPOSTO:**"]
        for a in d["alvo"]:
            if a["tipo"] == "bucket":
                L += [f"  - bucket `{a['bucket']}` regerado **no Windows** (retentativa de produção, defeito no reforço):",
                      f"    `python scripts/finetune/c22_fallback.py regerar --defeito \"{a['reforco']}\" {s}/{a['bucket']}`"]
            else:
                L += [f"  - condição `{a['tema_id']}` regerada **no Featherless** (retry direcionado):",
                      f"    `venv/bin/python scripts/montar_resultado_c22.py condicao {s} {a['tema_id']} --problema \"{a['problema']}\"`"]
        if any(a["tipo"] == "bucket" for a in d["alvo"]):
            L += [f"  - depois (Mac): `montar_resultado_c22.py repescagem {s}` (rotulagem + condições novas) e `validar`."]
        L += [""]
    L += ["Documento de leitura só com o que mudou: `repescagem_c22.py documento`."]
    (DOC_DIR / "repescagem_plano.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print(json.dumps({"filmes": list(DEFEITOS), "teto": p["teto"], "estimativa_usd": p["estimativa_featherless_usd"],
                      "buckets_a_regerar_no_windows": p["buckets_a_regerar_no_windows"]}, ensure_ascii=False, indent=1))


# ----------------------------------------------------------------------------------------------- documento

def diferencas(antes: dict, depois: dict) -> dict:
    """O que mudou entre dois documentos finais: `{bucket: [temas novos ou com exemplo mudado]}` e as condições novas.
    Item igual nos dois não aparece."""
    out: dict = {"buckets": {}, "condicoes": {}}
    for b in depois["buckets"]:
        ant = next((x for x in antes["buckets"] if x["bucket"] == b["bucket"]), {"temas": []})
        velhos = {t["tema"]: t["exemplo_parafraseado"] for t in ant["temas"]}
        novos = [t for t in b["temas"] if velhos.get(t["tema"]) != t["exemplo_parafraseado"]]
        if novos:
            out["buckets"][b["bucket"]] = novos
    for lado, _ in LP.LADOS:
        velhas = {c["texto"] for c in (antes.get("condicoes") or {}).get(lado, [])}
        novas = [c for c in (depois.get("condicoes") or {}).get(lado, []) if c["texto"] not in velhas]
        if novas:
            out["condicoes"][lado] = novas
    return out


def documento_do_filme(titulo: str, slug: str, dif: dict, depois: dict, desconhecidas: set[str]) -> list[str]:
    L = [f"## {titulo}  ·  `{slug}`", ""]
    m = lambda s: LP.marcar_ortografia(s, desconhecidas)  # noqa: E731
    for b, temas in dif["buckets"].items():
        L += [f"**{LP.ROTULO[b]}** (só o que mudou)", ""]
        for t in temas:
            marca = "⚠ " if t.get("quantidade_pendente") else ""
            L.append(f"- {marca}**{LP.marcar_ortografia(t['tema'], desconhecidas, negrito=False)}** — {LP.destacar(m(t['exemplo_parafraseado']))}")
        L.append("")
    if dif["condicoes"]:
        L += ["**Condições** (só as que mudaram)", ""]
        for lado, rotulo in LP.LADOS:
            for c in dif["condicoes"].get(lado, []):
                L.append(f"- {rotulo} {m(c['texto'])}  `[{c['tema_origem']}]`")
        L.append("")
    return L + ["---", ""]


def cmd_documento(a) -> None:
    from espectro24 import validacao_escrita as VE
    corretor = VE.corretor_pt_br()
    titulos = {f["slug"]: f"{f['titulo']} ({f['ano']})" for f in json.loads(
        (LP.FINETUNE / "finetune/c22/escopo.json").read_text(encoding="utf-8"))["incluidos"]}
    L = LP.cabecalho("repescagem (só o que mudou)")
    sem_mudanca = []
    for s in DEFEITOS:
        ant_p, novo_p = OUT / "_antes_repescagem" / s / "final.json", OUT / "final" / f"{s}.json"
        if not (novo_p.exists()):
            sem_mudanca.append(f"{s}: sem `final/` novo (reprovou nos validadores ou ainda não rodou)")
            continue
        if ant_p.exists():
            antes = json.loads(ant_p.read_text(encoding="utf-8"))
        else:        # filme que não chegou a ter `final/` (1917): o anterior é o bullets.json + condições arquivados
            base = OUT / "_antes_repescagem" / s
            antes = json.loads((base / "bullets.json").read_text(encoding="utf-8"))
            cp = base / "condicoes" / "condicoes_publicaveis.json"
            antes["condicoes"] = json.loads(cp.read_text(encoding="utf-8")) if cp.exists() else {}
        depois = json.loads(novo_p.read_text(encoding="utf-8"))
        dif = diferencas(antes, depois)
        desc = {p for o in VE.validar_ortografia(depois, corretor, VE.conhecidas_do_filme(depois["ficha"], LP._bruto(s)))
                for p in o["palavras"]}
        L += documento_do_filme(titulos[s], s, dif, depois, desc)
    if sem_mudanca:
        L += ["## Sem documento", ""] + [f"- {x}" for x in sem_mudanca] + [""]
    (DOC_DIR / "leitura_publicacao_c22_repescagem.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print("gravado", DOC_DIR / "leitura_publicacao_c22_repescagem.md", sem_mudanca)


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("listar").set_defaults(fn=cmd_listar)
    sub.add_parser("snapshot").set_defaults(fn=cmd_snapshot)
    sub.add_parser("documento").set_defaults(fn=cmd_documento)
    a = ap.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
