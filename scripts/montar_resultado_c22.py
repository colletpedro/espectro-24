#!/usr/bin/env python3
"""Monta o `resultado/<slug>.json` dos 35 filmes do C22 (síntese LOCAL do treinado) — sem publicar.

É o montador offline (`espectro24.montagem_offline.montar_documento`, validado em 29/29 idênticos:
`resultado/c22-publicacao/validacao_montador_29.json`) com a SÍNTESE injetada a partir da saída de produção do
C22 (`finetune/c22/producao/<slug>__<bucket>.json`, na árvore irmã `espectro-24-finetune`). A síntese é a única
parte que NÃO é regerada: o modelo local não é chamado aqui. As únicas chamadas de rede são

    - Featherless (DeepSeek-V4.1-Flash-1017, o modelo dos 29): rotulagem [D3] e condições (best-of-3);
    - TMDB (gratuito): `production_countries` para `ficha.paises` (a ficha em si vem do cache da conferência).

Estágios e custo: o livro-caixa é uma sessão NOVA (`FEATHERLESS_ETAPA=1`, teto de US$ 0,50 NO TOTAL, bem abaixo
do máximo de US$ 3,00 que o código aceita nessa etapa; a etapa 2 de 08/11 expirou). O custo real sai de
`uso.jsonl` por (estágio, filme) e do saldo da conta antes/depois (`credits/balance`, gratuito).

Nada daqui escreve `resultado/<slug>.json`, `dados/publicados.json` ou `frontend/`. A saída vai para
`execucoes/c22-publicacao-2026-11-30/` (fora do git):

    <slug>/bullets.json                      o documento montado (síntese + distribuição + eixos rotulados)
    <slug>/condicoes/condicoes.json          o bloco gerado (best-of-3)
    <slug>/condicoes/condicoes_publicaveis.json   depois da R13 e da trava de `publicar_condicoes`
    <slug>/estado.json                       validadores e custo do filme
    final/<slug>.json                        o `resultado/<slug>.json` que SERIA publicado (comando `validar`)
    invariantes.json                         sha256 de `resultado/*.json`, `dados/publicados.json`, bruto, produção…
    manifesto_resultado.json                 sha256 de final/*.json + origem de cada bucket (comando `validar`)

Uso (venv/bin/python, fora do Claude Code só para o `rodar`, se o dono preferir):

    montar_resultado_c22.py seco                  offline: as guardas do montador nos 35 + estimativa de custo (US$ 0)
    montar_resultado_c22.py preparar              plano, saldo inicial, invariantes, `paises` do TMDB (nenhum LLM)
    montar_resultado_c22.py rodar [slug ...]      rotulagem + condições (PAGO, sob o teto); retoma por checkpoint
    montar_resultado_c22.py validar               os validadores de publicação nos 35 -> final/ e manifesto_resultado.json
    montar_resultado_c22.py relatorio             custo real por estágio e por filme, saldo final
"""
from __future__ import annotations

import argparse
import collections
import copy
import hashlib
import json
import os
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

from espectro24.atomico import escrever_atomico  # noqa: E402

FINETUNE = ROOT.parent / "espectro-24-finetune"
PRODUCAO = FINETUNE / "finetune" / "c22" / "producao"
REPESCAGEM = FINETUNE / "finetune" / "c22" / "repescagem"   # bucket regerado com o defeito da leitura citado no reforço
ESCOPO = FINETUNE / "finetune" / "c22" / "escopo.json"
OUT = ROOT / "execucoes" / "c22-publicacao-2026-11-30"
CONSENSO_REL = "resultado/votacao-3/consenso_verificado.jsonl"
CONSENSO = ROOT / CONSENSO_REL
BRUTO = ROOT / "dados" / "bruto"
CACHE_FICHA = ROOT / "resultado" / "c22-publicacao" / "cache_tmdb"
CACHE_DETALHE = ROOT / "dados" / "cache" / "_tmdb_detalhe"
TMDB_CONFERENCIA = ROOT / "resultado" / "c22-publicacao" / "tmdb_conferencia.json"
DS = "deepseek-ai/DeepSeek-V4.1-Flash-1017"
TETO_USD = "0.50"
BUCKETS = ("negativas", "medianas", "positivas")
MODELO_SINTESE = "espectro-qwen3-8b-treinado"
# Proveniência da síntese esperada por filme no `validar` (padrão: o modelo local). `c22_api.py` registra aqui os
# filmes cuja síntese passou para a API (decisão do dono, 2026-12-01).
SINTESE_ESPERADA: dict[str, tuple[str, str]] = {}


