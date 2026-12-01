"""Validadores de ESCRITA do texto em português (nenhum edita texto).

(a) **Script não latino** — REPROVA. Qualquer letra que não seja latina (CJK, cirílico, árabe, hebraico, grego,
    devanágari, hangul…) em campo em português (`tema`, `exemplo_parafraseado`, `observacao_geral`, texto de
    condição) reprova o bucket ou a condição. Caso real: `1917`, medianas, "George MacKay e 裘德·洛".
(b) **Ortografia** — NÃO reprova: devolve as palavras desconhecidas pelo dicionário pt-BR para o documento de
    leitura destacá-las. Palavra que está no bruto/ficha do filme (nome próprio, título) não é sinalizada.
    O dicionário é injetado (`corretor`): a função `palavras_desconhecidas` não conhece nenhum arquivo.
"""
from __future__ import annotations

import re
import unicodedata
from typing import Callable, Iterable, Iterator

# `ª` e `º` são letras (Lo) sem nome LATIN, mas são português ("1ª", "2º")
_PERMITIDAS = frozenset("ªº")
LADOS_CONDICAO = ("vale_a_pena", "talvez_evite")
CAMPOS_BUCKET = ("tema", "exemplo_parafraseado")


def letras_nao_latinas(texto: str) -> list[str]:
    """As letras de `texto` que não são latinas, na ordem em que aparecem (com repetição)."""
    return [c for c in texto or "" if c.isalpha() and c not in _PERMITIDAS
            and not unicodedata.name(c, "").startswith("LATIN")]


def bloco_unicode(c: str) -> str:
    """Primeira palavra do nome Unicode (CJK, CYRILLIC, ARABIC, HANGUL, GREEK…), só para o relatório."""
    return unicodedata.name(c, "?").split()[0]


def textos_do_documento(doc: dict) -> Iterator[tuple[str, str, str]]:
    """`(local, campo, texto)` de todo campo em português que chega ao leitor ou ao revisor."""
    for b in doc.get("buckets") or []:
        nome = b.get("bucket") or "?"
        if b.get("observacao_geral"):
            yield nome, "observacao_geral", b["observacao_geral"]
        for t in b.get("temas") or []:
            for campo in CAMPOS_BUCKET:
                if t.get(campo):
                    yield nome, campo, t[campo]
    cond = doc.get("condicoes") or {}
    for lado in LADOS_CONDICAO:
        for c in cond.get(lado) or []:
            if c.get("texto"):
                yield lado, "condicao:" + str(c.get("tema_origem")), c["texto"]


def validar_script(doc: dict) -> list[dict]:
    """Ocorrências de letra não latina. Lista vazia = passa. Cada item diz onde, em qual campo e quais letras."""
    out = []
    for local, campo, texto in textos_do_documento(doc):
        letras = letras_nao_latinas(texto)
        if letras:
            out.append({"local": local, "campo": campo, "letras": sorted(set(letras)),
                        "blocos": sorted({bloco_unicode(c) for c in letras}), "trecho": texto[:160]})
    return out


def buckets_reprovados(ocorrencias: Iterable[dict]) -> set[str]:
    """Nomes de bucket reprovados (as condições reprovam a si mesmas, não um bucket)."""
    return {o["local"] for o in ocorrencias if o["local"] not in LADOS_CONDICAO}


# ----------------------------------------------------------------------------------------------- ortografia

_PALAVRA = re.compile(r"[^\W\d_]+(?:[-'’][^\W\d_]+)*", re.UNICODE)


def palavras(texto: str) -> list[str]:
    return _PALAVRA.findall(texto or "")


def vocabulario_do_filme(*fontes: str) -> set[str]:
    """Palavras (sem caixa) de títulos, nomes e termos que o bruto/ficha do filme traz: não são sinalizadas."""
    v: set[str] = set()
    for f in fontes:
        v.update(p.casefold() for p in palavras(f))
    return v


def palavras_desconhecidas(texto: str, corretor: Callable[[str], bool], conhecidas: set[str] = frozenset(),
                           min_letras: int = 3) -> list[str]:
    """Palavras de `texto` que `corretor(palavra)` recusa, sem repetição, na ordem de aparição.

    `corretor` devolve True para palavra correta. Fora da checagem: palavras curtas (< `min_letras`), as que têm
    letra não latina (cobertas por `validar_script`) e as de `conhecidas` (nome próprio do filme)."""
    vistas: set[str] = set()
    out = []
    for p in palavras(texto):
        k = p.casefold()
        if len(p) < min_letras or k in vistas or k in conhecidas or letras_nao_latinas(p):
            continue
        vistas.add(k)
        if not corretor(p) and not corretor(p.lower()) and not corretor(p.capitalize()):
            out.append(p)
    return out


# ----------------------------------------------------------------------------------------------- dicionário pt-BR

