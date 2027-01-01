"""Dataset do SFT-r2 no Kaggle (rodada 2) — `finetune/rodada2/TREINO_CONFIG_R2.md`. Só lê; nenhuma rede, US$ 0.

Entra: a síntese que passou nas exclusões por código e na limpeza com o juiz, e as condições dos filmes com `entra`.
O alvo NÃO é lido pronto: as respostas pagas gravadas passam de novo pela produção de `71c023a`, sem chamada, e o
resultado tem de ser o gravado. Texto que não saiu dessas respostas (editado, revisto à mão, de outro modelo) não tem
como entrar.

Aborta (não pula) com: filme reservado, dev, C22, teste da rodada 1 ou de fora da lista do plano; filme em treino e
validação; item fora do plano, pendente ou que a limpeza tirou; resposta de outro modelo (Gemini, local, API oficial da
DeepSeek); texto igual ao já publicado, ao do dataset da rodada 1 ou ao do lado local do piloto; condição de leitura
humana; prompt ou mensagem diferentes dos do plano; `<think>` ou marca de turno no texto.

Só uma coisa tira exemplo sem abortar: total acima de `MAX_SEQ` tokens. Ele sai inteiro e fica em
`meta.json["fora_por_comprimento"]`; nada é truncado.

Saída: `treino.jsonl`, `treino.sha256`, `meta.json`, `tensores_base.json` e `dataset-metadata.json` (`USUARIO`).
"""
from __future__ import annotations

import argparse
import collections
import json
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import comum as K  # noqa: E402
import reserva_avaliacao as RA  # noqa: E402
import rodada2_alvos as AL  # noqa: E402
import rodada2_testes as T  # noqa: E402
from rodada2_api import MODELO  # noqa: E402

TOKENIZER = "Qwen3-8B"
MAX_SEQ = 12288
SLUG_DATASET = "espectro24-finetune-treino-r2-dados"
LOG_BASE = K.FINETUNE_DIR / "kaggle" / "base_saida_qwen3" / "base" / "qwen3-8b-base__14336" / "log.json"
DATASET_R1 = K.FINETUNE_DIR / "kaggle" / "treino_dataset_qwen3" / "treino.jsonl"
SAIDA = K.FINETUNE_DIR / "kaggle" / "treino_dataset_r2"
CONJUNTOS = ("treino", "validacao")
MARCAS = ("<think>", "</think>", "<|im_start|>", "<|im_end|>")
LADOS = ("vale_a_pena", "talvez_evite")


def recusar(onde: str, motivo: str):
    raise SystemExit(f"{onde}: {motivo} — dataset não montado")


# =========================================================================== filmes e itens

def proibidos() -> dict[str, str]:
    """slug -> por quê. Contado aqui, dos arquivos de origem, e não do plano que está sendo conferido."""
    split, c22 = K.ler_json(K.FINETUNE_DIR / "split.json"), K.ler_json(K.FINETUNE_DIR / "c22" / "escopo.json")
    reserva = K.ler_json(RA.RESERVA)
    fora = {**{s: "fora por cautela" for s in {*RA.EXCLUIR_DA_RESERVA, *K.EXCLUIR_FILMES}},
            **{s: "teste da rodada 1" for s in split["teste"]},
            **{x["slug"]: "C22" for x in c22["incluidos"] + c22["excluidos"]},
            **{s: "dev" for s in reserva["dev"]}, **{s: "reservado" for s in reserva["reservados"]}}
    return fora


def conferir_filmes(filmes: dict[str, list[str]]) -> None:
    fora = proibidos()
    for c in CONJUNTOS:
        for s in filmes[c]:
            if s in fora:
                recusar(s, f"filme proibido ({fora[s]})")
    dois = sorted(set(filmes["treino"]) & set(filmes["validacao"]))
    if dois:
        recusar(str(dois), "filme em treino e validação")
    permitidos = AL.permitidos()
    for c in CONJUNTOS:
        alheios = sorted(set(filmes[c]) - set(permitidos[c]))
        if alheios:
            recusar(str(alheios), f"filme fora da lista de {c} do pré-registro")
    RA.recusar_reservados([s for c in CONJUNTOS for s in filmes[c]], "montar_dataset_r2")


