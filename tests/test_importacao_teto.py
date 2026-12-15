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


# --- o teto tem de comportar a reserva de pior caso da concorrência (master, 2026-12-14) ---

import pytest  # noqa: E402


def _pior_por_chamada():
    return IPP.reserva_pior_caso_nano(4)  # 4 unidades = 1 chamada do DeepSeek-V4.1-Flash-1017


def test_reserva_de_pior_caso_escala_com_as_chamadas_simultaneas():
    p = F.FEATHERLESS_PRECOS[IPP.DS]
    assert p["concurrency_cost"] == 4
    um = _pior_por_chamada()
    assert um > 0
    assert IPP.reserva_pior_caso_nano(16) == 4 * um
    assert IPP.reserva_pior_caso_nano(100) == 25 * um
    assert IPP.reserva_pior_caso_nano(3) == 0  # menos unidades que uma chamada: nenhuma cabe


def test_partida_recusada_no_caso_real_do_lote_10(tmp_path):
    """14/12: teto US$ 0,50 com 100 unidades → 101/109 chamadas recusadas uma a uma."""
    p = tmp_path / "s"
    _plano(p)
    s = F.Sessao(p, "0.50", etapa="1")
    with pytest.raises(IPP.TetoNaoComportaConcorrencia, match="partida recusada"):
        IPP.conferir_teto_comporta_concorrencia(s)


def test_partida_aceita_com_teto_que_comporta(tmp_path):
    p = tmp_path / "s"
    _plano(p)
    IPP.conferir_teto_comporta_concorrencia(F.Sessao(p, "0.41", 16, etapa="1"))  # geracao3 de 14/12
    q = tmp_path / "padrao"
    _plano(q)
    IPP.conferir_teto_comporta_concorrencia(F.Sessao(q, IPP.TETO_USD, etapa="1"))  # US$ 2,00, 100 unidades


def test_conta_o_que_ja_foi_lancado_no_livro(tmp_path):
    p = tmp_path / "s"
    _plano(p)
    s = F.Sessao(p, "0.41", 16, etapa="1")
    pior = IPP.reserva_pior_caso_nano(16)
    gasto = s.teto - pior + 1  # sobra 1 nano a menos que o pior caso
    import sqlite3
    with sqlite3.connect(p / "caixa.sqlite3") as db:
        db.execute("INSERT INTO chamadas VALUES ('x', ?, ?, 4, 'concluida', NULL)", (gasto, gasto))
    with pytest.raises(IPP.TetoNaoComportaConcorrencia, match="já lançado"):
        IPP.conferir_teto_comporta_concorrencia(s)
