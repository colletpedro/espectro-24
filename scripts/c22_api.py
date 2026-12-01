#!/usr/bin/env python3
"""C22, lotes 2 e 3 + repescagem: a SÍNTESE passa para a API (Featherless, DeepSeek-V4.1-Flash-1017).

Decisão do dono (2026-12-01): os 20 filmes dos lotes 2 e 3, `1917` e `dallas-buyers-club` recebem síntese NOVA pela
API, sobre a MESMA amostra de reviews do C22 (conferida por `viewing_id`, em ordem, contra `finetune/c22/entrada`);
`conclave` mantém a síntese local e só regera a condição NEG-D. A síntese LOCAL desses filmes fica preservada
(`finetune/c22/producao` e `execucoes/c22-publicacao-2026-11-30/`, nada é sobrescrito) e vira diagnóstico.

O caminho da síntese é o de produção dos importados (`importacao_ponta_a_ponta.rodar_filme`):
`synthesize.synthesize_bucket` (prompt de produção, retentativa com reforço, guarda de quantidade e o fallback de
UMA chamada). A classificação NÃO é refeita: o consenso versionado é o mesmo do C22 (a amostra é a classificada,
guarda C14.8 do montador). Rotulagem e condições são refeitas (dependem da síntese), pelo mesmo código de
`montar_resultado_c22.rodar_filme`.

Saída: `execucoes/c22-api-2026-12-01/` (fora do git), mesmo leiaute do montador (`<slug>/bullets.json`,
`<slug>/condicoes/…`, `final/<slug>.json`, `uso.jsonl`, `custo.json`). Livro-caixa NOVO, teto US$ 2,00.

    c22_api.py diagnostico     US$ 0: validadores de escrita sobre a síntese LOCAL dos 20 -> finetune/c22/diagnostico_local_lotes23.json
    c22_api.py estimar         US$ 0: custo ESTIMADO pelo histórico de uso por filme (para antes do teto)
    c22_api.py preparar        plano, saldo inicial, invariantes, manifesto de resultado/*.json (início)
    c22_api.py rodar [slug…]   síntese + rotulagem + condições (PAGO, sob o teto); retoma por checkpoint
    c22_api.py conclave        copia o estado do conclave e regera SÓ a condição NEG-D (retry direcionado)
    c22_api.py validar         validadores de publicação + escrita -> final/ e manifesto_resultado.json
    c22_api.py relatorio       custo real por estágio, saldo final, manifesto de resultado/*.json (fim)
"""
from __future__ import annotations

import argparse
import collections
import json
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

import montar_resultado_c22 as M  # noqa: E402

OUT_LOCAL = M.OUT                                          # a rodada da síntese LOCAL (só leitura aqui)
OUT = ROOT / "execucoes" / "c22-api-2026-12-01"
TETO_USD = "2.00"
DS = M.DS
FORA_JSON = M.FINETUNE / "docs" / "arquivo-de-estudos" / "finetune-c22" / "leitura_publicacao_c22_fora.json"
ENTRADA = M.FINETUNE / "finetune" / "c22" / "entrada"
DIAGNOSTICO = M.FINETUNE / "finetune" / "c22" / "diagnostico_local_lotes23.json"
REPESCAGEM_API = ("1917", "dallas-buyers-club")
CONCLAVE = "conclave"
CONCLAVE_TEMA = "NEG-D"
CONCLAVE_PROBLEMA = ('A condição anterior não completa a frase "Talvez evite se você…": reescreva como verbo no '
                     'presente, 3ª pessoa, começando pelo verbo (ex.: "se incomoda com…", "evita…"), sem sujeito e '
                     'sem ponto final.')
PROVENIENCIA_API = {"provider": "featherless", "modelo": DS, "origem": "api",
                    "rodada": "c22-api-2026-12-01",
                    "substitui": "síntese local do treinado (finetune/c22/producao, preservada)",
                    "amostra": "a mesma do C22 (finetune/c22/entrada, viewing_id em ordem)"}


def lotes() -> dict[str, list[str]]:
    l = M.ler(FORA_JSON)["lotes"]
    return {"lote_2": list(l[1]), "lote_3": list(l[2])}


def slugs_api() -> list[str]:
    lt = lotes()
    return list(REPESCAGEM_API) + lt["lote_2"] + lt["lote_3"]


def usar_esta_rodada() -> None:
    """Aponta o montador para a pasta e o livro-caixa desta rodada (o código de rotulagem/condições/validação é o dele)."""
    M.OUT = OUT
    M.TETO_USD = TETO_USD
    M.ambiente = ambiente_so_featherless
    M.montar = montar_api
    M.SINTESE_ESPERADA.update({s: ("featherless", DS) for s in slugs_api()})