def conferir_plano(plano: dict) -> None:
    conferir_filmes(plano["filmes"])
    ids = [p["id"] for p in plano["itens"]]
    if len(set(ids)) != len(ids):
        recusar("plano", "id repetido")
    for p in plano["itens"]:
        if p["conjunto"] not in CONJUNTOS or p["slug"] not in plano["filmes"][p["conjunto"]]:
            recusar(p["id"], "filme fora do conjunto do item")
        if p["id"] != AL.item_id(p["slug"], p["bucket"], p["tipo"]):
            recusar(p["id"], "id não é <slug>__<bucket>__<tipo>")
        if p["conjunto"] == "validacao" and p["tipo"] != "original":
            recusar(p["id"], "reamostra na validação")


def conferir_pastas(plano: dict) -> None:
    """Arquivo que o plano não conhece numa pasta de alvos é texto de origem desconhecida."""
    filmes = {s for c in CONJUNTOS for s in plano["filmes"][c]}
    for pasta, conhecidos in ((AL.DIR_SINTESE, {p["id"] for p in plano["itens"]}), (AL.DIR_CONDICOES, filmes)):
        extras = sorted(p.stem for p in pasta.glob("*.json") if p.stem not in conhecidos)
        if extras:
            recusar(f"{pasta.name}/{extras[0]}", f"fora do plano ({len(extras)} arquivo(s))")


# =========================================================================== limpeza (formato isolado aqui)

def ler_limpeza(resumo: dict, candidatos: dict) -> tuple[set[str], set[str], set[str]]:
    """(ficam, saem, pendentes), por id, do `resumo.json` de `rodada2_limpeza.resumir`."""
    if resumo["itens_sha256"] != candidatos["itens_sha256"]:
        recusar("limpeza/resumo.json", "julgou outros candidatos (itens_sha256)")
    por = {d: {x["id"] for x in resumo["itens"] if x["destino"] == d} for d in ("fica", "sai", "pendente")}
    if sum(map(len, por.values())) != len(resumo["itens"]) or sorted(por["fica"]) != sorted(resumo["limpos"]):
        recusar("limpeza/resumo.json", "`itens` e `limpos` não batem")
    if resumo["completo"] is not True and not por["pendente"]:
        recusar("limpeza/resumo.json", "pendente: não está completo")
    return por["fica"], por["sai"], por["pendente"]


def ids_que_entram(plano: dict, candidatos: dict, resumo: dict) -> list[str]:
    """Os ids limpos. Aborta se algum item do plano não tiver um destino decidido."""
    ficam, saem, pend = ler_limpeza(resumo, candidatos)
    if pend:
        recusar(sorted(pend)[0], f"limpeza pendente ({len(pend)} item(ns))")
    todos = {p["id"] for p in plano["itens"]}
    por_codigo = {x["id"] for x in candidatos["saem"]}
    bons = {x["id"] for x in candidatos["entram"]}
    alheios = sorted((ficam | saem | por_codigo | bons) - todos)
    if alheios:
        recusar(alheios[0], "item fora do plano")
    if ficam & saem or ficam - bons:
        recusar(sorted((ficam & saem) | (ficam - bons))[0], "está entre os limpos, mas saiu da seleção ou da limpeza")
    sem = sorted(todos - por_codigo - ficam - saem)
    if sem:
        recusar(sem[0], f"item não limpo: sem veredito da limpeza ({len(sem)} item(ns))")
    return sorted(ficam)


# =========================================================================== procedência

def conferir_modelo(onde: str, reg: dict, respostas: list[dict]) -> None:
    if reg.get("modelo") != MODELO:
        recusar(onde, f"modelo {reg.get('modelo')!r}, não {MODELO}")
    if reg.get("lado") == "local" or not respostas:
        recusar(onde, "saída local ou sem resposta paga registrada")
    for r in respostas:
        if r.get("modelo_efetivo") != MODELO:
            recusar(onde, f"resposta de {r.get('modelo_efetivo')!r}, não de {MODELO}")


