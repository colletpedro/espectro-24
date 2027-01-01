"""Rodada 2 — avaliação nos 10 filmes dev (30 buckets), antes de escolher o candidato. Regras: `PREREGISTRO_DEV.md`.

Três braços, com o prompt ATUAL e a mesma produção do piloto (`rodada2_piloto.produzir`, com a chamada extra da guarda):
r1_q6, r2_q6 e r2_q4. As entradas são as congeladas em `testes/entrada` (`testes/plano.json`).

    importar        (Windows)  os dois GGUF do r2, conferidos com `dev/kaggle_quant/log.json`
    gerar           (Windows)  um braço, retomável
    noite           (Windows)  os três em sequência, com retomada automática limitada
    preparar-juiz   (Mac)      as 5 reviews por bullet de r1_q6 e r2_q6 -> dev/juiz/entrada.jsonl
    julgar          (Windows)  juiz v2.2 congelado, com retomada automática limitada
    medir           (Mac)      -> dev/medicoes.json
    candidato       (Mac)      -> dev/candidato.json, só se o requisito mínimo foi cumprido

`gerar_fila`, `retomar` e `saida_valida` também servem aos reservados (`rodada2_final.py`).
"""
from __future__ import annotations

import argparse
import collections
import json
import math
import os
import platform
import re
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import rodada2_piloto as P  # noqa: E402
import rodada2_testes as T  # noqa: E402
from rodada2_testes import agora, gravar, ler  # noqa: E402

PASTA = T.FINETUNE / "rodada2" / "dev"
DIR_SINTESE = PASTA / "sintese"
DIR_IMPORTACAO = PASTA / "importacao"
ARQ_LOG = PASTA / "kaggle_quant" / "log.json"
ARQ_JUIZ_ENTRADA = PASTA / "juiz" / "entrada.jsonl"
ARQ_JUIZ_META = PASTA / "juiz" / "entrada_meta.json"
ARQ_JUIZ_CONTEXTO = PASTA / "juiz" / "contexto_medido.json"
ARQ_JUIZ_SAIDA = PASTA / "juiz" / "saida_v2.2.jsonl"
ARQ_MEDICOES = PASTA / "medicoes.json"
ARQ_CANDIDATO = PASTA / "candidato.json"
ARQ_PREREGISTRO = T.FINETUNE / "rodada2" / "PREREGISTRO_DEV.md"
# os dois sem depender do fim de linha do checkout (`sha_texto`)
PREREGISTRO_SHA256 = "d3d7d1d3618146cc402b8d0beed19bc2dc67a3827c82c958e7f2fff049d155eb"
PLANO_DEV_SHA256 = "3685d5a3c5e5c080c2000ea749cdfb57023242871124e2900b07f83c4aa039a0"
BUCKETS = P.BUCKETS

MODELOS_R2 = {"q6_k": "espectro-qwen3-8b-treinado-r2-q6k", "q4_k_m": "espectro-qwen3-8b-treinado-r2-q4"}
BRACOS = {"r2_q6": ("r2", "q6_k"), "r1_q6": ("r1", "q6_k"), "r2_q4": ("r2", "q4_k_m")}      # a ordem da noite
JULGADOS = ("r1_q6", "r2_q6")
COMPARACOES = (("r1_q6", "r2_q6"), ("r2_q4", "r2_q6"))      # diferença = segundo − primeiro
CANDIDATO = "r2_q6"
SEMENTE, N_BOOT = 20270102, 10_000
MIN_VALIDAS, MAX_NAO_LATINA = 28, 1                          # requisito mínimo, de 30 buckets

MAX_PAUSAS, MAX_SEM_AVANCO, ESPERA_S = 15, 4, 60
MAX_FALHAS = 3                                               # chamada que falha com o servidor de pé


class Pausa(SystemExit):
    """Parada que uma nova execução retoma (RAM, latência, servidor). `retomar` só trata esta."""


def fora_do_claude() -> None:
    if os.environ.get("CLAUDECODE"):
        raise SystemExit("rode FORA do Claude Code (CLAUDECODE está no ambiente)")


def sha_texto(arq: Path) -> str:
    """sha256 com CRLF lido como LF: o mesmo no Mac e no Windows, qualquer que seja o checkout."""
    import comum as K
    return K.sha256_texto(Path(arq).read_bytes().replace(b"\r\n", b"\n").decode("utf-8"))


def exigir_commitado(arqs) -> None:
    """Cada arquivo rastreado no git e igual ao HEAD."""
    import comum as K
    por = collections.defaultdict(list)
    for arq in map(Path, arqs):
        if not arq.exists():
            raise SystemExit(f"PARE: falta {arq}")
        por[arq.parent].append(arq.name)
    for pasta, nomes in por.items():
        for i in range(0, len(nomes), 50):
            lote, git = nomes[i:i + 50], ["git", "-C", str(pasta)]
            tem = K.rodar_texto([*git, "ls-files", "--", *lote])
            dif = K.rodar_texto([*git, "diff", "--name-only", "--relative", "HEAD", "--", *lote])
            if tem.returncode or dif.returncode:
                raise SystemExit(f"PARE: o git falhou em {pasta}: {(tem.stderr + dif.stderr).strip()[:300]}")
            fora = sorted(set(lote) - set(tem.stdout.splitlines()))
            if fora:
                raise SystemExit(f"PARE: {fora[0]} não está commitado ({len(fora)} arquivo(s) em {pasta.name}/)")
            if dif.stdout.strip():
                raise SystemExit(f"PARE: {dif.stdout.splitlines()[0]} difere do commitado")


def exigir_preregistro() -> None:
    exigir_commitado([ARQ_PREREGISTRO])
    if sha_texto(ARQ_PREREGISTRO) != PREREGISTRO_SHA256:
        raise SystemExit("PARE: PREREGISTRO_DEV.md não é o texto fixado no código")


# =========================================================================== importar (Windows)

