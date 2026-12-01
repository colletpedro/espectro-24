"""Repescagem do C22 (preparação): zero rede, zero LLM, nada roda no modelo nem no Featherless."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(RAIZ / "src"), str(RAIZ / "scripts")]

import montar_resultado_c22 as M  # noqa: E402
import repescagem_c22 as R  # noqa: E402


def _doc(ex, cond):
    return {"slug": "x", "buckets": [{"bucket": "positivas", "temas": [
        {"tema": "Arco", "exemplo_parafraseado": ex}, {"tema": "Ritmo", "exemplo_parafraseado": "Ritmo ágil."}]}],
        "condicoes": {"vale_a_pena": [{"texto": cond, "tema_origem": "POS-A"}], "talvez_evite": []}}


def test_diferencas_mostra_so_o_que_mudou():
    antes, depois = _doc("Ele se transforma.", "acompanha a mudança"), _doc("Reviews elogiam a atuação.", "acompanha a mudança")
    d = R.diferencas(antes, depois)
    assert [t["tema"] for t in d["buckets"]["positivas"]] == ["Arco"] and d["condicoes"] == {}
    d2 = R.diferencas(antes, _doc("Ele se transforma.", "aprecia a atuação"))
    assert d2["buckets"] == {} and d2["condicoes"]["vale_a_pena"][0]["texto"] == "aprecia a atuação"
    assert R.diferencas(antes, antes) == {"buckets": {}, "condicoes": {}}


def test_documento_marca_ortografia_e_quantidade_com_marcadores_distintos():
    doc = _doc("A maioria elogia o Genio.", "aprecia o Genio")
    dif = R.diferencas(_doc("x", "y"), doc)
    L = "\n".join(R.documento_do_filme("Filme (2000)", "x", dif, doc, {"Genio"}))
    assert "**⟪Genio⟫**" in L and "**⟦maioria⟧**" in L and "Ritmo ágil" not in L


def test_plano_cobre_os_tres_N_do_lote_1_e_cita_o_defeito():
    assert set(R.DEFEITOS) == {"1917", "conclave", "dallas-buyers-club"}
    tipos = {s: [a["tipo"] for a in d["alvo"]] for s, d in R.DEFEITOS.items()}
    assert tipos == {"1917": ["bucket"], "conclave": ["condicao"], "dallas-buyers-club": ["bucket", "bucket"]}
    assert all(a.get("reforco") or a.get("problema") for d in R.DEFEITOS.values() for a in d["alvo"])
    assert R.plano()["buckets_a_regerar_no_windows"] == ["1917/medianas", "dallas-buyers-club/positivas",
                                                          "dallas-buyers-club/negativas"]


def test_repescagem_de_bucket_so_vale_se_passou(tmp_path, monkeypatch):
    prod, rep = tmp_path / "producao", tmp_path / "repescagem"
    prod.mkdir(), rep.mkdir()
    bf_velho = {"temas": [{"tema": "A", "exemplo_parafraseado": "velho"}], "observacao_geral": "o"}
    bf_novo = {"temas": [{"tema": "A", "exemplo_parafraseado": "novo"}], "observacao_geral": "o"}
    for b in M.BUCKETS:
        (prod / f"f__{b}.json").write_text(json.dumps({"ok": True, "origem": "c22_sem_fallback", "bucket_final": bf_velho,
                                                        "quantidade_fallback": None, "pendentes_depois": 0}))
    monkeypatch.setattr(M, "PRODUCAO", prod)
    monkeypatch.setattr(M, "REPESCAGEM", rep)
    assert M.sintese_do_filme("f")["por_bucket"]["medianas"] == bf_velho
    (rep / "f__medianas.json").write_text(json.dumps({"passa": False, "bucket_final": bf_novo}))
    assert M.sintese_do_filme("f")["por_bucket"]["medianas"] == bf_velho          # reprovada: ignorada
    (rep / "f__medianas.json").write_text(json.dumps({"passa": True, "quantidade_fallback": None,
                                                      "pendentes_depois": 0, "bucket_final": bf_novo}))
    s = M.sintese_do_filme("f")
    assert s["por_bucket"]["medianas"] == bf_novo and s["origem"]["medianas"]["origem"] == "c22_repescagem"
    assert s["por_bucket"]["negativas"] == bf_velho