def frases_sintese(temas: list[dict]) -> list[str]:
    return [t["exemplo_parafraseado"].strip() for t in temas]


def frases_condicoes(c: dict) -> list[str]:
    return [i["texto"].strip() for l in LADOS for i in c.get(l) or []]


class TextosProibidos:
    """Textos que não podem ser alvo, por (tarefa, slug, bucket): os publicados em `71c023a` (API oficial da DeepSeek,
    Gemini, revisões manuais e regerações), os alvos da rodada 1 e o lado local do piloto.

    Síntese: recusa com metade ou mais das frases idênticas às de uma dessas fontes. Condições são frases curtas, que
    coincidem por acaso: recusa com 3 ou mais iguais, ou com todas iguais se forem ao menos 2. Abaixo disso a contagem
    fica em `coincidencias`, que vai para o `meta.json`; a origem já é provada pelas respostas pagas."""

    def __init__(self):
        self.por: dict[tuple, list[tuple[str, set[str]]]] = collections.defaultdict(list)
        self.coincidencias: dict[str, dict] = {}

    def juntar(self, fonte: str, tarefa: str, slug: str, bucket: str | None, frases: list[str]) -> None:
        if frases:
            self.por[(tarefa, slug, bucket)].append((fonte, set(frases)))

    def conferir(self, onde: str, tarefa: str, slug: str, bucket: str | None, frases: list[str]) -> None:
        for fonte, ruins in self.por[(tarefa, slug, bucket)]:
            iguais = sum(f in ruins for f in frases)
            if tarefa == "condicoes":
                demais = iguais >= 3 or (iguais >= 2 and iguais == len(frases))
            else:
                demais = bool(frases) and 2 * iguais >= len(frases)
            if demais:
                recusar(onde, f"{iguais} de {len(frases)} frases iguais às de {fonte}")
            if iguais and tarefa == "condicoes":
                self.coincidencias[onde] = {"iguais": iguais, "de": len(frases), "fonte": fonte}

    @classmethod
    def carregar(cls, filmes: list[str], main_: Path, dataset_r1: Path = DATASET_R1) -> "TextosProibidos":
        t = cls()
        for s in filmes:
            d = K.ler_json(main_ / "resultado" / f"{s}.json")
            for b in d["buckets"]:
                t.juntar("publicado em 71c023a", "sintese", s, b["bucket"], frases_sintese(b.get("temas") or []))
            t.juntar("publicado em 71c023a", "condicoes", s, None, frases_condicoes(d.get("condicoes") or {}))
        for l in dataset_r1.read_text(encoding="utf-8").split("\n"):
            if l.strip():
                x = json.loads(l)
                t.juntar("alvo da rodada 1", "sintese", x["slug"], x["bucket"],
                         frases_sintese(json.loads(x["messages"][-1]["content"])["temas"]))
        for p in sorted((AL.P.DIR_SINTESE / "local").glob("*__*.json")):
            d = K.ler_json(p)
            t.juntar("saída local do piloto", "sintese", d["slug"], d["bucket"],
                     frases_sintese((d.get("bucket_final") or {}).get("temas") or []))
        return t


# =========================================================================== a produção de 71c023a, sem chamada

