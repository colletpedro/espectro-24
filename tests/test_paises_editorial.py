"""[rodada editorial, etapa 0] `ficha.paises` entra em `resultado/*.json`
como campo NOVO e é a ÚNICA mudança desses arquivos.

DIFF entre o commit anterior à rodada (`BASE`, o HEAD em que ela começou) e
a árvore de trabalho: tirando `ficha.paises`, cada `resultado/*.json` é
idêntico ao da base, e `paises` não existia na base. O valor é a lista de
códigos ISO 3166-1 de `production_countries`, na ordem do TMDB, sem nomes.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
BASE = "a3807be"     # HEAD em que a rodada editorial começou


# [2026-12-06] Decisão do dono (CHANGELOG adendo 14): as 2 condições de eixo `livre` saíram do ar pela regra já
# fechada. É a ÚNICA mudança autorizada em filme da base além de `ficha.paises`: a base recebe exatamente essas
# retiradas (lado, posição e condição inteira conferidos) antes da comparação; qualquer outra diferença continua falhando.
RETIRADAS_AUTORIZADAS = {
    "im-still-here-2024.json": ("vale_a_pena", 3, {
        "texto": "se interessa por filmes com valor educativo voltados à preservação da memória",
        "tema_origem": "POS-E", "bucket_origem": "positivas",
        "tema_texto": "Valor histórico e educativo", "rotulo_forca": "muitos"}),
    "mother-2017.json": ("vale_a_pena", 0, {
        "texto": "se interessa por narrativas construídas como uma alegoria bíblica carregada de metáforas",
        "tema_origem": "POS-A", "bucket_origem": "positivas",
        "tema_texto": "Símbolos e metáforas religiosas", "rotulo_forca": "muitos"}),
}


def _base_com_retiradas_autorizadas(nome: str, base: dict) -> dict:
    if nome not in RETIRADAS_AUTORIZADAS:
        return base
    lado, i, cond = RETIRADAS_AUTORIZADAS[nome]
    base = json.loads(json.dumps(base))
    assert base["condicoes"][lado][i] == cond, f"{nome}: a retirada autorizada não bate com a base"
    del base["condicoes"][lado][i]
    return base


def _git(*args: str) -> str | None:
    if shutil.which("git") is None:
        return None
    r = subprocess.run(["git", *args], cwd=RAIZ, capture_output=True, text=True)
    return r.stdout if r.returncode == 0 else None


def _sem_paises(doc: dict) -> dict:
    d = json.loads(json.dumps(doc))
    if isinstance(d.get("ficha"), dict):
        d["ficha"].pop("paises", None)
    return d


def _paises_validos(nome: str, paises) -> None:
    assert isinstance(paises, list), nome
    assert all(isinstance(p, str) and re.fullmatch(r"[A-Z]{2}", p) for p in paises), (nome, paises)
    assert len(set(paises)) == len(paises), (nome, paises)


def test_diff_resultado_so_incluiu_ficha_paises():
    """Sobre os filmes que JÁ existiam na base: nenhum foi apagado e nenhum mudou além de `ficha.paises`.
    Os filmes ENTRADOS depois da base (catálogo que cresce: ex. os 29 de 08/11) não têm o que comparar com a
    base; para eles a verificação é a de estrutura, e `paises` é OBRIGATÓRIO (mesma exigência da rodada)."""
    listagem = _git("ls-tree", "--name-only", f"{BASE}:resultado")
    if listagem is None:
        pytest.skip(f"git ou o commit {BASE} indisponível")
    na_base = {n for n in listagem.split() if n.endswith(".json")}
    na_arvore = {p.name for p in (RAIZ / "resultado").glob("*.json")}
    assert na_base <= na_arvore, f"arquivo de resultado/ apagado: {sorted(na_base - na_arvore)}"

    com_paises = 0
    for nome in sorted(na_arvore):
        atual = json.loads((RAIZ / "resultado" / nome).read_text(encoding="utf-8"))
        if nome in na_base:
            base = json.loads(_git("show", f"{BASE}:resultado/{nome}"))
            assert "paises" not in (base.get("ficha") or {}), nome
            assert _sem_paises(atual) == _base_com_retiradas_autorizadas(nome, base), \
                f"{nome}: mudou algo além de ficha.paises"
            paises = (atual.get("ficha") or {}).get("paises")
            if paises is None:
                continue
        else:
            paises = (atual.get("ficha") or {}).get("paises")
            assert paises is not None, f"{nome}: filme novo sem ficha.paises"
        _paises_validos(nome, paises)
        com_paises += 1
    assert com_paises >= 99, com_paises


def test_paises_seguem_a_ordem_do_tmdb():
    """Onde o detalhe do TMDB está em cache, `paises` é exatamente a
    sequência de `production_countries` — mesma ordem, nada a mais."""
    cache = RAIZ / "dados" / "cache" / "_tmdb_detalhe"
    if not cache.exists():
        pytest.skip("cache do detalhe do TMDB ausente (dados/cache/ não é versionado)")
    conferidos = 0
    for p in sorted((RAIZ / "resultado").glob("*.json")):
        ficha = json.loads(p.read_text(encoding="utf-8")).get("ficha") or {}
        det = cache / f"{ficha.get('tmdb_id')}.json"
        if "paises" not in ficha or not det.exists():
            continue
        esperado = [c["iso_3166_1"] for c in
                    json.loads(det.read_text(encoding="utf-8"))["production_countries"]]
        assert ficha["paises"] == esperado, p.name
        conferidos += 1
    assert conferidos >= 1
