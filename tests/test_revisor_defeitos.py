"""`scripts/revisor_defeitos.py`: zero rede, zero LLM.

O que se prova:
1. o parser lê bullets e condições do documento de leitura, tira os marcadores e ignora condição riscada;
2. a citação do revisor só vale se estiver literalmente no trecho;
3. resposta sem avaliação de algum trecho é recusada (não vira "sem defeito" em silêncio);
4. a regra mecânica só olha "Talvez evite" e não confunde "não tolera" com tolerância;
5. o intervalo de Wilson e o critério de aceite (recall >= 0,80 E precisão >= 0,50);
6. a divisão calibração/validação é por filme e reprodutível pela semente.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(RAIZ / "src"), str(RAIZ / "scripts")]

import revisor_defeitos as R  # noqa: E402

DOC = """# Leitura

## Filme X (2000)  ·  `filme-x`

**Negativas**

- **Ritmo ⟪lentto⟫** — A **⟦maioria⟧** acha lento.
- ⚠ **Humor** — agrada a **⟦parte do público⟧**.
  ⚠ **QUANTIDADE RESIDUAL** (…)

### Condições

**Vale a pena se você…**

- gosta de ritmo lento  `[POS-A · muitos]`

**Talvez evite se você…**

- aceita um final fraco  `[NEG-A · alguns]`  ← **REGERADA**

**Condições retiradas (não vão ao ar; só para você saber o que saiu)**

- ~~se fascina por estatística~~  `[POS-C · Vale a pena se você…]` — tema no eixo `livre`

---
"""


def test_parser_le_bullets_e_condicoes_sem_marcadores_e_sem_riscadas():
    t = R.trechos_do_documento(DOC, "api", "doc.md")
    assert [x["localizacao"] for x in t] == ["negativas:0", "negativas:1", "vale_a_pena:POS-A", "talvez_evite:NEG-A"]
    assert t[0]["tema"] == "Ritmo lentto" and t[0]["texto"] == "A maioria acha lento."
    assert t[1]["texto"] == "agrada a parte do público."
    assert t[3]["texto"] == "aceita um final fraco"
    assert all(x["unidade"] == "api/filme-x" for x in t)


def test_citacao_so_vale_se_estiver_no_trecho():
    x = dict(tema="Ritmo", texto="O desfecho do elfo é doloroso.")
    assert R.citacao_confere("desfecho do  ELFO", x)
    assert R.citacao_confere("O desfecho… doloroso", x)
    assert not R.citacao_confere("a morte do elfo", x)
    assert not R.citacao_confere("", x)


def test_resposta_sem_algum_trecho_e_recusada():
    tr = [dict(id="u#a", tema=None, texto="aceita x"), dict(id="u#b", tema=None, texto="y")]
    aval, _ = R.interpretar(json.dumps({"avaliacoes": [
        {"n": 1, "defeitos": [{"tipo": "condicao_invertida", "citacao": "aceita"}]}, {"n": 2, "defeitos": []}]}), tr)
    assert aval["u#a"][0]["confere"] and aval["u#b"] == []
    with pytest.raises(ValueError, match="sem avaliação"):
        R.interpretar(json.dumps({"avaliacoes": [{"n": 1, "defeitos": []}]}), tr)


def test_regra_mecanica_so_em_talvez_evite_e_sem_confundir_negacao():
    regra = {"negacoes_que_anulam": [r"\bnão (aceita|tolera)\b"], "padroes": [r"\baceita\b", r"\btolera\b"]}
    c = lambda loc, txt: dict(tipo_trecho="condicao", localizacao=loc, texto=txt)  # noqa: E731
    assert R.invertida_mecanica(c("talvez_evite:NEG-A", "tolera um final fraco"), regra) == "tolera"
    assert R.invertida_mecanica(c("talvez_evite:NEG-A", "não tolera personagens artificiais"), regra) is None
    assert R.invertida_mecanica(c("vale_a_pena:POS-A", "tolera um ritmo lento"), regra) is None


def test_wilson_e_criterio_de_aceite():
    assert R.wilson(0, 0) is None
    lo, hi = R.wilson(2, 2)
    assert lo < 0.5 and hi == 1.0                         # n pequeno: IC largo mesmo com 2/2
    g = [dict(id=str(i), defeito=["spoiler"] if i < 5 else ["nenhum"]) for i in range(10)]
    m = R.metricas_tipo(g, {str(i): ({"spoiler"} if i < 4 or i in (6, 7, 8, 9) else set()) for i in range(10)}, "spoiler")
    assert m["recall"] == 0.8 and m["precisao"] == 0.5 and m["passa"]
    m = R.metricas_tipo(g, {str(i): ({"spoiler"} if i < 3 else set()) for i in range(10)}, "spoiler")
    assert m["recall"] == 0.6 and not m["passa"]


def test_divisao_por_filme_reprodutivel():
    f = [f"f{i}" for i in range(30)] * 2
    a, b = R.divisao(f), R.divisao(list(reversed(f)))
    assert a == b and len(a["validacao"]) == 9 and not set(a["validacao"]) & set(a["calibracao"])