def gguf_r2(quant: str) -> dict:
    """O GGUF do r2 pelo log do kernel: o par Q4 + Q6 tem de ter saído inteiro da mesma execução."""
    log = ler(ARQ_LOG)
    ex = (log.get("exportacoes") or {}).get(quant) or {}
    if log.get("par_completo") is not True or ex.get("gguf_ok") is not True or not ex.get("sha256"):
        raise SystemExit(f"{ARQ_LOG}: par_completo={log.get('par_completo')}, {quant}={ex}")
    da_r1 = {T.GGUF_Q4_RODADA1} | {e.get("sha256") for e in (ler(T.ARQ_LOG_QUANT).get("exportacoes") or {}).values()}
    if ex["sha256"] in da_r1:
        raise SystemExit(f"o {quant} deste log é o da RODADA 1: o kernel rodou com o adaptador antigo")
    return {"sha256": ex["sha256"], "nome": ex.get("nome"),
            "adaptador_sha256": (log.get("adaptador") or {}).get("sha256_lidos")}


def cmd_importar(a) -> None:
    fora_do_claude()
    import _guarda  # noqa: F401  (só loopback)
    import comum as K
    import viabilidade_ollama as V
    alvos = []
    for quant, caminho in (("q6_k", Path(a.q6)), ("q4_k_m", Path(a.q4))):
        esperado, sha = gguf_r2(quant), K.sha256_arquivo(caminho)
        print(f"{caminho.name}: {sha}", flush=True)
        if sha != esperado["sha256"]:
            raise SystemExit(f"sha256 {sha} ≠ o do log do kernel {esperado['sha256']}: NADA importado")
        alvos.append((quant, caminho, sha, esperado))
    V.matar_ollama()
    srv = V.subir_ollama()
    try:
        for quant, caminho, sha, esperado in alvos:
            nome = MODELOS_R2[quant]
            mf = DIR_IMPORTACAO / f"Modelfile.{nome}"
            mf.parent.mkdir(parents=True, exist_ok=True)
            mf.write_text(T.modelfile_para(caminho), encoding="utf-8")
            removido = V.remover_modelo(nome)
            c = K.rodar_texto(["ollama", "create", nome, "-f", str(mf)])
            gravar(DIR_IMPORTACAO / f"importar_{nome}.json",
                   {"quant": quant, "nome_ollama": nome, "gguf_sha256": sha, "gguf_bytes": caminho.stat().st_size,
                    "kernel": esperado, "removido_antes": removido,
                    "create": {"rc": c.returncode, "stderr_fim": c.stderr[-500:]}, "ts": agora()})
            if c.returncode:
                raise SystemExit(f"ollama create falhou: {c.stderr[-400:]}")
            print(f"importado {nome}", flush=True)
    finally:
        srv.terminate()
        V.matar_ollama()


def origem_do_braco(rodada: str, quant: str) -> dict:
    if rodada == "r1":
        return T.conferir_importado(quant)
    arq = DIR_IMPORTACAO / f"importar_{MODELOS_R2[quant]}.json"
    if not arq.exists():
        raise SystemExit(f"{MODELOS_R2[quant]} não foi importado (rode `importar`)")
    imp = ler(arq)
    if imp["gguf_sha256"] != gguf_r2(quant)["sha256"] or imp["create"]["rc"] != 0:
        raise SystemExit(f"o import de {MODELOS_R2[quant]} não confere com o log do kernel")
    return {"nome_ollama": imp["nome_ollama"], "gguf_sha256": imp["gguf_sha256"]}


# =========================================================================== geração local (dev e reservados)

def src_sha256() -> dict[str, str]:
    """{arquivo: sha256} do pacote em uso, sem depender do fim de linha do checkout."""
    import espectro24
    raiz = Path(espectro24.__file__).resolve().parent
    return {f.relative_to(raiz).as_posix(): sha_texto(f) for f in sorted(raiz.rglob("*")) if f.suffix in (".py", ".txt")}


def conferir_entrada(p: dict, pasta: Path, sistemas_sha: dict):
    """O `BucketResult` da entrada congelada; aborta se entrada, prompt ou mensagem não forem os do plano."""
    import comum as K
    from espectro24 import synthesize as S
    arq = pasta / f"{p['slug']}__{p['bucket']}.json"
    if sha_texto(arq) != p["entrada_sha256"]:
        raise SystemExit(f"{arq.name}: a entrada mudou desde o plano")
    b = P.bucket_da_entrada(ler(arq))
    if K.sha256_texto(S.build_system_prompt(p["bucket"])) != sistemas_sha[p["bucket"]]:
        raise SystemExit("o src deste checkout não tem o prompt do plano: rode o bloco 0")
    if K.sha256_texto(S.build_user_message(b)) != p["user_sha256"]:
        raise SystemExit(f"{arq.name}: a mensagem do usuário não é a do plano")
    return b


def terminou(arq: Path) -> bool:
    """Tem resultado definitivo: não é refeito. JSON inválido depois da retentativa da produção é definitivo."""
    if not arq.exists():
        return False
    r = ler(arq)
    return r.get("ok") is True or r.get("fora_por_memoria") is True or r.get("falha_definitiva") is True


def _texto_real(v) -> bool:
    return isinstance(v, str) and bool(re.search(r"[^\W\d_]", v)) and v.strip() not in ("None", "False", "True")


def saida_valida(reg: dict) -> bool:
    """A do piloto, e nenhum tema cujo texto é número, vazio ou `false` (a produção converte isso em texto)."""
    return P.valido(reg) and all(_texto_real(t.get(k)) for t in reg["bucket_final"]["temas"]
                                 for k in ("tema", "exemplo_parafraseado"))


def versao_do_ollama(V) -> str:
    """Só o número: a frase do `ollama --version` muda com o servidor de pé ou não."""
    m = re.search(r"\d+\.\d+\.\d+\S*", V.versao_ollama())
    if not m:
        raise SystemExit("`ollama --version` não diz a versão")
    return m.group(0)


