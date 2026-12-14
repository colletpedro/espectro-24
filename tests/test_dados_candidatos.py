"""Registros de treino versionados em `finetune/dados_candidatos/lotes-*` (decisão da master, 2026-12-14).

O lugar canônico desses registros é o git. Eles NÃO entram no treino sem decisão do Pedro, e a trava
contra slugs da C22 e dos conjuntos de avaliação continua valendo aqui:

  1. cada registro está inteiro: `n_pares` do manifesto = linhas de `pares_candidatos.jsonl`, 3 buckets
     por filme, os slugs dos pares = `slugs` do manifesto, e o sha256 dos pares confere;
  2. nada está incorporado ao treino (`incorporado_ao_treino` falso no manifesto e em cada par);
  3. todo slug está publicado (`dados/publicados.json`): filme retido não tem registro;
  4. nenhum slug está nas exclusões de `gerar_candidatos_sintese_featherless.exclusoes()` (C22, split de
     validação e teste, avaliações auxiliares). Esta parte precisa da árvore irmã `espectro-24-finetune`
     e é pulada sem ela, como em `test_candidatos_sintese_featherless.py`;
  5. nenhum slug está na lista C22 de `espectro24.excecao_c22.SLUGS` (55 filmes). Essa lista NÃO está
     contida nas exclusões do item 4 (só 35 dos 55 estão), e roda sempre, sem a árvore irmã.
"""
import hashlib
import json
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
PASTA = RAIZ / "finetune" / "dados_candidatos"
REGISTROS = sorted(PASTA.glob("lotes-*"))


def _ler(d):
    m = json.loads((d / "manifesto.json").read_text(encoding="utf-8"))
    pares = [json.loads(l) for l in (d / "pares_candidatos.jsonl").read_text(encoding="utf-8").split("\n") if l.strip()]
    return m, pares


def test_ha_registros_versionados():
    assert {"lotes-5-6-7-2026-12-01", "lotes-8-9-2026-12-06", "lotes-10-13-2026-12-07"} <= {d.name for d in REGISTROS}


@pytest.mark.parametrize("d", REGISTROS, ids=lambda d: d.name)
def test_registro_inteiro_e_fora_do_treino(d):
    m, pares = _ler(d)
    assert m["n_pares"] == len(pares)
    slugs = {p["slug"] for p in pares}
    assert slugs == set(m["slugs"])
    assert all(sum(1 for p in pares if p["slug"] == s) == 3 for s in slugs)
    assert hashlib.sha256((d / "pares_candidatos.jsonl").read_bytes()).hexdigest() == m["pares_sha256"]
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