class Producao:
    """Refaz cada saída a partir das respostas gravadas. Separada do resto para os testes trocarem."""

    def __init__(self, main_: Path):
        self.main = Path(main_)
        T.SRC_MAIN = (self.main / "src").resolve()
        T.preferir_src_main()

    def prompts_sha256(self) -> dict:
        return AL.prompts_sha256()

    @staticmethod
    def _gravadas(respostas: list[dict]):
        """Um `Chamador` que só tem as respostas já pagas: pedir outra é erro."""
        def nova(*_a, **_k):
            raise LookupError("a produção pediu uma chamada que não está gravada")
        return AL.Chamador(respostas, lambda _ts: None, nova)

    def sintese(self, p: dict, reg: dict) -> tuple[str, str, dict, list[str]]:
        """(system, user, bucket_final, motivos de exclusão por código)."""
        import rodada2_api as A
        from espectro24 import synthesize as S
        b = AL.conferir_item(p)
        ch = self._gravadas([{**r, "estagio": "x"} for r in reg["tentativas"]])
        call = A.cliente_conferido(lambda s, u: ch(s, u, estagio="x", slug=p["slug"], bucket=p["bucket"]), [])
        r = AL.P.produzir(b, MODELO, call)
        if len(ch.feitas) != len(reg["tentativas"]):
            raise LookupError("sobraram respostas gravadas que a produção não usou")
        return S.build_system_prompt(p["bucket"]), S.build_user_message(b), r["bucket_final"], \
            AL.motivos_sintese({**reg, **r, "estado": "ok" if r["json_parseia"] else "sem_alvo",
                                "motivo": "json_invalido"})

    def condicoes(self, slug: str, reg: dict, sinteses: dict[str, dict]) -> tuple[str, str, str, list[str]]:
        """(system, user, alvo, motivos)."""
        from espectro24 import condicoes as C
        ch = self._gravadas(reg["chamadas"])
        erros: list = []

        def rotular(system, user, _m):
            try:
                return ch(system, user, estagio="alvos_rotulagem", slug=slug)["texto"]
            except LookupError as e:                 # `rotular_bucket` engole a exceção
                erros.append(e)
                raise

        def gerar(system, user):
            r = ch(system, user, estagio="alvos_condicoes", slug=slug)
            return r["texto"], {**r["uso"], "cache_hit_tokens": 0, "cache_miss_tokens": r["uso"]["prompt_tokens"]}, 0.0
        doc = AL.documento_do_filme(slug, self.main, {b: r["bucket_final"] for b, r in sinteses.items()}, rotular)
        if erros:
            raise erros[0]
        bloco = C.gerar(doc, n=reg["best_of"], provider="featherless", model=MODELO, gerar=gerar)
        if len(ch.feitas) != len(reg["chamadas"]):
            raise LookupError("sobraram respostas gravadas que a produção não usou")
        user = C.serializar_briefing(C.montar_briefing(doc), variante=C.VARIANTE_EXPERIMENTO)
        return C.prompt_de(C.VARIANTE_EXPERIMENTO), user, AL.alvo_das_condicoes(bloco), \
            AL.motivos_condicoes(slug, bloco, doc, self.main)


# =========================================================================== exemplos

def exemplo(base: dict, system: str, user: str, alvo: str, tok) -> dict:
    for parte, txt in (("system", system), ("user", user), ("alvo", alvo)):
        marca = next((m for m in MARCAS if m in txt), None)
        if marca:
            recusar(base["id"], f"{marca} no texto ({parte})")
    if not alvo.startswith("{") or not isinstance(json.loads(alvo), dict):
        recusar(base["id"], "o alvo não é um objeto JSON")
    esperado = K.chat("qwen", system, user, alvo)
    entrada, total = K.contar(tok, K.chat("qwen", system, user, None)), K.contar(tok, esperado)
    return {**base, "messages": [{"role": "system", "content": system}, {"role": "user", "content": user},
                                 {"role": "assistant", "content": alvo}],
            "tokens": {TOKENIZER: {"entrada": entrada, "saida": total - entrada, "total": total}},
            "chat_esperado": {"qwen": esperado}, "chat_esperado_sha256": {"qwen": K.sha256_texto(esperado)}}