def divergencias(reg: dict, p: dict, gguf_sha256: str, config: dict) -> list[str]:
    """Campos em que um registro local não é o do trabalho esperado. `config`: amostragem, seed e num_predict."""
    esperado = {"slug": p["slug"], "bucket": p["bucket"], "user_sha256": p["user_sha256"], "num_ctx": p["num_ctx"], **config}
    return [k for k, v in esperado.items() if reg.get(k) != v] \
        + ([] if (reg.get("origem") or {}).get("gguf_sha256") == gguf_sha256 else ["gguf_sha256"])


def execucao(reg: dict) -> tuple:
    """O que tem de ser igual em todas as saídas comparadas: a máquina, o Ollama e o src."""
    return tuple(reg.get(k) for k in ("maquina", "ollama_versao", "src_sha256"))


def vigiar(call, erros: list):
    """A chamada extra da guarda de quantidade engole a falha de rede e deixaria o bucket como pronto. Aqui toda
    exceção da chamada fica em `erros`, para quem gera gravar `ok: False` e retomar."""
    def vigiada(*args, **kw):
        try:
            return call(*args, **kw)
        except Exception as e:
            erros.append(e)
            raise
    return vigiada


def _servidor_de_pe(V) -> bool:
    import requests
    try:
        return requests.get(f"{V.URL}/api/version", timeout=5).ok
    except requests.RequestException:
        return False


def _descarregar(V, K) -> None:
    """Um modelo por vez na memória: sem isto o Ollama pode tentar manter os dois lados carregados."""
    for nome in V.ollama_ps() or []:
        K.rodar_texto(["ollama", "stop", nome], timeout=120)
    t0 = time.time()
    while V.ollama_ps() and time.time() - t0 < 60:
        time.sleep(1)


def gerar_fila(fila: list[dict], sistemas_sha: dict, a, *, detalhe: bool = True) -> None:
    """Gera os trabalhos que faltam, na ordem da fila. Cada trabalho: `arq`, `p` (par do plano), `pasta_entrada`,
    `origem` (nome no Ollama e sha256 do GGUF) e `campos` (o que identifica o lado no registro).
    `detalhe=False` não mostra se a saída foi válida nem de que lado é."""
    import comum as K
    import gerar_sintese_teste as G
    import viabilidade_ollama as V
    from _latencia import GuardaDeLatencia, LatenciaAnomala
    from espectro24 import synthesize as S
    from espectro24.local_ollama import LLMLocalFalhou, resposta_json_local
    G.recusar_temperatura_do_ambiente()
    for t in fila:
        conferir_entrada(t["p"], t["pasta_entrada"], sistemas_sha)        # tudo conferido antes de subir o modelo
    config = {"amostragem": G.AMOSTRAGEM, "seed": G.SEED, "num_predict": G.TETO_SAIDA}
    aqui = {"maquina": platform.node(), "ollama_versao": versao_do_ollama(V),
            "src_sha256": K.sha256_texto(json.dumps(src_sha256(), sort_keys=True))}
    for t in fila:                                                        # saída velha de outro modelo ou configuração
        r = ler(t["arq"]) if t["arq"].exists() else None
        ruins = r and divergencias(r, t["p"], t["origem"]["gguf_sha256"], config) \
            + [k for k, v in aqui.items() if r.get(k) != v]
        if ruins:
            raise SystemExit(f"PARE: {t['arq'].name} já existe e foi gerado com outro(s) {ruins}")
    falta = [t for t in fila if not terminou(t["arq"])]
    print(f"{len(fila) - len(falta)} feitos, {len(falta)} a fazer", flush=True)
    if not falta:
        return
    partida = V.partida_limpa(a.ram_partida_min_gb, a.espera_ram_s)
    if not partida["limpa"]:
        raise Pausa(f"partida contaminada, nada foi gerado: {partida}")
    guarda = GuardaDeLatencia()
    chamar = guarda.envolver(resposta_json_local)
    srv, carregado = V.subir_ollama(), None
    try:
        for n, t in enumerate(falta, 1):
            p, nome, arq = t["p"], t["origem"]["nome_ollama"], t["arq"]
            b = conferir_entrada(p, t["pasta_entrada"], sistemas_sha)
            if carregado and carregado[0] != nome:
                _descarregar(V, K)
            if carregado != (nome, p["num_ctx"]):
                guarda.ignorar_proxima()                                  # paga a carga do modelo
                carregado = (nome, p["num_ctx"])
            antes = ler(arq) if arq.exists() else {}
            reg = {**t["campos"], "modelo": nome, "origem": t["origem"], "slug": p["slug"], "bucket": p["bucket"],
                   "num_ctx": p["num_ctx"], **config, "user_sha256": p["user_sha256"], **aqui, "partida": partida,
                   "ts": agora()}
            tent: list = []
            erros: list = []
            mon = V.Monitor(G.RAM_LIVRE_MIN_GB, ao_estourar=V.matar_ollama)
            mon.start()
            t0 = time.time()
            try:
                reg.update(P.produzir(b, nome, vigiar(G.cliente_registrado(
                    chamar, S.build_system_prompt(p["bucket"]), nome, p["num_ctx"], tent), erros)))
            except LLMLocalFalhou as e:
                erros = erros or [e]
            except LatenciaAnomala as e:
                reg.update({"ok": False, "erro": f"retentativa barrada pela guarda de latência: {e}"})
            finally:
                mon.parar.set()
                mon.join(timeout=5)
            falhou = bool(erros)
            if falhou:                                                    # inclusive a engolida na chamada extra
                reg.update({"ok": False, "erro": f"{type(erros[0]).__name__}: {erros[0]}"[:500]})
            if mon.estourou:                                              # a queda pode ter cortado só a chamada extra
                reg["ok"] = False
            abortos = antes.get("abortos_memoria", 0) + bool(mon.estourou)
            falhas = antes.get("falhas_de_chamada", 0) + bool(falhou and not mon.estourou and _servidor_de_pe(V))
            reg.update({"parede_s": round(time.time() - t0, 1), "tentativas": tent, "n_chamadas": len(tent),
                        "memoria": {k: (round(v, 2) if isinstance(v, float) else v) for k, v in mon.pico.items()},
                        "abortos_memoria": abortos, "fora_por_memoria": abortos >= G.MAX_ABORTOS_MEMORIA,
                        "falhas_de_chamada": falhas, "falha_definitiva": falhas >= MAX_FALHAS})
            gravar(arq, reg)
            print(f"[{n}/{len(falta)}] {p['slug']}/{p['bucket']}: gravado"
                  + (f" · {nome} · ok {reg.get('ok')} · {len(tent)} chamada(s) · {reg['parede_s']} s" if detalhe else "")
                  + f" · RAM livre mín. {reg['memoria'].get('ram_livre_min_gb')} GB", flush=True)
            if mon.estourou:
                raise Pausa("a guarda de RAM derrubou o servidor (gravado)")
            if falhou:
                raise Pausa("uma chamada ao Ollama falhou (gravado)")
            if guarda.pendente is not None:
                raise guarda.pendente
    except LatenciaAnomala as e:
        raise Pausa(f"guarda de latência: {e}")
    finally:
        srv.terminate()
        V.matar_ollama()


