"""Rodada 2 — montador do dataset do SFT-r2: o que entra, e uma recusa por teste. Dados sintéticos pequenos."""
import copy
import json
import subprocess
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
FT = RAIZ / "scripts" / "finetune"
sys.path[:0] = [str(FT), str(FT / "kaggle")]

import comum as K  # noqa: E402
import montar_dataset_r2 as M  # noqa: E402
import preparar_push_r2 as PP  # noqa: E402

AL = M.AL
TREINO = AL.permitidos()["treino"][:2]
VALID = AL.permitidos()["validacao"][:1]
B = AL.BUCKETS
SIS = {b: f"system {b}" for b in B}
SIS_C = "system condicoes"


class Tok:
    """Um token por palavra."""
    class _E:
        def __init__(self, n):
            self.ids = range(n)

    def encode(self, texto, add_special_tokens=False):
        return self._E(len(texto.split()))


class Falsa:
    """No lugar de `Producao`: o que 'a produção' devolve sai das respostas gravadas."""
    def prompts_sha256(self):
        return {"sintese": {b: K.sha256_texto(s) for b, s in SIS.items()}, "condicoes": K.sha256_texto(SIS_C)}

    def sintese(self, p, reg):
        user = K.ler_json(AL.DIR_ENTRADA / f"{p['id']}.json")["texto"]
        return SIS[p["bucket"]], user, json.loads(reg["tentativas"][-1]["texto"]), []

    def condicoes(self, slug, reg, sinteses):
        user = " | ".join(t["tema"] for b in B for t in sinteses[b]["bucket_final"]["temas"])
        return SIS_C, user, reg["chamadas"][-1]["texto"], []


def gravar(p, d):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")


def final(iid):
    return {"temas": [{"tema": f"tema {i} de {iid}", "mencoes_aproximadas": 3, "n_reviews_analisadas": 40,
                       "exemplo_parafraseado": f"frase {i} de {iid}"} for i in range(6)],
            "observacao_geral": f"geral de {iid}"}


class Mundo:
    def __init__(self, raiz):
        self.raiz = raiz
        filmes = {"treino": TREINO, "validacao": VALID}
        itens = []
        for c in ("treino", "validacao"):
            for s in filmes[c]:
                for b in B:
                    for tipo in ["original"] + (["reamostra_nova"] if s == TREINO[0] and b == B[0] else []):
                        iid = AL.item_id(s, b, tipo)
                        user = f"reviews de {iid}"
                        gravar(AL.DIR_ENTRADA / f"{iid}.json", {"texto": user})
                        p = {"id": iid, "slug": s, "bucket": b, "conjunto": c, "tipo": tipo,
                             "user_sha256": K.sha256_texto(user),
                             "entrada_sha256": K.sha256_arquivo(AL.DIR_ENTRADA / f"{iid}.json")}
                        itens.append(p)
                        bf = final(iid)
                        gravar(AL.DIR_SINTESE / f"{iid}.json", {
                            **p, "ok": True, "json_parseia": True, "estado": "ok", "modelo": M.MODELO,
                            "origem": "featherless", "bucket_final": bf,
                            "tentativas": [{"modelo_efetivo": M.MODELO, "texto": json.dumps(bf)}]})
        prompts = Falsa().prompts_sha256()
        self.plano = {"filmes": filmes, "itens": itens, "sistemas_sha256": prompts["sintese"],
                      "prompts_sha256": prompts, "commit_main": "71c023a"}
        for c in filmes:
            for s in filmes[c]:
                self.condicao(s, c)
        self.cand = {"itens_sha256": "x", "saem": [], "entram": [
            {"id": p["id"], "alvo_sha256": K.sha256_texto(AL.alvo_da_sintese(self.sintese(p["id"])))} for p in itens]}
        self.resumo = {"itens_sha256": "x", "completo": True, "limpos": [p["id"] for p in itens],
                       "itens": [{"id": p["id"], "destino": "fica"} for p in itens]}
        self.textos = M.TextosProibidos()
        self.tok = Tok()

    def sintese(self, iid):
        return K.ler_json(AL.DIR_SINTESE / f"{iid}.json")

    def condicao(self, s, c, **k):
        sint = {b: self.sintese(AL.item_id(s, b, "original")) for b in B}
        alvo = json.dumps({"vale_a_pena": [{"texto": f"gosta de {s}", "tema_origem": "POS-A"}],
                           "talvez_evite": [{"texto": f"evita {s}", "tema_origem": "NEG-A"}], "sem_condicao": []})
        gravar(AL.DIR_CONDICOES / f"{s}.json", {
            "slug": s, "conjunto": c, "estado": "ok", "entra": True, "motivos": [], "modelo": M.MODELO, "best_of": 3,
            "system": SIS_C, "user": Falsa().condicoes(s, {"chamadas": [{"texto": ""}]}, sint)[1], "alvo": alvo,
            "bloco": {"vale_a_pena": [], "talvez_evite": []},
            "sinteses_sha256": {b: K.sha256_arquivo(AL.DIR_SINTESE / f"{AL.item_id(s, b, 'original')}.json") for b in B},
            "chamadas": [{"modelo_efetivo": M.MODELO, "texto": alvo}], **k})

    def mudar(self, pasta, nome, f):
        arq = pasta / f"{nome}.json"
        d = K.ler_json(arq)
        f(d)
        gravar(arq, d)

    def montar(self):
        return M.montar(self.plano, self.cand, self.resumo, Falsa(), self.textos, self.tok)

    def recusa(self, texto):
        with pytest.raises(SystemExit, match=texto):
            self.montar()


