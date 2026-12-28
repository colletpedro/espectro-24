"""Registros de treino versionados em `finetune/dados_candidatos/` (decisões da master, 2026-12-14).

O lugar canônico desses registros é o git. Eles NÃO entram no treino sem decisão do Pedro, e a trava
contra slugs da C22 e dos conjuntos de avaliação continua valendo aqui:

  1. cada registro está inteiro: `n_pares` do manifesto = linhas do arquivo de pares, os buckets por
     filme (3 nos `lotes-*`; 1 no `featherless-2026-11-08`, que guardou só o bucket recuperado), os slugs
     dos pares = `slugs` do manifesto, e o sha256 dos pares confere;
  2. nada está incorporado ao treino (`incorporado_ao_treino` falso no manifesto e em cada par);
  3. todo slug está publicado (`dados/publicados.json`): filme retido não tem registro;
  4. nenhum slug está nas exclusões de `gerar_candidatos_sintese_featherless.exclusoes()` (C22, split de
     validação e teste, avaliações auxiliares). Esta parte precisa da árvore irmã `espectro-24-finetune`
     e é pulada sem ela, como em `test_candidatos_sintese_featherless.py`;
  5. nenhum slug está na lista C22 de `espectro24.excecao_c22.SLUGS` (55 filmes). Essa lista NÃO está
     contida nas exclusões do item 4 (só 35 dos 55 estão), e roda sempre, sem a árvore irmã.

A trava (itens 4 e 5) vale para TODA pasta de `dados_candidatos/`, não só as conhecidas: registro novo
já nasce travado. O `featherless-2026-11-08` versionado é a cópia FILTRADA (item 4 da master, 14/12):
os 20 slugs da lista C22 saíram; o original ficou fora do projeto.
"""
import hashlib
import json
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
PASTA = RAIZ / "finetune" / "dados_candidatos"
REGISTROS = sorted(d for d in PASTA.glob("*") if d.is_dir())
BUCKETS_POR_FILME = {"featherless-2026-11-08": 1}


def _arquivo_pares(d):
    (arq,) = [f for f in ("pares_candidatos.jsonl", "pares_candidatos_recuperados.jsonl") if (d / f).exists()]
    return d / arq


def _ler(d):
    m = json.loads((d / "manifesto.json").read_text(encoding="utf-8"))
    pares = [json.loads(l) for l in _arquivo_pares(d).read_text(encoding="utf-8").split("\n") if l.strip()]
    return m, pares


def test_ha_registros_versionados():
    assert {"lotes-5-6-7-2026-12-01", "lotes-8-9-2026-12-06", "lotes-10-13-2026-12-07",
            "lotes-14-19-2026-12-15", "featherless-2026-11-08"} <= {d.name for d in REGISTROS}


@pytest.mark.parametrize("d", REGISTROS, ids=lambda d: d.name)
def test_registro_inteiro_e_fora_do_treino(d):
    m, pares = _ler(d)
    assert m["n_pares"] == len(pares)
    slugs = {p["slug"] for p in pares}
    assert slugs == set(m["slugs"])
    n = BUCKETS_POR_FILME.get(d.name, 3)
    assert all(sum(1 for p in pares if p["slug"] == s) == n for s in slugs)
    assert hashlib.sha256(_arquivo_pares(d).read_bytes()).hexdigest() == m["pares_sha256"]
    assert m["incorporado_ao_treino"] is False
    assert all(p["incorporado_ao_treino"] is False for p in pares)
    pub = json.loads((RAIZ / "dados" / "publicados.json").read_text(encoding="utf-8"))
    pub = set(pub if isinstance(pub, list) else pub["slugs"])
    assert slugs <= pub, sorted(slugs - pub)


@pytest.mark.parametrize("d", REGISTROS, ids=lambda d: d.name)
def test_nenhum_slug_da_c22_nem_de_avaliacao(d):
    sys.path.insert(0, str(RAIZ / "scripts"))
    import gerar_candidatos_sintese_featherless as G
    if not (G.FT / "split.json").exists():
        pytest.skip("precisa da árvore irmã espectro-24-finetune (branch finetune)")
    motivos, _ = G.exclusoes()
    _, pares = _ler(d)
    proibidos = {p["slug"] for p in pares} & set(motivos)
    assert not proibidos, sorted(proibidos)


@pytest.mark.parametrize("d", REGISTROS, ids=lambda d: d.name)
def test_nenhum_slug_da_lista_c22_de_55(d):
    sys.path.insert(0, str(RAIZ / "src"))
    from espectro24.excecao_c22 import SLUGS as C22
    _, pares = _ler(d)
    proibidos = {p["slug"] for p in pares} & set(C22)
    assert not proibidos, sorted(proibidos)


def _G():
    sys.path.insert(0, str(RAIZ / "scripts"))
    import gerar_candidatos_sintese_featherless as G
    return G


@pytest.mark.parametrize("d", REGISTROS, ids=lambda d: d.name)
def test_reserva_de_avaliacao_da_rodada2(d):
    G = _G()
    reserva = G.reserva_avaliacao()
    if reserva is None:
        pytest.skip("precisa da árvore irmã espectro-24-finetune (branch finetune)")
    m, pares = _ler(d)
    assert G.violacoes_reserva(m, pares, reserva) == {"depois_da_reserva": [], "incorporados": []}


def test_trava_da_reserva_pega_registro_posterior_e_incorporado(tmp_path):
    G = _G()
    arq = tmp_path / "reserva.json"
    arq.write_text(json.dumps({"criado_em": "2026-12-07", "reservados": ["a", "b"], "dev": ["c"],
                               "reservado_desde": {"a": "2026-12-07", "b": "2026-12-14", "c": "2026-12-07"}}),
                   encoding="utf-8")
    reserva = G.reserva_avaliacao(arq)
    assert reserva == {"a": "2026-12-07", "b": "2026-12-14", "c": "2026-12-07"}
    pares = [{"slug": s, "incorporado_ao_treino": False} for s in ("a", "b", "c", "x")]
    antes = G.violacoes_reserva({"utc": "2026-12-06T23:00:00+00:00"}, pares, reserva)
    assert antes == {"depois_da_reserva": [], "incorporados": []}
    meio = G.violacoes_reserva({"utc": "2026-12-13T19:27:57+00:00"}, pares, reserva)
    assert meio == {"depois_da_reserva": ["a", "c"], "incorporados": []}
    pares[1]["incorporado_ao_treino"] = True
    assert G.violacoes_reserva({"utc": "2026-12-01T00:00:00+00:00"}, pares, reserva)["incorporados"] == ["b"]
    assert G.reserva_avaliacao(tmp_path / "nao_existe.json") is None
