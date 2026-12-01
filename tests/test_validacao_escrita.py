"""`espectro24.validacao_escrita`: script não latino (REPROVA) e ortografia pt-BR (só DESTACA). Zero rede, zero LLM.

O dicionário real (`dados/dicionarios/pt_BR.*`, hunspell VERO via `spylls`) só entra nos testes marcados com
`precisa_dicionario`; os demais injetam o corretor.
"""
from __future__ import annotations

import glob
import json
import shutil
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(RAIZ / "src"), str(RAIZ / "scripts")]

from espectro24 import validacao_escrita as VE  # noqa: E402

_tem = ((RAIZ / "dados" / "dicionarios" / "pt_BR.dic").exists()
        and (RAIZ / "dados" / "dicionarios" / "_leitor" / "spylls").exists())
precisa_dicionario = pytest.mark.skipif(not _tem, reason="dados/dicionarios/{pt_BR.*,_leitor} ausente")


def _doc(exemplo="Reviews elogiam o roteiro.", cond="aprecia um roteiro preciso", tema="Roteiro"):
    return {"slug": "x", "buckets": [{"bucket": "medianas", "observacao_geral": "Este grupo comenta.",
                                       "temas": [{"tema": tema, "exemplo_parafraseado": exemplo}]}],
            "condicoes": {"vale_a_pena": [{"texto": cond, "tema_origem": "POS-A"}], "talvez_evite": []}}


@pytest.mark.parametrize("texto,bloco", [("elogiam George MacKay e 裘德·洛", "CJK"), ("фильм хороший", "CYRILLIC"),
                                          ("فيلم جيد", "ARABIC"), ("영화", "HANGUL"), ("סרט", "HEBREW"),
                                          ("ἀγών", "GREEK"), ("ひらがな", "HIRAGANA")])
def test_script_nao_latino_e_detectado(texto, bloco):
    letras = VE.letras_nao_latinas(texto)
    assert letras and bloco in {VE.bloco_unicode(c) for c in letras}


def test_texto_em_portugues_nao_dispara():
    ok = "Ação, coração, pôr-do-sol, 1ª e 2º atos; ‘aspas’, travessão — e “aspas”: 100% (~96%) ççãõüÁÉÍÓÚÂÊÔÀ."
    assert VE.letras_nao_latinas(ok) == []


def test_bucket_reprovado_e_condicao_reprovada_sao_distintos():
    d = _doc(exemplo="Reviews elogiam 裘德·洛.", cond="aprecia 映画")
    o = VE.validar_script(d)
    assert {(x["local"], x["campo"]) for x in o} == {("medianas", "exemplo_parafraseado"),
                                                      ("vale_a_pena", "condicao:POS-A")}
    assert VE.buckets_reprovados(o) == {"medianas"}      # a condição reprova a si mesma, não um bucket
    assert VE.validar_script(_doc()) == []


def test_tema_e_observacao_geral_tambem_sao_checados():
    d = _doc(tema="Роteiro")                       # "Р" cirílico no meio de um tema
    d["buckets"][0]["observacao_geral"] = "Este grupo 好."
    assert {x["campo"] for x in VE.validar_script(d)} == {"tema", "observacao_geral"}


def test_todo_o_catalogo_no_ar_esta_limpo_de_script_nao_latino():
    """Regressão: nenhum `resultado/*.json` (o que está no ar e o que está pronto) tem letra não latina."""
    arqs = sorted(glob.glob(str(RAIZ / "resultado" / "*.json")))
    if not arqs:
        pytest.skip("sem resultado/")
    ruins = {}
    for a in arqs:
        d = json.loads(Path(a).read_text(encoding="utf-8"))
        if "buckets" in d and (o := VE.validar_script(d)):
            ruins[d["slug"]] = o
    assert ruins == {}


# ------------------------------------------------------------------------------------------- ortografia

def _corretor(erradas):
    return lambda p: p.lower() not in erradas


def test_ortografia_destaca_e_nunca_reprova():
    d = _doc(exemplo="O Genio e o doator elogiam o roteiro.")
    out = VE.validar_ortografia(d, _corretor({"genio", "doator"}))
    assert out == [{"local": "medianas", "campo": "exemplo_parafraseado", "palavras": ["Genio", "doator"]}]
    assert VE.validar_script(d) == []                 # ortografia não vira reprovação


