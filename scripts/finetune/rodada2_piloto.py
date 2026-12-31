"""Rodada 2, Fase 1 — piloto de preferência: local (rodada 1, Q6_K) × API (Featherless), leitura cega do dono.

Só filme elegível para treino e nunca visto pela rodada 1, C22, reserva ou dev. Os dois lados recebem a MESMA
amostra de reviews, o prompt ATUAL e a mesma produção (`synthesize_bucket`: retentativa de JSON, validações, guarda
de quantidade e a chamada extra dela). Nenhum texto é editado. A regra resposta → par está em `piloto/REGRA_PARES.md`
e em `par_da_resposta`.

    plano    (Mac)      sorteia os filmes, congela as 24 entradas -> piloto/plano.json
    api      (Mac)      lado API, PAGO, retomável                 -> piloto/sintese/api/
    gerar    (Windows)  lado local, Q6_K no Ollama, retomável     -> piloto/sintese/local/
    montar   (Mac)      documento cego, CSVs e mapa               -> piloto/leitura/, piloto/cego/
    avaliar  (Mac)      depois da leitura                         -> piloto/resultado.json
"""
from __future__ import annotations

import argparse
import collections
import copy
import csv
import io
import os
import random
import re
import statistics
import sys
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import rodada2_testes as T  # noqa: E402
from rodada2_testes import agora, gravar, ler  # noqa: E402

RAIZ, FINETUNE = T.RAIZ, T.FINETUNE
PASTA = FINETUNE / "rodada2" / "piloto"
ARQ_PLANO = PASTA / "plano.json"
DIR_ENTRADA = PASTA / "entrada"
DIR_SINTESE = PASTA / "sintese"
LEITURA = PASTA / "leitura"
ARQ_DOC = LEITURA / "leitura_piloto.md"
ARQ_RESPOSTAS = LEITURA / "respostas.csv"
ARQ_TEMPOS = LEITURA / "tempos.csv"
ARQ_MAPA = PASTA / "cego" / "mapa.json"
ARQ_MONTAGEM = PASTA / "cego" / "montagem.json"
ARQ_RESULTADO = PASTA / "resultado.json"
COMMIT_MAIN = "71c023a"                 # publicados, bruto e src congelados aqui
SEMENTE = 20261230
N_FILMES = 8                            # 24 buckets: passa de 1 h de propósito; o dono para no tempo
QUANT = "q6_k"
BUCKETS = ("negativas", "medianas", "positivas")
FORA_POR_CAUTELA = {"obsession-2025"}   # excluído do split da rodada 1 (corpus migrado do curta)
DEFEITOS = ("spoiler", "escrita", "invencao", "generico", "outro")
COLUNAS = ("ordem", "filme", "bucket", "melhor", "publicavel_A", "publicavel_B",
           "defeito_A", "trecho_A", "defeito_B", "trecho_B")


# =========================================================================== elegibilidade

def elegiveis(publicados: list[str]) -> list[str]:
    import reserva_avaliacao as RA
    vistos = RA.vistos_por_modelo_local()
    fora = set(vistos) | RA.ler_reservados() | FORA_POR_CAUTELA
    return sorted(set(publicados) - fora)


def recusar_inelegivel(slugs) -> None:
    import reserva_avaliacao as RA
    RA.recusar_reservados(slugs, "piloto")
    vistos = RA.vistos_por_modelo_local()
    ruins = sorted(s for s in slugs if s in vistos or s in FORA_POR_CAUTELA)
    if ruins:
        raise SystemExit(f"piloto: filme já visto pela rodada 1 ou C22, ou fora por cautela: {ruins}")


def lado_a(slug: str, bucket: str, semente: int = SEMENTE) -> str:
    """Qual origem fica no lado A. Sorteio por bucket, fixado pela semente antes de qualquer geração."""
    return random.Random(f"{semente}:{slug}:{bucket}").choice(("local", "api"))


# =========================================================================== plano (Mac)