def exemplo_de_sintese(p: dict, plano: dict, cand: dict, prod, proibido: TextosProibidos, tok) -> dict:
    iid = p["id"]
    arq = AL.DIR_SINTESE / f"{iid}.json"
    if not arq.exists():
        recusar(iid, "sem saída de síntese")
    reg = K.ler_json(arq)
    if reg.get("ok") is not True or reg.get("json_parseia") is not True or reg.get("estado") != "ok":
        recusar(iid, "síntese pendente ou sem alvo")
    for k in ("id", "slug", "bucket", "conjunto", "user_sha256", "entrada_sha256"):
        if reg.get(k) != p[k]:
            recusar(iid, f"`{k}` da saída não é o do plano")
    conferir_modelo(iid, reg, reg.get("tentativas") or [])
    if K.sha256_arquivo(AL.DIR_ENTRADA / f"{iid}.json") != p["entrada_sha256"]:
        recusar(iid, "a entrada congelada mudou desde o plano")
    proibido.conferir(iid, "sintese", p["slug"], p["bucket"], frases_sintese(reg["bucket_final"]["temas"]))
    try:
        system, user, final, motivos = prod.sintese(p, reg)
    except LookupError as e:
        recusar(iid, f"a produção não reproduz a saída: {e}")
    if K.sha256_texto(system) != plano["sistemas_sha256"][p["bucket"]]:
        recusar(iid, "o system não é o prompt do plano")
    if K.sha256_texto(user) != p["user_sha256"]:
        recusar(iid, "a mensagem do usuário não é a do plano")
    if final != reg["bucket_final"]:
        recusar(iid, "a produção não reproduz a saída gravada (texto alterado?)")
    if motivos:
        recusar(iid, f"excluído por código: {motivos}")
    alvo = AL.alvo_da_sintese(reg)
    if K.sha256_texto(alvo) != cand["alvo_sha256"]:
        recusar(iid, "o alvo não é o que passou pela limpeza")
    return exemplo({"id": iid, "tarefa": "sintese", "conjunto": p["conjunto"], "slug": p["slug"], "bucket": p["bucket"],
                    "origem": {"tipo": p["tipo"], "fonte": reg["origem"], "arquivo": f"alvos/sintese/{iid}.json",
                               "arquivo_sha256": K.sha256_arquivo(arq), "modelo": MODELO}}, system, user, alvo, tok)


def exemplo_de_condicoes(slug: str, conjunto: str, plano: dict, prod, proibido: TextosProibidos, tok) -> dict | None:
    """None se o filme não entra (motivo já registrado na seleção)."""
    iid, arq = f"{slug}__condicoes", AL.DIR_CONDICOES / f"{slug}.json"
    if not arq.exists():
        recusar(iid, "condições pendentes")
    reg = K.ler_json(arq)
    if reg.get("estado") not in AL.FINAIS:
        recusar(iid, "condições pendentes")
    if reg.get("slug") != slug or reg.get("conjunto") != conjunto:
        recusar(iid, "slug ou conjunto não é o do plano")
    if reg["entra"] is not True:
        return None
    conferir_modelo(iid, reg, reg.get("chamadas") or [])
    if any(i.get("origem") == "leitura_humana" for l in (*LADOS, "sem_condicao_publicavel")
           for i in reg["bloco"].get(l) or []):
        recusar(iid, "condição de leitura humana (lotes de revisão)")
    proibido.conferir(iid, "condicoes", slug, None, frases_condicoes(json.loads(reg["alvo"])))
    sinteses = {}
    for b in AL.BUCKETS:
        a = AL.DIR_SINTESE / f"{AL.item_id(slug, b, 'original')}.json"
        if K.sha256_arquivo(a) != reg["sinteses_sha256"][b]:
            recusar(iid, f"a síntese de {b} mudou depois das condições")
        sinteses[b] = K.ler_json(a)
        conferir_modelo(iid, sinteses[b], sinteses[b].get("tentativas") or [])
    try:
        system, user, alvo, motivos = prod.condicoes(slug, reg, sinteses)
    except LookupError as e:
        recusar(iid, f"a produção não reproduz a saída: {e}")
    if K.sha256_texto(system) != plano["prompts_sha256"]["condicoes"] or system != reg["system"]:
        recusar(iid, "o system não é o prompt do plano")
    if user != reg["user"]:
        recusar(iid, "a mensagem do usuário não é a da síntese do filme")
    if alvo != reg["alvo"]:
        recusar(iid, "a produção não reproduz a saída gravada (texto alterado?)")
    if motivos:
        recusar(iid, f"excluído por código: {motivos}")
    return exemplo({"id": iid, "tarefa": "condicoes", "conjunto": conjunto, "slug": slug, "bucket": None,
                    "origem": {"tipo": "condicoes", "fonte": "featherless", "arquivo": f"alvos/condicoes/{slug}.json",
                               "arquivo_sha256": K.sha256_arquivo(arq), "modelo": MODELO}}, system, user, alvo, tok)


