"""Rodada 2 — limpeza dos alvos com o juiz v2.2 congelado, pelas regras e funções da rodada 1 (`limpar_treino.py`).

O que muda: a unidade é o ITEM (um bucket pode ter original e reamostra), as reviews vêm da ENTRADA CONGELADA do item e
a referência da recuperação vem do commit `comum.ENTRADAS_COMMIT`. Chamado por `rodada2_alvos.py`:

    preparar-limpeza (Mac)      5 reviews por bullet -> alvos/limpeza/entrada.jsonl, entrada_meta.json; retomável por filme
    medir-contexto   (Windows)  cabe na janela do juiz? -> alvos/limpeza/contexto_medido.json
    julgar           (Windows)  validação, depois originais, depois reamostras -> alvos/limpeza/saida_v2.2.jsonl
    noite            (Windows)  os dois acima sem ninguém olhando, com retomadas; no fim, `resumir`
    resumir                     estados, itens que ficam e sha256 dos ids -> alvos/limpeza/resumo.json
"""
from __future__ import annotations

import collections
import json
import math
import multiprocessing
import os
import sys
import time
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent))
import limpar_treino as L  # noqa: E402  (instala `_guarda`: só loopback, nenhuma API paga)
import comum as K  # noqa: E402
import checagem_bullets as C  # noqa: E402
import juiz_bullets_v2 as J  # noqa: E402
import rodada2_alvos as R  # noqa: E402

DIR = R.PASTA / "limpeza"
ARQ_ENTRADA = DIR / "entrada.jsonl"
ARQ_META = DIR / "entrada_meta.json"
ARQ_CONTEXTO = DIR / "contexto_medido.json"
ARQ_SAIDA = DIR / "saida_v2.2.jsonl"
ARQ_RESUMO = DIR / "resumo.json"
DIR_PARTES = R.RAIZ / "execucoes" / "rodada2-limpeza" / "partes"     # fora do git: só para retomar
MAX_RETOMADAS = 5
MAX_FALHAS_PAR = 3              # com o servidor no ar: depois disso o par é pulado e o bullet fica pendente
PARES_SUSPEITOS = 5             # tantos pares distintos falhando sem nenhum sucesso no meio: reinicia o Ollama
PROGRESSO_MIN = 100             # retomada que rendeu isto de pares julgados zera a contagem
ORDEM = ("validacao", "originais", "reamostras")


class PrazoEsgotado(BaseException):
    """`BaseException`: `J.rodar` captura `Exception` e gravaria o prazo como falha de par."""


class ServidorCaiu(RuntimeError):
    pass