def cmd_plano(a) -> None:
    import comum as K
    import c22
    import gerar_sintese_teste as G
    T.preferir_src_main()
    from espectro24.prosa_local import _buckets_do_bruto
    from espectro24.synthesize import build_system_prompt
    if ARQ_PLANO.exists():
        raise SystemExit(f"{ARQ_PLANO} já existe: o plano é feito UMA vez")
    main_ = Path(a.main)
    pool = elegiveis(ler(main_ / "dados" / "publicados.json")["slugs"])
    if len(pool) < N_FILMES:
        raise SystemExit(f"PARE: só {len(pool)} filmes elegíveis nunca vistos, preciso de {N_FILMES}")
    filmes = random.Random(SEMENTE).sample(pool, N_FILMES)      # a ordem do sorteio é a da leitura
    recusar_inelegivel(filmes)
    atual = {b: build_system_prompt(b) for b in BUCKETS}
    antigo = ler(T.ARQ_PLANO)["sistemas_sha256"]["atual"]
    if {b: K.sha256_texto(t) for b, t in atual.items()} != antigo:
        raise SystemExit("o prompt atual não é o dos testes da Fase 0 (régua): confira o src")
    tok = K.carregar_tokenizer(G.TOKENIZER, a.tokenizers)
    pares = []
    for ordem, slug in enumerate(filmes, 1):
        doc = ler(main_ / "resultado" / f"{slug}.json")
        bs = {b.nome: b for b in _buckets_do_bruto(slug, doc["coleta"], main_ / "dados" / "bruto")}
        for nome in BUCKETS:
            b = bs[nome]
            if b.modo == "sem_analise":
                raise SystemExit(f"{slug}/{nome}: sem_analise")
            s, u = K.prompt_sintese(b)
            d = c22.entrada_do_bucket(slug, b)
            if s != atual[nome] or K.prompt_sintese(c22.bucket_da_entrada(d))[1] != u:
                raise SystemExit(f"{slug}/{nome}: a entrada congelada não reproduz o prompt")
            d["user_sha256"] = K.sha256_texto(u)
            arq = DIR_ENTRADA / f"{slug}__{nome}.json"
            gravar(arq, d)
            tk = K.contar(tok, K.chat("qwen", s, u, None))
            pares.append({"ordem_filme": ordem, "slug": slug, "bucket": nome, "n_reviews": len(d["reviews"]),
                          "tokens_prompt": tk, "num_ctx": G.num_ctx_da_chamada(tk),
                          "user_sha256": d["user_sha256"], "entrada_sha256": K.sha256_arquivo(arq)})
    gravar(ARQ_PLANO, {
        "gerado_por": "scripts/finetune/rodada2_piloto.py plano", "criado_em": agora(), "commit_main": COMMIT_MAIN,
        "semente": SEMENTE, "n_elegiveis": len(pool), "elegiveis": pool, "filmes": filmes,
        "titulos": {s: ler(main_ / "resultado" / f"{s}.json")["ficha"]["titulo"] for s in filmes},
        "sistemas_sha256": antigo, "reserva_sha256": K.sha256_arquivo(T.ARQ_RESERVA),
        "local": {"quant": QUANT, "modelo_ollama": T.MODELOS[QUANT], "gguf_sha256": T.gguf_do_kernel(QUANT)["sha256"],
                  "amostragem": G.AMOSTRAGEM, "seed": G.SEED, "num_predict": G.TETO_SAIDA},
        "pares": pares})
    print(f"plano: {len(pool)} elegíveis · {len(filmes)} filmes · {len(pares)} buckets · num_ctx máx. "
          f"{max(p['num_ctx'] for p in pares)} · sha256 {K.sha256_arquivo(ARQ_PLANO)}")


# =========================================================================== geração (os dois lados)

# As duas funções abaixo repetem `c22.bucket_da_entrada` e `gerar_sintese_teste.bucket_final` (testado): importar
# aqueles módulos instala a trava "nenhuma rede" (`_guarda`), que é deles e fica ligada. O lado pago não os carrega.

def bucket_da_entrada(d: dict):
    from espectro24.models import BucketResult, LevelResult, Review
    revs = [Review(viewing_id=r["viewing_id"], rating=r["rating"], text=r["text"], truncated=False,
                   full_text_url=None, spoiler=False) for r in d["reviews"]]
    nivel = LevelResult(nivel=0.0, filtro_aplicado=0, paginas_buscadas=0, n_brutas=len(revs), n_sem_nota=0,
                        n_descartadas_spoiler=0, n_descartadas_curtas=0, n_descartadas_truncamento=0,
                        validas=revs, n_alvo=len(revs))
    return BucketResult(nome=d["bucket"], alvo=d["alvo"], modo=d["modo"], estado_piso=d["estado_piso"], niveis=[nivel])


