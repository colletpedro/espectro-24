"""Rodada 2 — alvos do SFT-r2: plano, síntese, condições e seleção. Especificação: `rodada2/PREREGISTRO_ALVOS.md`.

    plano            (Mac)          filmes, entradas congeladas e reamostras, UMA vez -> alvos/plano.json, alvos/entrada/
    sintese          (Mac, PAGO)    um alvo por item, retomável                       -> alvos/sintese/
    condicoes        (Mac, PAGO)    um exemplo por filme, retomável                   -> alvos/condicoes/
    selecionar       (Mac)          exclusões por código e medidas                    -> alvos/candidatos.json
    preparar-limpeza (Mac)          \\
    julgar, noite    (Windows)       } `rodada2_limpeza.py`                           -> alvos/limpeza/
    resumir                         /

Item = `<slug>__<bucket>__o` (amostra original), `__n` (reamostra só com novas) ou `__s` (com sobreposição).

**Retomada.** Toda resposta paga é gravada na hora, no arquivo do item. Na volta, as respostas já pagas são reusadas na
mesma ordem (mesmo system e mesma mensagem) antes de qualquer chamada nova: nada é gerado de novo. Falha de transporte
é retomável; resposta quebrada duas vezes e JSON inválido são finais (`sem_alvo`). Cada chamada que falha prende
~US$ 0,06 de reserva no livro-caixa, então a etapa para com `MAX_ERROS` itens em erro ou com mais de `MAX_PRESAS`
reservas presas novas (adendo, §3).

**Threads.** O livro-caixa (`espectro24/featherless.py`) abre uma conexão sqlite por chamada, reserva o pior caso sob
`BEGIN IMMEDIATE` e escreve `uso.jsonl` dentro da mesma transação: é seguro entre threads (testado).
"""
from __future__ import annotations

import argparse
import collections
import importlib.util
import json
import os
import random
import sqlite3
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import rodada2_piloto as P  # noqa: E402
import rodada2_testes as T  # noqa: E402
from rodada2_testes import agora, ler  # noqa: E402

RAIZ, FINETUNE, BUCKETS = T.RAIZ, T.FINETUNE, P.BUCKETS
PASTA = FINETUNE / "rodada2" / "alvos"
ARQ_PLANO = PASTA / "plano.json"
DIR_ENTRADA = PASTA / "entrada"
DIR_SINTESE = PASTA / "sintese"
DIR_CONDICOES = PASTA / "condicoes"
ARQ_CANDIDATOS = PASTA / "candidatos.json"
ARQ_CUSTO = PASTA / "custo_api.json"
ARQ_PREREGISTRO = FINETUNE / "rodada2" / "PREREGISTRO_ALVOS.md"
ARQ_SPLIT = FINETUNE / "split.json"
MAIN_PADRAO = RAIZ / "execucoes" / f"main-{P.COMMIT_MAIN}"
CONSENSO = "resultado/votacao-3/consenso_verificado.jsonl"

SEMENTE = "20270101"
N_FILMES = {"treino": 109, "validacao": 8}
MIN_NOVA, MIN_SOBREPOSTA = 40, 20
TIPOS = {"original": "o", "reamostra_nova": "n", "reamostra_sobreposta": "s"}
ESPERADO_FASE1 = {"reamostra_nova": 27, "reamostra_sobreposta": 47,
                  "nova_por_bucket": {"negativas": 5, "medianas": 10, "positivas": 12}}
FINAIS = ("ok", "sem_alvo")
MAX_ERROS = 3
MAX_PRESAS = 4


def gravar(p: Path, d) -> None:
    """Como `T.gravar`, mas atômico: queda no meio da escrita não perde resposta paga."""
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + ".tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    os.replace(tmp, p)


def item_id(slug: str, bucket: str, tipo: str) -> str:
    return f"{slug}__{bucket}__{TIPOS[tipo]}"


# =========================================================================== filmes

def proibidos() -> dict[str, set[str]]:
    import reserva_avaliacao as RA
    r, split, c22 = ler(RA.RESERVA), ler(ARQ_SPLIT), ler(FINETUNE / "c22" / "escopo.json")
    return {"reservados": set(r["reservados"]), "dev": set(r["dev"]),
            "c22_incluidos": {x["slug"] for x in c22["incluidos"]},
            "c22_excluidos": {x["slug"] for x in c22["excluidos"]},
            "teste_rodada1": set(split["teste"]), "cautela": set(RA.EXCLUIR_DA_RESERVA)}


def permitidos() -> dict[str, list[str]]:
    split = ler(ARQ_SPLIT)
    return {"treino": sorted(set(split["treino"]) | set(ler(P.ARQ_PLANO)["elegiveis"])),
            "validacao": sorted(split["validacao"])}


def recusar_proibidos(filmes: dict[str, list[str]]) -> None:
    """Aborta com filme proibido, fora da lista do pré-registro ou nos dois conjuntos."""
    ruins = {k: sorted(v & {s for fs in filmes.values() for s in fs}) for k, v in proibidos().items()}
    ruins = {k: v for k, v in ruins.items() if v}
    if ruins:
        raise SystemExit(f"alvos: filmes proibidos: {ruins}")
    ok = permitidos()
    fora = {c: sorted(set(fs) - set(ok[c])) for c, fs in filmes.items() if set(fs) - set(ok[c])}
    if fora:
        raise SystemExit(f"alvos: filmes fora da lista do pré-registro: {fora}")
    if set(filmes.get("treino", ())) & set(filmes.get("validacao", ())):
        raise SystemExit("alvos: filme no treino e na validação")


# =========================================================================== reamostras