def retomar(rodar, feitos, espera_s: float = ESPERA_S) -> None:
    """Roda de novo depois de uma `Pausa`, com limite: MAX_SEM_AVANCO seguidas sem nada novo, MAX_PAUSAS no total.
    O Ollama que não sobe ou não responde a um comando também é pausa. Qualquer outro erro sobe na hora."""
    parado = 0
    for n in range(1, MAX_PAUSAS + 1):
        antes = feitos()
        try:
            return rodar()
        except (Pausa, subprocess.TimeoutExpired, RuntimeError) as e:
            if isinstance(e, RuntimeError) and not str(e).startswith("ollama serve"):
                raise                                                     # só o de `viabilidade_ollama.subir_ollama`
            parado = 0 if feitos() > antes else parado + 1
            print(f"PAUSA {n}/{MAX_PAUSAS} ({parado} sem avanço): {e}", flush=True)
            if parado >= MAX_SEM_AVANCO:
                raise SystemExit(f"PARE: {parado} pausas seguidas sem avanço: {e}")
            time.sleep(espera_s)
    raise SystemExit(f"PARE: {MAX_PAUSAS} pausas")


def _plano_dev() -> dict:
    if sha_texto(T.ARQ_PLANO) != PLANO_DEV_SHA256:
        raise SystemExit("testes/plano.json não é o do pré-registro")
    plano, reserva = ler(T.ARQ_PLANO), ler(T.ARQ_RESERVA)
    if sorted(reserva["dev"]) != sorted(plano["dev"]):
        raise SystemExit("o dev da reserva mudou depois do plano")
    T.recusar_fora_do_dev({p["slug"] for p in plano["pares"]}, reserva)
    return plano


def _arq(braco: str, p: dict) -> Path:
    return DIR_SINTESE / braco / f"{p['slug']}__{p['bucket']}.json"


def _gerar_braco(braco: str, a) -> None:
    plano, origem = _plano_dev(), origem_do_braco(*BRACOS[braco])
    print(f"{braco}: {origem['nome_ollama']}", flush=True)
    fila = [{"arq": _arq(braco, p), "p": p, "pasta_entrada": T.DIR_ENTRADA, "origem": origem,
             "campos": {"braco": braco, "quant": BRACOS[braco][1], "prompt": "atual"}}
            for p in sorted(plano["pares"], key=lambda p: (p["num_ctx"], p["slug"], p["bucket"]))]
    gerar_fila(fila, plano["sistemas_sha256"]["atual"], a)


def cmd_gerar(a) -> None:
    fora_do_claude()
    import _guarda  # noqa: F401  (só loopback, nenhuma chave no ambiente)
    _gerar_braco(a.braco, a)


def cmd_noite(a) -> None:
    fora_do_claude()
    import _guarda  # noqa: F401
    pares = _plano_dev()["pares"]
    for braco in BRACOS:
        origem_do_braco(*BRACOS[braco])                                   # os três importados, antes de começar
    for braco in BRACOS:
        retomar(lambda: _gerar_braco(braco, a), lambda: sum(terminou(_arq(braco, p)) for p in pares))
    print("noite completa: 3 braços", flush=True)


# =========================================================================== juiz v2.2

def pares_do_juiz(slug: str, bracos: dict, entradas: dict, recuperar, J, C) -> list[dict]:
    """`bracos`: {braço: {bucket: bucket_final válido}}. Os mesmos campos e a mesma cota de `limpar_treino.preparar`.
    Os braços vão juntos só para codificar as reviews uma vez: a pontuação de um bullet não depende dos outros."""
    from types import SimpleNamespace
    bl = [x for br, bs in bracos.items() for x in C.bullets_do_doc(
        {"slug": slug, "buckets": [{"bucket": b, "temas": f["temas"]} for b, f in bs.items()]}, br)]
    revs = {(slug, b): [SimpleNamespace(id=r["viewing_id"], texto=r["text"], nivel=r["rating"])
                        for r in entradas[b]["reviews"]] for b in {x["bucket"] for x in bl}}
    por_id, rev = {b["id_bullet"]: b for b in bl}, {(k[1], r.id): r for k, rs in revs.items() for r in rs}
    out = []
    for r in recuperar(bl, revs) if bl else []:
        b = por_id[r["id_bullet"]]
        for t in r["top"]:
            rv = rev[(b["bucket"], t["id"])]
            p = {"id_par": f"{b['id_bullet']}|{t['id']}", "id_bullet": b["id_bullet"], "lado": b["lado"], "slug": slug,
                 "bucket": b["bucket"], "i": b["i"], "tema": b["tema"], "exemplo": b["exemplo"], "review_id": t["id"],
                 "nivel": rv.nivel, "texto": rv.texto, "rank": t["rank"], "sim": t["sim"], "score": t["score"]}
            p["chars_prompt"] = J.chars_do_prompt(p, J.CONGELADA)
            p["cota_tokens"] = math.ceil(J.RAZAO_TOKENS_POR_CHAR * p["chars_prompt"])
            p["julgavel_estimado"] = p["cota_tokens"] + J.NUM_PREDICT <= J.num_ctx(J.CONGELADA)
            out.append(p)
    return out


