"""Testes que precisam do `src` de main (71c023a). Rodados por `test_rodada2_alvos.py` num processo próprio, sem rede
nem chave: outro teste da mesma sessão já teria carregado o `src` da worktree."""
import json
import sys
import threading
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "finetune"))
import rodada2_alvos as R  # noqa: E402
import rodada2_testes as T  # noqa: E402

T.SRC_MAIN = (R.MAIN_PADRAO / "src").resolve()
T.preferir_src_main()
import rodada2_api as A  # noqa: E402
import rodada2_piloto as P  # noqa: E402
from espectro24 import condicoes as C, featherless as F, synthesize as S  # noqa: E402
from espectro24.bruto import ReviewBruta  # noqa: E402

# assuntos sem palavra em comum: senão o par obrigatório puxa um tema a mais para o outro lado
TEMAS = {"Atuação do elenco": "O elenco convence em cada diálogo.", "Fotografia escura": "As imagens noturnas impressionam.",
         "Ritmo lento": "A narrativa avança devagar e cansa.", "Trilha sonora": "As músicas acompanham bem as cenas.",
         "Roteiro confuso": "A história tem pontas soltas.", "Direção segura": "O diretor conduz com firmeza."}


@pytest.fixture
def pasta(tmp_path, monkeypatch):
    monkeypatch.setattr(R, "DIR_SINTESE", tmp_path / "sintese")
    monkeypatch.setattr(R, "DIR_CONDICOES", tmp_path / "condicoes")
    return tmp_path


@pytest.fixture(scope="module")
def plano():
    return R.carregar_plano()


def resp(texto):
    return {"texto": texto, "modelo_pedido": A.MODELO, "modelo_efetivo": A.MODELO, "finish_reason": "stop",
            "uso": {"prompt_tokens": 1, "completion_tokens": 1}}


def sintese(bucket="medianas", n=6, temas=None, **extra):
    return json.dumps({"bucket": bucket, "temas": [
        {"tema": t, "mencoes_aproximadas": 9 - i, "n_reviews_analisadas": 40,
         "exemplo_parafraseado": x} for i, (t, x) in enumerate(list((temas or TEMAS).items())[:n])], "observacao_geral": "O grupo descreve o filme com interesse.", **extra},
        ensure_ascii=False)


class Api:
    """Cliente falso: devolve (ou levanta) o que está na fila, na ordem."""

    def __init__(self, *fila):
        self.fila, self.pedidos = list(fila), []

    def __call__(self, system, user, *, estagio, slug, bucket=None):
        self.pedidos.append((estagio, slug, bucket))
        x = self.fila.pop(0)
        if isinstance(x, BaseException):
            raise x
        return x if isinstance(x, dict) else resp(x)


# ---------------------------------------------------------------- plano

def test_plano_congelado_confere_com_o_codigo_e_com_as_entradas(plano):
    assert R.prompts_sha256() == plano["prompts_sha256"]
    for p in plano["itens"]:
        R.conferir_item(p)


def test_originais_do_piloto_sao_as_do_piloto(plano):
    pil = {(p["slug"], p["bucket"]): p["user_sha256"] for p in T.ler(P.ARQ_PLANO)["pares"]}
    meus = {(p["slug"], p["bucket"]): p["user_sha256"] for p in plano["itens"] if p["do_piloto"]}
    assert meus == pil and len(pil) == 24


def _revs(n, prefixo, nivel=3.0, chars=200, **k):
    return [ReviewBruta(**{**dict(id=f"{prefixo}{i}", nivel=nivel, texto=f"{prefixo}{i} ".ljust(chars, "x"),
                                  texto_completo=True, spoiler_flag=False, pagina_origem=1 + i // 12,
                                  url="", autor_hash="", truncada=False, data=None, n_chars=chars), **k}) for i in range(n)]


@pytest.mark.parametrize("n,tipo,n_novas", [(40, "reamostra_nova", 40), (55, "reamostra_nova", 40),
                                            (39, "reamostra_sobreposta", 39), (20, "reamostra_sobreposta", 20),
                                            (19, None, 0)])
