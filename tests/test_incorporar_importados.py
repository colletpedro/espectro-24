"""`scripts/incorporar_importados.py` — incorpora filmes importados à mão e já gerados.

Garantias: acrescenta as linhas do filme aos dois consensos (sem tocar nas existentes), registra
sha256 e n_linhas no manifesto, grava `resultado/<slug>.json` com as condições publicáveis; recusa
slug que já tem linhas ou resultado; `--dry-run` não escreve; `regravar_resultado` (filme já
incorporado, depois de regenerar um item) só refaz o resultado e recusa consenso que não bate.
Sem rede e sem LLM: árvore sintética em tmp_path.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "src"))
sys.path.insert(0, str(RAIZ / "scripts"))

import aplicar_regeneracao_r2 as A  # noqa: E402
import incorporar_importados as INC  # noqa: E402
from espectro24 import eixos as E  # noqa: E402
from espectro24 import pipeline as P  # noqa: E402


def _jl(p: Path, linhas):
    p.write_text("".join(json.dumps(l, ensure_ascii=False) + "\n" for l in linhas), encoding="utf-8")


def _filme(out: Path, slug: str, exemplo="Reviews descrevem o ritmo."):
    d = out / slug
    (d / "classificacao").mkdir(parents=True)
    (d / "condicoes").mkdir()
    ok = {"passa_publicado": True}
    (d / "bullets.json").write_text(json.dumps({"slug": slug, "ficha": {"paises": ["US"]},
                                                "exemplo": exemplo}), encoding="utf-8")
    (d / "estado.json").write_text(json.dumps({
        "estado": "gerado", "validadores_bullets": {"negativas": ok},
        "validadores_condicoes": {"flags": 0, "inconsistencias_recusa": 0, "recusas_invalidas": 0},
        "condicoes_validar_bloco": {}}), encoding="utf-8")
    (d / "condicoes" / "condicoes_publicaveis.json").write_text(
        json.dumps({"vale_a_pena": [{"texto": "gosta de ritmo"}], "talvez_evite": []}), encoding="utf-8")
    for n in ("consenso.jsonl", "consenso_verificado.jsonl"):
        _jl(d / "classificacao" / n, [{"slug": slug, "review_id": f"{slug}-{i}", "x": n} for i in range(3)])


@pytest.fixture
def arvore(tmp_path, monkeypatch):
    raiz = tmp_path / "raiz"
    vot = raiz / "resultado" / "votacao-3"
    vot.mkdir(parents=True)
    out = raiz / "execucoes" / "lote"
    out.mkdir(parents=True)
    for n in ("consenso.jsonl", "consenso_verificado.jsonl"):
        _jl(vot / n, [{"slug": "antigo", "review_id": "a-1", "x": n}])
    (vot / "verificador_manifesto.json").write_text(json.dumps({"fonte_n_linhas": 1}), encoding="utf-8")
    _filme(out, "novo")
    monkeypatch.setattr(INC, "RAIZ", raiz)
    monkeypatch.setattr(A, "VOTACAO", vot)
    monkeypatch.setattr(A, "OUT", out)
    monkeypatch.setattr(P, "ids_analisados_do_bruto", lambda s: {"x"})
    monkeypatch.setattr(E, "carregar_classificacao", lambda p: {"novo": {}})
    monkeypatch.setattr(E, "checar_amostra_classificada", lambda *a, **k: None)
    return raiz, vot, out


def test_incorpora_acrescenta_linhas_manifesto_e_resultado(arvore):
    raiz, vot, out = arvore
    rel = INC.incorporar(out, ["novo"], dry_run=False)
    for n in ("consenso.jsonl", "consenso_verificado.jsonl"):
        ls = A.linhas(vot / n)
        assert [l["slug"] for l in ls] == ["antigo", "novo", "novo", "novo"]
        assert ls[0] == {"slug": "antigo", "review_id": "a-1", "x": n}      # as existentes não mudam
        assert rel["filmes"]["novo"][n] == 3
    man = A.ler(vot / "verificador_manifesto.json")
    assert man["fonte_n_linhas"] == 4
    f = man["incorporacao_importacao_lote"]["filmes"][0]
    assert f["slug"] == "novo" and f["n_linhas"] == 3 and len(f["consenso_verificado_sha256"]) == 64
    doc = A.ler(raiz / "resultado" / "novo.json")
    assert doc["condicoes"]["vale_a_pena"][0]["texto"] == "gosta de ritmo"


def test_dry_run_nao_escreve(arvore):
    raiz, vot, out = arvore
    antes = (vot / "consenso.jsonl").read_bytes()
    INC.incorporar(out, ["novo"], dry_run=True)
    assert (vot / "consenso.jsonl").read_bytes() == antes
    assert not (raiz / "resultado" / "novo.json").exists()


def test_recusa_slug_que_ja_tem_resultado_ou_linhas(arvore):
    raiz, vot, out = arvore
    INC.incorporar(out, ["novo"], dry_run=False)
    with pytest.raises(AssertionError):
        INC.incorporar(out, ["novo"], dry_run=False)             # já tem resultado
    (raiz / "resultado" / "novo.json").unlink()
    with pytest.raises(AssertionError, match="já tem linhas"):
        INC.incorporar(out, ["novo"], dry_run=False)             # já tem linhas no consenso


def test_recusa_filme_nao_gerado(arvore):
    raiz, vot, out = arvore
    est = json.loads((out / "novo" / "estado.json").read_text())
    est["estado"] = "falhou"
    (out / "novo" / "estado.json").write_text(json.dumps(est), encoding="utf-8")
    with pytest.raises(AssertionError, match="não gerado"):
        INC.incorporar(out, ["novo"], dry_run=False)
    assert not (raiz / "resultado" / "novo.json").exists()


def test_regravar_resultado_refaz_so_o_resultado(arvore):
    raiz, vot, out = arvore
    INC.incorporar(out, ["novo"], dry_run=False)
    consenso = (vot / "consenso.jsonl").read_bytes()
    b = json.loads((out / "novo" / "bullets.json").read_text())
    b["exemplo"] = "Texto regenerado."
    (out / "novo" / "bullets.json").write_text(json.dumps(b), encoding="utf-8")
    INC.regravar_resultado(out, ["novo"], dry_run=True)
    assert A.ler(raiz / "resultado" / "novo.json")["exemplo"] == "Reviews descrevem o ritmo."
    INC.regravar_resultado(out, ["novo"], dry_run=False)
    assert A.ler(raiz / "resultado" / "novo.json")["exemplo"] == "Texto regenerado."
    assert (vot / "consenso.jsonl").read_bytes() == consenso


def test_regravar_resultado_recusa_consenso_que_nao_bate(arvore):
    raiz, vot, out = arvore
    INC.incorporar(out, ["novo"], dry_run=False)
    _jl(out / "novo" / "classificacao" / "consenso.jsonl", [{"slug": "novo", "review_id": "outra"}])
    with pytest.raises(AssertionError, match="não bate"):
        INC.regravar_resultado(out, ["novo"], dry_run=False)


def test_regravar_resultado_recusa_slug_nao_incorporado(arvore):
    _, _, out = arvore
    with pytest.raises(AssertionError, match="não bate"):
        INC.regravar_resultado(out, ["novo"], dry_run=False)