def novas_do_bucket(todas: list, bucket: str, originais: set[str], recusadas) -> list:
    """Reviews novas, pela definição do pré-registro: 150 caracteres ou mais, sem spoiler, fora da amostra original,
    e que a seleção de produção aceitaria (texto completo, não recusada, não resumo de trama)."""
    from espectro24 import selecao as S
    from espectro24.config import MIN_CHARS
    niveis = set(S.mapa_de_niveis(S.FRONTEIRAS)[bucket])
    return [r for r in todas if r.nivel in niveis and r.texto_completo and not r.spoiler_flag and r.n_chars >= MIN_CHARS
            and r.id not in originais and r.id not in recusadas and not S.e_resumo_de_trama(r.texto)]


def reamostrar(slug: str, bucket: str, todas: list, originais: list[str], recusadas, hist: dict, orc: dict):
    """(tipo, BucketResult, n novas na amostra) ou (None, None, 0). No máximo uma reamostra por bucket."""
    from espectro24 import selecao as S
    from espectro24.config import COTA_POR_BUCKET
    from espectro24.pipeline import montar_buckets
    novas = {r.id for r in novas_do_bucket(todas, bucket, set(originais), recusadas)}
    if len(novas) < MIN_SOBREPOSTA:
        return None, None, 0
    if len(novas) >= MIN_NOVA:
        tipo, pool, excluir, kw = "reamostra_nova", todas, frozenset(recusadas) | set(originais), {}
    else:
        falta = min(COTA_POR_BUCKET - len(novas), len(originais))
        fica = novas | set(random.Random(f"{SEMENTE}:{slug}:{bucket}").sample(originais, falta))
        # a seleção de produção sobre exatamente estas reviews: ordem, modo e piso saem dela, e nenhuma fica de fora
        tipo, pool, excluir, kw = ("reamostra_sobreposta", [r for r in todas if r.id in fica], frozenset(recusadas),
                                   {"min_chars": 0, "cascata": []})
    sel = S.selecionar(pool, hist or None, cota_por_bucket=COTA_POR_BUCKET, orcamento_paginas_por_nivel=orc,
                       excluir_ids=excluir, **kw)
    b = {x.nome: x for x in montar_buckets(sel, None)}[bucket]
    ids = [r.viewing_id for r in b.reviews_analisadas]
    n_novas = len(set(ids) & novas)
    if tipo == "reamostra_nova" and (len(ids) != COTA_POR_BUCKET or n_novas != len(ids)):
        raise SystemExit(f"{slug}/{bucket}: a reamostra nova saiu com {n_novas} novas em {len(ids)}")
    if tipo == "reamostra_sobreposta" and set(ids) != fica:
        raise SystemExit(f"{slug}/{bucket}: a reamostra sobreposta perdeu reviews")
    return tipo, b, n_novas


# =========================================================================== plano (Mac, US$ 0)

def prompts_sha256() -> dict:
    """sha256 dos prompts que as etapas pagas usam, lidos do `src` carregado."""
    import comum as K
    from espectro24 import condicoes as C, rotulagem as R
    from espectro24.synthesize import build_system_prompt
    return {"sintese": {b: K.sha256_texto(build_system_prompt(b)) for b in BUCKETS},
            "condicoes": K.sha256_texto(C.prompt_de(C.VARIANTE_EXPERIMENTO)),
            "condicoes_variante": C.VARIANTE_EXPERIMENTO, "rotulagem": K.sha256_texto(R.build_system_prompt())}