def test_regra_das_reamostras(n, tipo, n_novas):
    orig = _revs(40, "o")
    fora = _revs(9, "curta", chars=149) + _revs(9, "spoiler", spoiler_flag=True) + _revs(9, "corte", texto_completo=False) \
        + _revs(9, "trama", texto="### Resumo " + "x" * 200) + _revs(9, "alta", nivel=5.0) + _revs(3, "recusada")
    rec = {f"recusada{i}" for i in range(3)}
    args = ("f", "medianas", orig + fora + _revs(n, "nova"), [r.id for r in orig], rec, {3.0: 100}, {3.0: 4})
    t, b, k = R.reamostrar(*args)
    assert (t, k) == (tipo, n_novas)
    if tipo:
        ids = [r.viewing_id for r in b.reviews_analisadas]
        assert len(ids) == len(set(ids)) == 40 and sum(i.startswith("nova") for i in ids) == n_novas
        assert all(i.startswith(("nova", "o")) for i in ids) and b.modo != "sem_analise"
        assert ids == [r.viewing_id for r in R.reamostrar(*args)[1].reviews_analisadas]


# ---------------------------------------------------------------- síntese

def test_piloto_e_reproduzido_e_copiado_com_a_origem(plano, pasta):
    for p in [p for p in plano["itens"] if p["do_piloto"]]:
        assert R.importar_do_piloto(p) is None, p["id"]
        r = R.ler(R.arq_sintese(p["id"]))
        assert r["estado"] == "ok" and r["origem"] == "piloto" and r["origem_sha256"] == p["piloto_sha256"]
        assert R.motivos_sintese(r) == []


def _item(plano):
    return next(p for p in plano["itens"] if not p["do_piloto"] and p["bucket"] == "medianas")


def test_resposta_quebrada_duas_vezes_vira_sem_alvo_final(plano, pasta):
    p, api = _item(plano), Api(sintese(n=5), sintese(n=5))
    r = R.sintetizar(p, api)
    assert r["estado"] == "sem_alvo" and R.motivos_sintese(r) == ["resposta_quebrada"] and r["n_chamadas"] == 2
    assert all(t["recusada"] for t in r["tentativas"]) and R.final(R.arq_sintese(p["id"]))
    r = R.sintetizar(_item(plano), Api("isto não é json", "nem isto"))
    assert r["estado"] == "sem_alvo"


def test_json_invalido_duas_vezes_vira_sem_alvo(plano, pasta):
    r = R.sintetizar(_item(plano), Api("isto não é json", "nem isto"))
    assert R.motivos_sintese(r) == ["json_invalido"] and R.final(R.arq_sintese(r["id"]))


def test_transporte_e_retomavel_e_a_resposta_paga_nao_e_pedida_de_novo(plano, pasta):
    p = _item(plano)
    r = R.sintetizar(p, Api(sintese(n=5), S.LLMTransportError("caiu")))
    assert r["estado"] == "erro" and r["n_chamadas"] == 1 and not R.final(R.arq_sintese(p["id"]))
    api = Api(sintese())
    r = R.sintetizar(p, api)
    assert r["estado"] == "ok" and len(api.pedidos) == 1 and r["n_chamadas"] == 2
    assert [bool(t["recusada"]) for t in r["tentativas"]] == [True, False] and len(r["erros_anteriores"]) == 1
    assert json.loads(R.alvo_da_sintese(r))["bucket"] == p["bucket"]


# palavra de quantidade no nome do tema: a guarda não reescreve e faz a chamada extra
COM_QUANTIDADE = {**dict(list(TEMAS.items())[:5]), "A maioria elogia a direção": "O diretor conduz com firmeza."}


def test_queda_na_chamada_extra_da_guarda_e_retomavel_e_nao_sai_ok(plano, pasta):
    p = _item(plano)
    r = R.sintetizar(p, Api(sintese(temas=COM_QUANTIDADE), S.LLMTransportError("caiu")))
    assert r["estado"] == "erro" and "LLMTransportError" in r["erro"] and "bucket_final" not in r
    assert not R.final(R.arq_sintese(p["id"])) and "chamada_extra" not in r
    api = Api(sintese())
    r = R.sintetizar(p, api)
    assert r["estado"] == "ok" and r["quantidade_fallback"] == "aceito"
    assert len(api.pedidos) == 1 and r["n_chamadas"] == 2