def bucket_final(b) -> dict:
    from dataclasses import asdict
    return {"temas": [asdict(t) for t in b.temas], "observacao_geral": b.observacao_geral,
            "n_validas": b.n_validas, "n_analisadas": len(b.reviews_analisadas),
            "idioma_invalido": b.idioma_invalido, "escopo_suspeito": b.escopo_suspeito}


def conferir_entrada(p: dict, plano: dict):
    """O `BucketResult` da entrada congelada; aborta se entrada, prompt ou mensagem não forem os do plano."""
    import comum as K
    from espectro24 import synthesize as S
    arq = DIR_ENTRADA / f"{p['slug']}__{p['bucket']}.json"
    if K.sha256_arquivo(arq) != p["entrada_sha256"]:
        raise SystemExit(f"{arq.name}: a entrada mudou desde o plano")
    b = bucket_da_entrada(ler(arq))
    if K.sha256_texto(S.build_system_prompt(p["bucket"])) != plano["sistemas_sha256"][p["bucket"]]:
        raise SystemExit("o src deste checkout não tem o prompt do plano: rode o bloco 0")
    if K.sha256_texto(S.build_user_message(b)) != p["user_sha256"]:
        raise SystemExit(f"{arq.name}: a mensagem do usuário não é a do plano")
    return b


def produzir(b, modelo: str, client_call) -> dict:
    """A produção inteira, igual nos dois lados (inclui a chamada extra da guarda de quantidade)."""
    from espectro24 import synthesize as S
    final = S.synthesize_bucket(copy.deepcopy(b), model=modelo, client_call=client_call, fallback_quantidade=True)
    json_ok = final.observacao_geral != "Falha ao obter JSON válido do LLM."
    return {"ok": True, "json_parseia": json_ok, "bucket_final": bucket_final(final),
            "quantidade_fallback": final.quantidade_fallback}


def cmd_api(a) -> None:
    import comum as K
    T.preferir_src_main()
    import rodada2_api as A
    plano = ler(ARQ_PLANO)
    recusar_inelegivel(plano["filmes"])
    if "_guarda" in sys.modules:
        raise SystemExit("a trava sem rede (`_guarda`) está carregada: o lado pago não pode importar c22 nem G")
    conf = A.preparar(Path(a.env))
    print(conf, flush=True)
    for n, p in enumerate(plano["pares"], 1):
        arq = DIR_SINTESE / "api" / f"{p['slug']}__{p['bucket']}.json"
        if arq.exists() and ler(arq).get("ok") is True:
            continue
        b = conferir_entrada(p, plano)
        tent: list = []

        def call(system, user, _m, p=p, tent=tent):
            r = A.chamar(system, user, estagio="piloto_sintese_api", slug=p["slug"], bucket=p["bucket"])
            tent.append({"system_sha256": K.sha256_texto(system), **r})
            return r["texto"]
        reg = {"lado": "api", "modelo": A.MODELO, "slug": p["slug"], "bucket": p["bucket"],
               "user_sha256": p["user_sha256"], "ts": agora()}
        try:
            reg.update(produzir(b, A.MODELO, call))
        finally:                                    # resposta paga nunca se perde
            reg["tentativas"], reg["n_chamadas"] = tent, len(tent)
            gravar(arq, reg)
        print(f"[{n}/{len(plano['pares'])}] {p['slug']}/{p['bucket']}: json {reg['json_parseia']} · "
              f"{len(tent)} chamada(s)", flush=True)
    gravar(PASTA / "custo_api.json", {"ts": agora(), "conferencia": conf, "teto_fase1_usd": A.TETO_USD,
                                      "por_estagio": A.custo_por_estagio(),
                                      "saldo_depois_usd": A.conta("credits/balance").get("balance_usd")})
    print((PASTA / "custo_api.json").read_text(encoding="utf-8"))