def cmd_plano(a) -> None:
    import comum as K
    import c22
    import gerar_sintese_teste as G
    import rodada2_api as A
    T.preferir_src_main()
    from espectro24.bruto import carregar
    from espectro24.preco import FEATHERLESS_PRECOS
    from espectro24.prosa_local import _buckets_do_bruto
    from espectro24.recusas import ids_recusados
    if ARQ_PLANO.exists():
        raise SystemExit(f"{ARQ_PLANO} já existe: o plano é feito UMA vez")
    main_ = Path(a.main)
    filmes = permitidos()
    recusar_proibidos(filmes)
    if {c: len(v) for c, v in filmes.items()} != N_FILMES:
        raise SystemExit(f"PARE: {({c: len(v) for c, v in filmes.items()})}, o pré-registro diz {N_FILMES}")
    prompts, piloto = prompts_sha256(), ler(P.ARQ_PLANO)
    if prompts["sintese"] != piloto["sistemas_sha256"]:
        raise SystemExit("o prompt de síntese não é o do piloto: confira o src")
    do_piloto = {(p["slug"], p["bucket"]): p for p in piloto["pares"]}
    tok = K.carregar_tokenizer(G.TOKENIZER, a.tokenizers or K.TOKENIZERS_DIR_PADRAO)
    itens, bruto_sha = [], {}

    def item(slug, conjunto, tipo, b, n_novas, disponiveis=None) -> dict:
        iid = item_id(slug, b.nome, tipo)
        if b.modo == "sem_analise":
            raise SystemExit(f"{iid}: sem_analise")
        s, u = K.prompt_sintese(b)
        d = c22.entrada_do_bucket(slug, b)
        if K.sha256_texto(s) != prompts["sintese"][b.nome] or K.prompt_sintese(P.bucket_da_entrada(d))[1] != u:
            raise SystemExit(f"{iid}: a entrada congelada não reproduz o prompt")
        d["user_sha256"] = K.sha256_texto(u)
        pil = do_piloto.get((slug, b.nome)) if tipo == "original" else None
        if pil and pil["user_sha256"] != d["user_sha256"]:
            raise SystemExit(f"{iid}: a mensagem não é a do piloto")
        gravar(DIR_ENTRADA / f"{iid}.json", d)
        arq_p = P.DIR_SINTESE / "api" / f"{slug}__{b.nome}.json"
        n = len(d["reviews"])
        return {"id": iid, "slug": slug, "bucket": b.nome, "conjunto": conjunto, "tipo": tipo, "n_reviews": n,
                "novas_disponiveis": disponiveis, "n_novas": n_novas, "n_sobrepostas": None if n_novas is None else n - n_novas,
                "tokens_prompt": K.contar(tok, K.chat("qwen", s, u, None)), "user_sha256": d["user_sha256"],
                "entrada_sha256": K.sha256_arquivo(DIR_ENTRADA / f"{iid}.json"), "do_piloto": bool(pil),
                "piloto_sha256": K.sha256_arquivo(arq_p) if pil else None}

    # validação, originais e reamostras, nesta ordem: é a da geração, e a reamostra é o que menos falta faz
    for conjunto in ("validacao", "treino"):
        for slug in filmes[conjunto]:
            coleta = ler(main_ / "resultado" / f"{slug}.json")["coleta"]
            bs = {b.nome: b for b in _buckets_do_bruto(slug, coleta, main_ / "dados" / "bruto")}
            _, todas = carregar(slug, raiz=main_ / "dados" / "bruto")
            hist, orc = ({float(k): v for k, v in (coleta.get(c) or {}).items()}
                         for c in ("histograma_bruto", "orcamento_paginas_por_nivel"))
            bruto_sha[slug] = {n: K.sha256_arquivo(main_ / "dados" / "bruto" / slug / n)
                               for n in ("meta.json", "reviews.jsonl")}
            rec = ids_recusados(slug)
            for nome in BUCKETS:
                orig = [r.viewing_id for r in bs[nome].reviews_analisadas]
                disp = len(novas_do_bucket(todas, nome, set(orig), rec))
                itens.append(item(slug, conjunto, "original", bs[nome], None, disp))
                if conjunto == "treino":
                    tipo, b, n_novas = reamostrar(slug, nome, todas, orig, rec, hist, orc)
                    if tipo:
                        itens.append(item(slug, conjunto, tipo, b, n_novas, disp))
    itens.sort(key=lambda p: (p["conjunto"] != "validacao", p["tipo"] != "original", p["slug"],
                              BUCKETS.index(p["bucket"])))
    if len({p["id"] for p in itens}) != len(itens):
        raise SystemExit("ids repetidos no plano")
    contagem = contar(itens)
    fora = proibidos()
    gravar(ARQ_PLANO, {
        "gerado_por": "scripts/finetune/rodada2_alvos.py plano", "criado_em": agora(), "commit_main": P.COMMIT_MAIN,
        "preregistro_sha256": K.sha256_arquivo(ARQ_PREREGISTRO), "semente": SEMENTE, "filmes": filmes,
        "filmes_sha256": {c: K.sha256_texto("\n".join(v)) for c, v in filmes.items()},
        "exclusoes": {k: {"n": len(v), "sha256": K.sha256_texto("\n".join(sorted(v))), "slugs": sorted(v)}
                      for k, v in fora.items()},
        "n_excluidos_distintos": len(set().union(*fora.values())),
        "sistemas_sha256": prompts["sintese"], "prompts_sha256": prompts,
        "split_sha256": K.sha256_arquivo(ARQ_SPLIT), "reserva_sha256": K.sha256_arquivo(T.ARQ_RESERVA),
        "piloto_plano_sha256": K.sha256_arquivo(P.ARQ_PLANO),
        "fontes_sha256": {c: K.sha256_arquivo(main_ / c) for c in ("dados/publicados.json", CONSENSO)},
        "bruto_sha256": bruto_sha,
        "api": {"modelo": A.MODELO, "provedor": A.HOST, "teto_usd_fase1": A.TETO_USD,
                "preco_usd_por_token": {k: str(FEATHERLESS_PRECOS[A.MODELO][k]) for k in ("prompt", "completion")}},
        "contagem": contagem, "esperado_fase1": ESPERADO_FASE1, "itens": itens})
    print(json.dumps(contagem, ensure_ascii=False, indent=1))
    print(f"tokens do prompt: máx. {max(p['tokens_prompt'] for p in itens)} · sha256 {K.sha256_arquivo(ARQ_PLANO)}")


def contar(itens: list[dict]) -> dict:
    c = collections.Counter(f"{p['conjunto']}|{p['tipo']}" for p in itens)
    nova = [p for p in itens if p["tipo"] == "reamostra_nova"]
    return {"itens": len(itens), "por_conjunto_e_tipo": dict(c), "do_piloto": sum(p["do_piloto"] for p in itens),
            "nova_por_bucket": {b: sum(p["bucket"] == b for p in nova) for b in BUCKETS},
            "filmes_com_nova": len({p["slug"] for p in nova}),
            "sobreposta_por_bucket": {b: sum(p["bucket"] == b and p["tipo"] == "reamostra_sobreposta" for p in itens)
                                      for b in BUCKETS}}


# =========================================================================== peças das etapas pagas

def carregar_plano() -> dict:
    plano = ler(ARQ_PLANO)
    recusar_proibidos(plano["filmes"])
    todos = {c: set(v) for c, v in plano["filmes"].items()}
    ruins = [p["id"] for p in plano["itens"] if p["slug"] not in todos[p["conjunto"]]]
    if ruins:
        raise SystemExit(f"plano com item fora da lista de filmes: {ruins[:5]}")
    return plano


def conferir_item(p: dict):
    """O `BucketResult` da entrada congelada; aborta se entrada ou mensagem não forem as do plano."""
    import comum as K
    from espectro24 import synthesize as S
    arq = DIR_ENTRADA / f"{p['id']}.json"
    if K.sha256_arquivo(arq) != p["entrada_sha256"]:
        raise SystemExit(f"{arq.name}: a entrada mudou desde o plano")
    b = P.bucket_da_entrada(ler(arq))
    if K.sha256_texto(S.build_user_message(b)) != p["user_sha256"]:
        raise SystemExit(f"{arq.name}: a mensagem do usuário não é a do plano")
    return b