def test_resposta_quebrada_na_chamada_extra_e_final_e_fica_registrada(plano, pasta):
    r = R.sintetizar(_item(plano), Api(sintese(temas=COM_QUANTIDADE), sintese(n=5), sintese(n=5)))
    assert r["estado"] == "ok" and r["quantidade_fallback"] == "recusado_erro_chamada"
    assert r["chamada_extra"] == "resposta_quebrada_duas_vezes" and R.motivos_sintese(r) == []


def test_teto_para_e_o_que_ja_foi_pago_fica(plano, pasta):
    p = _item(plano)
    with pytest.raises(F.TetoExcedido):
        R.sintetizar(p, Api(sintese(n=5), F.TetoExcedido("teto")))
    assert len(R.ler(R.arq_sintese(p["id"]))["tentativas"]) == 1


@pytest.mark.parametrize("muda,motivo", [
    ({}, []), ({"idioma_invalido": True}, ["idioma_invalido"]), ({"escopo_suspeito": True}, ["escopo_suspeito"]),
    ({"observacao_geral": "Jude Law e 裘德 agradam."}, ["letra_nao_latina"]), ({"temas": []}, ["numero_de_temas"])])
def test_exclusoes_por_codigo(plano, pasta, muda, motivo):
    r = R.sintetizar(_item(plano), Api(sintese()))
    for t in r["bucket_final"]["temas"]:
        t["quantidade_pendente"] = 1                               # quantidade que sobra não exclui
    r["bucket_final"].update(muda)
    assert R.motivos_sintese(r) == motivo


# ---------------------------------------------------------------- condições

def _filme(plano, pasta):
    slug = plano["filmes"]["validacao"][0]
    for p in plano["itens"]:
        if p["slug"] == slug and p["tipo"] == "original":
            R.sintetizar(p, Api(sintese(p["bucket"])))
    regs, motivos = R.sinteses_do_filme(slug)
    assert motivos == []
    return slug, regs


def _rotulos(eixo="ritmo"):
    return json.dumps({"rotulos": [{"tema": t, "eixo": eixo} for t in TEMAS]}, ensure_ascii=False)


TEXTOS = {"A": "presta atenção na atuação de um elenco", "B": "repara em fotografia escura e imagens noturnas",
          "C": "repara em ritmo lento e narrativa que avança devagar"}


def _condicoes(sem=(), **troca):
    textos = {**TEXTOS, **troca}
    lados = {l: [{"texto": textos[x], "tema_origem": f"{c}-{x}"} for x in "ABC" if f"{c}-{x}" not in sem]
             for l, c in (("vale_a_pena", "POS"), ("talvez_evite", "NEG"))}
    return json.dumps({**lados, "sem_condicao": [{"tema_origem": s, "regra": "R2/R6", "motivo": "a ressalva não cabe"}
                                                 for s in sem]}, ensure_ascii=False)


def _flags_desligadas(monkeypatch):
    monkeypatch.setattr(C, "validar", lambda cond, idx: [])
    monkeypatch.setattr(C, "validar_com_avisos", lambda cond, idx: ([], []))
    monkeypatch.setattr(C, "pares_obrigatorios", lambda idx, n=3: [])


def _condicionar(plano, pasta, *fila):
    slug, regs = _filme(plano, pasta)
    api = Api(*fila)
    return R.condicionar(slug, "validacao", R.MAIN_PADRAO, regs, api), api