def cmd_preparar_juiz(a) -> None:
    import limpar_treino as L
    import encoder_e5 as E5
    K, C, J = L.K, L.C, L.J
    L.exigir_juiz()
    plano = _plano_dev()
    faltam = [f"{br}/{p['slug']}/{p['bucket']}" for br in JULGADOS for p in plano["pares"] if not terminou(_arq(br, p))]
    if faltam:
        raise SystemExit(f"faltam {len(faltam)} saídas: {faltam[:5]}")
    if ARQ_JUIZ_SAIDA.exists():
        raise SystemExit(f"{ARQ_JUIZ_SAIDA} já existe: a entrada não muda depois de julgar")
    enc, pares = L._CacheQueries(E5.Encoder.do_disco()), []
    with K.entradas_do_commit([]) as ent:                                 # a referência da rodada 1 (742cfe3c)
        for slug in plano["dev"]:
            ref = C.textos_de_referencia(K.RESULTADO_DIR, excluir={slug})
            entradas = {b: ler(T.DIR_ENTRADA / f"{slug}__{b}.json") for b in BUCKETS}
            regs = {(br, p["bucket"]): ler(_arq(br, p)) for br in JULGADOS for p in plano["pares"] if p["slug"] == slug}
            bons = {br: {b: regs[(br, b)]["bucket_final"] for b in BUCKETS if saida_valida(regs[(br, b)])}
                    for br in JULGADOS}
            pares += pares_do_juiz(slug, bons, entradas, lambda bl, rv: C.recuperar(bl, rv, enc, ref), J, C)
            print(f"  {slug}: {len(pares)} pares", flush=True)
    ARQ_JUIZ_ENTRADA.parent.mkdir(parents=True, exist_ok=True)
    ARQ_JUIZ_ENTRADA.write_bytes("".join(json.dumps(p, ensure_ascii=False) + "\n" for p in pares).encode("utf-8"))
    gravar(ARQ_JUIZ_META, {"ts": agora(), "juiz_config_sha256": L.HASH_CONGELADO, "referencia_commit": ent["commit"],
                           "e5_snapshot": enc.enc._dir.name, "pares": len(pares),
                           "bullets": len({p["id_bullet"] for p in pares}),
                           "entrada_sha256": sha_texto(ARQ_JUIZ_ENTRADA)})
    print(ARQ_JUIZ_META.read_text(encoding="utf-8"))


def _pares_julgaveis(L) -> list[dict]:
    if sha_texto(ARQ_JUIZ_ENTRADA) != ler(ARQ_JUIZ_META)["entrada_sha256"]:
        raise SystemExit("a entrada do juiz mudou desde `preparar-juiz`")
    L.ARQ_SAIDA = ARQ_JUIZ_SAIDA                                          # `_registros` de limpar_treino lê daqui
    return L.C._ler_jsonl(ARQ_JUIZ_ENTRADA)


def _julgar_uma_vez(L, pares: list[dict]) -> None:
    import viabilidade_ollama as V
    J = L.J
    V.matar_ollama()
    srv = V.subir_ollama()
    try:
        J._exigir_modelo()
        sha = ler(ARQ_JUIZ_META)["entrada_sha256"]
        m = ler(ARQ_JUIZ_CONTEXTO) if ARQ_JUIZ_CONTEXTO.exists() else {}
        if (m.get("config_sha256"), m.get("entrada_sha256")) != (L.HASH_CONGELADO, sha):
            medir = J._chamador(num_ctx=J.MEDICAO_NUM_CTX, num_predict=1, schema=J.schema(J.CONGELADA))
            medidos = [{"id_par": p["id_par"], "chars_prompt": p["chars_prompt"], "prompt_eval_count":
                        medir(J.system(J.CONGELADA), J.user(p, J.CONGELADA))["prompt_eval_count"]}
                       for p in J.maiores_pares([p for p in pares if p["julgavel_estimado"]], versao=J.CONGELADA)]
            m = {"config_sha256": L.HASH_CONGELADO, "entrada_sha256": sha, "medidos": medidos,
                 **J.julgar_medicao(medidos, J.CONGELADA)}
            gravar(ARQ_JUIZ_CONTEXTO, m)
        if not m["cabe"]:
            raise SystemExit(f"PARE: o prompt não cabe na janela do juiz: {ARQ_JUIZ_CONTEXTO}")
        guarda = L.GuardaDeLatencia()
        guarda.ignorar_proxima()
        chamar = guarda.envolver(J._chamador(num_ctx=J.num_ctx(J.CONGELADA), num_predict=J.NUM_PREDICT,
                                             schema=J.schema(J.CONGELADA)))
        filmes = list(dict.fromkeys(p["slug"] for p in pares))
        for n, slug in enumerate(filmes, 1):
            ps = [p for p in pares if p["slug"] == slug]
            for _ in range(2 * 5):                                        # até 5 postos; 2× para falha de chamada
                est = L.estado_dos_bullets(ps, L._registros())
                lote = sorted((e["proximo"] for e in est.values() if e["estado"] == "pendente"),
                              key=lambda p: (p["bucket"], p["review_id"], p["lado"], p["i"]))
                if not lote:
                    break
                J.rodar(lote, ARQ_JUIZ_SAIDA, chamar, versao=J.CONGELADA, progresso_a_cada=50)
            print(f"[{n}/{len(filmes)}] {slug}", flush=True)
        pend = sum(e["estado"] == "pendente" for e in L.estado_dos_bullets(pares, L._registros()).values())
        if pend:
            raise Pausa(f"{pend} bullets ainda sem veredito")
    except L.LatenciaAnomala as e:
        raise Pausa(f"guarda de latência: {e}")
    finally:
        srv.terminate()
        V.matar_ollama()