@pytest.fixture
def m(tmp_path, monkeypatch):
    for nome, sub in (("DIR_ENTRADA", "entrada"), ("DIR_SINTESE", "sintese"), ("DIR_CONDICOES", "condicoes")):
        monkeypatch.setattr(AL, nome, tmp_path / sub)
    return Mundo(tmp_path)


I0 = AL.item_id(TREINO[0], B[0], "original")


# ---------------------------------------------------------------- o que entra

def test_monta_sintese_e_condicoes_no_formato_da_rodada1(m):
    linhas, reg = m.montar()
    assert [(x["conjunto"], x["tarefa"]) for x in linhas] == \
        [("treino", "sintese")] * 7 + [("treino", "condicoes")] * 2 + [("validacao", "sintese")] * 3 \
        + [("validacao", "condicoes")]
    assert reg == {"fora_por_comprimento": {}, "sem_condicoes": [], "condicoes_com_os_3_buckets_limpos": 3,
                   "condicoes_com_frase_igual_a_publicada": {}}
    x = next(l for l in linhas if l["id"] == I0)
    s, u, alvo = (y["content"] for y in x["messages"])
    assert [y["role"] for y in x["messages"]] == ["system", "user", "assistant"]
    assert x["chat_esperado"]["qwen"] == K.chat("qwen", s, u, alvo)
    assert x["chat_esperado_sha256"]["qwen"] == K.sha256_texto(x["chat_esperado"]["qwen"])
    assert x["origem"]["modelo"] == M.MODELO and x["origem"]["tipo"] == "original"
    assert list(json.loads(alvo)) == ["bucket", "temas", "observacao_geral"]


def test_gravar_fecha_os_hashes_e_o_preparo_do_push_aceita(m, tmp_path):
    linhas, reg = m.montar()
    saida = tmp_path / "ds"
    meta = M.gravar(saida, linhas, reg, m.plano, {}, M.LOG_BASE)
    assert sorted(p.name for p in saida.iterdir()) == sorted(PP.ARQS_DATASET)
    assert (meta["n_treino"], meta["n_validacao"]) == (9, 4)
    assert meta["tokens_total_treino"] == sum(x["tokens"][M.TOKENIZER]["total"] for x in linhas[:9])
    assert meta["contagem_por_origem"]["treino"] == {"condicoes": 2, "original": 6, "reamostra_nova": 1}
    assert PP.conferir_dataset(saida)["treino_sha256"] == K.sha256_arquivo(saida / "treino.jsonl")
    assert json.loads((saida / "dataset-metadata.json").read_text())["id"] == "USUARIO/espectro24-finetune-treino-r2-dados"


