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


def test_auditar_candidatos_relata_reservado_e_dev_sem_editar(tmp_path):
    d = json.loads(RA.RESERVA.read_text(encoding="utf-8"))
    pasta = tmp_path / "dados_candidatos" / "lote-x"
    pasta.mkdir(parents=True)
    arq = pasta / "pares_candidatos.jsonl"
    linhas = [{"slug": d["reservados"][0], "t": "a b"}, {"slug": d["dev"][0]}, {"slug": "12-angry-men"}]
    arq.write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in linhas) + "\n", encoding="utf-8")
    antes = arq.read_bytes()
    out = RA.auditar_candidatos([tmp_path / "dados_candidatos"])
    (r,) = out.values()
    assert r == {"filmes": 3, "reservados": [d["reservados"][0]], "dev": [d["dev"][0]]}
    assert arq.read_bytes() == antes


def test_reserva_v2_tem_40_e_preserva_a_v1():
    d = json.loads(RESERVA.read_text(encoding="utf-8"))
    assert d["versao"] == 2 and len(d["reservados"]) == 40 and len(d["dev"]) == 10
    desde = d["reservado_desde"]
    assert set(desde) == set(d["reservados"]) | set(d["dev"])
    v1 = {s for s, x in desde.items() if x == RA.CRIADO_V1}
    v2 = {s for s, x in desde.items() if x == RA.CRIADO_V2}
    assert len(v1 - set(d["dev"])) == 23 and set(d["dev"]) <= v1
    assert v2 == set(d["ampliacao_v2"]["sorteados"]) and len(v2) == 17
    assert v2 <= set(d["ampliacao_v2"]["candidatos"]) and len(d["ampliacao_v2"]["candidatos"]) == 40
    assert set(d["livres_nao_reservados"]) == set(d["ampliacao_v2"]["candidatos"]) - v2
    assert set(RA.LOTES_10_13) <= set(d["ampliacao_v2"]["candidatos"])


def test_nenhum_reservado_ou_dev_foi_visto_por_modelo_local():
    d = json.loads(RESERVA.read_text(encoding="utf-8"))
    vistos = RA.vistos_por_modelo_local()
    assert not (set(d["reservados"]) | set(d["dev"])) & set(vistos)
