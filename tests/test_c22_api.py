"""`scripts/c22_api.py` e `scripts/leitura_api_c22.py`: zero rede, zero LLM.

O que se prova:
1. o ambiente da rodada só deixa a chave do Featherless (nenhuma outra `*_API_KEY` no processo);
2. a síntese pela API RECUSA amostra diferente da do C22 (`finetune/c22/entrada`, por `viewing_id` e em ordem);
3. o `validar` do montador exige a proveniência certa por filme: API para os da rodada, local para os demais;
4. o documento de leitura destaca palavra de quantidade (⟦ ⟧) e de ortografia (⟪ ⟫) com marcadores distintos.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(RAIZ / "src"), str(RAIZ / "scripts")]

import c22_api as A  # noqa: E402
import leitura_api_c22 as LA  # noqa: E402
import montar_resultado_c22 as M  # noqa: E402

precisa_finetune = pytest.mark.skipif(not A.FORA_JSON.exists(), reason="ramo finetune ausente")


def test_ambiente_so_deixa_a_chave_do_featherless(monkeypatch, tmp_path):
    env = tmp_path / ".env"
    env.write_text("GEMINI_API_KEY=g\nTMDB_API_KEY=t\nDEEPSEEK_API_KEY=d\nFEATHERLESS_API_KEY=f\n", encoding="utf-8")
    monkeypatch.setattr(A, "ROOT", tmp_path)
    # ambiente ISOLADO: a função escreve em `os.environ`, e nada pode vazar para os testes seguintes
    isolado = {k: v for k, v in os.environ.items() if not k.endswith(("_API_KEY", "_API_KEY_PROD"))
               and not k.startswith("FEATHERLESS_")}
    isolado["GEMINI_API_KEY_PROD"] = "x"                        # já no ambiente: sai também
    monkeypatch.setattr(os, "environ", isolado)
    A.ambiente_so_featherless()
    chaves = {k for k in os.environ if k.endswith(("_API_KEY", "_API_KEY_PROD"))}
    assert chaves == {"FEATHERLESS_API_KEY"}
    assert os.environ["FEATHERLESS_TETO_USD"] == A.TETO_USD == "2.00"
    assert os.environ["FEATHERLESS_SESSION_DIR"] == str(A.OUT)


def test_sintese_recusa_amostra_diferente_da_do_c22(monkeypatch):
    chamou = []
    monkeypatch.setattr(A, "_ids_da_entrada", lambda s, b: ["viewing:1", "viewing:2"])

    def montar_documento(slug, *, sintese, **k):
        b = SimpleNamespace(modo="completo", nome="medianas",
                            reviews_analisadas=[SimpleNamespace(viewing_id="viewing:2"), SimpleNamespace(viewing_id="viewing:1")])
        return sintese(b)

    import espectro24.montagem_offline as MO
    import espectro24.synthesize as S
    monkeypatch.setattr(MO, "montar_documento", montar_documento)
    monkeypatch.setattr(S, "synthesize_bucket", lambda *a, **k: chamou.append(1))
    with pytest.raises(ValueError, match="não é a do C22"):
        A.montar_api("x", rotular=None, ficha={"titulo": "x"})
    assert chamou == []                                          # nenhuma chamada paga com amostra errada


def test_validar_exige_a_proveniencia_esperada_por_filme(monkeypatch):
    monkeypatch.setattr(M, "SINTESE_ESPERADA", {})
    A_ = ("featherless", A.DS)
    monkeypatch.setitem(M.SINTESE_ESPERADA, "rodada-api", A_)
    assert M.SINTESE_ESPERADA.get("rodada-api", ("local", M.MODELO_SINTESE)) == A_
    assert M.SINTESE_ESPERADA.get("outro", ("local", M.MODELO_SINTESE)) == ("local", M.MODELO_SINTESE)
    fonte = (RAIZ / "scripts" / "montar_resultado_c22.py").read_text(encoding="utf-8")
    assert "SINTESE_ESPERADA.get(slug, (\"local\", MODELO_SINTESE))" in fonte


@precisa_finetune
def test_escopo_da_api_e_20_mais_repescagem_sem_conclave():
    s = A.slugs_api()
    assert len(s) == 22 and len(set(s)) == 22
    assert A.CONCLAVE not in s and set(A.REPESCAGEM_API) <= set(s)


def test_documento_destaca_quantidade_e_ortografia_com_marcadores_distintos():
    t = LA.marcar("a maioria acha o ritmo lentto", {"lentto"}, False)
    assert "**⟦maioria⟧**" in t and "**⟪lentto⟫**" in t


def test_cabecalho_da_leitura_vem_da_regua_versionada_e_nao_do_criterio_antigo():
    import leitura_publicacao_c22 as LP
    for cab in (LA.cabecalho("x", "x.csv"), LP.cabecalho("x")):
        texto = "\n".join(cab)
        assert "O QUE ACONTECE" in texto and "COMO O FILME É" in texto and "NÃO PODE" in texto
        assert "⚑ TRAMA" not in texto and "◐ borda" not in texto
    assert LP.ARQ_REGUA == RAIZ / "docs" / "LEITURA_TRAMA.md"


def test_regua_sem_marcadores_falha_em_vez_de_cair_no_criterio_antigo(monkeypatch, tmp_path):
    import leitura_publicacao_c22 as LP
    arq = tmp_path / "LEITURA_TRAMA.md"
    arq.write_text("# sem marcadores\n", encoding="utf-8")
    monkeypatch.setattr(LP, "ARQ_REGUA", arq)
    with pytest.raises(ValueError, match="marcadores"):
        LP.regua_de_trama()


def test_cabecalho_da_leitura_traz_a_regra_do_gate_reprova_e_ressalva():
    import leitura_publicacao_c22 as LP
    for cab in (LA.cabecalho("x", "x.csv"), LP.cabecalho("x")):
        texto = "\n".join(cab)
        assert "REPROVA (`N`)" in texto and "RESSALVA (`S`" in texto
