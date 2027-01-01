"""Rodada 2 — teste do acréscimo ao prompt: o que dá para conferir sem rede."""
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "scripts" / "finetune"))

import rodada2_prompt as R  # noqa: E402

BASE = "abc\n7. Reforço de idioma.\n" + R.ANCORA + "\n{}"


@pytest.mark.parametrize("v", ["v1", "v2"])
def test_acrescimo_so_insere_a_instrucao_8_antes_do_formato(v):
    n = R.system_rodada2(BASE, v)
    assert n.replace(R.VERSOES[v], "") == BASE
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
    resp = {"uso": {"prompt_tokens": 7000, "completion_tokens": 1200}}
    c = R.Caixa(0.05, preco, 3000)
    assert c.chamar("x" * 24000, lambda: resp) is resp
    assert c.gasto == pytest.approx(0.05 + 7000 * 0.225e-6 + 1200 * 0.9e-6) and c.reservado == pytest.approx(0)
    saiu = []
    with pytest.raises(SystemExit, match="teto"):
        R.Caixa(R.TETO_TESTE_USD - 0.004, preco, 3000).chamar("x" * 24000, lambda: saiu.append(1))
    assert not saiu and R.TETO_TESTE_USD == 0.15
    assert R.gasto_do_teste({"teste_prompt_v1": {"custo_usd": 0.03, "sem_custo": 0},
                             "piloto_sintese_api": {"custo_usd": 9, "sem_custo": 3}}) == 0.03
    with pytest.raises(SystemExit, match="PARE"):
        R.gasto_do_teste({"teste_prompt_v1": {"custo_usd": 0.03, "sem_custo": 1}})


def test_leitura_tem_um_bucket_por_filme_do_piloto():
    filmes = R.ler(R.P.ARQ_PLANO)["filmes"]
    l = R.buckets_da_leitura(filmes)
    assert [x["filme"] for x in l] == filmes and l == R.buckets_da_leitura(filmes)
    assert {x["A"] for x in l} == {"antigo", "novo"}


def test_em_paralelo_o_teto_nunca_e_passado_e_falha_conta_o_pior_caso():
    import threading
    from concurrent.futures import ThreadPoolExecutor
    preco = {"prompt": "0.000000225", "completion": "0.0000009"}
    pior = R.pior_caso("x" * 24000, preco, 3000)
    c, feitas, trava = R.Caixa(R.TETO_TESTE_USD - 2.5 * pior, preco, 3000), [], threading.Lock()

    def fazer():
        with trava:
            assert c.gasto + c.reservado <= R.TETO_TESTE_USD + 1e-9
            feitas.append(1)
        raise RuntimeError("rede")

    def um(_):
        try:
            c.chamar("x" * 24000, fazer)
        except RuntimeError:
            return "falhou"
        except SystemExit:
            return "barrada"
    with ThreadPoolExecutor(4) as ex:
        out = sorted(ex.map(um, range(4)))
    assert out == ["barrada", "barrada", "falhou", "falhou"] and len(feitas) == 2