def ambiente_so_featherless() -> None:
    """Como `montar_resultado_c22.ambiente`, mas do `.env` SÓ as variáveis `FEATHERLESS_*` entram no processo
    (regra da rodada: nenhuma outra chave no ambiente; a ficha vem do cache, sem TMDB)."""
    import os
    from dotenv import dotenv_values
    for k, v in dotenv_values(ROOT / ".env").items():
        if k.startswith("FEATHERLESS_") and v:
            os.environ.setdefault(k, v)
    for k in [k for k in os.environ if k.endswith(("_API_KEY", "_API_KEY_PROD")) and not k.startswith("FEATHERLESS_")]:
        os.environ.pop(k)
    os.environ.update(FEATHERLESS_SESSION_DIR=str(OUT), FEATHERLESS_TETO_USD=TETO_USD, FEATHERLESS_ETAPA="1")
    os.environ.pop("FEATHERLESS_PRAZO_UTC", None)


# ----------------------------------------------------------------------------------------------- manifesto

def manifesto_resultado() -> dict:
    h = {str(p.relative_to(ROOT)): M.sha(p) for p in sorted((ROOT / "resultado").glob("*.json"))}
    h["dados/publicados.json"] = M.sha(ROOT / "dados" / "publicados.json")
    return h


# ----------------------------------------------------------------------------------------------- diagnóstico local

def cmd_diagnostico(a) -> None:
    """Validadores de escrita sobre a síntese LOCAL dos 20 (o `final/` da rodada local). US$ 0, nada é sobrescrito."""
    from espectro24 import guarda_quantidade as GQ
    from espectro24 import validacao_escrita as VE
    import leitura_publicacao_c22 as L
    corretor = VE.corretor_pt_br()
    por_filme, tot = {}, collections.Counter()
    palavras_todas = collections.Counter()
    for lote, slugs in lotes().items():
        for s in slugs:
            doc = M.ler(OUT_LOCAL / "final" / f"{s}.json")
            conhecidas = VE.conhecidas_do_filme(doc["ficha"], L._bruto(s))
            so_sintese = {**doc, "condicoes": {}}
            scr = VE.validar_script(so_sintese)
            ort = VE.validar_ortografia(so_sintese, corretor, conhecidas)
            ort_cond = [o for o in VE.validar_ortografia(doc, corretor, conhecidas) if o["local"] in VE.LADOS_CONDICAO]
            n_pal = sum(len(VE.palavras(t)) for _, _, t in VE.textos_do_documento(so_sintese))
            temas = [t for b in doc["buckets"] for t in b["temas"]]
            prov = doc["proveniencia_llm"]["sintese"]["buckets"]
            qtd_texto = sum(len(GQ._PADRAO.findall(t["exemplo_parafraseado"])) for t in temas)
            f = {"lote": lote, "palavras_sintese": n_pal, "temas": len(temas),
                 "script_nao_latino": scr,
                 "ortografia_sintese": ort, "ortografia_condicoes": ort_cond,
                 "quantidade_pendente": [(b["bucket"], t["tema"]) for b in doc["buckets"] for t in b["temas"]
                                         if t.get("quantidade_pendente")],
                 "palavras_de_quantidade_no_texto_publicavel": qtd_texto,
                 "buckets_por_origem": {b: v["origem"] for b, v in prov.items()},
                 "fallback_de_quantidade": {b: v["quantidade_fallback"] for b, v in prov.items() if v["quantidade_fallback"]}}
            por_filme[s] = f
            tot["filmes"] += 1
            tot["palavras_sintese"] += n_pal
            tot["temas"] += len(temas)
            tot["ocorrencias_script_nao_latino"] += len(scr)
            tot["filmes_com_script_nao_latino"] += bool(scr)
            for o in ort:
                palavras_todas.update(p.casefold() for p in o["palavras"])
            tot["ocorrencias_ortografia_sintese"] += sum(len(o["palavras"]) for o in ort)
            tot["campos_ortografia_sintese"] += len(ort)
            tot["filmes_com_ortografia_sintese"] += bool(ort)
            tot["ocorrencias_ortografia_condicoes"] += sum(len(o["palavras"]) for o in ort_cond)
            tot["bullets_quantidade_pendente"] += len(f["quantidade_pendente"])
            tot["buckets_com_fallback_de_quantidade"] += len(f["fallback_de_quantidade"])
            for o in prov.values():
                tot["buckets_origem_" + o["origem"]] += 1
    saida = {
        "gerado_por": "scripts/c22_api.py diagnostico", "utc": datetime.now(timezone.utc).isoformat(),
        "etiqueta": "MEDIDO (validadores automáticos; nenhum rótulo humano)",
        "o_que_e": "validadores de escrita (validacao_escrita.py) sobre a síntese LOCAL (Qwen3-8B + LoRA) dos 20 filmes "
                   "dos lotes 2 e 3 do C22, antes da troca pela API. Diagnóstico do modelo local para a próxima rodada; "
                   "o dono não leu esses textos.",
        "fonte": "execucoes/c22-publicacao-2026-11-30/final/<slug>.json (fora do git) = finetune/c22/producao + fallback",
        "dicionario": VE.info_dicionario(),
        "notas": ["ortografia NÃO reprova; taxa de falso positivo medida nos 35 do C22: ~29% das palavras sinalizadas "
                  "(RESSALVAS_LEITURA / FINETUNE_REGISTRO, 2026-12-01)",
                  "ortografia_condicoes vem do DeepSeek (condições), não do modelo local: separado de propósito"],
        "totais": dict(tot),
        "palavras_sinalizadas_sintese": dict(palavras_todas.most_common()),
        "por_filme": por_filme,
    }
    M.salvar(DIAGNOSTICO, saida)
    print(json.dumps({"totais": saida["totais"], "palavras": saida["palavras_sinalizadas_sintese"],
                      "script": {s: [o["trecho"] for o in f["script_nao_latino"]] for s, f in por_filme.items()
                                 if f["script_nao_latino"]}}, ensure_ascii=False, indent=1))


