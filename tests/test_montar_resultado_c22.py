"""`scripts/montar_resultado_c22.py` e `scripts/leitura_publicacao_c22.py`: zero rede, zero LLM.

O que se prova (as peças que não dependem de chamada paga):
1. a síntese de produção é lida do bucket certo e RECUSA bucket sem síntese válida;
2. as guardas do montador (amostra do bruto = amostra classificada = amostra da síntese) passam nos 35;
3. o `rodar` não existe sem o livro-caixa (`FEATHERLESS_SESSION_DIR`): nenhum gasto sem teto;
4. a palavra de quantidade residual é destacada pela MESMA lista congelada da guarda.

Os testes que leem a árvore irmã `espectro-24-finetune` pulam se ela não existe (CI sem a branch `finetune`).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(RAIZ / "src"), str(RAIZ / "scripts")]

import leitura_publicacao_c22 as LP  # noqa: E402
import montar_resultado_c22 as M  # noqa: E402

precisa_finetune = pytest.mark.skipif(not (M.PRODUCAO / "manifesto.json").exists(),
                                      reason="saída de produção do C22 ausente (ramo finetune)")


@precisa_finetune
def test_escopo_tem_35_filmes_e_105_buckets_de_producao():
    slugs = M.slugs_do_escopo()
    assert len(slugs) == 35
    assert all((M.PRODUCAO / f"{s}__{b}.json").exists() for s in slugs for b in M.BUCKETS)


@precisa_finetune
def test_sintese_do_filme_traz_o_desfecho_do_fallback():
    s = M.sintese_do_filme("kill-bill-vol-2")
    assert set(s["por_bucket"]) == set(M.BUCKETS)
    assert s["fallback"]["positivas"] == "recusado_sem_ganho"          # o fallback recusado vai para o documento
    assert s["origem"]["positivas"]["pendentes_depois"] == 1


@precisa_finetune
def test_sintese_recusa_bucket_sem_sintese_valida(tmp_path, monkeypatch):
    for b in M.BUCKETS:
        (tmp_path / f"x__{b}.json").write_text(json.dumps(
            {"ok": b != "medianas", "origem": "c22_regeracao_reprovada", "bucket_final": {"temas": [{"tema": "t"}]},
             "pendentes_depois": 0}), encoding="utf-8")
    monkeypatch.setattr(M, "PRODUCAO", tmp_path)
    with pytest.raises(ValueError, match="sem síntese de produção válida"):
        M.sintese_do_filme("x")


@precisa_finetune
def test_guardas_do_montador_passam_nos_35(monkeypatch):
    """A rotulagem é substituída por um cliente que falha: o que se prova é o que roda ANTES dela
    (amostra do bruto = classificada = a da síntese). Nenhuma rede."""
    from espectro24 import recusas
    # o conftest zera o registro de recusas de conteúdo (isolamento); a seleção de PRODUÇÃO o lê, e a amostra
    # classificada dos 35 o pressupõe
    monkeypatch.setattr(recusas, "ARQ_RECUSAS", RAIZ / "resultado" / "votacao-3" / "recusas_conteudo.json")
    chamadas = []

    def sem_rede(system, user, model):
        chamadas.append(1)
        raise RuntimeError("sem rede")

    for slug in M.slugs_do_escopo():
        M.montar(slug, sem_rede, ficha={"titulo": slug})
    assert chamadas, "a rotulagem deveria ter sido tentada (e engolida como falha) em cada bucket"


def test_sessao_featherless_exige_o_livro_caixa(monkeypatch):
    from espectro24 import featherless as F
    monkeypatch.delenv("FEATHERLESS_SESSION_DIR", raising=False)
    with pytest.raises(ValueError, match="FEATHERLESS_SESSION_DIR"):
        F.sessao_ambiente()


def test_teto_da_sessao_do_c22_e_50_centavos():
    assert M.TETO_USD == "0.50"


def test_destaque_usa_a_lista_congelada_da_guarda():
    out = LP.destacar("Reviews dizem que a maioria gosta, mas poucos acham longo.")
    assert "**⟦maioria⟧**" in out and "**⟦poucos⟧**" in out
    assert LP.destacar("O filme tem ritmo ágil.") == "O filme tem ritmo ágil."


def test_bullet_residual_sai_marcado():
    doc = {"buckets": [{"bucket": "positivas", "temas": [
        {"tema": "A", "exemplo_parafraseado": "A maioria gosta.", "quantidade_pendente": True},
        {"tema": "B", "exemplo_parafraseado": "Ritmo ágil.", "quantidade_pendente": False}]}]}
    todos = LP.bullets(doc, "positivas")
    assert any("QUANTIDADE RESIDUAL" in l for l in todos) and any(l.startswith("- **B**") for l in todos)
    so = LP.bullets(doc, "positivas", so_pendentes=True)
    assert not any("**B**" in l for l in so)