def test_acima_de_max_seq_sai_inteiro_e_fica_registrado(m, monkeypatch):
    linhas, _ = m.montar()
    maior = max(x["tokens"][M.TOKENIZER]["total"] for x in linhas)
    longos = {x["id"] for x in linhas if x["tokens"][M.TOKENIZER]["total"] == maior}
    monkeypatch.setattr(M, "MAX_SEQ", maior - 1)
    ficam, reg = m.montar()
    assert set(reg["fora_por_comprimento"]) == longos and not longos & {x["id"] for x in ficam}
    assert len(ficam) == len(linhas) - len(longos)
    monkeypatch.setattr(M, "MAX_SEQ", maior)                 # exatamente no limite: fica
    assert len(m.montar()[0]) == len(linhas)


def test_filme_sem_condicoes_aprovadas_fica_so_com_a_sintese(m):
    m.condicao(TREINO[1], "treino", entra=False, motivos=["tema_sem_resposta"])
    linhas, reg = m.montar()
    assert reg["sem_condicoes"] == [TREINO[1]] and f"{TREINO[1]}__condicoes" not in {x["id"] for x in linhas}


# ---------------------------------------------------------------- filmes

def _trocar_filme(m, novo, conjunto="treino"):
    m.plano["filmes"] = {**m.plano["filmes"], conjunto: [*m.plano["filmes"][conjunto], novo]}


def _reserva():
    return K.ler_json(M.RA.RESERVA)


def _c22():
    return K.ler_json(K.FINETUNE_DIR / "c22" / "escopo.json")


@pytest.mark.parametrize("slug, motivo", [
    (_reserva()["reservados"][0], "reservado"), (_reserva()["dev"][0], r"\(dev\)"),
    (_c22()["incluidos"][0]["slug"], "C22"), (_c22()["excluidos"][0]["slug"], "C22"),
    (K.ler_json(K.FINETUNE_DIR / "split.json")["teste"][0], "teste da rodada 1"), ("obsession-2025", "cautela")])
@pytest.mark.parametrize("conjunto", ["treino", "validacao"])
def test_recusa_filme_proibido(m, slug, motivo, conjunto):
    _trocar_filme(m, slug, conjunto)
    m.recusa(motivo)


def test_proibidos_cobre_os_conjuntos_inteiros_e_nenhum_permitido():
    fora = M.proibidos()
    assert set(_reserva()["reservados"]) | set(_reserva()["dev"]) <= set(fora)
    assert len(_reserva()["reservados"]) == 40 and sum(v == "reservado" for v in fora.values()) == 40
    permitidos = AL.permitidos()
    assert not set(fora) & (set(permitidos["treino"]) | set(permitidos["validacao"]))


def test_recusa_o_mesmo_filme_em_treino_e_validacao(m):
    _trocar_filme(m, VALID[0], "treino")
    m.recusa("treino e validação")


def test_recusa_filme_fora_da_lista_do_preregistro(m):
    _trocar_filme(m, "filme-que-ninguem-conhece")
    m.recusa("fora da lista")


def test_recusa_reamostra_na_validacao(m):
    p = next(p for p in m.plano["itens"] if p["conjunto"] == "validacao")
    p.update(tipo="reamostra_nova", id=AL.item_id(p["slug"], p["bucket"], "reamostra_nova"))
    m.recusa("reamostra na validação")