def test_nome_do_filme_nao_e_sinalizado():
    d = _doc(exemplo="Mortensen e Mahershala elogiam o roteiro.")
    errado = _corretor({"mortensen", "mahershala"})
    assert VE.validar_ortografia(d, errado) != []
    conhecidas = VE.conhecidas_do_filme({"titulo": "Green Book", "diretor": "Peter Farrelly", "generos": []},
                                        ["Viggo Mortensen e Mahershala Ali dão um show.", "Muito bom."])
    assert {"mortensen", "mahershala"} <= conhecidas
    assert VE.validar_ortografia(d, errado, conhecidas) == []


def test_maiuscula_de_abertura_de_frase_do_bruto_nao_absolve():
    """"Genio" abrindo frase no bruto não prova nome próprio; o erro do modelo continua sinalizado."""
    c = VE.conhecidas_do_filme({}, ["Genio demais. Eu amei.", "Isso é Genio mesmo"])
    assert "genio" in c                                 # a 2ª ocorrência está no meio da frase (maiúscula: nome)
    c2 = VE.conhecidas_do_filme({}, ["Genio demais. Eu amei."])
    assert "genio" not in c2


def test_sigla_e_termo_do_produto_nao_sao_sinalizados():
    d = _doc(exemplo="PTSD e reviews sobre CGI.")
    assert VE.validar_ortografia(d, _corretor({"ptsd", "reviews", "cgi"})) == []


def test_palavra_curta_e_palavra_ja_vista_contam_uma_vez():
    out = VE.palavras_desconhecidas("é xx, ab ab zzzz zzzz", _corretor({"xx", "ab", "zzzz"}))
    assert out == ["zzzz"]


@precisa_dicionario
def test_dicionario_real_pega_os_defeitos_conhecidos_e_aceita_o_correto():
    c = VE.corretor_pt_br()
    for ruim in ("Genio", "doator", "Stereótipo", "iconica", "montre", "mizéria"):
        assert not c(ruim), ruim
    for bom in ("Gênio", "Estereótipo", "atuações", "roteiro", "espectadores", "ritmo", "Reviews".lower() and "filmes"):
        assert c(bom), bom


@precisa_dicionario
def test_dicionario_com_sha_diferente_e_recusado(tmp_path):
    base = tmp_path / "dados" / "dicionarios"
    base.mkdir(parents=True)
    for ext in (".aff", ".dic"):
        shutil.copy(RAIZ / "dados" / "dicionarios" / f"pt_BR{ext}", base / f"pt_BR{ext}")
    (base / "pt_BR.dic").write_bytes((base / "pt_BR.dic").read_bytes() + b"\npalavrafalsa\n")
    with pytest.raises(ValueError, match="sha256 diverge"):
        VE.corretor_pt_br(tmp_path)


def test_marcador_de_ortografia_e_diferente_do_de_quantidade():
    import leitura_publicacao_c22 as LP
    assert LP.marcar_ortografia("O Genio ri.", {"Genio"}) == "O **⟪Genio⟫** ri."
    assert LP.marcar_ortografia("Genio Genioso", {"Genio"}) == "**⟪Genio⟫** Genioso"          # palavra inteira
    assert LP.marcar_ortografia("Gênio", {"Genio"}) == "Gênio"
    assert LP.destacar("a maioria") == "a **⟦maioria⟧**"
    assert "⟪" not in LP.destacar("a maioria") and "⟦" not in LP.marcar_ortografia("Genio", {"Genio"})
    assert LP.marcar_ortografia("Genio", {"Genio"}, negrito=False) == "⟪Genio⟫"


def test_o_leitor_vendorizado_nao_sombreia_o_tests_do_projeto():
    """`pip install spylls` publica um `tests/` solto no site-packages e derruba a coleta; o leitor vendorizado
    não pode trazer esse pacote nem entrar antes dos caminhos do ambiente."""
    leitor = RAIZ / "dados" / "dicionarios" / "_leitor"
    if not leitor.exists():
        pytest.skip("leitor ausente")
    assert not (leitor / "tests").exists()
    import importlib.util
    spec = importlib.util.find_spec("tests")
    assert spec is None or str(leitor) not in str(spec.submodule_search_locations)