def test_condicoes_entram_e_o_alvo_volta_igual_por_extrair(plano, pasta, monkeypatch):
    _flags_desligadas(monkeypatch)
    c = _condicoes(sem=("NEG-B",))
    r, api = _condicionar(plano, pasta, *[_rotulos()] * 3, c, c, c)
    assert r["motivos"] == [] and r["entra"] is True and r["n_chamadas"] == 6
    assert [e for e, _, _ in api.pedidos] == ["alvos_rotulagem"] * 3 + ["alvos_condicoes"] * 3
    lido = C.extrair(r["alvo"])
    assert [x["tema_origem"] for x in lido["vale_a_pena"]] == ["POS-A", "POS-B", "POS-C"]
    assert lido["sem_condicao"] == [{"tema_origem": "NEG-B", "regra": "R2/R6", "motivo": "a ressalva não cabe"}]
    assert list(json.loads(r["alvo"])) == ["vale_a_pena", "talvez_evite", "sem_condicao"]
    assert R.conferir_ida_e_volta(r["bloco"], r["alvo"])
    assert not R.conferir_ida_e_volta(r["bloco"], r["alvo"].replace("elenco", "grupo"))


def test_filme_sai_inteiro_por_eixo_r13_ou_tema_sem_resposta(plano, pasta, monkeypatch):
    _flags_desligadas(monkeypatch)
    c = _condicoes()
    for rot, resposta, motivo in ((_rotulos("livre"), c, "eixo_livre"), (_rotulos("expectativa"), c, "r13_expectativa"),
                                  (_rotulos(), _condicoes().replace("NEG-C", "POS-C"), "tema_sem_resposta")):
        r, _ = _condicionar(plano, pasta, *[rot] * 3, *[resposta] * 4)
        assert not r["entra"] and motivo in r["motivos"]
        (R.DIR_CONDICOES / f"{r['slug']}.json").unlink()


def test_condicao_com_flag_depois_da_retentativa_tira_o_filme(plano, pasta):
    c = _condicoes(A="gosta de 3 atores")
    r, _ = _condicionar(plano, pasta, *[_rotulos()] * 3, c, c, c, c)
    assert not r["entra"] and "condicao_descartada" in r["motivos"] and r["n_chamadas"] == 7


def test_rotulagem_que_cai_nao_vira_livre_e_a_retomada_reusa(plano, pasta, monkeypatch):
    _flags_desligadas(monkeypatch)
    cai, c = S.LLMTransportError("caiu"), _condicoes()
    r, _ = _condicionar(plano, pasta, _rotulos(), cai, cai, _rotulos())
    assert r["estado"] == "erro" and r["n_chamadas"] == 2
    regs, _ = R.sinteses_do_filme(r["slug"])
    api = Api(_rotulos(), c, c, c)
    r = R.condicionar(r["slug"], "validacao", R.MAIN_PADRAO, regs, api)
    assert r["estado"] == "ok" and len(api.pedidos) == 4 and r["n_chamadas"] == 6


def test_resposta_cortada_conta_como_invalida_nas_condicoes(plano, pasta, monkeypatch):
    _flags_desligadas(monkeypatch)
    corta, c = (lambda x: {**resp(x), "finish_reason": "length"}), _condicoes()
    r, _ = _condicionar(plano, pasta, corta(_rotulos("livre")), *[_rotulos()] * 3, corta(c), c, c)
    assert r["entra"] and r["bloco"]["candidatos"][0]["n_condicoes"] == 0 and r["bloco"]["indice_escolhido"] == 1
    assert R.contar_respostas([r], "chamadas") == {"itens_com_queda": 0, "por_estagio": {
        "alvos_rotulagem": {"respostas": 4, "cortadas": 1}, "alvos_condicoes": {"respostas": 3, "cortadas": 1}}}


def test_teto_na_rotulagem_para_tudo(plano, pasta):
    with pytest.raises(F.TetoExcedido):
        _condicionar(plano, pasta, *[F.TetoExcedido("teto")] * 6)


def test_filme_com_bucket_sem_alvo_fica_sem_condicoes(plano, pasta):
    slug, _ = _filme(plano, pasta)
    p = next(p for p in plano["itens"] if p["slug"] == slug and p["bucket"] == "negativas")
    R.arq_sintese(p["id"]).unlink()
    assert R.sinteses_do_filme(slug) == (None, [])
    R.sintetizar(p, Api(sintese("negativas", n=5), sintese("negativas", n=5)))
    assert R.sinteses_do_filme(slug)[1] == ["bucket_sem_alvo:negativas:resposta_quebrada"]


