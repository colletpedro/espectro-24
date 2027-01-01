"""Rodada 2 — regra contra resposta quebrada, com a síntese de produção e sem rede."""
import json
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "scripts" / "finetune"))

import rodada2_api as A  # noqa: E402
import rodada2_piloto as P  # noqa: E402


def resposta(n=6, exemplo="O ritmo é visto por este grupo como lento e cansativo", obs="Este grupo destaca o ritmo do filme", **k):
    return {"bucket": "negativas", "observacao_geral": obs, "temas": [
        {"tema": f"Ritmo da narrativa {i}", "mencoes_aproximadas": 5, "n_reviews_analisadas": 10,
         "exemplo_parafraseado": exemplo, **k} for i in range(n)]}


def rodar(respostas):
    """`produzir` de verdade com respostas enlatadas."""
    fila, reg = list(respostas), []
    plano = A.json.loads(P.ARQ_PLANO.read_text(encoding="utf-8"))
    p = plano["pares"][0]
    b = P.bucket_da_entrada(A.json.loads((P.DIR_ENTRADA / f"{p['slug']}__{p['bucket']}.json").read_text(encoding="utf-8")))

    def fazer(_s, _u):
        r = fila.pop(0)
        return {"texto": r if isinstance(r, str) else json.dumps(r, ensure_ascii=False)}
    return lambda: P.produzir(b, A.MODELO, A.cliente_conferido(fazer, reg)), reg, fila


@pytest.mark.parametrize("ruim", [
    resposta(5), resposta(0), {"bucket": "x"}, {**resposta(), "temas": None}, {**resposta(), "temas": [3] * 6},
    resposta(exemplo=331), resposta(exemplo=False), resposta(exemplo=None), resposta(exemplo=" "), resposta(tema=198),
    resposta(obs=230), resposta(obs=None), [1]])
def test_recusa(ruim):
    assert A.motivo_quebrada(ruim)


def test_aceita_seis_ou_mais():
    assert A.motivo_quebrada(resposta()) is None and A.motivo_quebrada(resposta(8)) is None


def test_quebrada_e_refeita_uma_vez():
    f, reg, fila = rodar([resposta(exemplo=331), resposta()])
    out = f()
    assert out["ok"] and len(out["bucket_final"]["temas"]) == 6 and not fila
    assert [bool(x["recusada"]) for x in reg] == [True, False]


def test_quebrada_duas_vezes_nao_gera_saida():
    f, reg, fila = rodar([resposta(1), resposta(exemplo=False), resposta()])
    with pytest.raises(Exception, match="quebrada duas vezes"):
        f()
    assert len(reg) == 2 and len(fila) == 1


def test_json_que_nao_parseia_segue_o_caminho_da_producao():
    f, reg, _ = rodar(["isto não é json", resposta()])
    assert f()["json_parseia"] and [x["recusada"] for x in reg] == [None, None]


def test_chamada_extra_quebrada_mantem_o_texto_anterior():
    bom = resposta(exemplo="O ritmo é um incômodo recorrente para este grupo")
    f, reg, _ = rodar([bom, resposta(exemplo=331), resposta(exemplo=331)])
    out = f()
    assert out["quantidade_fallback"] == "recusado_erro_chamada"
    assert all("ritmo" in t["exemplo_parafraseado"] for t in out["bucket_final"]["temas"]) and len(reg) == 3
