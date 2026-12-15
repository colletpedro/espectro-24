"""Trava dos textos vetados por filme (`src/espectro24/vetados.py`, master, 2026-12-14).

Garantias: igualdade normalizada (minúsculas, espaços colapsados); PT e EN; mensagem com campo e texto;
`dados/vetados/` só cresce; o build e a montagem de publicação recusam; nenhum filme publicado traz um
texto vetado de volta. Caso real: o "arco trágico" de avengers-infinity-war, que voltou em 14/12 quando
uma regeneração de bucket remontou o documento a partir das sínteses em cache.
"""
from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RAIZ / "src"), str(RAIZ / "scripts"), str(RAIZ / "frontend")]

from espectro24 import vetados as V  # noqa: E402

ARCO = ("Este grupo sente que as relações não são bem construídas, resultando em momentos emocionantes que "
        "não convencem, e que personagens como Wanda e Visão carecem de base para o arco trágico.")
AIW = "avengers-infinity-war"
TEMA_MED = "Falta de peso emocional e química entre personagens"


def _publicados():
    return json.loads((RAIZ / "dados" / "publicados.json").read_text(encoding="utf-8"))["slugs"]


def _resultado(slug):
    return json.loads((RAIZ / "resultado" / f"{slug}.json").read_text(encoding="utf-8"))


def _vetado(pasta: Path, slug: str, texto: str, texto_en=None):
    V.registrar(slug, texto, "campo", "teste", "tests", texto_en=texto_en, pasta=pasta)


def _doc(exemplo="Reviews elogiam o ritmo.", cond="aprecia um ritmo ágil"):
    return {"buckets": [{"bucket": "positivas", "temas": [{"tema": "Ritmo", "exemplo_parafraseado": exemplo}]}],
            "condicoes": {"vale_a_pena": [{"texto": cond}], "talvez_evite": []}}


# --- normalização, PT, EN, mensagem ---------------------------------------------------------------

def test_igualdade_normalizada_minusculas_e_espacos(tmp_path):
    _vetado(tmp_path, "f", "Reviews   elogiam o\n ritmo.")
    assert V.violacoes("f", _doc("reviews elogiam o ritmo."), pasta=tmp_path)
    assert V.violacoes("f", _doc("  REVIEWS ELOGIAM O RITMO.  "), pasta=tmp_path)
    assert not V.violacoes("f", _doc("Reviews elogiam o ritmo"), pasta=tmp_path)        # sem o ponto: outro
    assert not V.violacoes("f", _doc("Reviews elogiam o ritmo. E mais."), pasta=tmp_path)  # campo inteiro


def test_so_vale_para_o_mesmo_filme(tmp_path):
    _vetado(tmp_path, "f", "aprecia um ritmo ágil")
    assert V.violacoes("f", _doc(), pasta=tmp_path)
    assert not V.violacoes("outro", _doc(), pasta=tmp_path)


def test_condicao_em_pt_e_traducao_em_en(tmp_path):
    _vetado(tmp_path, "f", "aprecia um ritmo lento", texto_en="appreciate a slow pace")
    doc = _doc()  # a condição PT é outra; a tradução que a página mostraria é a vetada
    assert not V.violacoes("f", doc, pasta=tmp_path)
    msgs = V.violacoes("f", doc, en={"aprecia um ritmo ágil": "Appreciate  a slow pace"}, pasta=tmp_path)
    assert msgs == ["f: condicoes.vale_a_pena[0].texto (EN) é texto vetado (teste): 'Appreciate  a slow pace'"]


def test_conferir_recusa_com_campo_e_texto(tmp_path):
    _vetado(tmp_path, "f", "Reviews elogiam o ritmo.")
    with pytest.raises(V.TextoVetado) as e:
        V.conferir("f", _doc(), pasta=tmp_path)
    assert "buckets[positivas].temas[0].exemplo_parafraseado (PT)" in str(e.value)
    assert "'Reviews elogiam o ritmo.'" in str(e.value)


def test_registrar_so_cresce_e_nao_duplica(tmp_path):
    assert V.registrar("f", "Texto A.", "c", "m", "x", pasta=tmp_path)
    assert not V.registrar("f", "  texto   a. ", "c", "m", "x", pasta=tmp_path)
    assert not V.registrar("f", "   ", "c", "m", "x", pasta=tmp_path)
    assert V.registrar("f", "Texto B.", "c", "m", "x", pasta=tmp_path)
    assert [v["texto"] for v in V.carregar("f", tmp_path)] == ["Texto A.", "Texto B."]


# --- o caso real: "arco trágico" de avengers ------------------------------------------------------

def test_arco_tragico_de_avengers_esta_vetado():
    assert V.normalizar(ARCO) in {V.normalizar(v["texto"]) for v in V.carregar(AIW)}


