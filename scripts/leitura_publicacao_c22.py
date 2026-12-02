#!/usr/bin/env python3
"""Documentos de leitura do dono dos filmes do C22 a publicar: bullets + condições, SEM prosa, "publico? S/N".

Lê `execucoes/c22-publicacao-2026-11-30/final/<slug>.json` (o `resultado/<slug>.json` que seria publicado, gravado
por `montar_resultado_c22.py validar`), a saída de produção do C22 (origem de cada bucket) e o resultado do C6.

    leitura_publicacao_c22_c6.md          os 5 do C6: RE-LEITURA de american-sniper/positivas (o fallback trocou o
                                          texto que o dono aprovou no C6) + as condições dos 5 (nunca lidas)
    leitura_publicacao_c22_lote_{1,2,3}.md  os outros 30, 10 por lote (ordem alfabética do slug), bullets + condições
    leitura_publicacao_c22_respostas.csv  filme,publico  (S/N; um por filme)
    leitura_publicacao_c22_fora.json      quem não chegou aos documentos e por quê

Os bullets com `quantidade_pendente` (palavra de quantidade que a guarda e o fallback não resolveram) vêm com a
palavra DESTACADA: `**⟦palavra⟧**` e a marca ⚠. Reprovar o bullet = reprovar o filme nesta rodada (sem edição de texto).

Uso:  venv/bin/python scripts/leitura_publicacao_c22.py
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

from espectro24 import guarda_quantidade as GQ  # noqa: E402
from espectro24 import validacao_escrita as VE  # noqa: E402

OUT = ROOT / "execucoes" / "c22-publicacao-2026-11-30"
FINETUNE = ROOT.parent / "espectro-24-finetune"
DOC_DIR = FINETUNE / "docs" / "arquivo-de-estudos" / "finetune-c22"   # versionados no ramo `finetune`
ARQ_RESPOSTAS = DOC_DIR / "leitura_publicacao_c22_respostas.csv"
ARQ_FORA = DOC_DIR / "leitura_publicacao_c22_fora.json"
BUCKETS = ("negativas", "medianas", "positivas")
ROTULO = {"negativas": "Negativas", "medianas": "Medianas", "positivas": "Positivas"}
LADOS = (("vale_a_pena", "Vale a pena se você…"), ("talvez_evite", "Talvez evite se você…"))


def destacar(texto: str) -> str:
    """A(s) palavra(s) de quantidade que a lista congelada acha no texto, em negrito entre ⟦ ⟧."""
    return GQ._PADRAO.sub(lambda m: f"**⟦{m.group(0)}⟧**", texto)


def marcar_ortografia(texto: str, desconhecidas: set[str], negrito: bool = True) -> str:
    """Palavra desconhecida pelo dicionário pt-BR, em negrito entre ⟪ ⟫ (marcador DIFERENTE do de quantidade, ⟦ ⟧)."""
    if not desconhecidas:
        return texto
    padrao = re.compile(r"(?<![\w])(" + "|".join(re.escape(p) for p in sorted(desconhecidas, key=len, reverse=True)) + r")(?![\w])")
    return padrao.sub(lambda m: f"**⟪{m.group(1)}⟫**" if negrito else f"⟪{m.group(1)}⟫", texto)


def _desconhecidas(doc: dict, corretor, conhecidas: set[str]) -> set[str]:
    if corretor is None:
        return set()
    return {p for o in VE.validar_ortografia(doc, corretor, conhecidas) for p in o["palavras"]}


def bullets(doc: dict, bucket: str, so_pendentes: bool = False, desconhecidas: set[str] = frozenset()) -> list[str]:
    b = next(x for x in doc["buckets"] if x["bucket"] == bucket)
    m = lambda s: marcar_ortografia(s, set(desconhecidas))  # noqa: E731
    out = []
    for t in b["temas"]:
        if so_pendentes and not t.get("quantidade_pendente"):
            continue
        if t.get("quantidade_pendente"):
            out.append(f"- ⚠ **{marcar_ortografia(t['tema'], set(desconhecidas), negrito=False)}** — {destacar(m(t['exemplo_parafraseado']))}  \n"
                       f"  ⚠ **QUANTIDADE RESIDUAL** (a guarda e o fallback não resolveram; reprovar este bullet = o filme não publica)")
        else:
            out.append(f"- **{marcar_ortografia(t['tema'], set(desconhecidas), negrito=False)}** — {m(t['exemplo_parafraseado'])}")
    return out + [""]


def condicoes(doc: dict, desconhecidas: set[str] = frozenset()) -> list[str]:
    c = doc["condicoes"]
    out = []
    for lado, rotulo in LADOS:
        out += [f"**{rotulo}**", ""]
        for x in c.get(lado) or []:
            out.append(f"- {marcar_ortografia(x['texto'], set(desconhecidas))}  `[{x['tema_origem']} · {x.get('rotulo_forca') or '—'}]`")
        out.append("")
    if c.get("sem_condicao_publicavel"):
        out.append("Sem condição publicável: " + "; ".join(
            f"{r.get('tema_origem')} ({r.get('motivo', '?')})" for r in c["sem_condicao_publicavel"]))
        out.append("")
    return out


def film(doc: dict, titulo: str, so_buckets: tuple[str, ...] = BUCKETS, desconhecidas: set[str] = frozenset()) -> list[str]:
    L = [f"## {titulo}  ·  `{doc['slug']}`", ""]
    for b in so_buckets:
        L += [f"**{ROTULO[b]}**", ""] + bullets(doc, b, desconhecidas=desconhecidas)
    L += ["### Condições", ""] + condicoes(doc, desconhecidas) + ["---", ""]
    return L


ARQ_REGUA = ROOT / "docs" / "LEITURA_TRAMA.md"


def _bloco_marcado(nome: str) -> list[str]:
    t = ARQ_REGUA.read_text(encoding="utf-8")
    ini, fim = f"<!-- {nome}:inicio -->", f"<!-- {nome}:fim -->"
    if t.count(ini) != 1 or t.count(fim) != 1 or t.index(ini) > t.index(fim):
        raise ValueError(f"{ARQ_REGUA}: marcadores `{nome}` ausentes ou fora de ordem")
    linhas = t.split(ini, 1)[1].split(fim, 1)[0].strip().splitlines()
    if not linhas:
        raise ValueError(f"{ARQ_REGUA}: bloco `{nome}` vazio")
    return linhas


def regua_de_trama() -> list[str]:
    """A régua de spoiler e a regra do gate (reprova × ressalva), entre os marcadores `regua` e `gate` de
    `docs/LEITURA_TRAMA.md` (fonte única; o cabeçalho de todo documento de leitura vem daqui). Sem os marcadores,
    falha: nunca cai num critério antigo."""
    return _bloco_marcado("regua") + [""] + _bloco_marcado("gate")


def cabecalho(titulo: str) -> list[str]:
    return [f"# Leitura do dono — {titulo}", "",
            f"Responda por filme na coluna `publico` de `{ARQ_RESPOSTAS.name}`:", "",
            "> **publico? S/N (S = bom E sem spoiler de trama)**", "",
            "`S` = você publica o filme como está (bullets e condições). `N` = há algo que impede. "
            "Se hesitar, é `N`. Texto não é editado: `N` tira o filme desta rodada.", "",
            *regua_de_trama(), "",
            "⚠ marca o bullet com palavra de quantidade residual; a palavra aparece como **⟦assim⟧**.", "",
            "**⟪assim⟫** = palavra que o dicionário pt-BR não conhece (ortografia; nomes do filme não entram). "
            "É só um aviso: pode ser anglicismo correto. Defeito de grafia real conta como `N` se você achar que impede.", "",
            "---", ""]


def _bruto(slug: str) -> list[str]:
    p = ROOT / "dados" / "bruto" / slug / "reviews.jsonl"
    with open(p, encoding="utf-8") as fh:        # NÃO `splitlines()`: separa em U+2028 dentro da string JSON
        return [json.loads(l).get("texto", "") for l in fh if l.strip()]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--docs", nargs="*", default=["lote_2", "lote_3"], help="quais documentos regravar (c6, lote_1..3)")
    ap.add_argument("--sem-ortografia", action="store_true")
    a = ap.parse_args()
    DOC_DIR.mkdir(parents=True, exist_ok=True)
    escopo = json.loads((FINETUNE / "finetune/c22/escopo.json").read_text(encoding="utf-8"))
    titulos = {f["slug"]: f"{f['titulo']} ({f['ano']})" for f in escopo["incluidos"]}
    c6 = [r["slug"] for r in json.loads((FINETUNE / "finetune/c22/c6_resultado.json").read_text())["por_filme"]
          if r["publicavel"]]
    final = {s: json.loads(p.read_text(encoding="utf-8")) for s in titulos
             if (p := OUT / "final" / f"{s}.json").exists()}
    valid = {l["slug"]: l for l in json.loads((OUT / "validacao.json").read_text())["filmes"]}
    fora = {s: valid[s]["problemas"] for s in titulos if s not in final}
    producao = {(s, b): json.loads((FINETUNE / f"finetune/c22/producao/{s}__{b}.json").read_text())
                for s in titulos for b in BUCKETS}
    corretor = None if a.sem_ortografia else VE.corretor_pt_br()
    desc = {s: _desconhecidas(d, corretor, VE.conhecidas_do_filme(d["ficha"], _bruto(s))) for s, d in final.items()}

    # a composição dos lotes é a JÁ PUBLICADA no fora.json (o lote 1 foi respondido): só se TIRA quem reprovou
    anterior = json.loads(ARQ_FORA.read_text(encoding="utf-8")) if ARQ_FORA.exists() else None
    if anterior:
        lotes = [[s for s in lote if s in final] for lote in anterior["lotes"]]
        sobra = []
    else:
        candidatos = sorted(s for s in titulos if s not in c6 and s in final)
        lotes = [candidatos[i * 10:(i + 1) * 10] for i in range(3)]
        sobra = candidatos[30:]

    trocados = [(s, b) for s in c6 for b in BUCKETS if producao[(s, b)]["origem"] == "c22_fallback_aceito"]
    if "c6" in a.docs:
        L = cabecalho("os 5 filmes do C6 (primeira publicação)")
        L += ["## RE-LEITURA — bucket que o fallback trocou depois da sua aprovação do C6", ""]
        for s, b in trocados:
            if s in final:
                L += [f"### {titulos[s]} — {ROTULO[b]}", ""] + bullets(final[s], b, desconhecidas=desc[s])
        L += ["---", ""]
        for s in c6:
            if s in final:
                L += [f"## {titulos[s]}  ·  `{s}`", "", "### Condições", ""] + condicoes(final[s], desc[s]) + ["---", ""]
        (DOC_DIR / "leitura_publicacao_c22_c6.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    for n, lote in enumerate(lotes, 1):
        if f"lote_{n}" in a.docs:
            L = cabecalho(f"lote {n} de 3")
            for s in lote:
                L += film(final[s], titulos[s], desconhecidas=desc[s])
            (DOC_DIR / f"leitura_publicacao_c22_lote_{n}.md").write_text("\n".join(L) + "\n", encoding="utf-8")

    if not ARQ_RESPOSTAS.exists():          # as respostas do dono nunca são sobrescritas
        with open(ARQ_RESPOSTAS, "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(["filme", "publico"])
            for s in [x for x in c6 if x in final] + [x for l in lotes for x in l]:
                w.writerow([s, ""])
    residuais = {s: [t["tema"] for b in d["buckets"] for t in b["temas"] if t.get("quantidade_pendente")]
                 for s, d in final.items() if any(t.get("quantidade_pendente") for b in d["buckets"] for t in b["temas"])}
    ARQ_FORA.write_text(json.dumps({"fora": fora, "sobra_sem_lote": sobra, "residuais": residuais,
                                    "c6": c6, "releitura": [f"{s}:{b}" for s, b in trocados],
                                    "lotes": lotes}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({"lotes": [len(x) for x in lotes], "fora": fora, "residuais": residuais,
                      "ortografia_marcadas": {s: sorted(v) for s, v in desc.items() if v and any(s in l for l in lotes[1:])}},
                     ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