class Chamador:
    """Chamadas de UM item: reusa as respostas já pagas, na ordem em que vieram, e grava cada resposta nova na hora."""

    def __init__(self, anteriores: list[dict], ao_pagar, api):
        self.fila = collections.defaultdict(collections.deque)
        for r in anteriores:
            self.fila[(r["estagio"], r["system_sha256"], r["user_sha256"])].append(r)
        self.feitas: list[dict] = []
        self.ao_pagar, self.api = ao_pagar, api

    def todas(self) -> list[dict]:
        """As desta execução e as pagas que ainda não foram reusadas: nada se perde se ela parar no meio."""
        return self.feitas + [r for f in self.fila.values() for r in f]

    def __call__(self, system: str, user: str, *, estagio: str, slug: str, bucket: str | None = None) -> dict:
        import comum as K
        chave = (estagio, K.sha256_texto(system), K.sha256_texto(user))
        if self.fila[chave]:
            r = self.fila[chave].popleft()
            self.feitas.append(r)
            return r
        r = {"estagio": chave[0], "system_sha256": chave[1], "user_sha256": chave[2],
             **self.api(system, user, estagio=estagio, slug=slug, bucket=bucket), "ts": agora()}
        self.feitas.append(r)
        self.ao_pagar(self.todas())
        return r


def reservas_presas() -> int:
    """Reservas `incerta` no livro-caixa: chamadas que falharam e seguem contando contra o teto."""
    import rodada2_api as A
    arq = A.SESSAO / "caixa.sqlite3"
    if not arq.exists():
        return 0
    db = sqlite3.connect(arq, timeout=30)
    try:
        return db.execute("SELECT count(*) FROM chamadas WHERE estado='incerta'").fetchone()[0]
    finally:
        db.close()


def conferir_presas(antes: int) -> None:
    novas = reservas_presas() - antes
    if novas > MAX_PRESAS:
        raise SystemExit(f"PARADA: {novas} reservas presas novas no livro-caixa (limite {MAX_PRESAS}). Veja a causa das "
                         "quedas e rode de novo (retoma).")


def em_paralelo(itens: list, fazer, trabalhadores: int) -> None:
    """`fazer(item) -> (linha, erro?)`. Antes de cada item confere as reservas presas desta execução. `Pare`, teto ou
    qualquer exceção não prevista param tudo; `MAX_ERROS` itens com erro de transporte também. Quem já começou termina
    e é gravado."""
    parar, trava, erros, n = threading.Event(), threading.Lock(), [], [0]
    presas_antes = reservas_presas()

    def um(x):
        if parar.is_set():
            return
        try:
            conferir_presas(presas_antes)
            linha, erro = fazer(x)
        except BaseException:
            parar.set()
            raise
        with trava:
            n[0] += 1
            if erro:
                erros.append(linha)
                if len(erros) >= MAX_ERROS:
                    parar.set()
            print(f"[{n[0]}/{len(itens)}] {linha}", flush=True)

    with ThreadPoolExecutor(max_workers=trabalhadores) as ex:
        futuros = [ex.submit(um, x) for x in itens]
        try:
            for f in futuros:
                f.result()
        except BaseException:                                 # inclui Ctrl+C: a fila não continua sozinha
            parar.set()
            raise
    if len(erros) >= MAX_ERROS:
        raise SystemExit(f"PARADA: {len(erros)} itens com erro de transporte; cada tentativa falha prende reserva no "
                         "livro-caixa. Veja a causa e rode de novo (retoma).")


def preparar_pago(a, plano: dict) -> dict:
    import comum as K
    import rodada2_api as A
    if "_guarda" in sys.modules:
        raise SystemExit("a trava sem rede (`_guarda`) está carregada: a parte paga não pode importar c22 nem G")
    if not 1 <= a.trabalhadores <= 3:
        raise SystemExit("o pré-registro permite no máximo 3 chamadas por vez")
    if prompts_sha256() != plano["prompts_sha256"] or plano["api"]["modelo"] != A.MODELO:
        raise SystemExit("o src ou o modelo não é o do plano")
    for c, sha in plano["fontes_sha256"].items():
        if K.sha256_arquivo(Path(a.main) / c) != sha:
            raise SystemExit(f"{c} não é o do plano")
    conf = A.preparar(Path(a.env))
    print(conf, flush=True)
    return conf


def fechar_pago(conf: dict) -> None:
    import rodada2_api as A
    try:
        saldo = A.conta("credits/balance").get("balance_usd")
    except Exception as e:  # noqa: BLE001 — não esconde a causa da parada
        saldo = f"indisponível: {type(e).__name__}"
    gravar(ARQ_CUSTO, {"ts": agora(), "conferencia": conf, "teto_fase1_usd": A.TETO_USD,
                       "por_estagio": A.custo_por_estagio(),
                       "saldo_depois_usd": saldo})
    print(ARQ_CUSTO.read_text(encoding="utf-8"), flush=True)


# =========================================================================== síntese (PAGO)

def arq_sintese(iid: str) -> Path:
    return DIR_SINTESE / f"{iid}.json"


def final(arq: Path) -> bool:
    return arq.exists() and ler(arq).get("estado") in FINAIS