def cmd_gerar(a) -> None:
    if os.environ.get("CLAUDECODE"):
        raise SystemExit("rode FORA do Claude Code (CLAUDECODE está no ambiente)")
    import _guarda  # noqa: F401  (só loopback, nenhuma chave no ambiente)
    import comum as K
    import gerar_sintese_teste as G
    import viabilidade_ollama as V
    from _latencia import GuardaDeLatencia, LatenciaAnomala
    from espectro24 import synthesize as S
    from espectro24.local_ollama import LLMLocalFalhou, resposta_json_local
    G.recusar_temperatura_do_ambiente()
    plano = ler(ARQ_PLANO)
    recusar_inelegivel(plano["filmes"])
    origem = T.conferir_importado(QUANT)
    if origem["gguf_sha256"] != plano["local"]["gguf_sha256"]:
        raise SystemExit("o GGUF importado não é o do plano")
    nome = origem["nome_ollama"]
    pasta = DIR_SINTESE / "local"
    pasta.mkdir(parents=True, exist_ok=True)
    # por num_ctx, para recarregar o modelo o mínimo; a ordem da leitura é a do plano
    fila = sorted(plano["pares"], key=lambda p: (p["num_ctx"], p["slug"], p["bucket"]))
    for p in fila:
        conferir_entrada(p, plano)                                # tudo conferido antes de subir o modelo
    falta = [p for p in fila if not G.ja_feito(pasta / f"{p['slug']}__{p['bucket']}.json")]
    print(f"piloto local: {nome} · {len(fila) - len(falta)} feitos, {len(falta)} a fazer", flush=True)
    if not falta:
        G.gravar_manifesto(pasta)
        return
    partida = V.partida_limpa(a.ram_partida_min_gb, a.espera_ram_s)
    if not partida["limpa"]:
        raise SystemExit(f"partida contaminada, nada foi gerado: {partida}")
    guarda = GuardaDeLatencia()
    guarda.ignorar_proxima()
    chamar = guarda.envolver(resposta_json_local)
    srv = V.subir_ollama()
    try:
        for n, p in enumerate(falta, 1):
            slug, bucket = p["slug"], p["bucket"]
            b = conferir_entrada(p, plano)
            s = S.build_system_prompt(bucket)
            reg = {"lado": "local", "modelo": nome, "origem": origem, "slug": slug, "bucket": bucket,
                   "num_ctx": p["num_ctx"], "num_predict": G.TETO_SAIDA, "amostragem": G.AMOSTRAGEM, "seed": G.SEED,
                   "user_sha256": p["user_sha256"], "partida": partida, "ts": agora()}
            arq = pasta / f"{slug}__{bucket}.json"
            tent: list = []
            mon = V.Monitor(G.RAM_LIVRE_MIN_GB, ao_estourar=V.matar_ollama)
            mon.start()
            t0 = time.time()
            try:
                reg.update(produzir(b, nome, G.cliente_registrado(chamar, s, nome, p["num_ctx"], tent)))
            except LLMLocalFalhou as e:
                reg.update({"ok": False, "erro": str(e)[:500]})
            except LatenciaAnomala as e:
                reg.update({"ok": False, "erro": f"retentativa barrada pela guarda de latência: {e}"})
            finally:
                mon.parar.set()
                mon.join(timeout=5)
            abortos = G.abortos_anteriores(arq) + (1 if mon.estourou else 0)
            if mon.estourou:                                      # a queda pode ter cortado só a chamada extra
                reg["ok"] = False
            reg.update({"parede_s": round(time.time() - t0, 1), "tentativas": tent, "n_chamadas": len(tent),
                        "memoria": {k: (round(v, 2) if isinstance(v, float) else v) for k, v in mon.pico.items()},
                        "abortos_memoria": abortos, "fora_por_memoria": abortos >= G.MAX_ABORTOS_MEMORIA})
            gravar(arq, reg)
            G.gravar_manifesto(pasta)
            print(f"[{n}/{len(falta)}] {slug}/{bucket}: ok {reg.get('ok')} · {len(tent)} chamada(s) · "
                  f"{reg['parede_s']} s · RAM livre mín. {reg['memoria'].get('ram_livre_min_gb')} GB", flush=True)
            if mon.estourou:
                raise SystemExit("a guarda de RAM derrubou o servidor (gravado): "
                                 + ("FORA POR MEMÓRIA, rode de novo para seguir" if reg["fora_por_memoria"]
                                    else "rode de novo"))
            if guarda.pendente is not None:
                raise guarda.pendente
    except LatenciaAnomala as e:
        raise SystemExit(f"PAUSA pela guarda de latência ({e}); rode de novo (retoma).")
    finally:
        srv.terminate()
        V.matar_ollama()


