#!/usr/bin/env python3
"""Documentos de leitura do dono da rodada do C22 com a síntese pela API (`c22_api.py`): bullets + condições, SEM prosa.

Os documentos da versão LOCAL (`leitura_publicacao_c22_lote_{2,3}.md`) ficam como diagnóstico e o dono não os lê.
Estes têm nomes distintos (`leitura_api_c22_*`) e um CSV de respostas por documento:

    leitura_api_c22_repescagem.md   1917 e dallas-buyers-club (síntese nova pela API) + conclave (só a condição NEG-D)
    leitura_api_c22_lote_2.md       os 10 do lote 2, síntese pela API
    leitura_api_c22_lote_3.md       os 10 do lote 3, síntese pela API (sem os do lote 4)
    leitura_api_c22_lote_4.md       moneyball, scarface-1983, the-dark-knight: bloqueados pelo eixo `livre` e liberados
                                    pela regra de 2026-12-01 (condição em eixo `livre` é retirada); mostra as retiradas
    leitura_api_c22_<doc>_respostas.csv   filme,publico,ressalva  (S/N; ressalva opcional; nunca sobrescrito)
    leitura_api_c22_fora.json       quem não chegou aos documentos e por quê

Destaques: palavra de quantidade **⟦assim⟧** (em todo bullet; ⚠ quando a guarda e o fallback não a resolveram) e
palavra que o dicionário pt-BR não conhece **⟪assim⟫** (nomes do filme não entram).

Uso:  venv/bin/python scripts/leitura_api_c22.py
"""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

import c22_api as A  # noqa: E402
import leitura_publicacao_c22 as L  # noqa: E402
from espectro24 import guarda_quantidade as GQ  # noqa: E402
from espectro24 import validacao_escrita as VE  # noqa: E402

DOC_DIR = L.DOC_DIR
PREFIXO = "leitura_api_c22"
LOTE_4 = ("moneyball", "scarface-1983", "the-dark-knight")
MOTIVO = {"eixo_livre": "tema no eixo `livre` (regra de 2026-12-01)", "r13_expectativa": "R13: tema no eixo `expectativa`"}
DEFEITO_ANTERIOR = {
    "1917": "síntese local: nome de ator em caracteres chineses (medianas). Agora: síntese NOVA pela API.",
    "dallas-buyers-club": ("síntese local: spoiler de arco (positivas e negativas, POS-C, NEG-A). Agora: síntese NOVA pela API. "
                           "Atenção (MEDIDO, leitura minha): a versão da API volta a descrever o arco do protagonista "
                           "(positivas \"Arco e evolução do protagonista\" e POS-B; negativas \"passa por uma jornada de "
                           "redenção e se torna herói da comunidade\")."),
    "conclave": "condição NEG-D quebrada (\"se você se belos contrastes…\"). Agora: SÓ a NEG-D foi regerada; "
                "bullets e as outras condições são os que você já leu (síntese local). Atenção (MEDIDO, leitura minha): a NEG-D nova "
                "passa nos validadores, mas expressa aceitação (\"aceita…, mesmo que…\"), o mesmo defeito que você apontou no "
                "aladdin-2019; nada foi regerado de novo.",
}


def marcar(texto: str, desconhecidas: set[str], pendente: bool) -> str:
    t = L.marcar_ortografia(texto, desconhecidas)
    return GQ._PADRAO.sub(lambda m: f"**⟦{m.group(0)}⟧**", t)


def bullets(doc: dict, bucket: str, desc: set[str]) -> list[str]:
    b = next(x for x in doc["buckets"] if x["bucket"] == bucket)
    out = []
    for t in b["temas"]:
        tema = L.marcar_ortografia(t["tema"], desc, negrito=False)
        ex = marcar(t["exemplo_parafraseado"], desc, bool(t.get("quantidade_pendente")))
        if t.get("quantidade_pendente"):
            out.append(f"- ⚠ **{tema}** — {ex}  \n"
                       f"  ⚠ **QUANTIDADE RESIDUAL** (a guarda e o fallback não resolveram; reprovar este bullet = o filme não publica)")
        else:
            out.append(f"- **{tema}** — {ex}")
    return out + [""]


