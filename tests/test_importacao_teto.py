"""Teto do livro-caixa do pipeline de importados (`scripts/importacao_ponta_a_ponta.py`).

Decisão do dono (2026-12-02): sessão NOVA abre com US$ 2,00; sessão já aberta mantém o teto
gravado no `caixa.sqlite3` (a configuração persistida é imutável em `featherless.Sessao`).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "src"))
sys.path.insert(0, str(RAIZ / "scripts"))

import importacao_ponta_a_ponta as IPP  # noqa: E402
from espectro24 import featherless as F  # noqa: E402


def _plano(pasta: Path):
    pasta.mkdir(parents=True, exist_ok=True)
    (pasta / "plano.json").write_text(json.dumps({"concurrency": 100, "max_context_length": None}))


def test_sessao_nova_abre_com_dois_dolares(tmp_path):
    assert IPP.TETO_USD == "2.00"
    assert IPP.teto_da_sessao(tmp_path / "nova") == "2.00"


def test_sessao_ja_aberta_mantem_o_teto_gravado(tmp_path):
    p = tmp_path / "antiga"
    _plano(p)
    F.Sessao(p, "1.50", etapa="1")
    assert IPP.teto_da_sessao(p) == "1.50"
    # e o Sessao reaberto com esse teto não esbarra na configuração imutável
    assert F.Sessao(p, IPP.teto_da_sessao(p), etapa="1").resumo()["teto_usd"] == 1.5


def test_sessao_nova_criada_com_o_padrao_registra_dois_dolares(tmp_path):
    p = tmp_path / "nova"
    _plano(p)
    F.Sessao(p, IPP.teto_da_sessao(p), etapa="1")
    assert IPP.teto_da_sessao(p) == "2.00"