@pytest.mark.parametrize("pasta", ["DIR_SINTESE", "DIR_CONDICOES"])
def test_recusa_texto_de_filme_fora_do_plano(m, pasta):
    gravar(getattr(AL, pasta) / "outro-filme__negativas__o.json", {})
    m.recusa("fora do plano")


# ---------------------------------------------------------------- limpeza

def _destino(m, destino):
    m.resumo["itens"][0]["destino"] = destino
    m.resumo["limpos"] = [x["id"] for x in m.resumo["itens"] if x["destino"] == "fica"]


def test_item_que_a_limpeza_tirou_nao_entra_mas_a_condicao_do_filme_fica(m):
    _destino(m, "sai")
    linhas, reg = m.montar()
    ids = {x["id"] for x in linhas}
    assert I0 not in ids and f"{TREINO[0]}__condicoes" in ids
    assert reg["condicoes_com_os_3_buckets_limpos"] == 2


def test_recusa_item_pendente_na_limpeza(m):
    _destino(m, "pendente")
    m.resumo["completo"] = False
    m.recusa("pendente")


def test_recusa_item_sem_veredito_da_limpeza(m):
    x = m.resumo["itens"].pop(0)
    m.resumo["limpos"].remove(x["id"])
    m.recusa("item não limpo")


def test_recusa_item_reprovado_que_aparece_como_limpo(m):
    m.resumo["itens"][0]["destino"] = "sai"                  # `limpos` continua com ele
    m.recusa("não batem")
    m.resumo["itens"][0]["destino"] = "fica"
    m.cand["saem"] = [{"id": m.cand["entram"].pop(0)["id"]}]
    m.recusa("saiu da seleção")


def test_recusa_limpeza_de_outros_candidatos(m):
    m.resumo["itens_sha256"] = "y"
    m.recusa("outros candidatos")


def test_recusa_sintese_ou_condicao_pendente(m):
    m.mudar(AL.DIR_CONDICOES, TREINO[1], lambda d: d.update(estado="erro"))
    m.recusa("condições pendentes")
    m.mudar(AL.DIR_SINTESE, I0, lambda d: d.update(ok=False))
    m.recusa("síntese pendente")


# ---------------------------------------------------------------- origem do texto

@pytest.mark.parametrize("modelo", ["gemini-3.7-flash", "deepseek-v4-flash", "deepseek-ai/DeepSeek-V4.1-Flash",
                                    "espectro-qwen3-8b-treinado-q6k", None])
@pytest.mark.parametrize("campo", ["modelo", "modelo_efetivo"])
def test_recusa_sintese_de_outro_modelo(m, modelo, campo):
    def f(d):
        (d if campo == "modelo" else d["tentativas"][0])[campo] = modelo
    m.mudar(AL.DIR_SINTESE, I0, f)
    m.recusa(f"{I0}.*{M.MODELO}")


@pytest.mark.parametrize("modelo", ["gemini-3.7-flash", "deepseek-v4-flash", "espectro-qwen3-8b-treinado-q6k", None])
def test_recusa_condicao_de_outro_modelo_em_qualquer_chamada(m, modelo):
    m.mudar(AL.DIR_CONDICOES, TREINO[0], lambda d: d["chamadas"].insert(0, {"modelo_efetivo": modelo, "texto": "{}"}))
    m.recusa("condicoes.*resposta de")


def test_recusa_saida_local(m):
    m.mudar(AL.DIR_SINTESE, I0, lambda d: d.update(lado="local"))
    m.recusa("saída local")


def test_recusa_sem_resposta_paga_registrada(m):
    m.mudar(AL.DIR_SINTESE, I0, lambda d: d.update(tentativas=[]))
    m.recusa("sem resposta paga")