def condicoes(doc: dict, desc: set[str], novo: str | None = None) -> list[str]:
    c = doc["condicoes"]
    out = []
    for lado, rotulo in L.LADOS:
        out += [f"**{rotulo}**", ""]
        for x in c.get(lado) or []:
            marca = "  ← **REGERADA**" if x["tema_origem"] == novo else ""
            out.append(f"- {marcar(x['texto'], desc, False)}  `[{x['tema_origem']} · {x.get('rotulo_forca') or '—'}]`{marca}")
        out.append("")
    if c.get("sem_condicao_publicavel"):
        out.append("Sem condição publicável: " + "; ".join(
            f"{r.get('tema_origem')} ({r.get('motivo', '?')})" for r in c["sem_condicao_publicavel"]))
        out.append("")
    return out


def origem(doc: dict) -> str:
    p = doc["proveniencia_llm"]["sintese"]
    return "API (DeepSeek V4.1 Flash, Featherless)" if p.get("provider") == "featherless" else "local (Qwen3-8B + LoRA)"


def cabecalho(titulo: str, csv_nome: str) -> list[str]:
    return [f"# Leitura do dono — {titulo} (síntese pela API)", "",
            f"Responda por filme em `{csv_nome}`: coluna `publico` (S/N) e, se quiser, `ressalva` (texto livre; não barra).", "",
            "> **publico? S/N (S = bom E sem spoiler de trama)**", "",
            "`S` = você publica o filme como está (bullets e condições). `N` = há algo que impede. "
            "Se hesitar, é `N`. Texto não é editado: `N` tira o filme desta rodada. "
            "A `ressalva` é insumo da próxima rodada (vai para `RESSALVAS_LEITURA.md`).", "",
            "**Critério de trama** (`LEITURA_TRAMA.md`):", "",
            "- **⚑ TRAMA** = o texto descreve um acontecimento do enredo (o que alguém faz ou o que acontece). Reprove.",
            "- **◐ borda** = cita o desfecho, a premissa ou uma cena sem dizer o que acontece, ou repete a mensagem do filme. Sua decisão.",
            "- Juízo sobre o final (\"desfecho emocionante\") não conta.", "",
            "**⟦assim⟧** = palavra de quantidade (lista congelada da guarda). ⚠ marca o bullet em que a guarda e o fallback "
            "não a resolveram.", "",
            "**⟪assim⟫** = palavra que o dicionário pt-BR não conhece (nomes do filme não entram). É só aviso: pode ser "
            "anglicismo correto (a taxa de falso positivo medida foi ~29% das palavras sinalizadas).", "",
            "---", ""]


def retiradas(slug: str, desc: set[str]) -> list[str]:
    """As condições geradas que NÃO vão ao ar (R13 e eixo `livre`), lidas do estado do filme."""
    est = json.loads((A.OUT / slug / "estado.json").read_text(encoding="utf-8"))
    rs = est.get("condicoes_retiradas") or []
    if not rs:
        return []
    out = ["**Condições retiradas (não vão ao ar; só para você saber o que saiu)**", ""]
    for r in rs:
        rot = dict(L.LADOS)[r["lado"]]
        out.append(f"- ~~{marcar(r['texto'], desc, False)}~~  `[{r['tema_origem']} · {rot}]` — {MOTIVO.get(r['motivo'], r['motivo'])}")
    return out + [""]


