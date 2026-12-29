"""Rodada 2, Fase 0 — testes baratos (a) quantização e (b) descompasso de prompt.

Nada é treinado. Só o treinado da rodada 1 (checkpoint-70), em três quantizações exportadas pelo
MESMO caminho (`kaggle/kernel_quant/exportar_quant.py`), nos 10 filmes DEV de
`finetune/rodada2/AVALIACAO_RESERVADA.json` (não reservados e nunca alvo na rodada 1).

Variantes (4 × 30 buckets):
    q4_treino   Q4_K_M (o da rodada 1, `e488697e…`) + prompt do TREINO
    q6_treino   Q6_K + prompt do treino
    q8_treino   Q8_0 + prompt do treino
    q4_atual    Q4_K_M + prompt ATUAL (com a régua de spoiler, `725050c`)
(a) compara q4/q6/q8 com o prompt fixo no do treino; (b) compara q4_treino × q4_atual.

O "prompt do treino" é o system de `finetune/kaggle/treino_dataset_qwen3/treino.jsonl` (um por bucket,
idêntico em todos os exemplos: o plano confere). O "atual" é o `build_system_prompt` do `src` de main.
A mensagem do usuário é a mesma nas duas (o `725050c` mudou só a instrução 1 do system).

Subcomandos (onde roda):
    plano    (Mac)      entradas congeladas dos 30 buckets, os dois system, tokens e num_ctx → testes/plano.json
    importar (Windows)  importa no Ollama o Q6_K ou o Q8_0 baixado do kernel (sha do log do kernel)
    gerar    (Windows)  uma variante, retomável; guarda de quantidade SEM fallback (regime do C22)
    medir    (Mac)      escrita (alfabeto, dicionário), M1 antes da guarda, JSON, tempo, RAM → testes/medicoes.json
    revisor  (Mac, PAGO; só com --aval-do-dono) revisor LLM congelado v2, só spoiler, só como indicador

Guarda: `plano` recusa qualquer filme fora do `dev` da reserva e qualquer reservado.
"""
from __future__ import annotations

import argparse
import collections
import json
import os
import statistics
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))

RAIZ = AQUI.parents[1]
FINETUNE = RAIZ / "finetune"
PASTA = FINETUNE / "rodada2" / "testes"
DIR_ENTRADA = PASTA / "entrada"
DIR_SINTESE = PASTA / "sintese"
ARQ_PLANO = PASTA / "plano.json"
ARQ_MEDICOES = PASTA / "medicoes.json"
ARQ_RESERVA = FINETUNE / "rodada2" / "AVALIACAO_RESERVADA.json"
ARQ_TREINO = FINETUNE / "kaggle" / "treino_dataset_qwen3" / "treino.jsonl"
ARQ_LOG_QUANT = PASTA / "kaggle_quant" / "log.json"          # o dono copia do download do kernel
MODELFILE_RODADA1 = FINETUNE / "kaggle" / "treino_saida_qwen3" / "treino" / "qwen3-8b-treinado__12288" / "Modelfile"
BUCKETS = ("negativas", "medianas", "positivas")
COMMIT_REGUA = "725050c2f5389633c31b04b433ab52303ce363be"

GGUF_Q4_RODADA1 = "e488697e7215f12c35c7fdfe9206a5af4438bfe47512a91a8698ad98cdcd6eac"
MODELOS = {"q4_k_m": "espectro-qwen3-8b-treinado",
           "q6_k": "espectro-qwen3-8b-treinado-q6k",
           "q8_0": "espectro-qwen3-8b-treinado-q80"}
VARIANTES = {"q4_treino": ("q4_k_m", "treino"), "q6_treino": ("q6_k", "treino"),
             "q8_treino": ("q8_0", "treino"), "q4_atual": ("q4_k_m", "atual")}
# revisor LLM (indicador; negativo na validação, finetune/revisor/RELATORIO.md)
TETO_REVISOR_USD = "0.05"     # gasto REAL; aval do dono, 2026-12-14: chegou aqui, nenhuma chamada nova
# Trava do livro-caixa, que reserva a janela inteira por chamada (US$ 0,0644): com 0,05 ela recusava
# até a primeira. Aval do dono, 2026-12-28.
TRAVA_REVISOR_USD = "0.10"