@pytest.mark.parametrize("fonte", ["publicado em 71c023a", "alvo da rodada 1", "saída local do piloto"])
def test_recusa_alvo_antigo_publicado_mesmo_com_o_modelo_declarado_certo(m, fonte):
    frases = M.frases_sintese(final(I0)["temas"])
    m.textos.juntar(fonte, "sintese", TREINO[0], B[0], frases[:2])
    assert m.montar()                                        # 2 de 6: coincidência não basta
    m.textos.juntar(fonte, "sintese", TREINO[0], B[0], frases[:3])
    m.recusa(f"frases iguais às de {fonte}")


def test_recusa_condicao_dos_lotes_de_revisao(m):
    m.textos.juntar("publicado em 71c023a", "condicoes", TREINO[0], None,
                    [f"gosta de {TREINO[0]}", f"evita {TREINO[0]}"])
    m.recusa("2 de 2 frases iguais")
    m.textos = M.TextosProibidos()
    m.mudar(AL.DIR_CONDICOES, TREINO[0],
            lambda d: d["bloco"]["vale_a_pena"].append({"texto": "x", "origem": "leitura_humana"}))
    m.recusa("leitura humana")


@pytest.mark.parametrize("n, iguais, recusa", [
    (1, 1, False), (2, 1, False), (2, 2, True), (3, 2, False), (4, 2, False), (3, 3, True), (12, 2, False),
    (12, 3, True), (5, 0, False)])
def test_regra_de_frases_iguais_nas_condicoes(n, iguais, recusa):
    t = M.TextosProibidos()
    frases = [f"condição {i}" for i in range(n)]
    t.juntar("publicado em 71c023a", "condicoes", "f", None, frases[:iguais] + ["outra"])
    if recusa:
        with pytest.raises(SystemExit, match=f"{iguais} de {n} frases"):
            t.conferir("x", "condicoes", "f", None, frases)
    else:
        t.conferir("x", "condicoes", "f", None, frases)
        assert t.coincidencias == ({"x": {"iguais": iguais, "de": n, "fonte": "publicado em 71c023a"}} if iguais else {})


def test_coincidencia_abaixo_do_limite_entra_e_fica_registrada(m):
    m.textos.juntar("publicado em 71c023a", "condicoes", TREINO[0], None, [f"gosta de {TREINO[0]}"])
    linhas, reg = m.montar()
    iid = f"{TREINO[0]}__condicoes"
    assert iid in {x["id"] for x in linhas}
    assert reg["condicoes_com_frase_igual_a_publicada"] == {
        iid: {"iguais": 1, "de": 2, "fonte": "publicado em 71c023a"}}


def test_recusa_texto_editado_a_mao(m):
    alvo = K.ler_json(AL.DIR_CONDICOES / f"{TREINO[0]}.json")["alvo"]
    m.mudar(AL.DIR_CONDICOES, TREINO[0], lambda d: d.update(alvo=alvo.replace("gosta", "adora")))
    m.recusa("texto alterado")

    def f(d):
        d["bucket_final"]["temas"][0]["exemplo_parafraseado"] = "texto revisto"
    m.mudar(AL.DIR_SINTESE, I0, f)
    m.recusa("texto alterado")


def test_recusa_alvo_diferente_do_que_foi_limpo(m):
    m.cand["entram"][0]["alvo_sha256"] = "0" * 64
    m.recusa("não é o que passou pela limpeza")


# ---------------------------------------------------------------- prompt, mensagem e formato

def test_recusa_prompt_que_nao_e_o_do_plano(m, monkeypatch):
    monkeypatch.setitem(SIS, B[0], "outro prompt")
    m.recusa("prompts não são os do plano")
    m.plano["prompts_sha256"] = Falsa().prompts_sha256()
    m.recusa("system não é o prompt do plano")


def test_recusa_entrada_mudada_ou_mensagem_diferente(m):
    gravar(AL.DIR_ENTRADA / f"{I0}.json", {"texto": "outras reviews"})
    m.recusa("entrada congelada mudou")
    p = next(p for p in m.plano["itens"] if p["id"] == I0)
    p["entrada_sha256"] = K.sha256_arquivo(AL.DIR_ENTRADA / f"{I0}.json")
    m.mudar(AL.DIR_SINTESE, I0, lambda d: d.update(entrada_sha256=p["entrada_sha256"]))
    m.recusa("mensagem do usuário não é a do plano")


