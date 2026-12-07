"""Guarda da reserva de avaliação da rodada 2 (scripts/finetune/reserva_avaliacao.py)."""
import json
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "scripts" / "finetune"))
import reserva_avaliacao as RA  # noqa: E402

RESERVA = RA.RESERVA


def test_arquivo_de_reserva_existe_e_tem_chaves():
    d = json.loads(RESERVA.read_text(encoding="utf-8"))
    assert d["semente"] == 20261207
    assert set(d["reservados"]).isdisjoint(d["dev"])
    assert len(d["reservados"]) == len(set(d["reservados"]))


def test_reservados_nao_estao_em_nenhum_conjunto_da_rodada1():
    d = json.loads(RESERVA.read_text(encoding="utf-8"))
    split = json.loads((RAIZ / "finetune" / "split.json").read_text(encoding="utf-8"))
    rodada1 = set(split["treino"]) | set(split["validacao"]) | set(split["teste"])
    assert set(d["reservados"]).isdisjoint(rodada1)


def test_guarda_recusa_reservado():
    reservado = sorted(RA.ler_reservados())[0]
    with pytest.raises(SystemExit, match="reservados"):
        RA.recusar_reservados(["12-angry-men", reservado], "teste", RESERVA)


def test_guarda_aceita_nao_reservado():
    RA.recusar_reservados(["12-angry-men"], "teste", RESERVA)


def test_guarda_recusa_sem_arquivo(tmp_path):
    with pytest.raises(SystemExit, match="ausente"):
        RA.recusar_reservados(["x"], "teste", tmp_path / "nao_existe.json")


def test_sorteio_e_deterministico():
    pool = [f"f{i:02d}" for i in range(30)]
    perfil = {s: "aclamado" if i % 3 == 0 else "etapa2" for i, s in enumerate(pool)}
    n = {s: 100 + i * 7 for i, s in enumerate(pool)}
    a = RA.sortear(pool, perfil, n, 9, 1)
    b = RA.sortear(pool, perfil, n, 9, 1)
    assert a == b and len(a) == 9