SRC_MAIN: Path | None = None


def preferir_src_main() -> None:
    """Chamar DEPOIS de importar os módulos de scripts/finetune (alguns repõem RAIZ/src na frente) e ANTES
    de qualquer `espectro24`. Confere de onde o pacote veio."""
    if SRC_MAIN is None:
        return
    while str(SRC_MAIN) in sys.path:
        sys.path.remove(str(SRC_MAIN))
    sys.path.insert(0, str(SRC_MAIN))
    import espectro24
    if Path(espectro24.__file__).resolve().parent.parent != SRC_MAIN:
        raise SystemExit(f"espectro24 veio de {espectro24.__file__}, não de {SRC_MAIN}")


def ler(p: Path):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def gravar(p: Path, d) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(d, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def agora() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


# ===========================================================================
# guarda da reserva
# ===========================================================================

def filmes_dev(reserva: dict) -> list[str]:
    """Os 10 do `dev`, conferidos: nenhum reservado, nenhum visto pela rodada 1/C22/guarda."""
    import reserva_avaliacao as RA
    dev = list(reserva["dev"])
    reservados = set(reserva["reservados"])
    batida = sorted(set(dev) & reservados)
    if batida:
        raise SystemExit(f"dev contém reservado: {batida}")
    vistos = RA.vistos_por_modelo_local()
    batida = sorted(s for s in dev if s in vistos)
    if batida:
        raise SystemExit(f"dev contém filme visto pela rodada 1: {batida}")
    return dev


def recusar_fora_do_dev(slugs, reserva: dict) -> None:
    fora = sorted(set(slugs) - set(reserva["dev"]))
    if fora:
        raise SystemExit(f"filmes fora do dev da reserva: {fora}")
    batida = sorted(set(slugs) & set(reserva["reservados"]))
    if batida:
        raise SystemExit(f"filmes RESERVADOS não entram em teste de desenvolvimento: {batida}")


# ===========================================================================
# prompts
# ===========================================================================

def sistemas_do_treino(arq: Path = ARQ_TREINO) -> dict[str, str]:
    """{bucket: system} do dataset de treino; aborta se um bucket tiver mais de um system."""
    por: dict[str, set] = collections.defaultdict(set)
    for linha in arq.read_text(encoding="utf-8").splitlines():
        if not linha.strip():
            continue
        x = json.loads(linha)
        sis = [m["content"] for m in x["messages"] if m["role"] == "system"]
        if len(sis) != 1:
            raise SystemExit(f"{x['slug']}/{x['bucket']}: {len(sis)} mensagens system")
        por[x["bucket"]].add(sis[0])
    if sorted(por) != sorted(BUCKETS) or any(len(v) != 1 for v in por.values()):
        raise SystemExit(f"system do treino não é único por bucket: { {b: len(v) for b, v in por.items()} }")
    return {b: next(iter(v)) for b, v in por.items()}


# ===========================================================================
# plano (Mac)
# ===========================================================================

def cmd_plano(a) -> None:
    import comum as K
    import c22
    import gerar_sintese_teste as G
    preferir_src_main()
    from espectro24.prosa_local import _buckets_do_bruto
    from espectro24.synthesize import build_system_prompt

    if ARQ_PLANO.exists():
        raise SystemExit(f"{ARQ_PLANO} já existe: o plano é feito UMA vez")
    reserva = ler(ARQ_RESERVA)
    dev = filmes_dev(reserva)
    recusar_fora_do_dev(dev, reserva)
    treino = sistemas_do_treino()
    atual = {b: build_system_prompt(b) for b in BUCKETS}
    if any(treino[b] == atual[b] for b in BUCKETS):
        raise SystemExit("o system atual é igual ao do treino: o src não é o de main com a régua")
    tok = K.carregar_tokenizer(G.TOKENIZER, a.tokenizers)
    bruto = Path(a.bruto)
    DIR_ENTRADA.mkdir(parents=True, exist_ok=True)
    pares = []
    for slug in dev:
        meta = ler(bruto / slug / "meta.json")
        bs = _buckets_do_bruto(slug, meta, bruto)
        if sorted(b.nome for b in bs) != sorted(BUCKETS):
            raise SystemExit(f"{slug}: buckets {[b.nome for b in bs]}, esperados os 3")
        for b in bs:
            s, u = K.prompt_sintese(b)
            if s != atual[b.nome]:
                raise SystemExit(f"{slug}/{b.nome}: prompt_sintese ≠ build_system_prompt")
            d = c22.entrada_do_bucket(slug, b)
            d["user_sha256"] = K.sha256_texto(u)
            if K.prompt_sintese(c22.bucket_da_entrada(d))[1] != u:
                raise SystemExit(f"{slug}/{b.nome}: a entrada congelada não reproduz o prompt")
            arq = DIR_ENTRADA / f"{slug}__{b.nome}.json"
            gravar(arq, d)
            tk = {v: K.contar(tok, K.chat("qwen", sis[b.nome], u, None))
                  for v, sis in (("treino", treino), ("atual", atual))}
            pares.append({"slug": slug, "bucket": b.nome, "n_reviews": len(d["reviews"]),
                          "tokens_prompt": tk, "num_ctx": G.num_ctx_da_chamada(max(tk.values())),
                          "user_sha256": d["user_sha256"], "entrada_sha256": K.sha256_arquivo(arq)})
    pares.sort(key=lambda p: (p["num_ctx"], p["slug"], p["bucket"]))
    plano = {"gerado_por": "scripts/finetune/rodada2_testes.py plano", "criado_em": agora(),
             "reserva_sha256": K.sha256_arquivo(ARQ_RESERVA), "dev": dev,
             "treino_jsonl_sha256": K.sha256_arquivo(ARQ_TREINO), "commit_regua": COMMIT_REGUA,
             "sistemas": {"treino": treino, "atual": atual},
             "sistemas_sha256": {v: {b: K.sha256_texto(t) for b, t in sis.items()}
                                 for v, sis in (("treino", treino), ("atual", atual))},
             "variantes": {k: {"quant": q, "prompt": p, "modelo_ollama": MODELOS[q]}
                           for k, (q, p) in VARIANTES.items()},
             "num_predict": G.TETO_SAIDA, "amostragem": G.AMOSTRAGEM, "seed": G.SEED,
             "regra_num_ctx": "(maior dos dois prompts + 3.000) × 1,10, múltiplo de 1.024 acima",
             "pares": pares}
    gravar(ARQ_PLANO, plano)
    print(f"plano: {len(pares)} buckets de {len(dev)} filmes · num_ctx máx. {max(p['num_ctx'] for p in pares)}"
          f" · sha256 {K.sha256_arquivo(ARQ_PLANO)}")


# ===========================================================================
# importar (Windows)
# ===========================================================================

def gguf_do_kernel(quant: str) -> dict:
    log = ler(ARQ_LOG_QUANT)
    ex = (log.get("exportacoes") or {}).get(quant) or {}
    if not ex.get("gguf_ok") or not ex.get("sha256"):
        raise SystemExit(f"o log do kernel não tem {quant} exportado com o llama.cpp fixo: {ex}")
    return {"sha256": ex["sha256"], "nome": ex["nome"], "q4_reproduz": log.get("q4_reproduz"),
            "mesmo_caminho_provado": log.get("mesmo_caminho_provado")}


def modelfile_para(gguf: Path) -> str:
    """O Modelfile da rodada 1 (template e parâmetros), só com o FROM trocado."""
    linhas = MODELFILE_RODADA1.read_text(encoding="utf-8").splitlines()
    froms = [i for i, l in enumerate(linhas) if l.startswith("FROM ")]
    if len(froms) != 1:
        raise SystemExit(f"Modelfile da rodada 1 com {len(froms)} linhas FROM")
    linhas[froms[0]] = f"FROM {gguf.resolve()}"
    return "\n".join(linhas) + "\n"


def cmd_importar(a) -> None:
    if os.environ.get("CLAUDECODE"):
        raise SystemExit("rode FORA do Claude Code (CLAUDECODE está no ambiente)")
    import _guarda  # noqa: F401  (só loopback)
    import comum as K
    import viabilidade_ollama as V
    if a.quant not in ("q6_k", "q8_0"):
        raise SystemExit("o Q4_K_M é o da rodada 1, já importado como espectro-qwen3-8b-treinado")
    esperado = gguf_do_kernel(a.quant)
    gguf = Path(a.gguf)
    sha = K.sha256_arquivo(gguf)
    print(f"{gguf.name}: {sha}", flush=True)
    if sha != esperado["sha256"]:
        raise SystemExit(f"sha256 {sha} ≠ o do log do kernel {esperado['sha256']}: NÃO importado")
    nome = MODELOS[a.quant]
    arq_mf = PASTA / "importacao" / f"Modelfile.{nome}"
    arq_mf.parent.mkdir(parents=True, exist_ok=True)
    arq_mf.write_text(modelfile_para(gguf), encoding="utf-8")
    V.matar_ollama()
    srv = V.subir_ollama()
    try:
        removido = V.remover_modelo(nome)
        t0 = time.time()
        c = K.rodar_texto(["ollama", "create", nome, "-f", str(arq_mf)])
        lista = K.rodar_texto(["ollama", "list"]).stdout
    finally:
        srv.terminate()
        V.matar_ollama()
    reg = {"quant": a.quant, "nome_ollama": nome, "gguf": str(gguf), "gguf_sha256": sha,
           "gguf_bytes": gguf.stat().st_size, "kernel": esperado, "removido_antes": removido,
           "create": {"rc": c.returncode, "s": round(time.time() - t0, 1), "stderr_fim": c.stderr[-1500:]},
           "ollama_list": [l for l in lista.splitlines() if nome in l],
           "ollama_versao": K.rodar_texto(["ollama", "--version"]).stdout.strip(), "ts": agora()}
    gravar(PASTA / "importacao" / f"importar_{nome}.json", reg)
    if c.returncode != 0:
        raise SystemExit(f"ollama create falhou: {c.stderr[-400:]}")
    print(f"importado {nome} ({gguf.stat().st_size / 2**30:.2f} GiB)")


def conferir_importado(quant: str) -> dict:
    """Q4: o GGUF da rodada 1 (import registrado em finetune/viabilidade). Q6/Q8: o import deste teste."""
    if quant == "q4_k_m":
        imp = ler(FINETUNE / "viabilidade" / "importar_espectro-qwen3-8b-treinado_20261103_041728.json")
        if imp["importacao"]["gguf_sha256"] != GGUF_Q4_RODADA1:
            raise SystemExit("o import do treinado não é o GGUF da rodada 1")
        return {"nome_ollama": MODELOS[quant], "gguf_sha256": GGUF_Q4_RODADA1}
    arq = PASTA / "importacao" / f"importar_{MODELOS[quant]}.json"
    if not arq.exists():
        raise SystemExit(f"{MODELOS[quant]} não foi importado (rode `importar --quant {quant}`)")
    imp = ler(arq)
    if imp["gguf_sha256"] != gguf_do_kernel(quant)["sha256"] or imp["create"]["rc"] != 0:
        raise SystemExit(f"o import de {quant} não confere com o log do kernel")
    return {"nome_ollama": imp["nome_ollama"], "gguf_sha256": imp["gguf_sha256"]}


# ===========================================================================
# gerar (Windows)
# ===========================================================================

def cmd_gerar(a) -> None:
    if os.environ.get("CLAUDECODE"):
        raise SystemExit("rode FORA do Claude Code (CLAUDECODE está no ambiente)")
    import _guarda  # noqa: F401  (só loopback, nenhuma chave no ambiente)
    import comum as K
    import c22
    import gerar_sintese_teste as G
    import viabilidade_ollama as V
    from _latencia import GuardaDeLatencia, LatenciaAnomala
    from espectro24 import synthesize as S
    from espectro24.local_ollama import LLMLocalFalhou, resposta_json_local
    import espectro24.guarda_quantidade as GQ

    G.recusar_temperatura_do_ambiente()
    quant, prompt = VARIANTES[a.variante]
    plano = ler(ARQ_PLANO)
    reserva = ler(ARQ_RESERVA)
    # a reserva pode crescer (v2, 2026-12-14) sem invalidar o plano: o que conta é o dev ser o mesmo e
    # nenhum filme do plano ter virado reservado
    if sorted(reserva["dev"]) != sorted(plano["dev"]):
        raise SystemExit("o dev da reserva mudou depois do plano")
    recusar_fora_do_dev({p["slug"] for p in plano["pares"]}, reserva)
    atual_aqui = {b: S.build_system_prompt(b) for b in BUCKETS}
    if {b: K.sha256_texto(t) for b, t in atual_aqui.items()} != plano["sistemas_sha256"]["atual"]:
        raise SystemExit("o src deste checkout não é o do plano (system atual difere): rode o bloco 0")
    sistema = plano["sistemas"][prompt]
    if {b: K.sha256_texto(t) for b, t in sistema.items()} != plano["sistemas_sha256"][prompt]:
        raise SystemExit("o system do plano foi alterado")
    if prompt == "treino":
        S.build_system_prompt = lambda nome: sistema[nome]      # noqa: E731 — só nesta execução
    S._parse_llm_json = G.parse_estrito                         # DESVIO_P04, como no C22
    origem = conferir_importado(quant)
    nome = origem["nome_ollama"]
    pasta = DIR_SINTESE / a.variante
    pasta.mkdir(parents=True, exist_ok=True)
    por = {(p["slug"], p["bucket"]): p for p in plano["pares"]}
    falta = [k for k in por if not G.ja_feito(pasta / f"{k[0]}__{k[1]}.json")]
    print(f"{a.variante}: {nome} · prompt {prompt} · {len(por) - len(falta)} feitos, {len(falta)} a fazer",
          flush=True)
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
        for n, (slug, bucket) in enumerate(falta, 1):
            p = por[(slug, bucket)]
            arq_e = DIR_ENTRADA / f"{slug}__{bucket}.json"
            if K.sha256_arquivo(arq_e) != p["entrada_sha256"]:
                raise SystemExit(f"{slug}/{bucket}: a entrada mudou desde o plano")
            b = c22.bucket_da_entrada(ler(arq_e))
            s = S.build_system_prompt(bucket)
            if K.sha256_texto(s) != plano["sistemas_sha256"][prompt][bucket]:
                raise SystemExit(f"{slug}/{bucket}: o system em uso não é o da variante")
            if K.sha256_texto(S.build_user_message(b)) != p["user_sha256"]:
                raise SystemExit(f"{slug}/{bucket}: a mensagem do usuário não é a do plano")
            reg = {"variante": a.variante, "quant": quant, "prompt": prompt, "modelo": nome, "origem": origem,
                   "slug": slug, "bucket": bucket, "num_ctx": p["num_ctx"],
                   "tokens_prompt_plano": p["tokens_prompt"][prompt], "num_predict": G.TETO_SAIDA,
                   "think": "false", "amostragem": G.AMOSTRAGEM, "seed": G.SEED,
                   "system_sha256": K.sha256_texto(s), "user_sha256": p["user_sha256"],
                   "partida": partida, "guarda_sha256": K.sha256_arquivo(Path(GQ.__file__)), "ts": agora()}
            arq = pasta / f"{slug}__{bucket}.json"
            mon = V.Monitor(G.RAM_LIVRE_MIN_GB, ao_estourar=V.matar_ollama)
            mon.start()
            t0 = time.time()
            tentativas: list = []
            try:
                campos, tentativas = c22.executar_par(b, nome, p["num_ctx"], chamar)
                reg.update(campos)
            except LLMLocalFalhou as e:
                reg.update({"ok": False, "erro": str(e)[:500]})
            except LatenciaAnomala as e:
                reg.update({"ok": False, "erro": f"retentativa barrada pela guarda de latência: {e}"})
            finally:
                mon.parar.set()
                mon.join(timeout=5)
            reg["parede_s"] = round(time.time() - t0, 1)
            reg["memoria"] = {k: (round(v, 2) if isinstance(v, float) else v) for k, v in mon.pico.items()}
            reg["tentativas"] = tentativas
            reg["n_chamadas"] = len(tentativas)
            reg["abortado_por_memoria"] = mon.estourou
            reg["abortos_memoria"] = G.abortos_anteriores(arq) + (1 if mon.estourou else 0)
            reg["fora_por_memoria"] = reg["abortos_memoria"] >= G.MAX_ABORTOS_MEMORIA
            if guarda.pendente is not None:
                reg["latencia_anomala"] = str(guarda.pendente)
            gravar(arq, reg)
            G.gravar_manifesto(pasta)
            print(f"[{n}/{len(falta)}] {slug}/{bucket}: ok {reg.get('ok')} · {reg['n_chamadas']} chamada(s) · "
                  f"{reg['parede_s']} s · RAM livre mín. {reg['memoria'].get('ram_livre_min_gb')} GB", flush=True)
            if mon.estourou:
                raise SystemExit(f"{slug}/{bucket}: a guarda de RAM derrubou o servidor (gravado). "
                                 f"{'FORA POR MEMÓRIA' if reg['fora_por_memoria'] else 'rode de novo'}")
            if guarda.pendente is not None:
                raise guarda.pendente
    except LatenciaAnomala as e:
        raise SystemExit(f"PAUSA pela guarda de latência ({e}); confira o Ollama e rode de novo (retoma).")
    finally:
        srv.terminate()
        V.matar_ollama()


# ===========================================================================
# medir (Mac)
# ===========================================================================

def _q(xs: list[float], q: float) -> float | None:
    if not xs:
        return None
    xs = sorted(xs)
    return round(xs[min(len(xs) - 1, int(q * len(xs)))], 1)


def medir_bucket(reg: dict, VE, GQ, corretor, conhecidas: set[str]) -> dict:
    bf = reg.get("bucket_final") or {}
    temas = bf.get("temas") or []
    doc = {"buckets": [{"bucket": reg["bucket"], "temas": temas, "observacao_geral": bf.get("observacao_geral")}]}
    nao_latinas = VE.validar_script(doc)
    desconhecidas = VE.validar_ortografia(doc, corretor, conhecidas)
    antes = [GQ.tem_quantidade(t.get("exemplo_antes_da_guarda") or t.get("exemplo_parafraseado") or "")
             for t in temas]
    return {"ok": reg.get("ok") is True, "json_parseia": reg.get("json_parseia"),
            "json_1a_tentativa": reg.get("json_parseia_1a_tentativa"), "n_temas": len(temas),
            "n_chamadas": reg.get("n_chamadas"), "parede_s": reg.get("parede_s"),
            "ram_livre_min_gb": (reg.get("memoria") or {}).get("ram_livre_min_gb"),
            "ws_ollama_gb": (reg.get("memoria") or {}).get("ws_ollama_gb"),
            "fora_por_memoria": reg.get("fora_por_memoria"),
            "script_nao_latino": len(nao_latinas), "palavras_desconhecidas": sum(len(o["palavras"]) for o in desconhecidas),
            "desconhecidas": [p for o in desconhecidas for p in o["palavras"]],
            "m1_antes_da_guarda": sum(antes),
            "m1_depois_da_guarda": sum(GQ.tem_quantidade(t.get("exemplo_parafraseado") or "") for t in temas),
            "quantidade_pendente": sum(bool(t.get("quantidade_pendente")) for t in temas)}


def cmd_medir(a) -> None:
    import comum as K
    preferir_src_main()
    from espectro24 import guarda_quantidade as GQ
    from espectro24 import validacao_escrita as VE

    plano = ler(ARQ_PLANO)
    main_ = Path(a.main)
    corretor = VE.corretor_pt_br(main_)
    conhecidas_por = {}
    for slug in plano["dev"]:
        textos = [r["text"] for r in ler(DIR_ENTRADA / f"{slug}__negativas.json")["reviews"]]
        for b in BUCKETS[1:]:
            textos += [r["text"] for r in ler(DIR_ENTRADA / f"{slug}__{b}.json")["reviews"]]
        with (main_ / "dados" / "bruto" / slug / "reviews.jsonl").open(encoding="utf-8") as f:
            textos += [json.loads(l).get("texto") or "" for l in f if l.strip()]
        ficha = ler(main_ / "resultado" / f"{slug}.json").get("ficha")
        conhecidas_por[slug] = VE.conhecidas_do_filme(ficha, textos)
    out = {"gerado_por": "scripts/finetune/rodada2_testes.py medir", "ts": agora(),
           "plano_sha256": K.sha256_arquivo(ARQ_PLANO), "dicionario": VE.info_dicionario(), "variantes": {}}
    for v in VARIANTES:
        pasta = DIR_SINTESE / v
        regs = {(p["slug"], p["bucket"]): pasta / f"{p['slug']}__{p['bucket']}.json" for p in plano["pares"]}
        if not all(x.exists() for x in regs.values()):
            out["variantes"][v] = {"completa": False, "feitos": sum(x.exists() for x in regs.values())}
            continue
        por_bucket = {f"{s}/{b}": medir_bucket(ler(x), VE, GQ, corretor, conhecidas_por[s])
                      for (s, b), x in sorted(regs.items())}
        m = list(por_bucket.values())
        tempos = collections.defaultdict(list)
        for (s, b), x in regs.items():
            tempos[b].append(por_bucket[f"{s}/{b}"]["parede_s"] or 0)
        bullets = sum(x["n_temas"] for x in m)
        out["variantes"][v] = {
            "completa": True, "buckets": len(m), "bullets": bullets,
            "buckets_ok": sum(x["ok"] for x in m), "json_1a_tentativa": sum(bool(x["json_1a_tentativa"]) for x in m),
            "buckets_com_script_nao_latino": sum(x["script_nao_latino"] > 0 for x in m),
            "palavras_desconhecidas": sum(x["palavras_desconhecidas"] for x in m),
            "m1_antes_da_guarda": sum(x["m1_antes_da_guarda"] for x in m),
            "m1_antes_da_guarda_pct": round(100 * sum(x["m1_antes_da_guarda"] for x in m) / bullets, 1) if bullets else None,
            "m1_depois_da_guarda": sum(x["m1_depois_da_guarda"] for x in m),
            "buckets_com_pendente": sum(x["quantidade_pendente"] > 0 for x in m),
            "tempo_por_bucket_s": {b: {"mediana": round(statistics.median(t), 1), "p90": _q(t, 0.9),
                                       "max": max(t)} for b, t in sorted(tempos.items())},
            "tempo_total_h": round(sum(x["parede_s"] or 0 for x in m) / 3600, 2),
            "ram_livre_min_gb": min((x["ram_livre_min_gb"] for x in m if x["ram_livre_min_gb"] is not None), default=None),
            "fora_por_memoria": sum(bool(x["fora_por_memoria"]) for x in m),
            "por_bucket": por_bucket}
    gravar(ARQ_MEDICOES, out)
    print(json.dumps({v: {k: d.get(k) for k in ("completa", "buckets_ok", "buckets_com_script_nao_latino",
                                                  "palavras_desconhecidas", "m1_antes_da_guarda_pct",
                                                  "tempo_total_h", "ram_livre_min_gb")}
                      for v, d in out["variantes"].items()}, ensure_ascii=False, indent=1))


# ===========================================================================
# revisor (Mac, PAGO; indicador de spoiler para o teste b)
# ===========================================================================

def trechos_da_variante(v: str, plano: dict) -> dict[str, list[dict]]:
    """{slug: trechos no formato do gabarito} — só bullets (a síntese não tem condição)."""
    out: dict[str, list[dict]] = {}
    for p in plano["pares"]:
        reg = ler(DIR_SINTESE / v / f"{p['slug']}__{p['bucket']}.json")
        for i, t in enumerate((reg.get("bucket_final") or {}).get("temas") or []):
            out.setdefault(p["slug"], []).append({
                "id": f"{v}/{p['slug']}#{p['bucket']}:{i}", "filme": p["slug"], "tipo_trecho": "bullet",
                "localizacao": f"{p['bucket']}:{i}", "tema": t.get("tema"), "texto": t.get("exemplo_parafraseado")})
    return out


def cmd_revisor(a) -> None:
    if not a.aval_do_dono:
        raise SystemExit("chamada PAGA (Featherless): só com --aval-do-dono, depois do aval no chat")
    sys.path[:0] = [str(Path(a.main) / "src"), str(Path(a.main) / "scripts")]
    import hashlib
    import revisor_defeitos as RD
    congelado = ler(FINETUNE / "revisor" / "congelado.json")
    prompt = FINETUNE / "revisor" / f"prompt_{congelado['versao']}.md"
    if hashlib.sha256(prompt.read_bytes()).hexdigest() != congelado["sha256"][prompt.name]:
        raise SystemExit("o prompt do revisor mudou depois do congelamento")
    plano = ler(ARQ_PLANO)
    RD.OUT = RAIZ / "execucoes" / "rodada2-testes-revisor"          # livro-caixa fora do git
    RD.TETO_USD = TRAVA_REVISOR_USD
    RD.ambiente_so_featherless()
    from espectro24 import featherless as F
    from montar_resultado_c22 import DS, conta
    RD.OUT.mkdir(parents=True, exist_ok=True)                       # preparo igual ao do revisor original
    for nome, endpoint in (("plano.json", "v1/plan"), ("saldo_inicial.json", "credits/balance")):
        if not (RD.OUT / nome).exists():
            gravar(RD.OUT / nome, conta(endpoint))
    sistema = prompt.read_text(encoding="utf-8")
    titulos = {s: s for s in plano["dev"]}
    for v in ("q4_treino", "q4_atual"):
        for slug, trechos in sorted(trechos_da_variante(v, plano).items()):
            arq = PASTA / "revisor" / v / f"{slug}.json"
            if arq.exists():
                continue
            user = RD.mensagem_usuario(f"{v}/{slug}", trechos, titulos[slug])
            reg = {"variante": v, "slug": slug, "versao": congelado["versao"], "tentativas": []}
            for _ in (1, 2):
                g = F.sessao_ambiente().resumo()
                if g["custo_usd"] + g["reservas_pendentes_usd"] >= float(TETO_REVISOR_USD):
                    raise SystemExit(f"gasto real ou incerto chegou a US$ {TETO_REVISOR_USD}: parado ({g})")
                r = F.resposta(sistema, user, DS, max_tokens=6000, json_mode=True, temperature=0,
                               estagio="revisor_rodada2_testes", slug=slug)
                txt = r.choices[0].message.content
                try:
                    aval, prob = RD.interpretar(txt, trechos)
                    reg["tentativas"].append({"ok": True, "problemas": prob})
                    reg.update(resposta=txt, avaliacoes=aval)
                    break
                except Exception as e:  # noqa: BLE001
                    reg["tentativas"].append({"ok": False, "erro": str(e)[:300]})
            gravar(arq, reg)
            print(v, slug, "ok" if "avaliacoes" in reg else "FALHA", F.sessao_ambiente().resumo()["custo_usd"])
    resumo = {}
    for v in ("q4_treino", "q4_atual"):
        n = marc = 0
        for arq in sorted((PASTA / "revisor" / v).glob("*.json")):
            for lst in (ler(arq).get("avaliacoes") or {}).values():
                n += 1
                marc += any(d["tipo"] == "spoiler" for d in lst)
        resumo[v] = {"bullets": n, "marcados_spoiler": marc}
    gravar(PASTA / "revisor" / "resumo.json", {"indicador_apenas": True, "ts": agora(), "spoiler": resumo})
    print(json.dumps(resumo, ensure_ascii=False))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("plano")
    p.add_argument("--bruto", required=True, help="dados/bruto do checkout principal (só leitura)")
    p.add_argument("--tokenizers", type=Path, default=None)
    i = sub.add_parser("importar")
    i.add_argument("--quant", required=True, choices=("q6_k", "q8_0"))
    i.add_argument("--gguf", required=True)
    g = sub.add_parser("gerar")
    g.add_argument("--variante", required=True, choices=sorted(VARIANTES))
    g.add_argument("--ram-partida-min-gb", type=float, default=6.0)
    g.add_argument("--espera-ram-s", type=float, default=300.0)
    m = sub.add_parser("medir")
    m.add_argument("--main", required=True, help="checkout de main (dados/bruto, resultado/, dados/dicionarios)")
    r = sub.add_parser("revisor")
    r.add_argument("--main", required=True, help="checkout de main (src/, scripts/ e .env com FEATHERLESS_*)")
    r.add_argument("--aval-do-dono", action="store_true")
    for x in (p, m):
        x.add_argument("--src-main", default=None,
                       help="Mac: src/ de main (o `comum` põe o src desta worktree, antigo, na frente)")
    a = ap.parse_args()
    global SRC_MAIN
    import comum as K
    if getattr(a, "src_main", None):
        SRC_MAIN = Path(a.src_main).resolve()
    if a.cmd == "plano" and a.tokenizers is None:
        a.tokenizers = K.TOKENIZERS_DIR_PADRAO
    {"plano": cmd_plano, "importar": cmd_importar, "gerar": cmd_gerar, "medir": cmd_medir,
     "revisor": cmd_revisor}[a.cmd](a)


if __name__ == "__main__":
    main()