def test_arco_tragico_voltando_numa_regeneracao_de_bucket_e_recusado():
    """14/12: o exemplo foi regenerado; a regeneração do bucket positivas remontou o documento pelas
    sínteses em cache e o exemplo antigo de medianas voltou. Com a trava, isso não passa."""
    doc = _resultado(AIW)
    assert not V.violacoes(AIW, doc)
    remontado = copy.deepcopy(doc)
    med = next(b for b in remontado["buckets"] if b["bucket"] == "medianas")
    tema = next(t for t in med["temas"] if t["tema"] == TEMA_MED)
    tema["exemplo_parafraseado"] = ARCO
    with pytest.raises(V.TextoVetado, match="arco trágico") as e:
        V.conferir(AIW, remontado)
    assert "buckets[medianas].temas[" in str(e.value) and "exemplo_parafraseado (PT)" in str(e.value)


def test_montagem_de_publicacao_recusa_texto_vetado(tmp_path, monkeypatch):
    import aplicar_regeneracao_r2 as A
    out = tmp_path / "exec"
    d = out / AIW
    (d / "condicoes").mkdir(parents=True)
    bullets = {k: v for k, v in _resultado(AIW).items() if k != "condicoes"}
    med = next(b for b in bullets["buckets"] if b["bucket"] == "medianas")
    next(t for t in med["temas"] if t["tema"] == TEMA_MED)["exemplo_parafraseado"] = ARCO
    (d / "bullets.json").write_text(json.dumps(bullets, ensure_ascii=False), encoding="utf-8")
    (d / "condicoes" / "condicoes_publicaveis.json").write_text(
        json.dumps(_resultado(AIW)["condicoes"], ensure_ascii=False), encoding="utf-8")
    ok = {"passa_publicado": True}
    (d / "estado.json").write_text(json.dumps({
        "estado": "gerado", "validadores_bullets": {"medianas": ok},
        "validadores_condicoes": {"flags": 0, "inconsistencias_recusa": 0, "recusas_invalidas": 0},
        "condicoes_validar_bloco": {}}), encoding="utf-8")
    monkeypatch.setattr(A, "OUT", out)
    with pytest.raises(V.TextoVetado, match="arco trágico"):
        A.montar_documento(AIW)


# --- o que está no ar -----------------------------------------------------------------------------

def test_arquivos_de_vetados_bem_formados():
    for arq in sorted(V.PASTA.glob("*.json")):
        d = json.loads(arq.read_text(encoding="utf-8"))
        assert d["slug"] == arq.stem
        vistos = set()
        for v in d["vetados"]:
            assert v["texto"].strip() and v["motivo"] and v["fonte"] and "campo" in v
            assert set(v) == {"texto", "texto_en", "campo", "motivo", "data", "commit", "fonte"}
            n = V.normalizar(v["texto"])
            assert n not in vistos, (arq.name, v["texto"])
            vistos.add(n)


@pytest.mark.parametrize("slug", _publicados())
def test_nenhum_filme_publicado_traz_texto_vetado(slug):
    tr = RAIZ / "dados" / "traducao_en"
    vocab = json.loads((tr / "_vocabulario.json").read_text(encoding="utf-8"))
    en = {k: v for k, v in (vocab.get("textos", vocab)).items() if isinstance(v, str)}
    if (tr / f"{slug}.json").exists():
        en.update({k: v for k, v in json.loads((tr / f"{slug}.json").read_text(encoding="utf-8"))
                   ["textos"].items() if v})
    assert V.violacoes(slug, _resultado(slug), en=en) == []


# --- revisão da régua (Pedro, 15/12/2026): linha revista para PODE não vira veto -------------------

def _popular():
    import popular_vetados as PV
    return PV


def test_veredito_vigente_le_a_revisao():
    PV = _popular()
    assert PV.veredito_vigente("NÃO PODE") == "NÃO PODE"
    assert PV.veredito_vigente("PODE") == "PODE"
    assert PV.veredito_vigente("~~NÃO PODE~~ (2026-12-01) → **PODE** — revisto pelo Pedro em 15/12/2026") == "PODE"
    assert PV.veredito_vigente("~~PODE~~ (2026-12-01) → **NÃO PODE** — revisto em 20/12/2026") == "NÃO PODE"
    with pytest.raises(ValueError):
        PV.veredito_vigente("TALVEZ")


def test_linha_revista_para_pode_nao_entra(tmp_path):
    PV = _popular()
    arq = tmp_path / "LEITURA.md"
    arq.write_text(
        "| # | Filme | Onde | Trecho | Régua | Motivo |\n|---|---|---|---|---|---|\n"
        '| 1 | f | exemplo | "Texto vetado." | NÃO PODE | m |\n'
        '| 2 | f | condição | "texto revisto" | ~~NÃO PODE~~ (2026-12-01) → **PODE** — revisto pelo Pedro em 15/12/2026 | m |\n'
        '| 3 | f | exemplo | "…trecho…" | NÃO PODE | m |\n'
        '| 4 | f | exemplo | "Sempre pôde." | PODE | m |\n', encoding="utf-8")
    assert [v["texto"] for v in PV.de_leitura_trama(arq)] == ["Texto vetado."]


def test_vertigo_revisto_fica_fora_e_os_nao_pode_vigentes_ficam():
    PV = _popular()
    linhas = PV.de_leitura_trama()
    assert not [v for v in linhas if v["slug"] == "vertigo"]
    assert {v["slug"] for v in linhas} == {"harry-potter-and-the-deathly-hallows-part-1"}  # #1 e #2
    assert not (V.PASTA / "vertigo.json").exists()