# =========================================================================== documento cego (Mac)

def entre_marcas(texto: str, nome: str) -> str:
    m = re.search(rf"<!-- {nome}:inicio -->\n(.*?)<!-- {nome}:fim -->", texto, re.S)
    if not m:
        raise SystemExit(f"LEITURA_TRAMA.md sem o trecho {nome}")
    return m.group(1).strip()


def valido(reg: dict) -> bool:
    return bool(reg.get("ok") and reg.get("json_parseia") and (reg.get("bucket_final") or {}).get("temas"))


def bloco(bf: dict) -> list[str]:
    return [f"- **{t['tema']}** — {t['exemplo_parafraseado']}" for t in bf["temas"]] \
        + [f"- _Observação geral:_ {bf['observacao_geral']}", ""]


def documento(plano: dict, regs: dict, regua: str) -> tuple[str, list[dict], list[dict]]:
    """(markdown, mapa, fora). `regs[(lado, slug, bucket)]`. O texto não diz de onde veio nenhum lado."""
    L = ["# Leitura cega — piloto de preferência", "",
         "Cada bucket tem duas versões, **A** e **B**, da mesma amostra de reviews. A posição foi sorteada bucket a "
         "bucket. Preencha `respostas.csv` (uma linha por bucket) e `tempos.csv` (uma linha por filme, HH:MM).", "",
         "- `melhor`: A, B ou empate.",
         "- `publicavel_A` e `publicavel_B`: S ou N, cada versão por si, pela regra abaixo.",
         f"- `defeito_A` e `defeito_B`: {', '.join(DEFEITOS)}. Mais de um: separe com `+`. Sem defeito: deixe vazio. "
         "Defeito com S é ressalva; com N é o que reprovou.",
         "- `trecho_A` e `trecho_B`: as palavras do defeito, copiadas.",
         "- Onde a regra abaixo fala na coluna `ressalva`, use `defeito` e `trecho`.", "",
         "Leia na ordem e **pare quando der cerca de 1 hora**, de preferência no fim de um filme. O que ficar em "
         "branco conta como não lido, e a parte lida vale. Pausa longa: anote o fim antes e escreva `pausa` em `obs`.",
         "", regua, "", "---", ""]
    mapa, fora = [], []
    for slug in plano["filmes"]:
        corpo = []
        for bucket in BUCKETS:
            r = {l: regs[(l, slug, bucket)] for l in ("local", "api")}
            ruins = [l for l in r if not valido(r[l])]
            if ruins:
                fora.append({"filme": slug, "bucket": bucket, "lado_sem_saida": ruins})
                continue
            la = lado_a(slug, bucket)
            lb = "api" if la == "local" else "local"
            mapa.append({"ordem": len(mapa) + 1, "filme": slug, "bucket": bucket, "A": la, "B": lb})
            corpo += [f"### {len(mapa)}. {bucket.capitalize()}", "", "**Versão A**", ""] \
                + bloco(r[la]["bucket_final"]) + ["**Versão B**", ""] + bloco(r[lb]["bucket_final"])
        if corpo:
            L += [f"## {plano['titulos'][slug]}  ·  `{slug}`", ""] + corpo + ["---", ""]
    return "\n".join(L) + "\n", mapa, fora