# ---------------------------------------------------------------- selecionar e livro-caixa

def test_selecionar_recusa_pendente_e_conta_o_resto(plano, pasta):
    itens = [p for p in plano["itens"] if not p["do_piloto"]][:3]
    mini = {"itens": itens, "filmes": {"treino": [], "validacao": sorted({p["slug"] for p in itens})}}
    R.sintetizar(itens[0], Api(sintese(itens[0]["bucket"])))
    R.sintetizar(itens[1], Api(sintese(n=5), sintese(n=5)))
    with pytest.raises(SystemExit, match="pendentes"):
        R.selecionar(mini)
    R.sintetizar(itens[2], Api({**resp(sintese(n=5)), "finish_reason": "length"}, S.LLMTransportError("caiu")))
    R.sintetizar(itens[2], Api(sintese(itens[2]["bucket"])))
    d = R.selecionar(mini)
    assert [x["id"] for x in d["entram"]] == [itens[0]["id"], itens[2]["id"]]
    assert d["motivos"] == {"resposta_quebrada": 1}
    assert (d["medidas"]["respostas"], d["medidas"]["quebradas"], d["medidas"]["itens_com_quebrada"]) == (5, 3, 2)
    assert d["medidas"]["sinteses"] == {"por_estagio": {"alvos_sintese": {"respostas": 5, "cortadas": 1}},
                                        "itens_com_queda": 1}
    assert d["medidas"]["condicoes"] == {"por_estagio": {}, "itens_com_queda": 0}
    uso = pasta / "uso.jsonl"
    uso.write_text('{"estagio": "a", "erro": "X"}\n{"estagio": "a"}\n{"estagio": "b", "erro": "Y"}\n')
    assert R.quedas_por_estagio(uso) == {"a": 1, "b": 1}
    assert d["itens_sha256"] == R.itens_sha256(d["entram"][::-1])


def test_livro_caixa_aguenta_threads_e_respeita_o_teto(tmp_path):
    (tmp_path / "plano.json").write_text('{"concurrency": 12}')
    erros = []

    def um(i):
        try:
            for _ in range(8):
                s = F.Sessao(tmp_path, "3.00")
                s.concluir(s.reservar(60_000_000, 4), {"estagio": "t", "i": i}, 1_000_000)
        except BaseException as e:  # noqa: BLE001
            erros.append(e)
    ts = [threading.Thread(target=um, args=(i,)) for i in range(3)]
    [t.start() for t in ts], [t.join() for t in ts]
    assert not erros and F.Sessao(tmp_path, "3.00").resumo()["custo_usd"] == pytest.approx(0.024)
    linhas = (tmp_path / "uso.jsonl").read_text().splitlines()
    assert len(linhas) == 24 and A.custo_por_estagio(tmp_path / "uso.jsonl")["t"]["chamadas"] == 24
    with pytest.raises(F.TetoExcedido):
        F.Sessao(tmp_path, "3.00").reservar(2_990_000_000, 4)


def test_para_com_mais_de_4_reservas_presas_novas(tmp_path, monkeypatch):
    monkeypatch.setattr(A, "SESSAO", tmp_path)
    (tmp_path / "plano.json").write_text('{"concurrency": 100}')
    s, feitos = F.Sessao(tmp_path, "3.00"), []

    def prender(n):
        for _ in range(n):
            s.concluir(s.reservar(1_000_000, 1), {"estagio": "t"}, None)
    prender(3)                                                 # antigas: não contam

    def fazer(x):
        feitos.append(x)
        prender(1)                                             # queda que a retentativa recuperou: o item sai bem
        return str(x), False
    with pytest.raises(SystemExit, match="5 reservas presas novas"):
        R.em_paralelo(list(range(20)), fazer, 1)
    assert len(feitos) == 5 and R.reservas_presas() == 8


def test_a_parte_paga_nao_carrega_a_trava_sem_rede():
    R.publicar_condicoes(R.MAIN_PADRAO)
    assert "_guarda" not in sys.modules and "c22" not in sys.modules