def sha_lf(arq: Path) -> str:
    """sha256 sem depender do fim de linha que o git gravou no Windows."""
    import hashlib
    return hashlib.sha256(Path(arq).read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def escapar(t: str) -> str:
    """`C._ler_jsonl` usa `splitlines`, que parte a linha nestes caracteres (há review com U+2028)."""
    for c in ("\x85", "\u2028", "\u2029"):
        t = t.replace(c, f"\\u{ord(c):04x}")
    return t


def linha(d: dict) -> str:
    return escapar(json.dumps(d, ensure_ascii=False)) + "\n"


# =========================================================================== preparar-limpeza (Mac)

def pares_do_filme(itens: list[dict], sinteses: dict[str, dict], enc, ref: list[str]) -> list[dict]:
    """Os pares (bullet, review) dos itens de UM filme. Cada item é um grupo próprio; ids únicos por item."""
    bullets, grupos, info, revs = [], {}, {}, {}
    for it in itens:
        iid = it["id"]
        d = R.ler(R.DIR_ENTRADA / f"{iid}.json")
        grupos[(iid, it["bucket"])] = [SimpleNamespace(id=r["viewing_id"], texto=r["text"]) for r in d["reviews"]]
        revs.update({(iid, r["viewing_id"]): r for r in d["reviews"]})
        for i, t in enumerate(sinteses[iid]["bucket_final"]["temas"]):
            b = {"id_bullet": f"alvo|{iid}|{i}", "slug": iid, "bucket": it["bucket"], "i": i, "tema": t["tema"],
                 "exemplo": t.get("exemplo_parafraseado") or ""}
            bullets.append(b)
            info[b["id_bullet"]] = (b, it)
    fora = []
    for r in C.recuperar(bullets, grupos, enc, ref):
        b, it = info[r["id_bullet"]]
        for t in r["top"]:
            rv = revs[(it["id"], t["id"])]
            p = {"id_par": f"{b['id_bullet']}|{t['id']}", "id_bullet": b["id_bullet"], "lado": "alvo", "slug": it["slug"],
                 "conjunto": it["conjunto"], "item": it["id"], "tipo": it["tipo"], "bucket": it["bucket"], "i": b["i"],
                 "tema": b["tema"], "exemplo": b["exemplo"], "review_id": t["id"], "nivel": rv["rating"],
                 "texto": rv["text"], "rank": t["rank"], "sim": t["sim"], "score": t["score"]}
            p["chars_prompt"] = J.chars_do_prompt(p, J.CONGELADA)
            p["cota_tokens"] = math.ceil(J.RAZAO_TOKENS_POR_CHAR * p["chars_prompt"])
            p["julgavel_estimado"] = p["cota_tokens"] + J.NUM_PREDICT <= J.num_ctx(J.CONGELADA)
            fora.append(p)
    return fora


class _Cache(L._CacheQueries):
    """O da rodada 1, e também as passagens do filme: original e reamostra repetem reviews. Os pesos vão para a memória
    (menos a matriz de vocabulário): os mesmos bits, sem reler o arquivo a cada camada."""

    def __init__(self, enc):
        import numpy as np
        super().__init__(enc)
        self.pas: dict = {}
        if hasattr(enc, "p"):
            enc.p = {k: v if "word_embeddings" in k else np.array(v) for k, v in enc.p.items()}

    def passagens(self, textos):
        import numpy as np
        falta = [t for t in dict.fromkeys(textos) if t not in self.pas]
        if falta:
            self.pas.update(zip(falta, self.enc.passagens(falta)))
        return np.stack([self.pas[t] for t in textos])


_ENC: list = []


def encoder_com_referencia(textos: list[str], pasta: Path | None = None) -> _Cache:
    """O encoder com os vetores da referência já no cache. Eles são os mesmos em todos os filmes e custam ~2 min por
    processo: ficam em disco, sob o sha dos textos e do snapshot do modelo."""
    import encoder_e5 as E5
    import numpy as np
    pasta = pasta or DIR_PARTES.parent
    enc, textos = _Cache(E5.Encoder.do_disco()), list(dict.fromkeys(textos))
    arq = pasta / f"referencia_{K.sha256_texto(enc.enc._dir.name + chr(10) + chr(10).join(textos))[:16]}.npy"
    if not arq.exists():
        pasta.mkdir(parents=True, exist_ok=True)
        tmp = arq.with_suffix(".tmp.npy")
        np.save(tmp, enc.queries(textos))
        os.replace(tmp, arq)
    enc.cache.update(zip(textos, np.load(arq)))
    return enc


def _parte(tarefa: tuple) -> tuple[str, int]:
    slug, itens, ref, total, chave = tarefa
    if not _ENC:
        _ENC.append(encoder_com_referencia(total))
    _ENC[0].pas.clear()
    sint = {it["id"]: R.ler(R.arq_sintese(it["id"])) for it in itens}
    ps = pares_do_filme(itens, sint, _ENC[0], ref)
    R.gravar(DIR_PARTES / f"{slug}.json", {"chave": chave, "pares": ps})
    return slug, len(ps)


def referencias(slugs) -> dict[str, list[str]]:
    """{filme: bullets publicados no commit da rodada 1, sem o próprio filme}. Recusa reservado ou dev nela."""
    import reserva_avaliacao as RA
    with K.entradas_do_commit([]) as man:
        nomes = {p.stem for p in K.RESULTADO_DIR.glob("*.json")}
        if nomes & RA.ler_reservados():
            raise SystemExit(f"a referência tem filme reservado ou dev: {sorted(nomes & RA.ler_reservados())}")
        refs = {s: C.textos_de_referencia(K.RESULTADO_DIR, excluir={s}) for s in slugs}
        refs["_total"] = C.textos_de_referencia(K.RESULTADO_DIR)
        refs["_entradas"] = {k: man[k] for k in ("commit", "n_arquivos", "sha256")}
    return refs


def candidatos() -> dict:
    d = R.ler(R.ARQ_CANDIDATOS)
    plano = R.carregar_plano()
    if d["plano_sha256"] != K.sha256_arquivo(R.ARQ_PLANO) or d["itens_sha256"] != R.itens_sha256(d["entram"]):
        raise SystemExit("candidatos.json não é deste plano: rode `selecionar`")
    do_plano = {p["id"]: p for p in plano["itens"]}
    if any(do_plano[x["id"]]["conjunto"] != x["conjunto"] for x in d["entram"]):
        raise SystemExit("candidatos.json com item em outro conjunto")
    return d


def cmd_preparar(a) -> None:
    import encoder_e5 as E5
    L.exigir_juiz()
    cand = candidatos()
    for x in cand["entram"]:
        if K.sha256_arquivo(R.arq_sintese(x["id"])) != x["sintese_sha256"]:
            raise SystemExit(f"{x['id']}: a síntese mudou desde `selecionar`")
    por = collections.defaultdict(list)
    for x in cand["entram"]:
        por[x["slug"]].append(x)
    refs, t0 = referencias(por), time.time()
    tarefas = []
    for slug, itens in por.items():
        chave = K.sha256_texto(R.itens_sha256(itens) + K.sha256_texto("\n".join(refs[slug])))
        arq = DIR_PARTES / f"{slug}.json"
        if not (arq.exists() and R.ler(arq)["chave"] == chave):
            tarefas.append((slug, itens, refs[slug], refs["_total"], chave))
    print(f"recuperação: {len(por) - len(tarefas)} filmes prontos, {len(tarefas)} a fazer", flush=True)
    if tarefas:
        encoder_com_referencia(refs["_total"])                # uma vez, antes de abrir os processos
        print(f"  referência pronta · {time.time() - t0:.0f}s", flush=True)
    with multiprocessing.get_context("spawn").Pool(a.processos) as pool:
        for n, (slug, k) in enumerate(pool.imap_unordered(_parte, tarefas), 1):
            print(f"  {n}/{len(tarefas)} {slug}: {k} pares · {time.time() - t0:.0f}s", flush=True)
    pares = [p for slug in por for p in R.ler(DIR_PARTES / f"{slug}.json")["pares"]]
    conferir_pares(pares, cand["entram"])
    DIR.mkdir(parents=True, exist_ok=True)
    ARQ_ENTRADA.write_text("".join(map(linha, pares)), encoding="utf-8", newline="\n")
    nj = [p for p in pares if not p["julgavel_estimado"]]
    pasta_e5 = E5.diretorio_do_modelo()
    R.gravar(ARQ_META, {
        "gerado_por": "scripts/finetune/rodada2_alvos.py preparar-limpeza", "juiz_config_sha256": L.HASH_CONGELADO,
        "modelo_e5": E5.MODELO_ID, "e5_snapshot": pasta_e5.name,
        "e5_pesos_sha256": C._sha256_arquivo(pasta_e5 / "model.safetensors"), "k": C.K_RECUPERADAS,
        "referencia_catalogo": len(refs["_total"]), "referencia_entradas": refs["_entradas"],
        "regra_referencia": "bullets publicados no commit da rodada 1, fora do C22 e do PRÓPRIO filme",
        "regra_reviews": "as da entrada congelada do item", "filmes": len(por), "itens": len(cand["entram"]),
        "bullets": len({p["id_bullet"] for p in pares}), "pares": len(pares), "pares_nao_julgaveis_estimados": len(nj),
        "bullets_com_par_nao_julgavel": len({p["id_bullet"] for p in nj}), "plano_sha256": cand["plano_sha256"],
        "itens_sha256": cand["itens_sha256"], "entrada_sha256": sha_lf(ARQ_ENTRADA),
        "por_filme": {s: {"itens": len(v), "referencia": len(refs[s]),
                          "referencia_sha256": K.sha256_texto("\n".join(refs[s]))} for s, v in por.items()}})
    print({k: v for k, v in R.ler(ARQ_META).items() if k != "por_filme"})


def conferir_pares(pares: list[dict], itens: list[dict]) -> None:
    """Todo candidato com exatamente 6 bullets, cada um com até K reviews; nenhum id repetido."""
    if len({p["id_par"] for p in pares}) != len(pares):
        raise SystemExit("ids de par repetidos")
    bullets = collections.defaultdict(set)
    for p in pares:
        bullets[p["item"]].add(p["id_bullet"])
    ruins = [x["id"] for x in itens if len(bullets.get(x["id"], ())) != 6]
    if ruins or set(bullets) != {x["id"] for x in itens}:
        raise SystemExit(f"a entrada da limpeza não cobre os candidatos: {ruins[:5]}")


# =========================================================================== juiz (Windows)

def carregar_entrada() -> list[dict]:
    meta = R.ler(ARQ_META)
    if sha_lf(ARQ_ENTRADA) != meta["entrada_sha256"] or meta["juiz_config_sha256"] != L.HASH_CONGELADO:
        raise SystemExit("entrada.jsonl não é a do entrada_meta.json")
    cand = candidatos()
    if cand["itens_sha256"] != meta["itens_sha256"]:
        raise SystemExit("os candidatos mudaram desde `preparar-limpeza`")
    pares = C._ler_jsonl(ARQ_ENTRADA)
    conferir_pares(pares, cand["entram"])
    return pares


def grupos(pares: list[dict]) -> list[tuple[str, list[dict]]]:
    """Um grupo por filme em cada etapa: validação, originais, reamostras. Se a noite não bastar, falta o que vale menos."""
    def etapa(p):
        return ORDEM[0] if p["conjunto"] == "validacao" else ORDEM[1] if p["tipo"] == "original" else ORDEM[2]
    por = collections.defaultdict(list)
    for p in pares:
        por[(ORDEM.index(etapa(p)), p["slug"])].append(p)
    return [(f"{ORDEM[e]} {s}", por[(e, s)]) for e, s in sorted(por)]


def consertar_saida(arq: Path) -> bool:
    """Deixa a saída legível: escapa os separadores que o juiz copiou da review e tira a última linha cortada por queda
    da máquina (o par é refeito). Devolve se tirou linha."""
    if not arq.exists():
        return False
    bruto = arq.read_bytes()
    corpo, _, fim = bruto.rpartition(b"\n")
    cortada = False
    if fim:
        try:
            json.loads(fim.decode("utf-8"))
            corpo = bruto
        except ValueError:                                    # inclui UnicodeDecodeError
            cortada = True
    novo = escapar(corpo.decode("utf-8")).encode("utf-8") + (b"\n" if corpo else b"")
    if novo != bruto:
        tmp = arq.with_suffix(".tmp")
        tmp.write_bytes(novo)
        os.replace(tmp, arq)
    return cortada


def contexto_valido() -> bool:
    m = R.ler(ARQ_CONTEXTO) if ARQ_CONTEXTO.exists() else {}
    return bool(m.get("config_sha256") == L.HASH_CONGELADO and m.get("cabe")
                and m.get("entrada_sha256") == R.ler(ARQ_META)["entrada_sha256"])


def _exigir_windows() -> None:
    L._fora_do_claude()
    L.exigir_juiz()
    J._exigir_ambiente()


def cmd_medir_contexto(a) -> None:
    _exigir_windows()
    L.medir_contexto(carregar_entrada(), ARQ_CONTEXTO, entrada_sha256=R.ler(ARQ_META)["entrada_sha256"])


def servidor_responde() -> bool:
    import requests
    import viabilidade_ollama as V
    for _ in range(3):
        try:
            if requests.get(f"{V.URL}/api/version", timeout=10).ok:
                return True
        except requests.RequestException:
            pass
        time.sleep(2)
    return False


class Falhas:
    """Falhas por par nesta execução, lidas da saída. Valem entre as retomadas da mesma noite; as de servidor fora do ar
    não contam contra o par."""

    def __init__(self, arq: Path):
        self.arq, self.seguidas = arq, set()
        self.esquecer()

    def _linhas(self) -> list[dict]:
        return C._ler_jsonl(self.arq)

    def esquecer(self) -> None:
        self.base, self.por_par = len(self._linhas()), collections.Counter()
        self.seguidas.clear()

    def reler(self) -> None:
        self.por_par = collections.Counter(r["id_par"] for r in self._linhas()[self.base:] if not r["ok"])

    def depois_da_rodada(self, r: dict) -> None:
        if not r["falhas"]:
            self.seguidas.clear()
            return
        if not servidor_responde():
            self.esquecer()
            raise ServidorCaiu("o Ollama não responde")
        antes = self.por_par
        self.reler()
        if r["falhas"] < r["rodados"]:
            self.seguidas.clear()
            return
        self.seguidas |= {p for p, n in self.por_par.items() if n > antes[p]}
        if len(self.seguidas) >= PARES_SUSPEITOS:             # no ar, mas nada passa: reinicia, e as falhas contam
            self.seguidas.clear()
            raise ServidorCaiu(f"{PARES_SUSPEITOS} ou mais pares seguidos só com falha")

    def pular(self, par: dict) -> bool:
        return self.por_par[par["id_par"]] >= MAX_FALHAS_PAR

    def avisar(self) -> None:
        for p in sorted(p for p, n in self.por_par.items() if n >= MAX_FALHAS_PAR):
            print(f"PULADO depois de {self.por_par[p]} falhas (fica pendente): {p}", flush=True)


def julgar(pares: list[dict], a, fim: float | None, falhas: Falhas) -> None:

    def ao_chamar():
        if fim is not None and time.monotonic() >= fim:
            raise PrazoEsgotado

    def ao_rodar(r):
        consertar_saida(ARQ_SAIDA)
        falhas.depois_da_rodada(r)
    consertar_saida(ARQ_SAIDA)
    falhas.reler()                                            # a falha que pausou a rodada anterior também conta
    L.julgar_grupos(grupos(pares), ARQ_SAIDA, fator=a.latencia_fator, janela=a.latencia_janela, ao_chamar=ao_chamar,
                    ao_rodar=ao_rodar, pular=falhas.pular)


def _fim(a) -> float | None:
    return time.monotonic() + a.horas * 3600 if a.horas else None


def cmd_julgar(a) -> None:
    _exigir_windows()
    pares = carregar_entrada()
    if not contexto_valido():
        raise SystemExit(f"sem {ARQ_CONTEXTO} válido — rode `medir-contexto` antes")
    consertar_saida(ARQ_SAIDA)
    falhas = Falhas(ARQ_SAIDA)
    try:
        julgar(pares, a, _fim(a), falhas)
    except PrazoEsgotado:
        print("prazo esgotado: parou limpo; rode de novo para retomar", flush=True)
    finally:
        falhas.avisar()


def cmd_noite(a) -> None:
    """Roda sem ninguém: pausa por latência (código 3) ou servidor caído reinicia o Ollama e retoma, até
    `MAX_RETOMADAS` seguidas sem render `PROGRESSO_MIN` pares. Contexto que não cabe ou modelo ausente encerra."""
    import viabilidade_ollama as V
    _exigir_windows()
    pares, fim, retomadas, motivo = carregar_entrada(), _fim(a), 0, None
    if consertar_saida(ARQ_SAIDA):
        print("a última linha da saída estava cortada e foi tirada", flush=True)
    feitos, falhas = len(L._registros(ARQ_SAIDA)), Falhas(ARQ_SAIDA)
    try:
        while motivo is None:
            try:
                V.matar_ollama()
                V.subir_ollama()
                if not contexto_valido():
                    L.medir_contexto(pares, ARQ_CONTEXTO, entrada_sha256=R.ler(ARQ_META)["entrada_sha256"])
                julgar(pares, a, fim, falhas)
                motivo = "fim"
            except PrazoEsgotado:
                motivo = "prazo esgotado"
            except (SystemExit, Exception) as e:  # noqa: BLE001
                if isinstance(e, SystemExit) and e.code != 3 and "inacessível" not in str(e):
                    motivo = f"erro sem retomada: {e}"
                    break
                agora_ = len(L._registros(ARQ_SAIDA))
                retomadas = 1 if agora_ - feitos >= PROGRESSO_MIN else retomadas + 1
                feitos = agora_
                print(f"interrompido ({type(e).__name__}: {e}); retomada {retomadas} de {MAX_RETOMADAS}", flush=True)
                if retomadas > MAX_RETOMADAS:
                    motivo = "limite de retomadas"
                elif fim is not None and time.monotonic() >= fim:
                    motivo = "prazo esgotado"
                else:
                    time.sleep(30)
    finally:
        V.matar_ollama()
    falhas.avisar()
    print(f"noite: {motivo}", flush=True)
    cmd_resumir(a)


# =========================================================================== resumir

def resumir(pares: list[dict], regs: dict, itens: list[dict]) -> dict:
    """Item fica só com os 6 bullets `com_apoio`. Pendente nunca conta como limpo, e sem tudo julgado não há sha do
    conjunto: `completo` é falso."""
    est = collections.defaultdict(collections.Counter)
    for e, item in ((e, b.split("|")[1]) for b, e in L.estado_dos_bullets(pares, regs).items()):
        est[item][e["estado"]] += 1
    linhas, cont = [], collections.defaultdict(collections.Counter)
    for x in itens:
        c = est[x["id"]]
        destino = ("sai" if c["sem_apoio"] or c["indeterminado"] else "pendente" if c["com_apoio"] != 6 else "fica")
        linhas.append({**{k: x[k] for k in ("id", "slug", "bucket", "conjunto", "tipo")}, "estados": dict(c),
                       "destino": destino})
        cont[f"{x['conjunto']}|{x['tipo']}"][destino] += 1
    limpos = sorted(l["id"] for l in linhas if l["destino"] == "fica")
    # item já reprovado pode ter bullet por julgar: o destino dele não muda mais
    completo = not any(l["destino"] == "pendente" for l in linhas)
    por_filme = collections.Counter(l["slug"] for l in linhas if l["destino"] == "fica" and l["tipo"] == "original")
    return {"juiz_config_sha256": L.HASH_CONGELADO, "regra_remocao": ["indeterminado", "sem_apoio"], "completo": completo,
            "pares_julgados": sum(p["id_par"] in regs for p in pares), "pares_na_entrada": len(pares),
            "estados_bullets": dict(sum(est.values(), collections.Counter())),
            "por_conjunto_e_tipo": {k: dict(v) for k, v in sorted(cont.items())},
            "filmes_com_3_originais_limpos": sorted(s for s, n in por_filme.items() if n == 3),
            "pendentes": [l["id"] for l in linhas if l["destino"] == "pendente"], "limpos": limpos, "limpos_sha256": K.sha256_texto("\n".join(limpos)) if completo else None, "itens": linhas}


def cmd_resumir(a) -> None:
    pares, cand = carregar_entrada(), candidatos()
    d = {"gerado_por": "scripts/finetune/rodada2_alvos.py resumir", "ts": R.agora(),
         "entrada_sha256": R.ler(ARQ_META)["entrada_sha256"], "itens_sha256": cand["itens_sha256"],
         **resumir(pares, L._registros(ARQ_SAIDA), cand["entram"])}
    regs = L._registros(ARQ_SAIDA)
    falhou = collections.Counter(r["id_par"] for r in C._ler_jsonl(ARQ_SAIDA) if not r["ok"] and r["id_par"] not in regs)
    d["pares_que_so_falharam"] = dict(sorted(falhou.items()))
    limpos3 = set(d["filmes_com_3_originais_limpos"])
    d["condicoes_de_filme_com_3_limpos"] = {c: sum(s in limpos3 for s in v) for c, v in cand["condicoes"]["entram"].items()}
    R.gravar(ARQ_RESUMO, d)
    print(json.dumps({k: v for k, v in d.items() if k not in ("itens", "limpos", "filmes_com_3_originais_limpos")},
                     ensure_ascii=False, indent=1))
    print("COMPLETO" if d["completo"] else "INCOMPLETO: há item pendente; rode `noite` de novo (retoma)", flush=True)


COMANDOS = {"preparar-limpeza": cmd_preparar, "medir-contexto": cmd_medir_contexto, "julgar": cmd_julgar,
            "noite": cmd_noite, "resumir": cmd_resumir}