# ----------------------------------------------------------------------------------------------- estimativa

HISTORICO_USO = ("execucoes/importacao-manual-2026-11-26/uso.jsonl", "execucoes/lote-2026-11-29/uso.jsonl",
                 "execucoes/regeneracao-r2-2026-11-26/uso.jsonl", "execucoes/c22-publicacao-2026-11-30/uso.jsonl",
                 "execucoes/featherless-etapa2-2026-11-08/uso.jsonl")


def cmd_estimar(a) -> None:
    """Custo ESTIMADO (US$ 0): custo por filme por estágio no histórico de DeepSeek-V4.1-Flash na Featherless.
    Síntese: média e máximo por filme; rotulagem e condições: as do próprio C22 (mesma amostra, mesmo código)."""
    por = collections.defaultdict(lambda: collections.defaultdict(float))     # (arquivo, estágio) -> slug -> usd
    for rel in HISTORICO_USO:
        p = ROOT / rel
        if not p.exists():
            continue
        for l in p.read_text().splitlines():
            r = json.loads(l)
            if r.get("modelo") not in (None, DS):
                continue
            por[r.get("estagio")][(rel, r.get("slug"))] += r.get("custo_usd") or 0.0
    est = {}
    for estagio in ("sintese", "rotulagem", "condicoes"):
        v = list(por[estagio].values())
        est[estagio] = {"filmes_no_historico": len(v), "media_usd": round(sum(v) / len(v), 6), "max_usd": round(max(v), 6)}
    n = len(slugs_api())
    media = sum(e["media_usd"] for e in est.values()) * n
    pior = sum(e["max_usd"] for e in est.values()) * n
    conclave = est["condicoes"]["max_usd"]                       # o retry direcionado é ~1 chamada do estágio (até 3)
    saida = {"etiqueta": "ESTIMADO", "filmes_api": n, "por_filme_por_estagio": est,
             "total_media_usd": round(media + conclave, 4), "total_pior_caso_usd": round(pior + conclave, 4),
             "teto_usd": float(TETO_USD), "passa_do_teto": pior + conclave > float(TETO_USD)}
    OUT.mkdir(parents=True, exist_ok=True)
    M.salvar(OUT / "estimativa.json", saida)
    print(json.dumps(saida, ensure_ascii=False, indent=1))
    if saida["passa_do_teto"]:
        raise SystemExit("estimativa passa do teto: PARE")


# ----------------------------------------------------------------------------------------------- preparar

def cmd_preparar(a) -> None:
    usar_esta_rodada()
    M.ambiente()
    OUT.mkdir(parents=True, exist_ok=True)
    from espectro24 import featherless as F
    if not (OUT / "plano.json").exists():
        M.salvar(OUT / "plano.json", M.conta("v1/plan"))
    if not (OUT / "saldo_inicial.json").exists():
        M.salvar(OUT / "saldo_inicial.json", M.conta("credits/balance"))
    if not (OUT / "invariantes.json").exists():
        M.salvar(OUT / "invariantes.json", M._invariantes(M.slugs_do_escopo()))
    if not (OUT / "manifesto_resultado_inicio.json").exists():
        M.salvar(OUT / "manifesto_resultado_inicio.json", manifesto_resultado())
    M.conferir_invariantes()
    print("sessão:", F.sessao_ambiente().resumo())
    print("saldo_inicial:", M.ler(OUT / "saldo_inicial.json"))