def cmd_julgar(a) -> None:
    fora_do_claude()
    import limpar_treino as L
    L.exigir_juiz()
    L.J._exigir_ambiente()
    pares = _pares_julgaveis(L)
    retomar(lambda: _julgar_uma_vez(L, pares), lambda: len(L._registros()))
    print("juiz completo", flush=True)


# =========================================================================== medir (Mac)

# `validos` e `bullets*` só têm saída válida; `buckets`, todas.
# nome: (numerador, denominador, lado ruim: +1 maior é pior, −1 menor é pior, 0 só descritiva)
MEDIDAS = {"m1_antes_da_guarda": ("m1_antes", "bullets_crus", 1), "m1_depois_da_guarda": ("m1_depois", "bullets", 1),
           "palavras_fora_do_dicionario": ("palavras_fora", "validos", 1),
           "buckets_com_letra_nao_latina": ("nao_latina", "buckets", 1),
           "json_invalido_1a_tentativa": ("json_1a_ruim", "buckets", 1), "saida_invalida": ("invalida", "buckets", 1),
           "temas_por_bucket": ("bullets", "validos", -1), "temas_duplicados": ("duplicados", "validos", 1),
           "aberturas_com_formula": ("aberturas", "bullets", 1), "anglicismos": ("anglicismos", "validos", 1),
           "bullets_sem_apoio": ("sem_apoio", "julgados", 1),
           "tempo_s": ("parede_s", "buckets", 0)}


def m1_antes(reg: dict, S, tem_quantidade) -> tuple[int, int]:
    """Quantidade no texto CRU: a primeira resposta que parseia, antes da guarda e da chamada extra dela."""
    for t in reg.get("tentativas") or []:
        try:
            temas = S._construir_temas(S._parse_sintese(t.get("texto") or ""), 10**6)
        except ValueError:
            continue
        return sum(bool(tem_quantidade(x.exemplo_antes_da_guarda or x.exemplo_parafraseado)) for x in temas), len(temas)
    return 0, 0


def textos_da_invalida(reg: dict) -> list[str]:
    """Tudo que uma saída inválida deixou: o bucket final e o texto cru da última tentativa, com `\\uXXXX` decodificado."""
    bf, tent = reg.get("bucket_final") or {}, reg.get("tentativas") or []
    cru = str(tent[-1].get("texto") or "") if tent else ""
    return [str(bf.get("observacao_geral") or ""), *(str(v) for t in bf.get("temas") or [] for v in t.values()),
            re.sub(r"\\u([0-9a-fA-F]{4})", lambda m: chr(int(m[1], 16)), cru)]


def medir_bucket(reg: dict, f) -> dict:
    """`f`: S, GQ, VE, corretor, ingles e conhecidas (do filme). Os campos são os de `MEDIDAS`."""
    import rodada2_prompt as R
    valida = saida_valida(reg)
    # texto só de saída válida: a inválida conta em `saida_invalida`, não como texto sem defeito
    r = reg if valida else {**reg, "bucket_final": {"temas": [], "observacao_geral": ""}}
    bf = r["bucket_final"]
    doc = {"buckets": [{"bucket": reg["bucket"], "temas": bf["temas"], "observacao_geral": bf.get("observacao_geral")}]}
    x = R.medir_registros([r], f.corretor, f.ingles, f.GQ.tem_quantidade)
    cru, n_cru = m1_antes(reg, f.S, f.GQ.tem_quantidade) if valida else (0, 0)
    fora = [w for o in f.VE.validar_ortografia(doc, f.corretor, f.conhecidas) for w in o["palavras"]]
    textos = [bf.get("observacao_geral"), *(t[k] for t in bf["temas"] for k in ("tema", "exemplo_parafraseado"))]
    if not valida:                                                        # requisito mínimo: olha o que houver, final e cru
        textos = textos_da_invalida(reg)
    nao_latina = f.VE.validar_script({"buckets": [{"bucket": reg["bucket"], "temas": [], "observacao_geral": "\n".join(
        t for t in textos if t)}]})
    mem = reg.get("memoria") or {}
    return {"buckets": 1, "validos": int(valida), "invalida": int(not valida), "json_1a_ruim": int(not x["json_1a_tentativa"]),
            "json_final": bool(reg.get("json_parseia")), "bullets": len(bf["temas"]), "bullets_crus": n_cru,
            "m1_antes": cru, "m1_depois": x["quantidade_depois_da_guarda"], "palavras_fora": len(fora),
            "palavras_lista": fora, "nao_latina": int(bool(nao_latina)),
            "duplicados": x["temas_duplicados"], "aberturas": x["aberturas_com_formula"],
            "anglicismos": x["anglicismos"], "anglicismos_lista": x["anglicismos_lista"],
            "parede_s": reg.get("parede_s") or 0.0, "n_chamadas": reg.get("n_chamadas") or 0,
            "ram_livre_min_gb": mem.get("ram_livre_min_gb"), "ws_ollama_gb": mem.get("ws_ollama_gb"),
            "fora_por_memoria": bool(reg.get("fora_por_memoria"))}


def pesos_por_filme(n_filmes: int, semente: int, n: int = N_BOOT):
    """Reamostra FILMES inteiros: (n, n_filmes), quantas vezes cada um entra."""
    import numpy as np
    return np.random.default_rng(semente).multinomial(n_filmes, [1 / n_filmes] * n_filmes, size=n)


