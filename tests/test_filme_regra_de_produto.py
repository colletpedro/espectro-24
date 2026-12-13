"""[rodada página do filme] A REGRA DE PRODUTO da página do filme não mudou.

A rodada mudou a FORMA da página (topo, veredito, tipografia, galeria,
"na mesma coleção"); as decisões de produto ficam: a ordem dos grupos por
peso, a abertura e o fechamento do Mixed, o layout de 2 ou 3 colunas, 6
bullets por grupo, a ordem e a quantidade das condições, o peso do meio.

O `filme.js` REAL roda, filme a filme, contra um DOM mínimo
(`tests/_filme_harness.js`, o projeto não tem runner de JS com DOM), e o
resultado é comparado com o snapshot `snapshots/filme_regra_de_produto_antes.json`,
tirado do `filme.js` DE ANTES da rodada. Um filme cujo INPUT (share_real,
ordem_colunas, nº de temas e de condições) mudou desde o snapshot — um
republish — sai da comparação: o que se trava é a regra, não os dados.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
JS = RAIZ / "frontend" / "js"
FILME_JS = JS / "filme.js"
HARNESS = RAIZ / "tests" / "_filme_harness.js"
SNAPSHOT = RAIZ / "tests" / "snapshots" / "filme_regra_de_produto_antes.json"
DATA = RAIZ / "frontend" / "data"

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="sem node")

# a regra de cada coluna de condição → grupo → faixa de notas
FAIXA = {"negativas": "0,5 a 2", "medianas": "2,5 a 3", "positivas": "3,5 a 5"}


def _rodar(env=None, *args):
    e = dict(os.environ)
    e.update(env or {})
    r = subprocess.run(["node", str(HARNESS), str(FILME_JS), *args],
                       capture_output=True, text=True, timeout=300, env=e)
    assert r.returncode == 0, r.stderr[-2000:]
    return json.loads(r.stdout)


@pytest.fixture(scope="module")
def padrao():
    return _rodar()


@pytest.fixture(scope="module")
def estatico():
    return _rodar({"HARNESS_TOPO": "estatico"})


def _sem_comentarios(fonte):
    fonte = re.sub(r"/\*.*?\*/", "", fonte, flags=re.S)
    return re.sub(r"//.*", "", fonte)


# --- 1. a regra de produto, antes e depois -------------------------------

CAMPOS_DA_REGRA = ("colunas", "layout", "meio", "bullets", "condicoes", "peso_meio")


def test_a_regra_de_produto_e_identica_antes_e_depois_nos_filmes(padrao):
    antes = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    comparados = 0
    for slug, a in antes.items():
        d = padrao.get(slug)
        assert d is not None, f"{slug} sumiu do data.js"
        assert "erro" not in d, f"{slug}: {d.get('erro', '')[:300]}"
        if a["entrada"] != d["entrada"]:
            continue                      # republish: o input mudou
        comparados += 1
        for campo in CAMPOS_DA_REGRA:
            assert a[campo] == d[campo], f"{slug}: `{campo}` mudou\n{a[campo]}\n{d[campo]}"
    # trava contra trap vazio: se quase tudo foi "republicado", o teste não vigia nada
    assert comparados >= 90, comparados


def test_o_snapshot_cobre_o_catalogo_inteiro():
    antes = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    assert len(antes) >= 99
    assert any(v["layout"] == "3" for v in antes.values())          # meio dominante
    assert any(v["meio"] for v in antes.values())                   # meio recolhido
    assert any(not v["condicoes"] for v in antes.values())          # sem condições


# --- 2. nada de ★, nada de pesquisa ---------------------------------------

def test_nao_ha_estrela_na_pagina_do_filme(padrao):
    codigo = _sem_comentarios(FILME_JS.read_text(encoding="utf-8"))
    assert "★" not in codigo
    assert "★" not in (RAIZ / "frontend" / "filme.html").read_text(encoding="utf-8")
    for slug, d in padrao.items():
        assert "★" not in d["texto_da_pagina"], slug
        assert all(t.startswith("notas ") for t in d["faixas_de_notas"]), slug


def test_a_pesquisa_ab_saiu_do_html_e_do_filme_js():
    html = (RAIZ / "frontend" / "filme.html").read_text(encoding="utf-8")
    assert "survey" not in html.lower()
    assert "mountSurvey" not in FILME_JS.read_text(encoding="utf-8")
    assert (JS / "survey.js").exists()      # o arquivo pode ficar, sem uso


def test_a_nota_das_aspas_removidas_nao_e_exibida(padrao):
    assert "aspas de citação removidas" not in _sem_comentarios(
        FILME_JS.read_text(encoding="utf-8"))
    assert not any("aspas de citação" in d["texto_da_pagina"] for d in padrao.values())


# --- 3. ?topo=estatico: a mesma página, só o topo muda ----------------------

def test_topo_estatico_e_padrao_so_diferem_no_topo(padrao, estatico):
    assert set(padrao) == set(estatico)
    for slug, p in padrao.items():
        e = estatico[slug]
        if p["topo"] == "solido":
            # sem still nenhum (`teste-degradado`): as duas variantes caem no
            # topo sólido, e a página é a mesma
            assert e["topo"] == "solido", slug
        else:
            assert p["topo"] == "faixa" and e["topo"] == "manchete", slug
        p2 = {k: v for k, v in p.items() if k != "topo"}
        e2 = {k: v for k, v in e.items() if k != "topo"}
        assert p2 == e2, f"{slug}: o resto da página mudou com ?topo=estatico"


# --- 4. o logo e o título na linha: reutilizados, não duplicados -------------

def test_a_regra_do_logo_e_tituloNaLinha_moram_so_no_componente_compartilhado():
    cartoes = _sem_comentarios((JS / "cartoes.js").read_text(encoding="utf-8"))
    filme = _sem_comentarios(FILME_JS.read_text(encoding="utf-8"))
    inicio = _sem_comentarios((JS / "inicio.js").read_text(encoding="utf-8"))
    assert cartoes.count("S.modoDoLogo(") == 1 and cartoes.count("S.tituloNaLinha(") == 1
    for fonte in (filme, inicio):
        for duplicata in ("modoDoLogo", "tituloNaLinha", "is-branco", "logo_branco"):
            assert duplicata not in fonte, duplicata
    # e a página do filme usa o mesmo componente da manchete da home
    assert "C.montarManchete(" in filme and "C.montarManchete(" in inicio


# --- 5. as condições: o grupo de cada coluna vem da ORIGEM nos dados --------

def test_o_rotulo_da_coluna_de_condicao_vem_do_bucket_de_origem(padrao):
    vistos = 0
    for slug, d in padrao.items():
        dados = json.loads((DATA / f"{slug}.json").read_text(encoding="utf-8"))
        c = dados.get("condicoes")
        if not c:
            assert d["rotulos"] == [], slug
            continue
        # as colunas saem na ordem de `ordem_colunas`
        ordem = [l for l in c["ordem_colunas"] if c.get(l)]
        assert [r["lado"] for r in d["rotulos"]] == ["pos" if l == "vale_a_pena" else "neg" for l in ordem], slug
        for lado, r in zip(ordem, d["rotulos"]):
            origens = {x["bucket_origem"] for x in c[lado]}
            assert len(origens) == 1, (slug, lado, origens)
            grupo = origens.pop()
            assert r["grupo"] == grupo, slug
            assert r["texto"].startswith(c["peso"][lado]["peso_texto"] + " · quem deu de " + FAIXA[grupo]), (slug, r["texto"])
            vistos += 1
    assert vistos >= 190


def test_o_rotulo_segue_a_origem_e_nao_o_lado_nem_a_ordem():
    """Caso sintético: as condições de `vale_a_pena` passam a ter origem no
    MEIO e a `ordem_colunas` se inverte. O rótulo acompanha a origem."""
    patch = {"slug": "arrival-2016", "lado": "vale_a_pena", "bucket": "medianas",
             "ordem": ["talvez_evite", "vale_a_pena"]}
    d = _rodar({"HARNESS_PATCH": json.dumps(patch)}, "arrival-2016")["arrival-2016"]
    assert [r["lado"] for r in d["rotulos"]] == ["neg", "pos"]
    assert d["rotulos"][0]["grupo"] == "negativas"
    assert d["rotulos"][0]["texto"].endswith("quem deu de 0,5 a 2")
    assert d["rotulos"][1]["grupo"] == "medianas"
    assert d["rotulos"][1]["texto"].endswith("quem deu de 2,5 a 3")


# --- 6. veredito: a linha fina --------------------------------------------

def test_sem_veredito_a_linha_e_a_justificativa_da_home_e_woman_of_fire_mantem_o_aviso(padrao):
    sem = 0
    for slug, d in padrao.items():
        v = d["veredito"]
        dados = json.loads((DATA / f"{slug}.json").read_text(encoding="utf-8"))
        if v and v["classe"].startswith("verdict-absent"):
            # estado sem contraste: o aviso atual, no mesmo lugar
            assert v["texto"].startswith("A amostra analisada deste filme é pequena demais"), slug
            assert slug in ("woman-of-fire", "the-hangover", "teste-degradado"), slug  # the-hangover: 2026-12-13, aval do dono
        elif dados.get("veredito"):
            assert v["origem"] == "veredito"
            assert v["texto"] == dados["veredito"]["texto"], slug
        elif v:
            assert v["origem"] == "justificativa", slug
            assert "HATERS, MIXED e FANS" in v["texto"], slug
            assert "faz aniversário" not in v["texto"]      # sem data: só conteúdo
            sem += 1
    assert sem >= 10


# --- 7. na mesma coleção -------------------------------------------------------

@pytest.fixture(scope="module")
def colecoes():
    return _rodar({"HARNESS_COLECOES": "1"})


def test_na_mesma_colecao_regra_determinismo_exclusao_e_fallback(padrao, colecoes):
    ordem = colecoes["ordem"]
    excluidos = set(colecoes["excluidos"])
    recem = set(colecoes["recem"])
    de_colecao = fallback = 0
    for slug, d in padrao.items():
        c = d["colecao"]
        assert c is not None, slug
        assert slug not in c["slugs"], f"{slug}: o próprio filme apareceu"
        assert not (set(c["slugs"]) & excluidos), slug
        assert len(set(c["slugs"])) == len(c["slugs"]) == 3, slug
        esperada = next((x for x in ordem
                         if len(x["slugs"]) >= 4 and slug in x["slugs"]), None)
        if esperada:
            de_colecao += 1
            assert c["origem"] == "colecao" and c["chave"] == esperada["chave"], slug
            assert set(c["slugs"]) <= set(esperada["slugs"]), slug
            assert c["href"] == "filmes/?colecao=" + esperada["chave"].replace(":", "%3A"), slug
        else:
            fallback += 1
            assert c["origem"] == "recem" and set(c["slugs"]) <= recem, slug
            assert c["href"].startswith("filmes/?desde="), slug
    assert de_colecao > 50 and fallback >= 1


def test_na_mesma_colecao_e_deterministica(padrao):
    outra = _rodar()
    assert {k: v["colecao"] for k, v in padrao.items()} == {k: v["colecao"] for k, v in outra.items()}


def test_o_titulo_da_secao_e_o_titulo_da_colecao(padrao):
    import re as _re
    texto = (JS / "textos_home.js").read_text(encoding="utf-8")
    for slug, d in padrao.items():
        c = d["colecao"]
        if c["origem"] == "colecao":
            assert f'"{c["chave"]}": "{c["titulo"]}"' in texto or f'{c["chave"]}: "{c["titulo"]}"' in texto \
                or f'"home.prateleira.{c["chave"]}": "{c["titulo"]}"' in texto, slug  # [i18n] dicionário pt


# --- 8. a galeria e a linha de metadado -------------------------------------

def test_a_galeria_tem_ate_4_stills_em_todas_as_larguras(padrao):
    assert max(d["galeria"] for d in padrao.values()) == 4
    assert padrao["woman-of-fire"]["galeria"] == 3       # só tem 3 stills
    assert padrao["teste-degradado"]["galeria"] == 0     # sem imagem: sem seção
    assert "fp-galeria" not in padrao["teste-degradado"]["secoes"]


def test_a_ordem_das_secoes_da_pagina(padrao):
    d = padrao["arrival-2016"]
    assert d["secoes"] == ["verdict", "proportion", "grupos", "decide",
                           "disclosure", "fp-galeria", "fp-colecao"]


def test_a_linha_de_metadado_do_topo_diretor_paises_ano_generos_duracao():
    r = subprocess.run(["node", "-e", """
        const T = require(%s);
        const f = {titulo: 'A Chegada', diretor: 'Denis Villeneuve', paises: ['US', 'CA', 'FR'],
                   ano: 2016, generos: ['Drama', 'Ficção científica', 'Mistério']};
        const sem = T.partesDaFicha(f, 116, false).map(p => p.tipo + '=' + p.texto);
        const com = T.partesDaFicha(f, 116, true).map(p => p.tipo);
        const nada = T.partesDaFicha({ano: 2000}, null, false).map(p => p.tipo);
        console.log(JSON.stringify({sem, com, nada}));
    """ % json.dumps(str(JS / "textos_home.js"))], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    o = json.loads(r.stdout)
    assert [x.split("=")[0] for x in o["sem"]] == ["diretor", "paises", "ano", "generos", "duracao"]
    assert o["sem"][2] == "ano=2016" and o["sem"][4] == "duracao=116 min"
    assert o["sem"][3] == "generos=Drama, Ficção científica"          # até 2
    assert o["com"][0] == "titulo"
    assert o["nada"] == ["ano"]


# --- 9. uma margem esquerda só -------------------------------------------------

def test_os_blocos_de_texto_compartilham_a_mesma_regra_de_coluna():
    """Todo bloco que não é imagem começa na margem esquerda da coluna de
    `--larg-dados`: a regra é UMA (um seletor agrupado, `--col-esq`), e a
    prosa só estreita o bloco, sem recentralizar."""
    css = re.sub(r"/\*.*?\*/", "", (RAIZ / "frontend" / "css" / "styles.css").read_text(encoding="utf-8"), flags=re.S)
    m = re.search(r"((?:\.pagina-filme [^{,]+,\s*)+\.pagina-filme \.disclosure--narrativa)\s*\{([^}]*)\}", css)
    assert m, "a regra de coluna única sumiu"
    seletores = {x.strip() for x in m.group(1).split(",")}
    assert seletores == {".pagina-filme .verdict", ".pagina-filme .verdict-absent",
                         ".pagina-filme .proportion", ".pagina-filme .grupos",
                         ".pagina-filme .decide", ".pagina-filme .disclosure--narrativa"}
    assert "max-width: var(--larg-dados)" in m.group(2)
    assert "margin-left: var(--col-esq)" in m.group(2)
    assert "--col-esq: max(0px, calc((100% - var(--larg-dados)) / 2))" in css
    # o topo usa a mesma `--col-esq` (com o piso do gutter)
    assert css.count("max(20px, var(--col-esq))") >= 2
    # nada recentraliza esses blocos depois
    for sel in (".verdict", ".proportion", ".grupos", ".decide", ".disclosure--narrativa"):
        for corpo in re.findall(r"\.pagina-filme " + re.escape(sel) + r"\s*\{([^}]*)\}", css):
            assert "margin-left: auto" not in corpo and not re.search(r"margin:\s*[^;]*auto", corpo), sel
    # a prosa: 68ch, alinhada à esquerda
    assert re.search(r"\.disclosure--narrativa \{ max-width: var\(--larg-prosa\); \}", css)


# --- 10. destaque discreto de grupo pequeno (?pct=) -----------------------------------

def _pct(variante, patch=None, slug="top-gun-maverick"):
    env = {"HARNESS_PCT": variante}
    if patch:
        env["HARNESS_PATCH"] = json.dumps({"slug": slug, **patch})
    return _rodar(env, slug)[slug]


def test_o_N_de_1_em_cada_N_e_calculado_certo():
    for share, esperado in ((4, "cerca de 1 em cada 25"), (3.2, "cerca de 1 em cada 31"),
                            (5, "cerca de 1 em cada 20"), (1, "cerca de 1 em cada 100"),
                            (0.6, "menos de 1 em cada 100"), (0, "menos de 1 em cada 100")):
        d = _pct("frase", {"share": {"negativas": share}})
        g = next(x for x in d["pesos_grupo"] if x["g"] == "negativas")
        assert g["extra"] == " · " + esperado, (share, g)


def test_a_frase_so_aparece_abaixo_do_limiar_e_para_qualquer_grupo():
    base = _pct("frase")
    for g in base["pesos_grupo"]:
        assert (g["extra"] is not None) == (g["g"] == "negativas"), g      # 4% → sim; 14% e 82% → não
    # o limiar é inclusivo (<= 5) e vale para FANS e MIXED, não só HATERS
    d = _pct("frase", {"share": {"positivas": 3, "negativas": 6, "medianas": 5}})
    por = {g["g"]: g for g in d["pesos_grupo"]}
    assert por["positivas"]["extra"] == " · cerca de 1 em cada 33"
    assert por["medianas"]["extra"] == " · cerca de 1 em cada 20"
    assert por["negativas"]["extra"] is None                                # 6% > limiar
    # a coluna de "Para decidir" segue o mesmo peso
    d = _pct("frase", {"peso_pct": {"vale_a_pena": 2}})
    pos = next(c for c, r in zip(d["pesos_coluna"], d["rotulos"]) if r["lado"] == "pos")
    assert pos["extra"] == " · cerca de 1 em cada 50"
    assert pos["texto"].startswith("~2% das notas · cerca de 1 em cada 50 · quem deu de 3,5 a 5")


def test_a_barra_aparece_em_todos_os_grupos_com_largura_proporcional():
    d = _pct("barra")
    assert len(d["pesos_grupo"]) == 3
    for g in d["pesos_grupo"]:
        assert g["barra"], g
        pct = int(re.search(r"~(\d+)%", g["texto"]).group(1))
        assert g["barra"]["largura"] == f"{pct}%", g
        assert g["barra"]["aria"] == f"cerca de {pct}% das notas"
        assert g["barra"]["g"] == g["g"]
    for c in d["pesos_coluna"]:
        assert c["barra"] and c["barra"]["largura"].endswith("%")
    assert not any(g["extra"] for g in d["pesos_grupo"])        # barra não traz a frase


def test_pct_nenhum_e_a_pagina_de_antes():
    d = _pct("nenhum")
    assert all(g["extra"] is None and g["barra"] is None for g in d["pesos_grupo"])
    assert all(c is None or (c["extra"] is None and c["barra"] is None) for c in d["pesos_coluna"])


def test_pct_nao_muda_a_regra_de_produto(padrao):
    for variante in ("frase", "barra"):
        outra = _rodar({"HARNESS_PCT": variante})
        for slug, p in padrao.items():
            for campo in CAMPOS_DA_REGRA + ("secoes", "topo"):
                assert p[campo] == outra[slug][campo], (variante, slug, campo)


def test_a_frase_nova_nao_tem_vocabulario_proibido():
    import importlib.util
    spec = importlib.util.spec_from_file_location("t_home", RAIZ / "tests" / "test_home_nova.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    for share in (0, 0.6, 1, 2, 3.2, 4, 5):
        d = _pct("frase", {"share": {"negativas": share}})
        frase = next(g for g in d["pesos_grupo"] if g["g"] == "negativas")["extra"]
        assert not mod._proibidos_em(frase.replace("·", "")), (share, frase)


def test_o_trilho_da_barra_tem_contraste_minimo_de_1_5_contra_o_fundo():
    css = (RAIZ / "frontend" / "css" / "styles.css").read_text(encoding="utf-8")
    trilho = re.search(r"--trilho-pct:\s*(#[0-9a-fA-F]{6})", css).group(1)

    def lum(h):
        c = [int(h.lstrip("#")[i:i + 2], 16) / 255 for i in (0, 2, 4)]
        c = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
        return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]
    a, b = lum(trilho), lum("#0b0c10")
    assert (a + 0.05) / (b + 0.05) >= 1.5
    assert "width: 48px" in css and "border-radius: 0" in css


def test_pct_e_constante_unica_e_padrao_barra(padrao):
    js = FILME_JS.read_text(encoding="utf-8")
    assert "var LIMIAR_PCT_PEQUENO = 5;" in js
    assert len(re.findall(r'var PCT_PADRAO = "[a-z]+";', js)) == 1
    assert 'var PCT_PADRAO = "barra";' in js
    # sem parâmetro, todo grupo tem a barra
    for g in padrao["top-gun-maverick"]["pesos_grupo"]:
        assert g["barra"], g


def test_a_linha_do_peso_do_grupo_nunca_quebra_por_dentro():
    """A barra e o número são uma peça só (nowrap); a linha desce inteira,
    alinhada à esquerda, quando não cabe, e só vai para a direita quando o
    grupo tem largura para isso (container query)."""
    css = re.sub(r"/\*.*?\*/", "", (RAIZ / "frontend" / "css" / "styles.css").read_text(encoding="utf-8"), flags=re.S)
    assert re.search(r"\.pagina-filme \.group \{ container-type: inline-size; \}", css)
    corpos = re.findall(r"\.pagina-filme \.group__share \{([^}]*)\}", css)
    assert any("white-space: nowrap" in c and "margin-left: 0" in c for c in corpos)
    assert re.search(r"@container \(min-width: 380px\) \{\s*\.pagina-filme \.group__share \{ margin-left: auto; \}", css)


# --- 9. INGLÊS: as regras de produto valem nos dois idiomas ---------------
# [i18n] Roda o filme.js REAL com `?lang=en`. Conteúdo gerado (narrativa,
# temas, condições, veredito) continua em português, sob um aviso visível.

@pytest.fixture(scope="module")
def ingles():
    return _rodar({"HARNESS_LANG": "en"})


def _txt_en(d):
    return d["texto_da_pagina"]


def test_en_a_pagina_renderiza_sem_erro_e_com_aviso_de_analise_em_pt(ingles):
    assert ingles
    for slug, d in ingles.items():
        assert "erro" not in d, f"{slug}: {d.get('erro', '')[:300]}"
        assert "This analysis is currently available in Portuguese only." in _txt_en(d), slug
        assert d["secoes"][0].startswith("disclaimer"), slug


def test_en_a_regra_estrutural_e_a_mesma_do_pt(padrao, ingles):
    for slug, p in padrao.items():
        e = ingles[slug]
        for campo in CAMPOS_DA_REGRA:
            if campo == "meio":   # o resumo ("~X% ficaram…") muda de idioma
                assert e["meio"] is None or e["meio"]["aberto"] == p["meio"]["aberto"], slug
            elif campo != "peso_meio":  # idem: texto do peso do meio
                assert e[campo] == p[campo], f"{slug}: {campo}"


def test_en_rotulos_de_secao_e_de_grupo_em_ingles(ingles):
    for slug, d in ingles.items():
        t = _txt_en(d)
        assert "RECEPTION" in t and "WHAT EACH GROUP SAYS" in t, slug
        for pt in ("RECEPÇÃO", "O QUE CADA GRUPO DIZ", "Aprofundar", "Ler a análise"):
            assert pt not in t, f"{slug}: {pt} vazou em inglês"
        for g in d["pesos_grupo"]:
            if g["texto"] is None:
                continue
            assert re.search(r"~\d+% of ratings", g["texto"]), (slug, g)
        for r in d["rotulos"]:
            if r["texto"]:
                assert "das notas" not in r["texto"], (slug, r)


def test_en_condicoes_com_abertura_em_ingles(ingles):
    achou = 0
    for slug, d in ingles.items():
        t = _txt_en(d)
        if d["condicoes"]:
            achou += 1
            assert ("Worth it if you…" in t) or ("Maybe skip it if you…" in t), slug
            assert "Vale a pena se você" not in t and "Talvez evite se você" not in t, slug
    assert achou


def test_en_faixas_de_notas_com_ponto_decimal(ingles):
    vistos = set()
    for d in ingles.values():
        vistos.update(d["faixas_de_notas"])
    assert vistos and vistos <= {"ratings 0.5 to 2", "ratings 2.5 to 3", "ratings 3.5 to 5"}, vistos


def test_en_nenhuma_nota_agregada_nem_porcentagem_solta(ingles):
    # o "N%" da UI vem sempre como "~N%"; sem estrela nem nota média agregada
    for slug, d in ingles.items():
        t = _txt_en(d)
        for m in re.finditer(r"(?<![~\d.])\d+%", t):
            pytest.fail(f"{slug}: porcentagem solta {m.group(0)!r}")
        assert "★" not in t and not re.search(r"average (rating|score)", t, re.I), slug


def test_en_modo_degradado_continua_visivel_em_ingles():
    patch = json.dumps({"slug": "12-angry-men",
                        "modo": {"negativas": "reduzido", "positivas": "sem_analise"}})
    pt = _rodar({"HARNESS_PATCH": patch})["12-angry-men"]
    en = _rodar({"HARNESS_PATCH": patch, "HARNESS_LANG": "en"})["12-angry-men"]
    for d in (pt, en):
        assert "erro" not in d, d.get("erro", "")[:300]
    h = pt["html_da_pagina"]
    assert "Leia com cautela" in h
    assert "Poucas críticas negativas reúnem" in h
    assert "Sem análise temática" in h
    h = en["html_da_pagina"]
    assert "Read with caution" in h
    assert "Few negative reviews have enough depth to make up this group." in h
    assert "No thematic analysis" in h and "reviews available on Letterboxd" in h
    assert "Leia com cautela" not in h and "Sem análise temática" not in h


# --- 10. INGLÊS COM TRADUÇÃO: texto traduzido, sem aviso; sem tradução, PT + aviso

def _fixture_en(slug, completo):
    d = json.loads((DATA / f"{slug}.json").read_text(encoding="utf-8"))
    textos = {}
    def tr(x):
        if isinstance(x, str) and x.strip():
            textos[x] = "EN::" + x[:30]
    tr((d.get("veredito") or {}).get("texto"))
    for b in d.get("buckets", []):
        for t in b.get("temas") or []:
            tr(t.get("tema")); tr(t.get("exemplo_parafraseado"))
    for lado in ("vale_a_pena", "talvez_evite"):
        for c in (d.get("condicoes") or {}).get(lado) or []:
            tr(c.get("texto"))
    for par in re.split(r"\n{2,}", d.get("narrativa") or ""):
        tr(par.strip())
    if not completo:
        textos.pop(next(iter(textos)))      # uma só string fica sem tradução
    return {"vocabulario": {}, "filmes": {slug: {"titulo_en": "Fixture Title", "textos": textos}}}


def test_en_com_traducao_completa_mostra_o_texto_em_ingles_e_sem_aviso():
    slug = "12-angry-men"
    fx = _fixture_en(slug, True)
    d = _rodar({"HARNESS_LANG": "en", "HARNESS_EN_FIXTURE": json.dumps(fx)}, slug)[slug]
    assert "erro" not in d, d.get("erro", "")[:300]
    assert d["aviso_pt"] == 0 and d["n_lang_pt"] == 0
    assert "EN::" in d["texto_da_pagina"]
    assert "This analysis is currently available in Portuguese only." not in d["texto_da_pagina"]


def test_en_sem_traducao_mostra_pt_com_aviso_e_lang_pt_br():
    slug = "12-angry-men"
    d = _rodar({"HARNESS_LANG": "en"}, slug)[slug]
    assert d["aviso_pt"] == 1 and d["n_lang_pt"] > 5
    assert "EN::" not in d["texto_da_pagina"]


def test_en_traducao_parcial_mantem_o_aviso_so_no_que_faltou():
    slug = "12-angry-men"
    fx = _fixture_en(slug, False)
    d = _rodar({"HARNESS_LANG": "en", "HARNESS_EN_FIXTURE": json.dumps(fx)}, slug)[slug]
    assert d["aviso_pt"] == 1 and d["n_lang_pt"] == 1


def test_en_com_as_traducoes_reais_nenhum_dos_filmes_publicados_tem_aviso():
    publicados = json.loads((RAIZ / "dados" / "publicados.json").read_text(encoding="utf-8"))
    slugs = publicados if isinstance(publicados, list) else list(publicados.get("slugs", publicados))
    out = _rodar({"HARNESS_LANG": "en", "HARNESS_EN": "real"}, *slugs)
    assert len(out) == len(slugs) >= 100
    for slug, d in out.items():
        assert "erro" not in d, (slug, d.get("erro", "")[:300])
        assert d["aviso_pt"] == 0 and d["n_lang_pt"] == 0, slug