def sintetizar(p: dict, api) -> dict:
    """Um item, da entrada congelada ao registro gravado. `api` é `rodada2_api.chamar` (ou um falso, nos testes)."""
    import rodada2_api as A
    from espectro24 import synthesize as S
    arq = arq_sintese(p["id"])
    antes = ler(arq) if arq.exists() else {}
    reg = {**{k: p[k] for k in ("id", "slug", "bucket", "tipo", "conjunto", "user_sha256", "entrada_sha256")},
           "modelo": A.MODELO, "origem": "featherless", "ts": agora(), "estado": "erro",
           "erros_anteriores": antes.get("erros_anteriores", []) + ([antes["erro"]] if antes.get("erro") else [])}
    b = conferir_item(p)
    ch = Chamador(antes.get("tentativas", []), lambda ts: gravar(arq, {**reg, "tentativas": ts}), api)
    vistas: list = []
    quedas: list = []

    def fazer(system, user):
        try:
            return ch(system, user, estagio="alvos_sintese", slug=p["slug"], bucket=p["bucket"])
        except (S.LLMError, TimeoutError) as e:     # a guarda de quantidade engole a da chamada extra
            quedas.append(e)
            raise
    try:
        r = P.produzir(b, A.MODELO, A.cliente_conferido(fazer, vistas))
        if quedas:
            raise quedas[0]
        reg.update(r)
        if r["quantidade_fallback"] == "recusado_erro_chamada":             # sem queda, só resta a resposta quebrada
            reg["chamada_extra"] = "resposta_quebrada_duas_vezes"
        reg["estado"] = "ok" if reg["json_parseia"] else "sem_alvo"
        if not reg["json_parseia"]:
            reg["motivo"] = "json_invalido"
    except S.LLMError as e:
        if not quedas and str(e).startswith("resposta quebrada duas vezes"):
            reg.update(estado="sem_alvo", motivo="resposta_quebrada", detalhe=str(e))
        else:
            reg["erro"] = f"{type(e).__name__}: {str(e)[:300]}"
    except TimeoutError as e:
        reg["erro"] = f"{type(e).__name__}: {e}"
    finally:                                                  # resposta paga nunca se perde
        for r, v in zip(ch.feitas, vistas):
            r["recusada"] = v["recusada"]
        reg["tentativas"] = ch.todas()
        reg["n_chamadas"] = len(reg["tentativas"])
        gravar(arq, reg)
    return reg


def importar_do_piloto(p: dict) -> str | None:
    """Copia a saída do piloto para o item. Ela é refeita pela produção só com as respostas gravadas (sem chamada): a
    resposta que valeu tem de passar em `motivo_quebrada` e o resultado tem de ser o gravado. Devolve o motivo se não."""
    import comum as K
    import rodada2_api as A
    orig = P.DIR_SINTESE / "api" / f"{p['slug']}__{p['bucket']}.json"
    if K.sha256_arquivo(orig) != p["piloto_sha256"]:
        raise SystemExit(f"{orig.name}: a saída do piloto mudou desde o plano")
    d = ler(orig)
    if d["user_sha256"] != p["user_sha256"] or d["modelo"] != A.MODELO \
            or any(t["modelo_efetivo"] != A.MODELO for t in d["tentativas"]):
        raise SystemExit(f"{orig.name}: mensagem ou modelo diferente do plano")
    ts = [{"estagio": "piloto_sintese_api", "user_sha256": p["user_sha256"], **t} for t in d["tentativas"]]
    fila, vistas = collections.deque(ts), []

    def gravada(system, _user):
        if not fila or fila[0]["system_sha256"] != K.sha256_texto(system):
            raise LookupError("a produção pediu uma chamada que o piloto não fez")
        return fila.popleft()
    try:
        r = P.produzir(conferir_item(p), A.MODELO, A.cliente_conferido(gravada, vistas))
    except LookupError as e:
        return str(e)
    if fila or not r["json_parseia"] or r["bucket_final"] != d["bucket_final"]:
        return "a produção não reproduz a saída gravada"
    gravar(arq_sintese(p["id"]), {
        **{k: p[k] for k in ("id", "slug", "bucket", "tipo", "conjunto", "user_sha256", "entrada_sha256")},
        "modelo": A.MODELO, "origem": "piloto", "origem_arquivo": orig.relative_to(RAIZ).as_posix(),
        "origem_sha256": p["piloto_sha256"], "ts": agora(), **r, "estado": "ok", "tentativas": vistas,
        "n_chamadas": len(vistas)})
    return None


def cmd_sintese(a) -> None:
    T.preferir_src_main()
    import rodada2_api as A
    plano = carregar_plano()
    for p in plano["itens"]:
        if p["do_piloto"] and not arq_sintese(p["id"]).exists():
            motivo = importar_do_piloto(p)
            print(f"piloto {p['id']}: {'copiado' if motivo is None else 'NÃO copiado, será gerado: ' + motivo}", flush=True)
    falta = [p for p in plano["itens"] if not final(arq_sintese(p["id"]))]
    print(f"síntese: {len(plano['itens']) - len(falta)} prontos, {len(falta)} a fazer", flush=True)
    for p in falta:
        conferir_item(p)                                      # tudo conferido antes de gastar
    falta = falta[:a.limite] if a.limite is not None else falta
    if not falta:
        return
    conf = preparar_pago(a, plano)

    def fazer(p):
        t0 = time.time()
        r = sintetizar(p, A.chamar)
        extra = r.get("erro") or r.get("motivo") or ""
        return (f"{p['id']}: {r['estado']} {extra} · {r['n_chamadas']} chamada(s) · {time.time() - t0:.0f} s",
                r["estado"] == "erro")
    try:
        em_paralelo(falta, fazer, a.trabalhadores)
    finally:
        fechar_pago(conf)


def alvo_da_sintese(reg: dict) -> str:
    """O texto-alvo do SFT, como na rodada 1."""
    import comum as K
    return K.serializar_alvo(K.alvo_publicado({"bucket": reg["bucket"], **reg["bucket_final"]}))