def comparar(a: dict, b: dict, medida: str) -> dict | None:
    """b − a, pareada: os mesmos filmes entram nos dois lados de cada reamostra. `a` e `b`: {(slug, bucket): campos}."""
    import numpy as np
    num, den, ruim = MEDIDAS[medida]
    if set(a) != set(b):
        raise SystemExit("braços com buckets diferentes")
    if not all(num in x and den in x for d in (a, b) for x in d.values()):
        return None                                                       # medida que um dos braços não tem (juiz no Q4)
    filmes = sorted({s for s, _ in a})
    tot = {l: np.array([[sum(x[c] for (s, _), x in d.items() if s == f) for c in (num, den)] for f in filmes], float)
           for l, d in (("a", a), ("b", b))}
    if not tot["a"][:, 1].sum() or not tot["b"][:, 1].sum():
        return None
    W = pesos_por_filme(len(filmes), SEMENTE)
    with np.errstate(invalid="ignore", divide="ignore"):
        taxa = {l: (W @ t[:, 0]) / (W @ t[:, 1]) for l, t in tot.items()}
    lo, hi = (float(v) for v in np.nanpercentile(taxa["b"] - taxa["a"], [2.5, 97.5]))
    va, vb = (float(t[:, 0].sum() / t[:, 1].sum()) for t in (tot["a"], tot["b"]))
    leitura = "descritiva" if not ruim else "pior" if min(lo * ruim, hi * ruim) > 0 else \
        "melhor" if max(lo * ruim, hi * ruim) < 0 else "sem diferença demonstrada"
    return {"primeiro": round(va, 4), "segundo": round(vb, 4), "diferenca": round(vb - va, 4),
            "ic95": [round(lo, 4), round(hi, 4)], "leitura_do_segundo": leitura}


def requisito_minimo(por_bucket: dict) -> dict:
    validas = sum(not x["invalida"] for x in por_bucket.values())
    nl = sum(x["nao_latina"] for x in por_bucket.values())
    return {"braco": CANDIDATO, "buckets": len(por_bucket), "saidas_validas": validas, "minimo": MIN_VALIDAS,
            "buckets_com_letra_nao_latina": nl, "maximo": MAX_NAO_LATINA,
            "cumpre": len(por_bucket) == 30 and validas >= MIN_VALIDAS and nl <= MAX_NAO_LATINA}


def agregar(por_bucket: dict) -> dict:
    import statistics
    xs = list(por_bucket.values())

    def taxa(num, den):
        d = sum(x[den] for x in xs)
        return round(sum(x[num] for x in xs) / d, 4) if d else None
    ram = [x["ram_livre_min_gb"] for x in xs if x["ram_livre_min_gb"] is not None]
    return {"totais": {c: sum(x[c] for x in xs) for c in xs[0] if isinstance(xs[0][c], (int, float)) and c not in
                       ("ram_livre_min_gb", "ws_ollama_gb")},
            "taxas": {m: taxa(n, d) for m, (n, d, _) in MEDIDAS.items() if all(n in x and d in x for x in xs)},
            "temas_por_bucket": dict(collections.Counter(str(x["bullets"]) for x in xs)),
            "tempo_mediana_s": round(statistics.median(x["parede_s"] for x in xs), 1),
            "tempo_total_h": round(sum(x["parede_s"] for x in xs) / 3600, 2),
            "ram_livre_min_gb": min(ram, default=None),
            "ws_ollama_max_gb": max((x["ws_ollama_gb"] for x in xs if x["ws_ollama_gb"] is not None), default=None)}


def _juiz_por_bucket() -> dict | None:
    """{(braco, slug, bucket): contagem de estados}, ou None se não há juiz. Bullet pendente é erro."""
    if not ARQ_JUIZ_SAIDA.exists():
        return None
    import limpar_treino as L
    est = L.estado_dos_bullets(_pares_julgaveis(L), L._registros())
    pend = sum(e["estado"] == "pendente" for e in est.values())
    if pend:
        raise SystemExit(f"{pend} bullets sem veredito: termine `julgar`")
    out = collections.defaultdict(collections.Counter)
    for id_bullet, e in est.items():
        out[(id_bullet.split("|")[0], e["slug"], e["bucket"])][e["estado"]] += 1
    return out


def conferir_bracos(plano: dict) -> None:
    """Cada saída é do GGUF, da amostra e da configuração esperados, e todas saíram da mesma máquina, Ollama e src."""
    config, execucoes = {k: plano[k] for k in ("amostragem", "seed", "num_predict")}, set()
    for br, (rodada, quant) in BRACOS.items():
        sha = (T.gguf_do_kernel(quant) if rodada == "r1" else gguf_r2(quant))["sha256"]
        for p in plano["pares"]:
            r = ler(_arq(br, p))
            ruins = divergencias(r, p, sha, config)
            if ruins:
                raise SystemExit(f"PARE: {br}/{p['slug']}/{p['bucket']} não é do plano: {ruins}")
            execucoes.add(execucao(r))
    if len(execucoes) != 1 or None in next(iter(execucoes)):
        raise SystemExit(f"PARE: os braços não rodaram na mesma máquina, Ollama e src: {sorted(map(str, execucoes))}")


def cmd_medir(a) -> None:
    from types import SimpleNamespace
    exigir_preregistro()
    juiz = _juiz_por_bucket()                                             # antes do src de main: o juiz usa o da worktree
    T.preferir_src_main()
    from espectro24 import guarda_quantidade as GQ
    from espectro24 import synthesize as S
    from espectro24 import validacao_escrita as VE
    plano, main_ = _plano_dev(), Path(a.main)
    faltam = [f"{br}/{p['slug']}/{p['bucket']}" for br in BRACOS for p in plano["pares"] if not terminou(_arq(br, p))]
    if faltam:
        raise SystemExit(f"faltam {len(faltam)} saídas: {faltam[:5]}")
    conferir_bracos(plano)
    f = SimpleNamespace(S=S, GQ=GQ, VE=VE, corretor=VE.corretor_pt_br(main_), conhecidas=set(),
                        ingles={w.strip().lower() for w in open("/usr/share/dict/words", encoding="utf-8")})
    por = {br: {} for br in BRACOS}
    for slug in plano["dev"]:
        textos = [r["text"] for b in BUCKETS for r in ler(T.DIR_ENTRADA / f"{slug}__{b}.json")["reviews"]]
        with (main_ / "dados" / "bruto" / slug / "reviews.jsonl").open(encoding="utf-8") as fh:
            textos += [json.loads(l).get("texto") or "" for l in fh if l.strip()]
        f.conhecidas = VE.conhecidas_do_filme(ler(main_ / "resultado" / f"{slug}.json").get("ficha"), textos)
        for br in BRACOS:
            for p in (p for p in plano["pares"] if p["slug"] == slug):
                x = medir_bucket(ler(_arq(br, p)), f)
                if juiz is not None and br in JULGADOS:
                    c = juiz.get((br, slug, p["bucket"]), {})
                    x.update(sem_apoio=c.get("sem_apoio", 0), indeterminados=c.get("indeterminado", 0),
                             julgados=c.get("sem_apoio", 0) + c.get("com_apoio", 0))
                por[br][(slug, p["bucket"])] = x
    out = {"gerado_por": "scripts/finetune/rodada2_dev.py medir", "ts": agora(),
           "plano_sha256": sha_texto(T.ARQ_PLANO), "preregistro_sha256": PREREGISTRO_SHA256, "semente": SEMENTE, "reamostras": N_BOOT,
           "juiz": "completo" if juiz is not None else "NÃO RODADO: sem a medida bullets_sem_apoio",
           "requisito_minimo": requisito_minimo(por[CANDIDATO]),
           "comparacoes": {f"{x}_x_{y}": {m: comparar(por[x], por[y], m) for m in MEDIDAS} for x, y in COMPARACOES},
           "bracos": {br: agregar(d) for br, d in por.items()},
           "por_bucket": {br: {f"{s}/{b}": x for (s, b), x in d.items()} for br, d in por.items()}}
    gravar(ARQ_MEDICOES, out)
    print(json.dumps({k: out[k] for k in ("juiz", "requisito_minimo", "comparacoes")}, ensure_ascii=False, indent=1))