# ----------------------------------------------------------------------------------------------- síntese pela API

def _ids_da_entrada(slug: str, bucket: str) -> list[str] | None:
    p = ENTRADA / f"{slug}__{bucket}.json"
    return [str(r["viewing_id"]) for r in M.ler(p)["reviews"]] if p.exists() else None


def montar_api(slug: str, rotular, *, ficha=None):
    """`montar_resultado_c22.montar` com a síntese pela API no lugar da injeção da produção local."""
    import etapa2_featherless as E2
    from espectro24 import synthesize as S
    from espectro24.montagem_offline import montar_documento
    chamadas = E2.Chamador(OUT / slug, slug)

    def sintese(b):
        if b.modo == "sem_analise":
            return b
        esperado = _ids_da_entrada(slug, b.nome)
        visto = [str(r.viewing_id) for r in b.reviews_analisadas]
        if esperado is None or visto != esperado:
            raise ValueError(f"{slug}/{b.nome}: a amostra não é a do C22 (entrada {esperado and len(esperado)}, "
                             f"bruto {len(visto)})")
        return S.synthesize_bucket(b, client_call=chamadas.texto("sintese"), model=DS, provider="featherless")

    return montar_documento(
        slug, bruto_raiz=M.BRUTO, consenso_path=M.CONSENSO, sintese=sintese,
        ficha=ficha if ficha is not None else M.ficha_do_filme(slug), rotular=rotular, modelo_rotulagem=DS,
        proveniencia_sintese=dict(PROVENIENCIA_API), fonte_registrada=M.CONSENSO_REL, classificacao_rotulo="existente")


def cmd_rodar(a) -> None:
    usar_esta_rodada()
    alvo = a.slugs or slugs_api()
    fora = [s for s in alvo if s not in slugs_api()]
    if fora:
        raise SystemExit(f"fora do escopo da API: {fora}")
    for s in alvo:
        M.rodar_filme(s)


def cmd_conclave(a) -> None:
    """Conclave: a síntese LOCAL fica (o dono só reprovou a condição); a condição NEG-D é regerada pelo retry
    direcionado do estágio, no livro-caixa desta rodada. O estado da rodada local é copiado, nunca alterado."""
    usar_esta_rodada()
    dest = OUT / CONCLAVE
    if not dest.exists():
        shutil.copytree(OUT_LOCAL / CONCLAVE, dest)
    if not (dest / ".condicao_regerada").exists():
        import importacao_ponta_a_ponta as IPP
        IPP.ambiente = ambiente_so_featherless          # o `ambiente` dele carrega o .env inteiro
        a.slugs, a.problema = [CONCLAVE, CONCLAVE_TEMA], CONCLAVE_PROBLEMA
        M.cmd_condicao(a)
        (dest / ".condicao_regerada").write_text(datetime.now(timezone.utc).isoformat(), encoding="utf-8")


# ----------------------------------------------------------------------------------------------- validar / relatório

def cmd_validar(a) -> None:
    usar_esta_rodada()
    from espectro24 import validacao_escrita as VE  # noqa: F401  (validar_um já roda o de script)
    a.slugs = a.slugs or slugs_api() + [CONCLAVE]
    M.cmd_validar(a)


def cmd_relatorio(a) -> None:
    usar_esta_rodada()
    M.cmd_relatorio(a)
    fim = manifesto_resultado()
    ini = M.ler(OUT / "manifesto_resultado_inicio.json")
    mudou = sorted(k for k in set(ini) | set(fim) if ini.get(k) != fim.get(k))
    M.salvar(OUT / "manifesto_resultado_fim.json", fim)
    print("resultado/*.json e publicados.json mudaram:", mudou or "nada")


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    for nome, fn in (("diagnostico", cmd_diagnostico), ("estimar", cmd_estimar), ("preparar", cmd_preparar),
                     ("rodar", cmd_rodar), ("conclave", cmd_conclave), ("validar", cmd_validar),
                     ("relatorio", cmd_relatorio)):
        s = sub.add_parser(nome)
        s.add_argument("slugs", nargs="*")
        s.add_argument("--motivo", default="")
        s.add_argument("--problema", default="")
        s.set_defaults(fn=fn)
    a = ap.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