# ----------------------------------------------------------------------------------------------- utilitários

def ler(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def salvar(p, d):
    p = Path(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    escrever_atomico(p, json.dumps(d, ensure_ascii=False, indent=2) + "\n")


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def slugs_do_escopo() -> list[str]:
    return [r["slug"] for r in ler(ESCOPO)["incluidos"]]


def ambiente():
    """A chave da Featherless entra SÓ no `rodar`/`preparar`; o teto e o livro-caixa são os desta sessão."""
    from dotenv import load_dotenv
    load_dotenv(ROOT / ".env")
    os.environ.update(FEATHERLESS_SESSION_DIR=str(OUT), FEATHERLESS_TETO_USD=TETO_USD, FEATHERLESS_ETAPA="1")
    os.environ.pop("FEATHERLESS_PRAZO_UTC", None)


def conta(endpoint):
    import requests
    r = requests.get("https://api.featherless.ai/" + endpoint,
                     headers={"Authorization": "Bearer " + os.environ["FEATHERLESS_API_KEY"]}, timeout=30)
    r.raise_for_status()
    return r.json()


# ----------------------------------------------------------------------------------------------- entradas

def sintese_do_filme(slug: str) -> dict:
    """A síntese de produção dos 3 buckets: `{bucket: bucket_final}`, o desfecho do fallback e a origem."""
    por_bucket, fallback, origem, arq = {}, {}, {}, {}
    for b in BUCKETS:
        p = PRODUCAO / f"{slug}__{b}.json"
        r = ler(p)
        rep = REPESCAGEM / f"{slug}__{b}.json"
        if rep.exists():                       # repescagem: só vale se PASSOU (validadores, guarda e script latino)
            rr = ler(rep)
            if rr.get("passa"):
                r = {"ok": True, "origem": "c22_repescagem", "quantidade_fallback": rr.get("quantidade_fallback"),
                     "bucket_final": rr["bucket_final"], "pendentes_depois": rr.get("pendentes_depois", 0)}
                p = rep
        if not r.get("ok") or not (r.get("bucket_final") or {}).get("temas"):
            raise ValueError(f"{slug}/{b}: sem síntese de produção válida (origem {r.get('origem')})")
        por_bucket[b] = r["bucket_final"]
        fallback[b] = r.get("quantidade_fallback")
        origem[b] = {"origem": r["origem"], "quantidade_fallback": r.get("quantidade_fallback"),
                     "pendentes_depois": r["pendentes_depois"], "sha256": sha(p)}
        arq[b] = p.name
    return {"por_bucket": por_bucket, "fallback": fallback, "origem": origem}


def proveniencia_sintese(slug: str, s: dict) -> dict:
    from espectro24.sintese_local import GGUF_SHA256
    return {"provider": "local", "modelo": MODELO_SINTESE, "gguf_sha256": GGUF_SHA256,
            "fonte": "finetune/c22/producao (ramo finetune)", "buckets": s["origem"]}


class _SemRede:
    """Sessão HTTP que recusa: a ficha do C22 vem do cache da conferência; se faltar, é erro, não rede."""

    def get(self, *a, **k):
        raise RuntimeError("a ficha deveria vir do cache da conferência TMDB; nenhuma rede nesta etapa")


def ficha_do_filme(slug: str) -> dict:
    """A ficha da conferência TMDB (cache, identidade comprovada) + `paises` do detalhe do TMDB (cache em
    `dados/cache/_tmdb_detalhe`, o que `test_paises_seguem_a_ordem_do_tmdb` confere)."""
    import importar_manual as IM
    from espectro24 import ficha as F
    meta = ler(BRUTO / slug / "meta.json")
    ident = F.resolver_identidade(None, slug, meta_bruto=meta)
    ficha, aviso, descartada = F.buscar_ficha(
        ident["titulo"], ident["ano"], cache_dir=CACHE_FICHA, api_key="x", session=_SemRede(),
        ano_fonte="letterboxd", identidade=ident)
    if ficha is None:
        raise ValueError(f"{slug}: ficha indisponível no cache ({aviso} {descartada})")
    ficha = copy.deepcopy(ficha)
    arq = CACHE_DETALHE / f"{ficha['tmdb_id']}.json"
    if not arq.exists():
        raise ValueError(f"{slug}: detalhe TMDB {ficha['tmdb_id']} ausente; rode `preparar`")
    det = ler(arq)
    ficha["paises"] = IM.validar_paises([c.get("iso_3166_1") for c in det.get("production_countries") or []],
                                        ficha["tmdb_id"])
    return ficha


def montar(slug: str, rotular, *, ficha=None):
    from espectro24.montagem_offline import montar_documento
    s = sintese_do_filme(slug)
    return montar_documento(
        slug, bruto_raiz=BRUTO, consenso_path=CONSENSO, sintese=s["por_bucket"],
        ficha=ficha if ficha is not None else ficha_do_filme(slug), rotular=rotular, modelo_rotulagem=DS,
        proveniencia_sintese=proveniencia_sintese(slug, s), fallback_por_bucket=s["fallback"],
        fonte_registrada=CONSENSO_REL, classificacao_rotulo="existente")


# ----------------------------------------------------------------------------------------------- seco

class _Parada(Exception):
    pass


def cmd_seco(a) -> None:
    """Offline, US$ 0: as guardas do montador (amostra do bruto = amostra classificada; síntese = amostra) nos 35
    e os prompts de rotulagem que SERIAM enviados (para a estimativa de custo)."""
    from espectro24 import pipeline as P
    from espectro24.preco import FEATHERLESS_PRECOS
    slugs = a.slugs or slugs_do_escopo()
    preco = FEATHERLESS_PRECOS[DS]
    linhas = []
    for slug in slugs:
        r = {"slug": slug}
        prompts = []

        def captura(system, user, model, _p=prompts):
            _p.append((system, user))
            raise _Parada

        try:
            # `rotular_bucket` engole a exceção da chamada (conta como falha de rotulagem): a captura NÃO aborta
            # a montagem, e é por isso que as guardas, que rodam ANTES da rotulagem, são o que este teste prova.
            montar(slug, captura, ficha={"titulo": slug})
            r["guardas"] = "ok"
        except Exception as e:  # noqa: BLE001
            r["guardas"] = f"FALHOU: {type(e).__name__}: {str(e)[:300]}"
        am = P.amostra_do_bruto(slug, raiz=BRUTO)
        r["amostra"] = {b: len(rs) for b, rs in am.items()}
        unicos = {}
        for system, user in prompts:
            unicos.setdefault(user, system)
        r["rotulagem_prompts_distintos"] = len(unicos)
        r["rotulagem_prompt_chars"] = [len(s) + len(u) for u, s in unicos.items()]
        linhas.append(r)
    ok = [l for l in linhas if l["guardas"] == "ok"]
    out = {"gerado_por": "scripts/montar_resultado_c22.py seco", "filmes": linhas,
           "guardas_ok": len(ok), "guardas_falhou": [l for l in linhas if l["guardas"] != "ok"],
           "preco_usd_por_token": {"prompt": preco["prompt"], "completion": preco["completion"]}}
    OUT.mkdir(parents=True, exist_ok=True)
    salvar(OUT / "seco.json", out)
    print(json.dumps({"guardas_ok": len(ok), "guardas_falhou": [(l["slug"], l["guardas"]) for l in linhas
                                                              if l["guardas"] != "ok"]}, ensure_ascii=False, indent=1))


# ----------------------------------------------------------------------------------------------- preparar

def _invariantes(slugs) -> dict:
    h = {}
    for p in sorted((ROOT / "resultado").glob("*.json")):
        h[str(p.relative_to(ROOT))] = sha(p)
    h["dados/publicados.json"] = sha(ROOT / "dados" / "publicados.json")
    h[CONSENSO_REL] = sha(CONSENSO)
    # a SELEÇÃO de produção lê o registro de recusas de conteúdo: mudar o registro muda a amostra
    h["resultado/votacao-3/recusas_conteudo.json"] = sha(ROOT / "resultado" / "votacao-3" / "recusas_conteudo.json")
    h["resultado/c22-publicacao/tmdb_conferencia.json"] = sha(TMDB_CONFERENCIA)
    for s in slugs:
        for n in ("meta.json", "reviews.jsonl"):
            h[f"dados/bruto/{s}/{n}"] = sha(BRUTO / s / n)
        for b in BUCKETS:
            h[f"finetune/c22/producao/{s}__{b}.json"] = sha(PRODUCAO / f"{s}__{b}.json")
    h["finetune/c22/producao/manifesto.json"] = sha(PRODUCAO / "manifesto.json")
    return h


def conferir_invariantes() -> None:
    quebrados = []
    for rel, h in ler(OUT / "invariantes.json").items():
        p = (FINETUNE / rel) if rel.startswith("finetune/") else (ROOT / rel)
        if not p.exists() or sha(p) != h:
            quebrados.append(rel)
    if quebrados:
        raise SystemExit(f"entradas protegidas alteradas: {quebrados[:5]}")


def cmd_reinvariantes(a) -> None:
    """Depois de uma PUBLICAÇÃO (que muda `resultado/*.json` e `dados/publicados.json` de propósito): regrava os sha256
    protegidos e registra o motivo. Confere antes que o publicado do C22 é byte a byte o `final/` validado."""
    slugs = slugs_do_escopo()
    antigo = ler(OUT / "invariantes.json")
    novo = _invariantes(slugs)
    mudou = sorted(k for k in novo if antigo.get(k) != novo[k] and not k.startswith("resultado/"))
    publicados = ler(ROOT / "dados" / "publicados.json")["slugs"]
    for s in slugs:
        if s in publicados:
            assert sha(ROOT / "resultado" / f"{s}.json") == sha(OUT / "final" / f"{s}.json"), f"{s}: resultado/ != final/"
    novos_resultados = sorted(k for k in novo if k.startswith("resultado/") and k not in antigo)
    log_p = OUT / "invariantes_log.json"
    log = ler(log_p) if log_p.exists() else []
    log.append({"utc": datetime.now(timezone.utc).isoformat(), "motivo": a.motivo, "alterados_fora_de_resultado": mudou,
                "resultados_novos": novos_resultados,
                "publicados_do_c22": sorted(s for s in slugs if s in publicados)})
    salvar(log_p, log)
    salvar(OUT / "invariantes.json", novo)
    print(json.dumps(log[-1], ensure_ascii=False, indent=1))


def cmd_preparar(a) -> None:
    import importar_manual as IM
    from espectro24 import featherless as F
    slugs = slugs_do_escopo()
    ambiente()
    OUT.mkdir(parents=True, exist_ok=True)
    # 1) `paises` do TMDB (gratuito), só o que falta no cache
    conf = {f["slug"]: f for f in ler(TMDB_CONFERENCIA)["filmes"]}
    falta = 0
    for s in slugs:
        assert conf[s]["estado"] == "validada", s
        if not (CACHE_DETALHE / f"{conf[s]['tmdb_id']}.json").exists():
            IM.paises_do_tmdb(conf[s]["tmdb_id"], cache=CACHE_DETALHE)
            falta += 1
    # 2) plano e saldo (gratuitos); o livro-caixa nasce vazio, com o teto desta sessão
    if not (OUT / "plano.json").exists():
        salvar(OUT / "plano.json", conta("v1/plan"))
    if not (OUT / "saldo_inicial.json").exists():
        salvar(OUT / "saldo_inicial.json", conta("credits/balance"))
    if not (OUT / "invariantes.json").exists():
        salvar(OUT / "invariantes.json", _invariantes(slugs))
    conferir_invariantes()
    sess = F.sessao_ambiente()
    print("detalhes TMDB baixados agora:", falta)
    print("sessão:", sess.resumo())
    print("saldo_inicial:", ler(OUT / "saldo_inicial.json"))


# ----------------------------------------------------------------------------------------------- rodar

def rodar_filme(slug: str) -> None:
    import etapa2_featherless as E2
    import publicar_condicoes as PC
    from espectro24 import condicoes as C
    from espectro24 import featherless as F
    from espectro24.config import BEST_OF_N
    from espectro24.validacao_publicado import validar_publicado

    ambiente()
    F.sessao_ambiente()
    conferir_invariantes()
    p = OUT / slug
    p.mkdir(parents=True, exist_ok=True)
    estado = ler(p / "estado.json") if (p / "estado.json").exists() else {}
    estado.update(slug=slug, inicio_utc=estado.get("inicio_utc") or datetime.now(timezone.utc).isoformat())
    chamadas = E2.Chamador(p, slug)

    # 1) montagem + rotulagem (a única chamada de LLM do montador)
    if not (p / "bullets.json").exists():
        salvar(p / "bullets.json", montar(slug, chamadas.texto("rotulagem")))
    doc = ler(p / "bullets.json")
    estado["validadores_bullets"] = {b["bucket"]: validar_publicado(b) if b["modo"] != "sem_analise"
                                     else {"passa_publicado": None, "estado": "sem_analise"} for b in doc["buckets"]}
    estado["rotulagem_telemetria"] = {k: v for k, v in (doc["eixos"].get("rotulagem") or {}).items()
                                      if k in ("n_chamadas", "falharam", "houve_retentativa")}
    salvar(p / "estado.json", estado)

    # 2) condições (DeepSeek, best-of-3) + R13 + a trava de `publicar_condicoes`
    cdest = p / "condicoes" / "condicoes.json"
    if not cdest.exists():
        salvar(cdest, C.gerar(doc, n=BEST_OF_N, provider="featherless", model=DS, gerar=chamadas.condicoes(DS)))
    estado["validadores_condicoes"] = E2.validar_condicoes(doc, ler(cdest))
    pdest = p / "condicoes" / "condicoes_publicaveis.json"
    try:
        bloco, n_ret = PC.aplicar_retiradas(slug, ler(cdest), doc)
        estado["condicoes_retiradas_r13"] = n_ret          # nome histórico: conta R13 E eixo `livre`
        estado["condicoes_retiradas"] = PC.condicoes_retiradas(slug, ler(cdest), doc)
        estado["condicoes_validar_bloco"] = {"avisos": PC.validar_bloco(slug, bloco, C.indexar(doc))}
        salvar(pdest, bloco)
    except Exception as e:  # noqa: BLE001 — a trava reprova: o filme fica fora, sem edição manual do texto
        estado["condicoes_validar_bloco"] = {"REPROVADO": f"{type(e).__name__}: {str(e)[:400]}"}
        if pdest.exists():
            pdest.unlink()
    estado.update(estado="gerado", fim_utc=datetime.now(timezone.utc).isoformat())
    salvar(p / "estado.json", estado)
    conferir_invariantes()
    print(slug, "gerado", F.sessao_ambiente().resumo(), flush=True)


def cmd_repescagem(a) -> None:
    """Refaz rotulagem e condições de filme cujo bucket foi regerado (`finetune/c22/repescagem/`). Arquiva o estado
    anterior em `_antes_repescagem/<slug>/` e MANTÉM `chamadas/` (prompt idêntico = resposta gravada, custo zero)."""
    import shutil
    for s in a.slugs:
        p = OUT / s
        ant = OUT / "_antes_repescagem" / s
        if (ant / ".repescagem").exists():
            raise SystemExit(f"{s}: já passou pela repescagem (UMA por filme); estado anterior em {ant}")
        if not ant.exists():                               # `repescagem_c22.py snapshot` já pode tê-lo feito
            ant.parent.mkdir(parents=True, exist_ok=True)
            shutil.copytree(p, ant)
            if (OUT / "final" / f"{s}.json").exists():
                shutil.copy(OUT / "final" / f"{s}.json", ant / "final.json")
        (ant / ".repescagem").write_text(datetime.now(timezone.utc).isoformat(), encoding="utf-8")
        for rel in ("bullets.json", "estado.json", "condicoes/condicoes.json", "condicoes/condicoes_publicaveis.json"):
            (p / rel).unlink(missing_ok=True)
        rodar_filme(s)


def cmd_condicao(a) -> None:
    """Regera UMA condição (`regenerar_item.py condicao`, retry direcionado do estágio) no MESMO livro-caixa de US$ 0,50."""
    import importacao_ponta_a_ponta as IPP
    import regenerar_item as RI
    IPP.TETO_USD = TETO_USD
    IPP.definir_out(OUT)
    IPP.conferir_invariantes = conferir_invariantes     # as nossas incluem caminhos da árvore `finetune`
    slug, tema_id = a.slugs
    print(json.dumps(RI.regenerar_condicao(OUT, slug, tema_id, a.problema or None), ensure_ascii=False, indent=1)[:3000])


def cmd_rodar(a) -> None:
    for s in a.slugs or slugs_do_escopo():
        rodar_filme(s)


# ----------------------------------------------------------------------------------------------- custo

def custo_por_estagio() -> tuple[dict, dict]:
    por = collections.defaultdict(lambda: [0.0, 0, 0, 0])
    por_filme = collections.defaultdict(lambda: collections.defaultdict(float))
    arq = OUT / "uso.jsonl"
    for l in (arq.read_text().splitlines() if arq.exists() else []):
        r = json.loads(l)
        c = r.get("custo_usd") or 0.0
        k = r.get("estagio") or "?"
        por[k][0] += c
        por[k][1] += 1
        por[k][2] += r.get("prompt_tokens") or 0
        por[k][3] += r.get("completion_tokens") or 0
        por_filme[r.get("slug") or "?"][k] += c
    return ({k: {"usd": round(v[0], 6), "chamadas": v[1], "tok_entrada": v[2], "tok_saida": v[3]}
             for k, v in por.items()},
            {s: {k: round(x, 6) for k, x in d.items()} for s, d in por_filme.items()})


def cmd_relatorio(a) -> None:
    from espectro24 import featherless as F
    ambiente()
    saida = {"sessao": F.sessao_ambiente().resumo()}
    saida["custo_por_estagio"], saida["custo_por_filme"] = custo_por_estagio()
    saida["custo_total_usd"] = round(sum(v["usd"] for v in saida["custo_por_estagio"].values()), 6)
    try:
        saida["saldo_final"] = conta("credits/balance")
        salvar(OUT / "saldo_final.json", saida["saldo_final"])
        ini = float(ler(OUT / "saldo_inicial.json")["balance_usd"])
        saida["debito_saldo_usd"] = round(ini - float(saida["saldo_final"]["balance_usd"]), 6)
    except Exception as e:  # noqa: BLE001
        saida["saldo_final"] = f"indisponivel: {type(e).__name__}"
    salvar(OUT / "custo.json", saida)
    print(json.dumps({k: saida[k] for k in saida if k != "custo_por_filme"}, ensure_ascii=False, indent=1))


# ----------------------------------------------------------------------------------------------- validar

def _relativo(obj):
    for v in [obj.get("eixos", {}).get("verificador", {}), *(obj.get("proveniencia_llm") or {}).values()]:
        if isinstance(v, dict) and isinstance(v.get("fonte"), str):
            try:
                v["fonte"] = str(Path(v["fonte"]).relative_to(ROOT))
            except ValueError:
                pass


def validar_um(slug: str) -> tuple[dict, dict | None]:
    """Os validadores de publicação de UM filme (os de `preparar_publicacao_29.carregar`, mais os da síntese
    local). Devolve `(relatório, documento final ou None)`. Nunca edita texto."""
    import etapa2_featherless as E2
    import publicar_condicoes as PC
    from espectro24 import condicoes as C
    from espectro24.validacao_publicado import validar_publicado

    r: dict = {"slug": slug, "problemas": []}
    p = OUT / slug
    est = ler(p / "estado.json") if (p / "estado.json").exists() else {}
    if est.get("estado") != "gerado":
        r["problemas"].append("filme não gerado")
        return r, None
    doc = ler(p / "bullets.json")
    if doc.get("slug") != slug:
        r["problemas"].append("slug do documento diverge")
    for b in doc["buckets"]:
        v = validar_publicado(b) if b["modo"] != "sem_analise" else {"passa_publicado": None}
        if v["passa_publicado"] is not True:
            r["problemas"].append(f"bucket {b['bucket']}: validadores de síntese reprovam "
                                  f"{[k for k, ok in (v.get('publicado') or {}).items() if ok is False]}")
        if b.get("quantidade_fallback") is None and any(t.get("quantidade_pendente") for t in b["temas"]):
            r["problemas"].append(f"bucket {b['bucket']}: pendente sem desfecho de fallback registrado")
    fi = doc["ficha"]
    ident = fi.get("identidade") or {}
    if not (ident.get("status") == "validada" and fi.get("tmdb_id") and ident.get("tmdb_id_letterboxd") == fi["tmdb_id"]):
        r["problemas"].append("identidade TMDB × Letterboxd não comprovada")
    for campo in ("poster_path", "sinopse_oficial", "generos"):
        if not fi.get(campo):
            r["problemas"].append(f"ficha sem {campo}")
    if not fi.get("paises"):
        r["problemas"].append("ficha sem paises")
    det = ler(CACHE_DETALHE / f"{fi['tmdb_id']}.json")
    if [c["iso_3166_1"] for c in det["production_countries"]] != fi.get("paises"):
        r["problemas"].append("paises divergem do detalhe do TMDB")
    if det.get("id") != fi["tmdb_id"] or abs(int(det["release_date"][:4]) - int(fi["ano"])) > 1:
        r["problemas"].append("detalhe do TMDB não confere com a ficha (id/ano)")
    if not (doc.get("eixos") or {}).get("verificador", {}).get("aplicado"):
        r["problemas"].append("eixos sem verificador aplicado")
    if (doc["eixos"].get("rotulagem") or {}).get("falharam"):
        r["problemas"].append(f"rotulagem falhou em {doc['eixos']['rotulagem']['falharam']}")
    ps = (doc.get("proveniencia_llm") or {}).get("sintese") or {}
    prov_esperada = SINTESE_ESPERADA.get(slug, ("local", MODELO_SINTESE))
    if (ps.get("provider"), ps.get("modelo")) != prov_esperada:
        r["problemas"].append(f"proveniência da síntese não é a esperada {prov_esperada}")
    from espectro24 import validacao_escrita as VE
    pc = p / "condicoes" / "condicoes_publicaveis.json"
    cb = est.get("condicoes_validar_bloco") or {}
    ocorrencias = VE.validar_script({**doc, "condicoes": ler(pc) if pc.exists() else {}})
    r["script_nao_latino"] = ocorrencias
    for o in ocorrencias:
        r["problemas"].append(f"script não latino em {o['local']}/{o['campo']}: {o['letras']} ({'/'.join(o['blocos'])})")
    if "REPROVADO" in cb or not pc.exists():
        r["problemas"].append(f"condições: {cb.get('REPROVADO', 'bloco publicável ausente')}")
        return r, None
    bloco = ler(pc)
    try:
        PC.validar_bloco(slug, bloco, C.indexar(doc))
    except Exception as e:  # noqa: BLE001
        r["problemas"].append(f"condições: {type(e).__name__}: {str(e)[:300]}")
    if bloco.get("modelo") != DS:
        r["problemas"].append("condições não são do DeepSeek V4.1")
    pend = [(b["bucket"], t["tema"]) for b in doc["buckets"] for t in b["temas"] if t.get("quantidade_pendente")]
    r["bullets_pendentes"] = pend
    r["n_condicoes"] = sum(len(bloco.get(l) or []) for l in C.LADOS)
    r["retidas_r13"] = est.get("condicoes_retiradas_r13")
    if r["problemas"]:
        return r, None
    final = copy.deepcopy(doc)
    final["condicoes"] = bloco
    _relativo(final)
    return r, final


def cmd_validar(a) -> None:
    conferir_invariantes()
    slugs = a.slugs or slugs_do_escopo()
    linhas, filmes = [], {}
    for s in slugs:
        r, final = validar_um(s)
        r["passa"] = final is not None
        linhas.append(r)
        if final is not None:
            salvar(OUT / "final" / f"{s}.json", final)
            filmes[s] = {"sha256": sha(OUT / "final" / f"{s}.json"),
                         "origem_buckets": {b["bucket"]: (final["proveniencia_llm"]["sintese"].get("buckets") or {}).get(
                             b["bucket"], {"origem": final["proveniencia_llm"]["sintese"].get("origem"),
                                           "quantidade_fallback": b.get("quantidade_fallback")})
                                            for b in final["buckets"]}}
        elif (OUT / "final" / f"{s}.json").exists():
            (OUT / "final" / f"{s}.json").unlink()
    from espectro24.config import SPEC_VERSION
    man = {"gerado_por": "scripts/montar_resultado_c22.py validar", "utc": datetime.now(timezone.utc).isoformat(),
           "spec_version": SPEC_VERSION, "filmes_validados": len(filmes), "filmes_reprovados": [l["slug"] for l in linhas if not l["passa"]],
           "bullets_pendentes": {l["slug"]: l["bullets_pendentes"] for l in linhas if l.get("bullets_pendentes")},
           "resultado_dir_inalterado": True, "filmes": filmes}
    salvar(OUT / "manifesto_resultado.json", man)
    salvar(OUT / "validacao.json", {"filmes": linhas})
    print(json.dumps({"validados": len(filmes), "reprovados": [(l["slug"], l["problemas"]) for l in linhas if not l["passa"]],
                      "bullets_pendentes": man["bullets_pendentes"]}, ensure_ascii=False, indent=1))


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    for nome, fn in (("seco", cmd_seco), ("preparar", cmd_preparar), ("rodar", cmd_rodar),
                     ("validar", cmd_validar), ("relatorio", cmd_relatorio),
                     ("reinvariantes", cmd_reinvariantes), ("repescagem", cmd_repescagem),
                     ("condicao", cmd_condicao)):
        s = sub.add_parser(nome)
        s.add_argument("slugs", nargs="*")
        s.add_argument("--motivo", default="")
        s.add_argument("--problema", default="")
        s.set_defaults(fn=fn)
    a = ap.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