def cmd_montar(a) -> None:
    import comum as K
    if ARQ_RESPOSTAS.exists():
        raise SystemExit(f"{ARQ_RESPOSTAS} já existe: o documento é montado UMA vez")
    plano = ler(ARQ_PLANO)
    recusar_inelegivel(plano["filmes"])
    regs = {}
    for lado in ("local", "api"):
        for p in plano["pares"]:
            r = ler(DIR_SINTESE / lado / f"{p['slug']}__{p['bucket']}.json")
            if r["user_sha256"] != p["user_sha256"]:
                raise SystemExit(f"{lado} {p['slug']}/{p['bucket']}: amostra diferente da do plano")
            if lado == "local" and not (r.get("ok") or r.get("fora_por_memoria")):
                raise SystemExit(f"{p['slug']}/{p['bucket']}: o lado local não terminou")
            regs[(lado, p["slug"], p["bucket"])] = r
    trama = (Path(a.main) / "docs" / "LEITURA_TRAMA.md").read_text(encoding="utf-8")
    texto, mapa, fora = documento(plano, regs, entre_marcas(trama, "regua") + "\n\n" + entre_marcas(trama, "gate"))
    LEITURA.mkdir(parents=True, exist_ok=True)
    ARQ_DOC.write_text(texto, encoding="utf-8")
    gravar(ARQ_MAPA, {"semente": SEMENTE, "itens": mapa})
    with ARQ_RESPOSTAS.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, COLUNAS, restval="")
        w.writeheader()
        w.writerows({k: m[k] for k in ("ordem", "filme", "bucket")} for m in mapa)
    with ARQ_TEMPOS.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(("filme", "inicio", "fim", "obs"))
        w.writerows((s, "", "", "") for s in dict.fromkeys(m["filme"] for m in mapa))
    gravar(ARQ_MONTAGEM, {"ts": agora(), "documento_sha256": K.sha256_arquivo(ARQ_DOC),
                          "mapa_sha256": K.sha256_arquivo(ARQ_MAPA), "buckets": len(mapa), "fora": fora})
    print(f"documento: {len(mapa)} buckets · fora {len(fora)} · mapa sha256 {K.sha256_arquivo(ARQ_MAPA)}")


# =========================================================================== depois da leitura (Mac)

def ler_resposta(linha: dict) -> dict | None:
    """Normaliza e valida. Linha sem nada preenchido = não lida (None); pela metade = erro, nunca palpite."""
    x = {k: (linha.get(k) or "").strip() for k in COLUNAS}
    if not any(x[k] for k in COLUNAS[3:]):
        return None
    onde = f"linha {x['ordem']} ({x['filme']}/{x['bucket']})"
    m = x["melhor"].upper()
    if m not in ("A", "B", "EMPATE"):
        raise SystemExit(f"{onde}: `melhor` = {x['melhor']!r}")
    out = {**{k: x[k] for k in ("ordem", "filme", "bucket")}, "melhor": m}
    for l in "AB":
        pub = x[f"publicavel_{l}"].upper()
        if pub not in ("S", "N"):
            raise SystemExit(f"{onde}: `publicavel_{l}` = {x[f'publicavel_{l}']!r}")
        d = [y.strip().lower().replace("ç", "c").replace("ã", "a").replace("é", "e")
             for y in x[f"defeito_{l}"].split("+") if y.strip()]
        if set(d) - set(DEFEITOS):
            raise SystemExit(f"{onde}: `defeito_{l}` = {x[f'defeito_{l}']!r}")
        out[f"publicavel_{l}"], out[f"defeitos_{l}"] = pub == "S", d
    return out


def par_da_resposta(r: dict) -> tuple[str | None, str]:
    """(lado escolhido ou None, motivo). `REGRA_PARES.md`: o melhor vira "escolhido" só se for publicável e sem
    spoiler nem escrita, qualquer que seja a origem; o outro lado é o "rejeitado"."""
    m = r["melhor"]
    if m == "EMPATE":
        return None, "empate"
    if not r[f"publicavel_{m}"]:
        return None, "melhor_nao_publicavel"
    if {"spoiler", "escrita"} & set(r[f"defeitos_{m}"]):
        return None, "melhor_com_spoiler_ou_escrita"
    return m, "par_defeito" if not r["publicavel_" + ("B" if m == "A" else "A")] else "par_preferencia"


def ler_csv(arq: Path) -> list[dict]:
    """Aceita o que Excel e Numbers em pt-BR gravam: `;` no lugar da vírgula e cp1252. O conteúdo não muda."""
    bruto = arq.read_bytes()
    try:
        texto = bruto.decode("utf-8-sig")
    except UnicodeDecodeError:
        texto = bruto.decode("cp1252")
    cab = texto.split("\n", 1)[0]
    return list(csv.DictReader(io.StringIO(texto, newline=""), delimiter=";" if cab.count(";") > cab.count(",") else ","))


def minutos(inicio: str, fim: str) -> float:
    a, b = (datetime.strptime(":".join(x.strip().split(":")[:2]), "%H:%M") for x in (inicio, fim))
    d = (b - a).total_seconds() / 60
    return d if d >= 0 else d + 1440