def montar(plano: dict, candidatos: dict, resumo: dict, prod, proibido: TextosProibidos, tok) -> tuple[list[dict], dict]:
    """(exemplos, registro do que ficou fora). Aborta em qualquer recusa."""
    conferir_plano(plano)
    conferir_pastas(plano)
    if prod.prompts_sha256() != plano["prompts_sha256"]:
        recusar("src", "os prompts não são os do plano")
    entram = ids_que_entram(plano, candidatos, resumo)
    por_id, cand = {p["id"]: p for p in plano["itens"]}, {x["id"]: x for x in candidatos["entram"]}
    todos = [exemplo_de_sintese(por_id[i], plano, cand[i], prod, proibido, tok) for i in entram]
    sem_condicoes = []
    proibido.coincidencias.clear()
    for c in CONJUNTOS:
        for slug in plano["filmes"][c]:
            x = exemplo_de_condicoes(slug, c, plano, prod, proibido, tok)
            if x is None:
                sem_condicoes.append(slug)
            else:
                todos.append(x)
    longos = {x["id"]: x["tokens"][TOKENIZER]["total"] for x in todos if x["tokens"][TOKENIZER]["total"] > MAX_SEQ}
    ficam = sorted((x for x in todos if x["id"] not in longos),
                   key=lambda x: (CONJUNTOS.index(x["conjunto"]), x["tarefa"] != "sintese", x["id"]))
    chats = collections.Counter(x["chat_esperado_sha256"]["qwen"] for x in ficam)
    rep = [x["id"] for x in ficam if chats[x["chat_esperado_sha256"]["qwen"]] > 1]
    if rep:
        recusar(str(rep[:4]), "exemplos idênticos")
    conferir_filmes({c: sorted({x["slug"] for x in ficam if x["conjunto"] == c}) for c in CONJUNTOS})
    limpos = set(entram)
    return ficam, {
        "fora_por_comprimento": longos, "sem_condicoes": sorted(sem_condicoes),
        "condicoes_com_frase_igual_a_publicada": dict(sorted(proibido.coincidencias.items())),
        "condicoes_com_os_3_buckets_limpos": sum(
            all(AL.item_id(x["slug"], b, "original") in limpos for b in AL.BUCKETS)
            for x in ficam if x["tarefa"] == "condicoes")}


# =========================================================================== gravação

def da_base(log_base: Path) -> tuple[str, dict]:
    """(commit do llama.cpp, registro) da exportação da BASE, como no montador da rodada 1."""
    log = K.ler_json(log_base)
    commit = (log.get("llama_cpp") or {}).get("commit")
    g = [x for x in log.get("gguf_arquivos") or [] if x["nome"].endswith(".gguf")]
    if not commit or len(g) != 1 or not log.get("gguf_ok") or not (log.get("llama_cpp_depois") or {}).get("ok"):
        recusar(str(log_base), "o log da base não tem llama.cpp, GGUF único, gguf_ok e llama_cpp_depois.ok")
    return commit, {"log_sha256": K.sha256_arquivo(log_base), "gguf_sha256": g[0]["sha256"],
                    "unsloth": (log.get("versoes") or {}).get("unsloth"),
                    "repo_revisao": (log.get("repo_confirmado") or {}).get("sha")}


def contagem(linhas: list[dict]) -> dict:
    c = collections.Counter((x["conjunto"], x["origem"]["tipo"]) for x in linhas)
    return {conj: {t: n for (k, t), n in sorted(c.items()) if k == conj} for conj in CONJUNTOS}