def test_recusa_condicao_sobre_outra_sintese(m):
    m.mudar(AL.DIR_CONDICOES, TREINO[0], lambda d: d.update(user="outro briefing"))
    m.recusa("não é a da síntese do filme")
    m.mudar(AL.DIR_CONDICOES, TREINO[0], lambda d: d["sinteses_sha256"].update({B[1]: "0"}))
    m.recusa("mudou depois das condições")


@pytest.mark.parametrize("marca", ["<think>", "</think>", "<|im_end|>"])
def test_recusa_think_e_marca_de_turno(marca):
    with pytest.raises(SystemExit, match="no texto"):
        M.exemplo({"id": "x"}, "s", "u", '{"a": "%s"}' % marca, Tok())


def test_recusa_exemplos_identicos(m):
    a, b = (next(p for p in m.plano["itens"] if p["id"] == AL.item_id(TREINO[0], B[0], t))
            for t in ("original", "reamostra_nova"))
    for pasta in (AL.DIR_ENTRADA, AL.DIR_SINTESE):
        gravar(pasta / f"{b['id']}.json", K.ler_json(pasta / f"{a['id']}.json"))
    b.update(user_sha256=a["user_sha256"], entrada_sha256=a["entrada_sha256"])
    m.mudar(AL.DIR_SINTESE, b["id"], lambda d: d.update(id=b["id"]))
    c = {x["id"]: x for x in m.cand["entram"]}
    c[b["id"]]["alvo_sha256"] = c[a["id"]]["alvo_sha256"]
    m.recusa("idênticos")


# ---------------------------------------------------------------- a produção de verdade

@pytest.mark.skipif(not AL.MAIN_PADRAO.exists() or not AL.ARQ_PLANO.exists(), reason="sem a árvore 71c023a ou o plano")
def test_producao_refaz_a_saida_do_piloto_e_pega_texto_editado():
    """Com o `src` de 71c023a, num processo limpo: as respostas do piloto reproduzem a saída; resposta a mais não."""
    cod = f"""
import sys; sys.path[:0] = [{str(FT)!r}, {str(FT / 'kaggle')!r}]
import montar_dataset_r2 as M, comum as K
AL = M.AL
prod, plano = M.Producao(AL.MAIN_PADRAO), K.ler_json(AL.ARQ_PLANO)
assert prod.prompts_sha256() == plano['prompts_sha256']
M.conferir_plano(plano)
for p in [p for p in plano['itens'] if p['do_piloto']][:3]:
    reg = K.ler_json(AL.P.DIR_SINTESE / 'api' / (p['slug'] + '__' + p['bucket'] + '.json'))
    reg['tentativas'] = [{{'user_sha256': p['user_sha256'], **t}} for t in reg['tentativas']]
    s, u, final, motivos = prod.sintese(p, reg)
    assert K.sha256_texto(s) == plano['sistemas_sha256'][p['bucket']] and K.sha256_texto(u) == p['user_sha256']
    assert final == reg['bucket_final'] and motivos == []
    try:
        prod.sintese(p, {{**reg, 'tentativas': reg['tentativas'] + [reg['tentativas'][0]]}})
    except LookupError:
        pass
    else:
        raise AssertionError('resposta sobrando passou')
t = M.TextosProibidos.carregar(plano['filmes']['treino'][:5] + plano['filmes']['validacao'], AL.MAIN_PADRAO)
assert {{'sintese', 'condicoes'}} == {{k[0] for k in t.por}}
"""
    r = subprocess.run([sys.executable, "-c", cod], capture_output=True, text=True, cwd=RAIZ)
    assert r.returncode == 0, r.stderr[-3000:]