def resumir(respostas: list[dict], mapa: dict, tempos: dict[str, float]) -> dict:
    motivos, pref, escolhidos = (collections.Counter() for _ in range(3))
    por = {l: {"lidos": 0, "publicavel": 0, "defeitos": collections.Counter()} for l in ("local", "api")}
    pares = []
    for r in respostas:
        orig = mapa[(r["filme"], r["bucket"])]
        pref["empate" if r["melhor"] == "EMPATE" else orig[r["melhor"]]] += 1
        for l in "AB":
            e = por[orig[l]]
            e["lidos"] += 1
            e["publicavel"] += r[f"publicavel_{l}"]
            e["defeitos"].update(r[f"defeitos_{l}"])
        esc, motivo = par_da_resposta(r)
        motivos[motivo] += 1
        if esc:
            escolhidos[orig[esc]] += 1
            pares.append({"filme": r["filme"], "bucket": r["bucket"], "escolhido": orig[esc], "tipo": motivo})
    com_tempo = [r for r in respostas if r["filme"] in tempos]
    n_tempo = sum((p["filme"] in tempos) for p in pares)
    horas = sum(tempos.values()) / 60
    return {"buckets_lidos": len(respostas), "pares_uteis": len(pares), "motivos": dict(motivos),
            "preferencia_por_origem": dict(pref), "escolhido_por_origem": dict(escolhidos),
            "por_origem": {k: {**v, "defeitos": dict(v["defeitos"])} for k, v in por.items()},
            "horas_medidas": round(horas, 2), "buckets_com_tempo": len(com_tempo),
            "pares_uteis_por_hora": round(n_tempo / horas, 1) if horas else None,
            "minutos_por_filme": {"mediana": round(statistics.median(tempos.values()), 1), "por_filme": tempos}
            if tempos else None, "pares": pares}


def cmd_avaliar(a) -> None:
    import comum as K
    mont = ler(ARQ_MONTAGEM)
    if K.sha256_arquivo(ARQ_MAPA) != mont["mapa_sha256"] or K.sha256_arquivo(ARQ_DOC) != mont["documento_sha256"]:
        raise SystemExit("o mapa ou o documento mudou depois da montagem")
    mapa = {(m["filme"], m["bucket"]): m for m in ler(ARQ_MAPA)["itens"]}
    resp = [x for x in map(ler_resposta, ler_csv(ARQ_RESPOSTAS)) if x]
    lidos = collections.Counter(r["filme"] for r in resp)
    total = collections.Counter(f for f, _ in mapa)
    tempos, sem_uso = {}, []
    for l in ler_csv(ARQ_TEMPOS):
        if not (l["inicio"] or "").strip():
            continue
        if (l["fim"] or "").strip() and lidos[l["filme"]] == total[l["filme"]] and "pausa" not in (l["obs"] or "").lower():
            tempos[l["filme"]] = minutos(l["inicio"], l["fim"])
        else:
            sem_uso.append(l["filme"])
    out = {"gerado_por": "scripts/finetune/rodada2_piloto.py avaliar", "ts": agora(),
           "respostas_sha256": K.sha256_arquivo(ARQ_RESPOSTAS), "tempo_nao_usado": sem_uso, **resumir(resp, mapa, tempos)}
    gravar(ARQ_RESULTADO, out)
    print(ARQ_RESULTADO.read_text(encoding="utf-8"))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("plano")
    p.add_argument("--tokenizers", type=Path, default=None)
    c = sub.add_parser("api")
    c.add_argument("--env", required=True, help=".env com FEATHERLESS_* (só elas são usadas)")
    m = sub.add_parser("montar")
    for x in (p, c, m):
        x.add_argument("--main", required=True, help=f"árvore de main em {COMMIT_MAIN}")
    g = sub.add_parser("gerar")
    g.add_argument("--ram-partida-min-gb", type=float, default=6.0)
    g.add_argument("--espera-ram-s", type=float, default=300.0)
    sub.add_parser("avaliar")
    a = ap.parse_args()
    import comum as K
    if getattr(a, "main", None):
        T.SRC_MAIN = (Path(a.main) / "src").resolve()
    if a.cmd == "plano" and a.tokenizers is None:
        a.tokenizers = K.TOKENIZERS_DIR_PADRAO
    {"plano": cmd_plano, "api": cmd_api, "gerar": cmd_gerar, "montar": cmd_montar, "avaliar": cmd_avaliar}[a.cmd](a)


if __name__ == "__main__":
    main()