def gravar(saida: Path, linhas: list[dict], registro: dict, plano: dict, fontes: dict, log_base: Path) -> dict:
    saida.mkdir(parents=True, exist_ok=True)
    arq = saida / "treino.jsonl"
    arq.write_text("".join(json.dumps(l, ensure_ascii=False) + "\n" for l in linhas), encoding="utf-8")
    sha = K.sha256_arquivo(arq)
    (saida / "treino.sha256").write_text(f"{sha}  treino.jsonl\n", encoding="utf-8")
    commit, base = da_base(log_base)
    shutil.copy2(log_base.with_name("tensores.json"), saida / "tensores_base.json")
    base["tensores_sha256"] = K.sha256_arquivo(saida / "tensores_base.json")
    cand = K._candidato(TOKENIZER)

    def tokens(**filtro):
        return K.quantis([x["tokens"][TOKENIZER]["total"] for x in linhas if all(x[k] == v for k, v in filtro.items())])
    meta = {"gerado_por": "scripts/finetune/kaggle/montar_dataset_r2.py", "tokenizer": TOKENIZER,
            "tokenizer_repo": cand["repo"], "tokenizer_revisao": cand["revisao"], "max_seq_length": MAX_SEQ,
            "modelo_professor": MODELO, "commit_main": plano["commit_main"], "treino_sha256": sha,
            "n_treino": sum(x["conjunto"] == "treino" for x in linhas),
            "n_validacao": sum(x["conjunto"] == "validacao" for x in linhas),
            "contagem_por_origem": contagem(linhas), "fontes_sha256": fontes, **registro,
            "sha256_ids": K.sha256_texto("".join(f"{x['conjunto']}|{x['id']}\n" for x in linhas)),
            "filmes": {**{c: sorted(plano["filmes"][c]) for c in CONJUNTOS}, "proibidos": sorted(proibidos())},
            "tokens_total": {f"{c}|{t}": tokens(conjunto=c, tarefa=t) for c in CONJUNTOS for t in ("sintese", "condicoes")},
            "tokens_total_treino": sum(x["tokens"][TOKENIZER]["total"] for x in linhas if x["conjunto"] == "treino"),
            "llama_cpp_commit": commit, "base": base}
    for nome, d in (("meta.json", meta),
                    ("dataset-metadata.json", {"title": "espectro24 finetune treino r2 (privado)",
                                               "id": f"USUARIO/{SLUG_DATASET}", "licenses": [{"name": "other"}]})):
        (saida / nome).write_text(json.dumps(d, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return meta


def main() -> None:
    import _guarda  # noqa: F401  (nenhuma rede, nenhuma chave; só no uso como script)
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--main", type=Path, default=AL.MAIN_PADRAO, help="árvore de main em 71c023a")
    ap.add_argument("--limpeza", type=Path, default=AL.PASTA / "limpeza" / "resumo.json")
    ap.add_argument("--tokenizers", type=Path, default=K.TOKENIZERS_DIR_PADRAO)
    ap.add_argument("--log-kernel-base", type=Path, default=LOG_BASE)
    ap.add_argument("--saida", type=Path, default=SAIDA)
    a = ap.parse_args()
    prod = Producao(a.main)
    plano, cand, resumo = (K.ler_json(p) for p in (AL.ARQ_PLANO, AL.ARQ_CANDIDATOS, a.limpeza))
    if cand["plano_sha256"] != K.sha256_arquivo(AL.ARQ_PLANO):
        recusar("candidatos.json", "é de outro plano")
    textos = TextosProibidos.carregar([s for c in CONJUNTOS for s in plano["filmes"][c]], a.main)
    linhas, registro = montar(plano, cand, resumo, prod, textos, K.carregar_tokenizer(TOKENIZER, a.tokenizers))
    fontes = {"plano": K.sha256_arquivo(AL.ARQ_PLANO), "candidatos": K.sha256_arquivo(AL.ARQ_CANDIDATOS),
              "limpeza": K.sha256_arquivo(a.limpeza)}
    meta = gravar(a.saida, linhas, registro, plano, fontes, a.log_kernel_base)
    print(json.dumps({k: v for k, v in meta.items() if k != "filmes"}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