# =========================================================================== candidato (Mac)

def conferir_procedencia(dataset: Path, log_treino: Path) -> dict:
    """dataset montado = dataset que o treino leu; adaptador que o treino gravou = adaptador que virou os GGUF."""
    import comum as K
    import reserva_avaliacao as RA
    sys.path.insert(0, str(Path(__file__).resolve().parent / "kaggle"))
    import preparar_push_r2 as PP
    sha = PP.conferir_dataset(dataset)["treino_sha256"]                   # treino.jsonl = meta.json = treino.sha256
    log = ler(log_treino)
    adaptador = PP.conferir_log_do_treino(log, (PP.KERNEL_TREINO / "treino.py").read_text(encoding="utf-8"),
                                          (PP.KERNEL_QUANT / "exportar_quant.py").read_text(encoding="utf-8"), sha)
    if gguf_r2(BRACOS[CANDIDATO][1])["adaptador_sha256"] != adaptador:
        raise SystemExit("PARE: o adaptador exportado não é o do log do treino")
    linhas = (Path(dataset) / "treino.jsonl").read_text(encoding="utf-8").split("\n")
    slugs = [json.loads(l).get("slug") for l in linhas if l.strip()]
    if not slugs or not all(slugs):
        raise SystemExit("dataset vazio ou com linha sem `slug`: não dá para conferir os reservados")
    RA.recusar_reservados(slugs, "dataset do candidato")                  # reservados e dev
    return {"dataset_sha256": {"treino.jsonl": sha}, "adaptador_sha256": adaptador,
            "log_treino_sha256": K.sha256_arquivo(log_treino), "epoca_escolhida": log.get("escolhida")}


def cmd_candidato(a) -> None:
    exigir_preregistro()
    if ARQ_CANDIDATO.exists():
        raise SystemExit(f"{ARQ_CANDIDATO} já existe: o candidato é escolhido UMA vez")
    med = ler(ARQ_MEDICOES)
    if med["juiz"] != "completo":
        raise SystemExit("o juiz não rodou: as medidas pré-registradas não estão completas")
    if med["preregistro_sha256"] != PREREGISTRO_SHA256:
        raise SystemExit("PARE: as medições são de outro pré-registro")
    if med["requisito_minimo"]["cumpre"] is not True:
        raise SystemExit(f"PARE: requisito mínimo NÃO cumprido, os reservados não se abrem: {med['requisito_minimo']}")
    quant = BRACOS[CANDIDATO][1]
    gravar(ARQ_CANDIDATO, {"candidato": CANDIDATO, "escolhido_em": agora(), "nome_ollama": MODELOS_R2[quant],
                           "gguf_sha256": gguf_r2(quant)["sha256"], **conferir_procedencia(a.dataset, a.log_treino),
                           "medicoes_sha256": sha_texto(ARQ_MEDICOES), "preregistro_sha256": PREREGISTRO_SHA256,
                           "requisito_minimo": med["requisito_minimo"]})
    print(ARQ_CANDIDATO.read_text(encoding="utf-8"))


def argumentos_de_ram(s) -> None:
    s.add_argument("--ram-partida-min-gb", type=float, default=6.0)
    s.add_argument("--espera-ram-s", type=float, default=300.0)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    i = sub.add_parser("importar")
    i.add_argument("--q6", required=True, help="Qwen3-8B.Q6_K.gguf baixado do kernel")
    i.add_argument("--q4", required=True, help="Qwen3-8B.Q4_K_M.gguf baixado do kernel")
    g = sub.add_parser("gerar")
    g.add_argument("--braco", required=True, choices=sorted(BRACOS))
    argumentos_de_ram(g)
    argumentos_de_ram(sub.add_parser("noite"))
    sub.add_parser("preparar-juiz")
    sub.add_parser("julgar")
    sub.add_parser("medir").add_argument("--main", required=True, help=f"árvore de main em {P.COMMIT_MAIN}")
    c = sub.add_parser("candidato")
    c.add_argument("--dataset", type=Path, default=T.FINETUNE / "kaggle" / "treino_dataset_r2", help="pasta do montador")
    c.add_argument("--log-treino", type=Path, required=True, help="log.json do treino r2 completo")
    a = ap.parse_args()
    if getattr(a, "main", None):
        T.SRC_MAIN = (Path(a.main) / "src").resolve()
    {"importar": cmd_importar, "gerar": cmd_gerar, "noite": cmd_noite, "preparar-juiz": cmd_preparar_juiz,
     "julgar": cmd_julgar, "medir": cmd_medir, "candidato": cmd_candidato}[a.cmd](a)


if __name__ == "__main__":
    main()