def motivos_sintese(reg: dict) -> list[str]:
    """Exclusões por código do pré-registro. Vazio = é alvo. Quantidade residual não exclui."""
    from espectro24 import validacao_escrita as VE
    if reg["estado"] == "sem_alvo":
        return [reg["motivo"]]
    bf = reg["bucket_final"]
    m = [] if len(bf["temas"]) == 6 else ["numero_de_temas"]
    m += [k for k in ("idioma_invalido", "escopo_suspeito") if bf[k]]
    return m + (["letra_nao_latina"] if VE.validar_script({"buckets": [{"bucket": reg["bucket"], **bf}]}) else [])


# =========================================================================== condições (PAGO)

def publicar_condicoes(main_: Path):
    """`scripts/publicar_condicoes.py` da árvore de main (o da worktree é mais velho)."""
    nome = "_publicar_condicoes_main"
    if nome not in sys.modules:
        spec = importlib.util.spec_from_file_location(nome, Path(main_) / "scripts" / "publicar_condicoes.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        sys.modules[nome] = mod
    return sys.modules[nome]


def documento_do_filme(slug: str, main_: Path, sinteses: dict[str, dict], rotular) -> dict:
    """O documento que `condicoes.gerar` e a R13 leem, pelo montador de produção, sem ficha. `rotular` é a única chamada."""
    import rodada2_api as A
    from espectro24 import pipeline as PP
    from espectro24.montagem_offline import montar_documento
    am = PP.amostra_do_bruto(slug, raiz=Path(main_) / "dados" / "bruto")
    for b in BUCKETS:
        congelados = [r["viewing_id"] for r in ler(DIR_ENTRADA / f"{item_id(slug, b, 'original')}.json")["reviews"]]
        if [r.id for r in am[b]] != congelados:
            raise SystemExit(f"{slug}/{b}: a amostra do bruto não é a da entrada congelada")
    return montar_documento(slug, bruto_raiz=Path(main_) / "dados" / "bruto", consenso_path=Path(main_) / CONSENSO,
                            sintese=sinteses, ficha=None, rotular=rotular, modelo_rotulagem=A.MODELO,
                            fonte_registrada=CONSENSO)


def alvo_das_condicoes(bloco: dict) -> str:
    """O JSON que o prompt pede, montado da saída final. `extrair` dele devolve as condições e recusas do bloco."""
    import comum as K
    return K.serializar_alvo({
        **{lado: [{"texto": c["texto"], "tema_origem": c["tema_origem"]} for c in bloco[lado]]
           for lado in ("vale_a_pena", "talvez_evite")},
        "sem_condicao": [{k: r[k] for k in ("tema_origem", "regra", "motivo")} for r in bloco["sem_condicao_publicavel"]]})


def conferir_ida_e_volta(bloco: dict, alvo: str) -> bool:
    from espectro24 import condicoes as C
    lido = C.extrair(alvo)
    return all([(c["tema_origem"], c["texto"]) for c in lido[l]] == [(c["tema_origem"], c["texto"]) for c in bloco[l]]
               for l in C.LADOS) and [tuple(r[k] for k in ("tema_origem", "regra", "motivo")) for r in lido["sem_condicao"]] \
        == [tuple(r[k] for k in ("tema_origem", "regra", "motivo")) for r in bloco["sem_condicao_publicavel"]]


def motivos_condicoes(slug: str, bloco: dict | None, doc: dict, main_: Path) -> list[str]:
    """Por que o filme NÃO entra (vazio = entra). Filme que falha sai inteiro."""
    from espectro24 import condicoes as C, validacao_escrita as VE
    PC = publicar_condicoes(main_)
    if bloco is None:
        return ["sem_bloco"]
    m = [nome for nome, campo in (("condicao_descartada", "descartadas"), ("recusa_invalida", "recusas_invalidas"),
                                  ("par_desfeito", "par_desfeito")) if bloco.get(campo)]
    if any(bloco["temas_saltados"].values()):
        m.append("tema_sem_resposta")
    if (doc["eixos"].get("rotulagem") or {}).get("falharam"):
        m.append("rotulagem_falhou")
    try:
        m += sorted(set(PC.motivos_de_retirada(slug, bloco, doc).values()))
        PC.validar_bloco(slug, bloco, C.indexar(doc))
    except PC.CondicaoInvalida as e:
        m.append(f"validar_bloco: {e}")
    if VE.validar_script({"condicoes": bloco}):
        m.append("letra_nao_latina")
    if not conferir_ida_e_volta(bloco, alvo_das_condicoes(bloco)):
        m.append("ida_e_volta")
    return m


def cortada(r: dict) -> bool:
    return r["finish_reason"] != "stop"


def inteira(r: dict) -> str:
    """Resposta cortada conta como inválida (adendo, §4): vazia, mesmo que o JSON parseie."""
    return "" if cortada(r) else r["texto"]


def condicionar(slug: str, conjunto: str, main_: Path, sinteses: dict[str, dict], api) -> dict:
    """Um filme: rotulagem dos temas, condições best-of-N com a retentativa, motivos e alvo. `sinteses` = registros."""
    import comum as K
    import rodada2_api as A
    from espectro24 import condicoes as C, synthesize as S
    from espectro24.config import BEST_OF_N, LLM_MAX_TOKENS
    arq = DIR_CONDICOES / f"{slug}.json"
    antes = ler(arq) if arq.exists() else {}
    reg = {"slug": slug, "conjunto": conjunto, "modelo": A.MODELO, "max_tokens": LLM_MAX_TOKENS, "best_of": BEST_OF_N,
           "sinteses_sha256": {b: K.sha256_arquivo(arq_sintese(r["id"])) for b, r in sinteses.items()},
           "ts": agora(), "estado": "erro", "entra": False,
           "erros_anteriores": antes.get("erros_anteriores", []) + ([antes["erro"]] if antes.get("erro") else [])}
    if antes and antes["sinteses_sha256"] != reg["sinteses_sha256"]:
        raise SystemExit(f"{slug}: a síntese mudou desde as chamadas de condições já pagas")
    ch = Chamador(antes.get("chamadas", []), lambda cs: gravar(arq, {**reg, "chamadas": cs}), api)
    grave: list = []

    def rotular(system, user, _modelo):
        try:
            return inteira(ch(system, user, estagio="alvos_rotulagem", slug=slug))
        except Exception as e:      # `rotular_bucket` engole a exceção e daria "livre": ela é levantada depois
            grave.append(e)
            raise

    def gerar(system, user):
        t0 = time.monotonic()
        r = ch(system, user, estagio="alvos_condicoes", slug=slug)
        uso = {**r["uso"], "cache_hit_tokens": 0, "cache_miss_tokens": r["uso"]["prompt_tokens"]}
        return inteira(r), uso, time.monotonic() - t0
    try:
        doc = documento_do_filme(slug, main_, {b: r["bucket_final"] for b, r in sinteses.items()}, rotular)
        fatais = [e for e in grave if not isinstance(e, (S.LLMError, TimeoutError))]       # teto, por exemplo
        if fatais or (grave and doc["eixos"]["rotulagem"]["falharam"]):
            raise (fatais or grave)[0]
        b = C.montar_briefing(doc)
        reg["system"] = C.prompt_de(C.VARIANTE_EXPERIMENTO)
        reg["user"] = C.serializar_briefing(b, variante=C.VARIANTE_EXPERIMENTO)
        bloco = C.gerar(doc, n=BEST_OF_N, provider="featherless", model=A.MODELO, gerar=gerar)
        primeira = next(c for c in ch.feitas if c["estagio"] == "alvos_condicoes")
        if primeira["user_sha256"] != K.sha256_texto(reg["user"]) or primeira["system_sha256"] != K.sha256_texto(reg["system"]):
            raise SystemExit(f"{slug}: o prompt gravado não é o enviado")
        motivos = motivos_condicoes(slug, bloco, doc, main_)
        reg.update(estado="ok", bloco=bloco, eixos=doc["eixos"], alvo=alvo_das_condicoes(bloco), entra=not motivos,
                   motivos=motivos)
    except (S.LLMError, TimeoutError) as e:
        reg["erro"] = f"{type(e).__name__}: {str(e)[:300]}"
    finally:
        reg["chamadas"] = ch.todas()
        reg["n_chamadas"] = len(reg["chamadas"])
        gravar(arq, reg)
    return reg


def sinteses_do_filme(slug: str) -> tuple[dict[str, dict] | None, list[str]]:
    """Registros originais dos 3 buckets, ou None se falta terminar algum; e por que o filme fica sem condições."""
    regs = {}
    for b in BUCKETS:
        arq = arq_sintese(item_id(slug, b, "original"))
        if not final(arq):
            return None, []
        regs[b] = ler(arq)
    return regs, [f"bucket_sem_alvo:{b}:{m}" for b, r in regs.items() for m in motivos_sintese(r)]


def cmd_condicoes(a) -> None:
    T.preferir_src_main()
    import rodada2_api as A
    plano, main_ = carregar_plano(), Path(a.main)
    import comum as K
    fila, espera = [], []
    for conjunto in ("validacao", "treino"):
        for slug in plano["filmes"][conjunto]:
            for n, sha in plano["bruto_sha256"][slug].items():
                if K.sha256_arquivo(main_ / "dados" / "bruto" / slug / n) != sha:
                    raise SystemExit(f"{slug}/{n}: o bruto não é o do plano")
            if final(DIR_CONDICOES / f"{slug}.json"):
                continue
            regs, motivos = sinteses_do_filme(slug)
            if regs is None:
                espera.append(slug)
            elif motivos:
                gravar(DIR_CONDICOES / f"{slug}.json", {"slug": slug, "conjunto": conjunto, "ts": agora(),
                       "estado": "sem_alvo", "entra": False, "motivos": motivos, "chamadas": [], "n_chamadas": 0})
                print(f"{slug}: sem condições, {motivos}", flush=True)
            else:
                fila.append((slug, conjunto, regs))
    print(f"condições: {len(fila)} filmes a fazer · {len(espera)} esperando a síntese {espera[:5]}", flush=True)
    fila = fila[:a.limite] if a.limite is not None else fila
    if not fila:
        return
    conf = preparar_pago(a, plano)
    publicar_condicoes(main_)

    def fazer(x):
        t0 = time.time()
        r = condicionar(x[0], x[1], main_, x[2], A.chamar)
        fim = r.get("erro") or ("entra" if r["entra"] else f"sai: {r['motivos']}")
        return f"{x[0]}: {fim} · {r['n_chamadas']} chamada(s) · {time.time() - t0:.0f} s", r["estado"] == "erro"
    try:
        em_paralelo(fila, fazer, a.trabalhadores)
    finally:
        fechar_pago(conf)


# =========================================================================== selecionar (US$ 0)

def itens_sha256(itens: list[dict]) -> str:
    import comum as K
    return K.sha256_texto("".join(f"{x['id']} {x['alvo_sha256']}\n" for x in sorted(itens, key=lambda x: x["id"])))


def contar_respostas(registros: list[dict], campo: str) -> dict:
    """Por estágio: respostas pagas e quantas vieram cortadas; e os itens que tiveram queda de transporte."""
    por: dict = collections.defaultdict(lambda: {"respostas": 0, "cortadas": 0})
    for r in registros:
        for c in r[campo]:
            por[c["estagio"]]["respostas"] += 1
            por[c["estagio"]]["cortadas"] += cortada(c)
    return {"por_estagio": dict(por), "itens_com_queda": sum(bool(r.get("erros_anteriores")) for r in registros)}


def quedas_por_estagio(uso_jsonl: Path) -> dict:
    """Tentativas que falharam, do livro-caixa: inclui as que a retentativa de transporte recuperou."""
    linhas = uso_jsonl.read_text(encoding="utf-8").splitlines() if uso_jsonl.exists() else []
    return dict(collections.Counter(r["estagio"] for r in map(json.loads, linhas) if r.get("erro")))


def selecionar(plano: dict) -> dict:
    """O que entra, o que sai e por quê, mais as medidas. Recusa síntese pendente."""
    import comum as K
    pend = [p["id"] for p in plano["itens"] if not final(arq_sintese(p["id"]))]
    if pend:
        raise SystemExit(f"{len(pend)} itens de síntese pendentes, ex.: {pend[:5]}")
    entram, saem, quant, regs = [], [], [], []
    med = collections.Counter()
    for p in plano["itens"]:
        r = ler(arq_sintese(p["id"]))
        if r["user_sha256"] != p["user_sha256"]:
            raise SystemExit(f"{p['id']}: síntese de outra mensagem")
        regs.append(r)
        med["respostas"] += len(r["tentativas"])
        med["quebradas"] += sum(t.get("recusada") is not None for t in r["tentativas"])
        med["itens_com_quebrada"] += any(t.get("recusada") is not None for t in r["tentativas"])
        base = {k: p[k] for k in ("id", "slug", "bucket", "conjunto", "tipo")}
        motivos = motivos_sintese(r)
        if motivos:
            saem.append({**base, "motivos": motivos})
            continue
        entram.append({**base, "origem": r["origem"], "sintese_sha256": K.sha256_arquivo(arq_sintese(p["id"])),
                       "alvo_sha256": K.sha256_texto(alvo_da_sintese(r)), "quantidade_fallback": r["quantidade_fallback"]})
        n = sum(bool(t["quantidade_pendente"]) for t in r["bucket_final"]["temas"])
        if n:
            quant.append({"id": p["id"], "temas": n})
    filmes = [s for c in ("validacao", "treino") for s in plano["filmes"][c]]
    conds = {s: ler(DIR_CONDICOES / f"{s}.json") for s in filmes if final(DIR_CONDICOES / f"{s}.json")}
    return {"itens_sha256": itens_sha256(entram), "contagem_entra": contar_tipos(entram), "contagem_sai": contar_tipos(saem),
            "motivos": dict(collections.Counter(m for x in saem for m in x["motivos"])),
            "medidas": {**med, "taxa_quebradas": round(med["quebradas"] / med["respostas"], 4) if med["respostas"] else None,
                        "sinteses": contar_respostas(regs, "tentativas"),
                        "condicoes": contar_respostas(list(conds.values()), "chamadas"),
                        "quantidade_residual": {"itens": len(quant), "temas": sum(x["temas"] for x in quant),
                                                "temas_total": 6 * len(entram), "onde": quant}},
            "condicoes": {"pendentes": sorted(set(filmes) - set(conds)),
                          "entram": {c: [s for s in plano["filmes"][c] if s in conds and conds[s]["entra"]]
                                     for c in plano["filmes"]},
                          "saem": {s: r["motivos"] for s, r in conds.items() if not r["entra"]},
                          "motivos": dict(collections.Counter(m.split(":")[0] for r in conds.values() if not r["entra"]
                                                              for m in r["motivos"]))},
            "entram": entram, "saem": saem}


def contar_tipos(itens: list[dict]) -> dict:
    return dict(collections.Counter(f"{x['conjunto']}|{x['tipo']}" for x in itens))


def cmd_selecionar(a) -> None:
    import comum as K
    T.preferir_src_main()
    import rodada2_api as A
    d = {"gerado_por": "scripts/finetune/rodada2_alvos.py selecionar", "ts": agora(),
         "plano_sha256": K.sha256_arquivo(ARQ_PLANO), **selecionar(carregar_plano()),
         "custo_por_estagio": A.custo_por_estagio(), "quedas_por_estagio": quedas_por_estagio(A.SESSAO / "uso.jsonl")}
    gravar(ARQ_CANDIDATOS, d)
    print(json.dumps({k: v for k, v in d.items() if k not in ("entram", "saem")}, ensure_ascii=False, indent=1))


# =========================================================================== linha de comando

def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    for nome in ("plano", "sintese", "condicoes", "selecionar"):
        s = sub.add_parser(nome)
        s.add_argument("--main", default=str(MAIN_PADRAO), help=f"árvore de main em {P.COMMIT_MAIN}")
        if nome == "plano":
            s.add_argument("--tokenizers", type=Path, default=None)
        if nome in ("sintese", "condicoes"):
            s.add_argument("--env", required=True, help=".env com FEATHERLESS_* (só elas são usadas)")
            s.add_argument("--trabalhadores", type=int, default=3)
            s.add_argument("--limite", type=int, default=None, help="no máximo N itens nesta execução")
    s = sub.add_parser("preparar-limpeza")
    s.add_argument("--processos", type=int, default=4)
    for nome in ("medir-contexto", "julgar", "noite"):
        s = sub.add_parser(nome)
        if nome != "medir-contexto":
            s.add_argument("--latencia-fator", type=float, default=4.0)
            s.add_argument("--latencia-janela", type=int, default=20)
            s.add_argument("--horas", type=float, default=None, help="para limpo depois deste prazo")
    sub.add_parser("resumir")
    a = ap.parse_args()
    if getattr(a, "main", None):
        T.SRC_MAIN = (Path(a.main) / "src").resolve()
    aqui = {"plano": cmd_plano, "sintese": cmd_sintese, "condicoes": cmd_condicoes, "selecionar": cmd_selecionar}
    if a.cmd in aqui:
        aqui[a.cmd](a)
    else:
        import rodada2_limpeza as RL
        RL.COMANDOS[a.cmd](a)


if __name__ == "__main__":
    main()