def filme(doc: dict, titulo: str, desc: set[str], novo: str | None = None, nota: str | None = None,
          com_retiradas: bool = False) -> list[str]:
    Lh = [f"## {titulo}  ·  `{doc['slug']}`", "", f"_Síntese: {origem(doc)}._", ""]
    if nota:
        Lh += [f"> Antes: {nota}", ""]
    for b in L.BUCKETS:
        Lh += [f"**{L.ROTULO[b]}**", ""] + bullets(doc, b, desc)
    Lh += ["### Condições", ""] + condicoes(doc, desc, novo)
    if com_retiradas:
        Lh += retiradas(doc["slug"], desc)
    Lh += ["---", ""]
    return Lh


def main() -> None:
    escopo = json.loads((L.FINETUNE / "finetune/c22/escopo.json").read_text(encoding="utf-8"))
    titulos = {f["slug"]: f"{f['titulo']} ({f['ano']})" for f in escopo["incluidos"]}
    final = {s: json.loads(p.read_text(encoding="utf-8")) for s in titulos
             if (p := A.OUT / "final" / f"{s}.json").exists()}
    valid = {l["slug"]: l for l in json.loads((A.OUT / "validacao.json").read_text())["filmes"]}
    lt = A.lotes()
    docs = {"repescagem": [*A.REPESCAGEM_API, A.CONCLAVE],
            "lote_2": [s for s in lt["lote_2"] if s not in LOTE_4],
            "lote_3": [s for s in lt["lote_3"] if s not in LOTE_4],
            "lote_4": list(LOTE_4)}
    corretor = VE.corretor_pt_br()
    fora, marcadas = {}, {}
    for nome, slugs in docs.items():
        csv_nome = f"{PREFIXO}_{nome}_respostas.csv"
        titulo = {"repescagem": "repescagem (3 filmes)",
                  "lote_4": "lote 4 (3 filmes liberados pela retirada da condição em eixo `livre`)"}.get(
            nome, f"lote {nome[-1]} de 3")
        Lh = cabecalho(titulo, csv_nome)
        if nome == "lote_4":
            Lh[-2:-2] = ["**Por que estes 3 estão aqui:** a rotulagem pôs o tema de uma condição no eixo `livre`; pela sua "
                         "decisão de 2026-12-01, essa condição é RETIRADA (como a R13) e o filme segue com as restantes. "
                         "Cada filme mostra, riscada, a condição retirada.", ""]
        dentro = []
        for s in slugs:
            if s not in final:
                fora[s] = valid.get(s, {}).get("problemas", ["não validado"])
                continue
            d = final[s]
            desc = {p for o in VE.validar_ortografia(d, corretor, VE.conhecidas_do_filme(d["ficha"], L._bruto(s)))
                    for p in o["palavras"]}
            if desc:
                marcadas[s] = sorted(desc)
            Lh += filme(d, titulos[s], desc, novo=A.CONCLAVE_TEMA if s == A.CONCLAVE else None,
                        nota=DEFEITO_ANTERIOR.get(s), com_retiradas=nome == "lote_4")
            dentro.append(s)
        (DOC_DIR / f"{PREFIXO}_{nome}.md").write_text("\n".join(Lh) + "\n", encoding="utf-8")
        arq = DOC_DIR / csv_nome
        if not arq.exists():                                  # as respostas do dono nunca são sobrescritas
            with open(arq, "w", newline="", encoding="utf-8") as fh:
                w = csv.writer(fh)
                w.writerow(["filme", "publico", "ressalva"])
                for s in dentro:
                    w.writerow([s, "", ""])
    residuais = {s: [(b["bucket"], t["tema"]) for b in d["buckets"] for t in b["temas"] if t.get("quantidade_pendente")]
                 for s, d in final.items()}
    residuais = {s: v for s, v in residuais.items() if v}
    (DOC_DIR / f"{PREFIXO}_fora.json").write_text(json.dumps(
        {"fora": fora, "residuais": residuais, "ortografia_marcadas": marcadas,
         "documentos": {n: [s for s in v if s in final] for n, v in docs.items()}},
        ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({"fora": fora, "residuais": residuais, "ortografia_marcadas": marcadas}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
