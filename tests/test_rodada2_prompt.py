"""Rodada 2 — teste do acréscimo ao prompt: o que dá para conferir sem rede."""
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "scripts" / "finetune"))

import rodada2_prompt as R  # noqa: E402

BASE = "abc\n7. Reforço de idioma.\n" + R.ANCORA + "\n{}"


def test_acrescimo_so_insere_a_instrucao_8_antes_do_formato():
    n = R.system_rodada2(BASE, "v1")
    assert n.replace(R.VERSOES["v1"], "") == BASE
    assert n.index("7. Reforço") < n.index("8. Escrita dos temas") < n.index("Formato de saída")
    assert len(R.VERSOES) <= R.MAX_VERSOES
    with pytest.raises(SystemExit):
        R.system_rodada2("sem o formato", "v1")


def test_o_src_de_producao_nao_tem_o_acrescimo():
    for arq in (RAIZ / "src").rglob("*.py"):
        assert "8. Escrita dos temas" not in arq.read_text(encoding="utf-8"), arq


def test_abertura_com_formula():
    for s in ("Reviews apontam", "As reviews medianas", "Este grupo vê", "O grupo", "Espectadores do", "Pessoas dizem",
              "Críticas apontam"):
        assert R.ABERTURA.match(s), s
    for s in ("O ritmo é visto", "A trilha agrada a este grupo", "O filme divide"):
        assert not R.ABERTURA.match(s) and not R.ABERTURA_AMPLA.match(s), s
    for s in ("Há quem diga", "Parte do grupo vê", "Para este grupo, o ritmo", "Diz-se que"):
        assert R.ABERTURA_AMPLA.match(s), s


def test_duplicados_e_anglicismos():
    assert R.duplicados(["Ode à literatura e à arte", "Arte e literatura: ode", "Ritmo"]) == 1
    assert R.duplicados(["Ritmo lento", "Ritmo irregular"]) == 0
    pt = {"o", "ritmo", "filme", "culto"}
    f = lambda s: R.anglicismos(s, lambda w: w in pt, {"cult", "review", "reviews", "thriller"})
    assert f("As reviews do filme cult, o hype e os rewatches") == ["hype", "rewatches", "cult"]
    assert f("thrillers") == ["thrillers"] and f("Reviews") == []


def _m(**k):
    return {"temas": 144, "aberturas_com_formula": 43, "temas_duplicados": 1, "anglicismos": 5, "json_final": 24,
            "json_1a_tentativa": 24, "quantidade_depois_da_guarda": 5, **k}


@pytest.mark.parametrize("pior", [dict(aberturas_com_formula=44), dict(temas_duplicados=2), dict(anglicismos=6),
                                  dict(json_final=23), dict(json_1a_tentativa=23), dict(temas=143),
                                  dict(quantidade_depois_da_guarda=6)])
def test_criterio_reprova_se_qualquer_linha_piorar(pior):
    assert R.julgar(_m(), _m())["passa"] is True
    assert R.julgar(_m(**pior), _m())["passa"] is False


def test_gerar_exige_aval_e_o_teto_segura_a_proxima_chamada():
    class A:
        aval_do_dono = False
    with pytest.raises(SystemExit, match="aval"):
        R.cmd_gerar(A())
    preco = {"prompt": "0.000000225", "completion": "0.0000009"}
    assert R.cabe_no_teto(0.05, "x" * 24000, preco, 3000)
    assert not R.cabe_no_teto(0.096, "x" * 24000, preco, 3000)
    assert R.gasto_do_teste({"teste_prompt_v1": {"custo_usd": 0.03, "sem_custo": 0},
                             "piloto_sintese_api": {"custo_usd": 9, "sem_custo": 3}}) == 0.03
    with pytest.raises(SystemExit, match="PARE"):
        R.gasto_do_teste({"teste_prompt_v1": {"custo_usd": 0.03, "sem_custo": 1}})


def test_leitura_tem_um_bucket_por_filme_do_piloto():
    filmes = R.ler(R.P.ARQ_PLANO)["filmes"]
    l = R.buckets_da_leitura(filmes)
    assert [x["filme"] for x in l] == filmes and l == R.buckets_da_leitura(filmes)
    assert {x["A"] for x in l} == {"antigo", "novo"}