DIR_DICIONARIOS = None  # preenchido na primeira chamada (evita importar `Path` só para isto)
DICIONARIO_PT_BR = "dados/dicionarios/pt_BR"          # .aff e .dic
# Origem registrada (MEDIDO em 2026-12-01): LibreOffice/dictionaries, pt_BR/pt_BR.{aff,dic}, último commit que
# toca os dois arquivos; o leitor é `spylls` (Hunspell em Python puro).
DICIONARIO_ORIGEM = {
    "projeto": "VERO (pt-BR, LibreOffice/dictionaries)",
    "commit": "5cf23af85b47be6e398add826da1a02175be4238", "data": "2021-11-12",
    "aff_sha256": "21d8ad2a769a60e17e2b5ea4ef11d4d593a58b9e2a82d642ef82d6a4c5523865",
    "dic_sha256": "a38bfb26b68ece2834e79fe83e48d5792652970ace12db89d1b9674bf9933183",
    "licenca": "LGPLv3 / MPL",
    # O leitor está VENDORIZADO em `dados/dicionarios/_leitor` (MPL 2.0): `pip install spylls` publica um pacote
    # `tests` solto na raiz do site-packages, que passa a sombrear o `tests/` do projeto (`from tests.… import`) e
    # derruba a coleta da suíte. Sem o pacote `tests` e sem os dicionários de exemplo que ele traz.
    "leitor": "spylls 0.1.7 (vendorizado, MPL 2.0)",
}

# Vocabulário do PRÓPRIO produto que o dicionário não tem (estrangeirismos que o pipeline usa de propósito).
# Lista curta e fechada: palavra nova aqui é decisão, não conveniência.
TERMOS_DO_PRODUTO = frozenset({"reviews", "review", "remake", "remakes", "cgi", "spoiler", "spoilers", "thriller",
                               "blockbuster", "streaming", "cult", "slasher", "gore", "sci-fi", "feel-good",
                               "plot", "twist", "twists", "hype", "score"})


def info_dicionario() -> dict:
    """Qual dicionário e qual leitor (versão) rodaram: vai para o relatório."""
    return dict(DICIONARIO_ORIGEM)


def corretor_pt_br(raiz=None) -> Callable[[str], bool]:
    """`corretor(palavra) -> bool` sobre o hunspell pt-BR de `dados/dicionarios/`. Levanta se o arquivo não bate com o
    sha256 registrado (dicionário trocado em silêncio mudaria o que é "desconhecido")."""
    import hashlib
    import sys
    from pathlib import Path
    raiz = Path(raiz) if raiz else Path(__file__).resolve().parents[2]
    leitor = str(Path(__file__).resolve().parents[2] / "dados" / "dicionarios" / "_leitor")
    if leitor not in sys.path:
        sys.path.append(leitor)                    # no FIM: nunca sombreia nada do ambiente
    from spylls.hunspell import Dictionary
    base = raiz / DICIONARIO_PT_BR
    for ext, chave in ((".aff", "aff_sha256"), (".dic", "dic_sha256")):
        h = hashlib.sha256(base.with_suffix(ext).read_bytes()).hexdigest()
        if h != DICIONARIO_ORIGEM[chave]:
            raise ValueError(f"{base.with_suffix(ext).name}: sha256 diverge do registrado ({h[:12]}…)")
    d = Dictionary.from_files(str(base))
    return lambda p: bool(d.lookup(p))


def conhecidas_do_filme(ficha: dict | None, textos_do_bruto: Iterable[str] = ()) -> set[str]:
    """Palavras que o filme traz e que não são erro: tudo da ficha (título, diretor, sinopse, gêneros) e, do bruto, as
    palavras com INICIAL MAIÚSCULA que não abrem frase (nomes de pessoas, personagens, lugares, títulos). O resto do
    bruto NÃO entra: erro de digitação de reviewer não pode absolver erro do modelo."""
    f = ficha or {}
    v = vocabulario_do_filme(f.get("titulo") or "", f.get("diretor") or "", f.get("sinopse_oficial") or "",
                             *(f.get("generos") or []))
    for t in textos_do_bruto:
        for m in _PALAVRA.finditer(t or ""):
            ini = m.start()
            if not m.group(0)[0].isupper():
                continue
            antes = (t[:ini]).rstrip()
            if not antes or antes[-1] in ".!?…\n:\"“”(":
                continue                                    # abre frase: a maiúscula não prova nome próprio
            v.add(m.group(0).casefold())
    return v


def validar_ortografia(doc: dict, corretor: Callable[[str], bool], conhecidas: set[str] = frozenset()) -> list[dict]:
    """Palavras desconhecidas por campo (NUNCA reprova): `[{local, campo, palavras}]`."""
    permitidas = set(conhecidas) | TERMOS_DO_PRODUTO
    out = []
    for local, campo, texto in textos_do_documento(doc):
        # sigla (PTSD, CGI, KKK, LGBTQ+) não é palavra de dicionário
        sem_sigla = " ".join(p for p in palavras(texto) if not (len(p) > 1 and p.isupper()))
        ps = palavras_desconhecidas(sem_sigla, corretor, permitidas)
        if ps:
            out.append({"local": local, "campo": campo, "palavras": ps})
    return out
