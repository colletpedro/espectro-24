"""Adaptador da importação manual (`scripts/importar_manual.py`).

Garantias: o bruto sai no formato do coletor (o resto do pipeline não sabe a
diferença); recusa do arquivo inteiro com mensagem clara; identidade fora do
TMDB vai para a quarentena; dedupe por `review_id` e por `url`; spoiler tratado
como o coletor (flag gravado, exclusão na seleção); nenhuma rede.
"""
from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "src"))
sys.path.insert(0, str(RAIZ / "scripts"))

import importar_manual as IM  # noqa: E402
from espectro24.bruto import ReviewBruta, carregar, persistir  # noqa: E402
from espectro24.selecao import selecionar  # noqa: E402

HIST = {"0.5": 1, "1": 2, "1.5": 3, "2": 4, "2.5": 5, "3": 6, "3.5": 7,
        "4": 8, "4.5": 9, "5": 10}


def _meta(**kw):
    m = {"slug": "/film/filme-x/", "titulo": "Filme X", "ano": 1999,
         "tmdb_id": "123", "histograma": dict(HIST), "total_notas": 55,
         "coletado_em": "2026-11-26T12:40:00-03:00"}
    m.update(kw)
    return m


def _rev(usuario="ana", nota=4.0, texto="Texto de teste com bastante conteudo.",
         spoiler=False, sufixo="", slug="filme-x", **kw):
    r = {"review_id": f"/{usuario}/film/{slug}/{sufixo}",
         "url": f"https://letterboxd.com/{usuario}/film/{slug}/{sufixo}",
         "usuario": usuario, "nota": nota, "data": "2026-11-25",
         "spoiler": spoiler, "review": texto}
    r.update(kw)
    return r


def _ficha_ok(identidade):
    return ({"tmdb_id": int(identidade["tmdb_id_letterboxd"]), "duracao_min": 120,
             "ano": identidade["ano"],
             "identidade": {"ano_tmdb": identidade["ano"]}}, None, None)


def _paises_ok(tmdb_id):
    return ["US", "GB"]


def _escrever(tmp, meta, reviews, nome="in"):
    d = tmp / nome
    d.mkdir(parents=True, exist_ok=True)
    (d / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
    (d / "reviews.jsonl").write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in reviews),
        encoding="utf-8")
    return d / "meta.json", d / "reviews.jsonl"


def _importar(tmp, meta, reviews, ficha_fn=_ficha_ok, **kw):
    m, r = _escrever(tmp, meta, reviews)
    kw.setdefault("paises_fn", _paises_ok)
    return IM.importar(m, r, raiz_bruto=tmp / "bruto",
                       raiz_importacao=tmp / "imp", ficha_fn=ficha_fn, **kw)


def _sem_rede(monkeypatch):
    import socket

    def _proibido(*a, **k):
        raise AssertionError("o adaptador não pode abrir conexão de rede")
    monkeypatch.setattr(socket.socket, "connect", _proibido)


# --- slug -----------------------------------------------------------------

@pytest.mark.parametrize("entrada,esperado", [
    ("/film/boogie-nights/", "boogie-nights"),
    ("film/boogie-nights", "boogie-nights"),
    ("boogie-nights", "boogie-nights"),
    ("https://letterboxd.com/film/boogie-nights/", "boogie-nights"),
    ("/film/primetime-2026/", "primetime-2026"),
])
def test_slug_normalizado(entrada, esperado):
    assert IM.normalizar_slug(entrada) == esperado


@pytest.mark.parametrize("ruim", ["", "   ", None, "/film/", "/film/a/b/", "Boogie Nights"])
def test_slug_invalido_e_recusado(ruim):
    with pytest.raises(IM.ImportacaoRecusada):
        IM.normalizar_slug(ruim)


# --- histograma -----------------------------------------------------------

def test_histograma_normaliza_chaves_para_a_forma_do_coletor():
    h = IM.validar_histograma(dict(HIST), 55)
    assert list(h) == ["0.5", "1.0", "1.5", "2.0", "2.5", "3.0", "3.5", "4.0", "4.5", "5.0"]
    assert sum(h.values()) == 55


def test_histograma_que_nao_soma_e_recusado():
    with pytest.raises(IM.ImportacaoRecusada, match="soma=55 total_notas=56"):
        IM.validar_histograma(dict(HIST), 56)


@pytest.mark.parametrize("hist", [{}, {"6": 1}, {"abc": 1}, {"1": -1}, {"1": 1.5}])
def test_histograma_invalido_e_recusado(hist):
    with pytest.raises(IM.ImportacaoRecusada):
        IM.validar_histograma(hist, 1)


def test_histograma_nivel_repetido_por_formato_e_recusado():
    with pytest.raises(IM.ImportacaoRecusada, match="repetido"):
        IM.validar_histograma({"1": 1, "1.0": 1}, 2)


# --- meta -----------------------------------------------------------------

@pytest.mark.parametrize("campo", list(_meta()))
def test_meta_sem_campo_obrigatorio_e_recusado(campo, tmp_path):
    m = _meta()
    del m[campo]
    with pytest.raises(IM.ImportacaoRecusada, match=campo):
        IM.validar_meta(m)


def test_meta_normalizado():
    n = IM.validar_meta(_meta())
    assert (n["slug"], n["ano"], n["tmdb_id"]) == ("filme-x", 1999, 123)


# --- reviews --------------------------------------------------------------

@pytest.mark.parametrize("nota", [0, 0.0, 0.4, 5.5, 6, -1, 3.3, "4", True, None])
def test_nota_fora_de_05_a_5_recusa_o_arquivo_inteiro(nota, tmp_path):
    revs = [_rev("ana"), _rev("bia", nota=nota)]
    with pytest.raises(IM.ImportacaoRecusada, match="linha 2"):
        _importar(tmp_path, _meta(), revs)
    assert not (tmp_path / "bruto").exists()   # NADA gravado, nem a review boa


@pytest.mark.parametrize("campo", ["review_id", "url", "usuario", "nota", "data", "spoiler", "review"])
def test_review_sem_campo_obrigatorio_recusa_o_arquivo(campo, tmp_path):
    r = _rev("bia")
    del r[campo]
    with pytest.raises(IM.ImportacaoRecusada, match=campo):
        _importar(tmp_path, _meta(), [_rev("ana"), r])
    assert not (tmp_path / "bruto").exists()


def test_data_null_e_aceita_e_o_meta_conta_as_reviews_sem_data(tmp_path):
    """Decisão do dono (2026-11-30): `data: null` (review sem data de diário) é aceita; a chave TEM de
    existir (teste acima) e texto fora de AAAA-MM-DD continua recusando o arquivo."""
    rel = _importar(tmp_path, _meta(), [_rev("ana"), _rev("bia", data=None), _rev("cai", data=None)])
    assert rel["n_novas"] == 3
    meta, reviews = carregar("filme-x", raiz=tmp_path / "bruto")
    assert [r.data for r in reviews] == ["2026-11-25", None, None]
    assert meta["importacao_manual"]["reviews_sem_data"] == 2


def test_data_string_vazia_vale_null(tmp_path):
    """Decisão do dono (2026-12-01): os lotes 5-7 trazem `data: ""` onde os anteriores traziam `null`;
    a string vazia EXATA vale `null` (e conta em `reviews_sem_data`)."""
    rel = _importar(tmp_path, _meta(), [_rev("ana"), _rev("bia", data=""), _rev("cai", data=None)])
    assert rel["n_novas"] == 3
    meta, reviews = carregar("filme-x", raiz=tmp_path / "bruto")
    assert [r.data for r in reviews] == ["2026-11-25", None, None]
    assert meta["importacao_manual"]["reviews_sem_data"] == 2


@pytest.mark.parametrize("ruim", ["  ", "ontem", "2026-13-01", "2026-02-30", "26-11-25", 20261125, False])
def test_data_que_nao_e_nem_null_nem_data_valida_continua_recusando(ruim, tmp_path):
    with pytest.raises(IM.ImportacaoRecusada, match="linha 2"):
        _importar(tmp_path, _meta(), [_rev("ana"), _rev("bia", data=ruim)])
    assert not (tmp_path / "bruto").exists()


def test_outros_campos_null_continuam_recusando(tmp_path):
    for campo in ("review_id", "url", "usuario", "nota", "spoiler", "review"):
        r = _rev("bia")
        r[campo] = None
        with pytest.raises(IM.ImportacaoRecusada, match=campo):
            _importar(tmp_path, _meta(), [_rev("ana"), r])


def test_review_com_texto_vazio_e_descartada_e_contada(tmp_path):
    """Decisão do dono (2026-12-01): texto vazio é defeito de UMA linha; ela sai, o resto entra, e o
    relatório e o meta a registram (antes: recusava o arquivo inteiro)."""
    rel = _importar(tmp_path, _meta(), [_rev("ana"), _rev("bia", texto="   "), _rev("cai", texto="")])
    assert rel["n_novas"] == 1 and rel["n_linhas_arquivo"] == 3
    assert rel["linhas_descartadas"] == [{"linha": 2, "motivo": "review_vazia"},
                                         {"linha": 3, "motivo": "review_vazia"}]
    meta, reviews = carregar("filme-x", raiz=tmp_path / "bruto")
    assert [r.id for r in reviews] == ["/ana/film/filme-x/"]
    assert meta["importacao_manual"]["n_linhas_descartadas"] == 2


def test_arquivo_so_com_reviews_vazias_continua_recusado(tmp_path):
    with pytest.raises(IM.ImportacaoRecusada, match="sem nenhuma review"):
        _importar(tmp_path, _meta(), [_rev("ana", texto="   ")])
    assert not (tmp_path / "bruto").exists()


def test_review_id_fora_do_padrao_e_descartada_e_contada(tmp_path):
    """O exportador dos lotes 5-7 pôs nome de exibição com "/" no lugar do usuário
    (`/Kats /marty/film/...`): a linha sai e é contada; o resto do arquivo entra."""
    ruim = _rev("ana")
    ruim.update(review_id="/Kats /marty/film/filme-x/", url="https://letterboxd.com/Kats /marty/film/filme-x/",
                usuario="Kats /marty")
    rel = _importar(tmp_path, _meta(), [ruim, _rev("bia")])
    assert rel["n_novas"] == 1
    assert rel["linhas_descartadas"] == [{"linha": 1, "motivo": "review_id_fora_do_padrao"}]


def test_review_id_de_outro_filme_ou_usuario_continua_recusando_o_arquivo(tmp_path):
    with pytest.raises(IM.ImportacaoRecusada, match="outro filme"):
        _importar(tmp_path, _meta(), [_rev("ana"), _rev("bia", slug="outro")])
    r = _rev("ana")
    r["review_id"] = "/bia/film/filme-x/"
    with pytest.raises(IM.ImportacaoRecusada, match="outro usuário"):
        _importar(tmp_path, _meta(), [r])


def _rev_lote8_9(usuario="ana", review_id=None, slug="filme-x", **kw):
    """Formato do exportador dos lotes 8-9: `texto` no lugar de `review`, id do exportador."""
    r = _rev(usuario, slug=slug, **kw)
    r["texto"] = r.pop("review")
    r["review_id"] = review_id
    return r


def test_formato_lotes_8_9_id_numerico_vira_o_id_da_url_e_o_original_fica_no_meta(tmp_path):
    rel = _importar(tmp_path, _meta(), [_rev_lote8_9("ana", 1605384379), _rev_lote8_9("bia", 1552058726)])
    assert rel["n_novas"] == 2 and rel["n_linhas_descartadas"] == 0
    meta, rs = carregar("filme-x", raiz=tmp_path / "bruto")
    assert sorted(r.id for r in rs) == ["/ana/film/filme-x/", "/bia/film/filme-x/"]
    assert all(r.texto == "Texto de teste com bastante conteudo." for r in rs)
    assert meta["importacao_manual"]["review_ids_exportados"] == {
        "/ana/film/filme-x/": 1605384379, "/bia/film/filme-x/": 1552058726}


def test_formato_lotes_8_9_id_sem_barra_inicial_vira_o_id_da_url(tmp_path):
    rel = _importar(tmp_path, _meta(), [_rev_lote8_9("ana", "ana/film/filme-x/")])
    assert rel["n_novas"] == 1
    meta, rs = carregar("filme-x", raiz=tmp_path / "bruto")
    assert [r.id for r in rs] == ["/ana/film/filme-x/"]
    assert meta["importacao_manual"]["review_ids_exportados"] == {"/ana/film/filme-x/": "ana/film/filme-x/"}


def test_formato_antigo_nao_registra_ids_exportados(tmp_path):
    _importar(tmp_path, _meta(), [_rev("ana")])
    meta, _ = carregar("filme-x", raiz=tmp_path / "bruto")
    assert "review_ids_exportados" not in meta["importacao_manual"]


@pytest.mark.parametrize("review_id, motivo", [
    ("bia/film/filme-x/", "não confere com a url"),
    ("/ana/film/outro/", "não confere com a url"),
    (True, "tipo inválido"),
    (None, "tipo inválido"),
    (0, "numérico inválido"),
    (1.5, "tipo inválido"),
])
def test_formato_lotes_8_9_id_que_nao_confere_recusa_o_arquivo(review_id, motivo, tmp_path):
    with pytest.raises(IM.ImportacaoRecusada, match=motivo):
        _importar(tmp_path, _meta(), [_rev_lote8_9("ana", 123), _rev_lote8_9("ana", review_id, sufixo="1/")])
    assert not (tmp_path / "bruto" / "filme-x").exists()


def test_formato_lotes_8_9_url_fora_do_padrao_recusa_o_arquivo(tmp_path):
    r = _rev_lote8_9("ana", 123, url="https://letterboxd.com/ana/list/filme-x/")
    with pytest.raises(IM.ImportacaoRecusada, match="url fora do padrão"):
        _importar(tmp_path, _meta(), [r])


def test_review_e_texto_na_mesma_linha_recusa_o_arquivo(tmp_path):
    r = _rev("ana")
    r["texto"] = "outro"
    with pytest.raises(IM.ImportacaoRecusada, match="`review` e `texto`"):
        _importar(tmp_path, _meta(), [r])


def test_formato_lotes_8_9_continua_conferindo_filme_e_usuario_pela_url(tmp_path):
    with pytest.raises(IM.ImportacaoRecusada, match="outro filme"):
        _importar(tmp_path, _meta(), [_rev_lote8_9("ana", 1, slug="outro")])
    with pytest.raises(IM.ImportacaoRecusada, match="outro usuário"):
        _importar(tmp_path, _meta(), [{**_rev_lote8_9("ana", 1), "usuario": "bia"}])


def test_separador_unicode_dentro_do_texto_nao_parte_a_linha(tmp_path):
    """U+2028/U+2029/U+0085 crus são válidos dentro de uma string JSON; `splitlines()` partia a linha
    (the-shining e elite-squad, lotes 6 e 7). Só "\n" separa linhas."""
    texto = "primeira parte\u2028segunda\u2029terceira\x85quarta"
    rel = _importar(tmp_path, _meta(), [_rev("ana", texto=texto), _rev("bia")])
    assert rel["n_novas"] == 2 and rel["n_linhas_descartadas"] == 0
    _, reviews = carregar("filme-x", raiz=tmp_path / "bruto")
    assert reviews[0].texto == texto


def test_review_de_outro_filme_recusa_o_arquivo(tmp_path):
    with pytest.raises(IM.ImportacaoRecusada, match="outro filme"):
        _importar(tmp_path, _meta(), [_rev("ana"), _rev("bia", slug="outro")])


def test_review_id_de_outro_usuario_recusa(tmp_path):
    r = _rev("ana")
    r["review_id"] = "/bia/film/filme-x/"
    with pytest.raises(IM.ImportacaoRecusada, match="outro usuário"):
        _importar(tmp_path, _meta(), [r])


def test_json_corrompido_recusa_em_vez_de_ignorar_linha(tmp_path):
    m, r = _escrever(tmp_path, _meta(), [_rev("ana")])
    r.write_text(r.read_text() + "{quebrado\n", encoding="utf-8")
    with pytest.raises(IM.ImportacaoRecusada, match="JSON inválido"):
        IM.importar(m, r, raiz_bruto=tmp_path / "bruto", ficha_fn=_ficha_ok, paises_fn=_paises_ok)


def test_arquivo_sem_reviews_e_recusado(tmp_path):
    with pytest.raises(IM.ImportacaoRecusada, match="sem nenhuma review"):
        _importar(tmp_path, _meta(), [])


# --- formato do bruto -----------------------------------------------------

def test_grava_no_formato_do_coletor(tmp_path):
    rel = _importar(tmp_path, _meta(), [_rev("ana", 4.0), _rev("bia", 0.5, spoiler=True)])
    assert (rel["n_novas"], rel["modo"]) == (2, "novo")
    meta, reviews = carregar("filme-x", raiz=tmp_path / "bruto")
    # o carregador do pipeline lê sem saber a origem
    assert [r.nivel for r in reviews] == [4.0, 0.5]
    r = reviews[0]
    assert isinstance(r, ReviewBruta)
    assert (r.id, r.texto_completo, r.truncada, r.pagina_origem, r.data) == (
        "/ana/film/filme-x/", True, False, 1, "2026-11-25")
    assert r.n_chars == len(r.texto)
    assert r.autor_hash and "ana" not in r.autor_hash
    assert r.ordenacao_origem == "importacao_manual"
    assert reviews[1].spoiler_flag is True
    # chaves que o pipeline lê do meta
    assert meta["histograma_bruto"]["1.0"] == 2 and meta["slug"] == "filme-x"
    assert meta["identidade_letterboxd"]["tmdb_id_letterboxd"] == 123
    assert meta["ano_lancamento"] == 1999
    # nada que o pipeline interprete como orçamento de páginas / estratificação
    assert "orcamento_paginas_por_nivel" not in meta


def test_meta_marca_origem_data_e_hash_dos_arquivos(tmp_path):
    m, r = _escrever(tmp_path, _meta(), [_rev("ana")])
    IM.importar(m, r, raiz_bruto=tmp_path / "bruto", ficha_fn=_ficha_ok,
                paises_fn=_paises_ok, agora="2026-11-26T15:00:00+00:00")
    meta, _ = carregar("filme-x", raiz=tmp_path / "bruto")
    im = meta["importacao_manual"]
    assert im["origem"] == "importacao_manual"
    assert im["importado_em"] == "2026-11-26T15:00:00+00:00"
    assert im["arquivos"]["meta"]["sha256"] == IM.sha256_arquivo(m)
    assert im["arquivos"]["reviews"]["sha256"] == IM.sha256_arquivo(r)
    assert "diario" in im["data_semantica"] and "NAO" in im["data_semantica"]
    # nada que dependa da data de publicação foi calculado
    assert "janela_temporal" not in {k for k in meta if meta[k] not in (None, "")} - {"importacao_manual"}
    assert "dias_por_100_paginas" not in meta


def test_importacao_e_idempotente_byte_a_byte(tmp_path):
    revs = [_rev("ana"), _rev("bia", 2.0)]
    _importar(tmp_path, _meta(), revs, agora="2026-11-26T15:00:00+00:00")
    arq = tmp_path / "bruto" / "filme-x" / "reviews.jsonl"
    antes = arq.read_bytes()
    rel = _importar(tmp_path, _meta(), revs, agora="2026-11-26T15:00:00+00:00")
    assert rel["n_novas"] == 0 and rel["n_ja_existentes_por_id"] == 2
    assert arq.read_bytes() == antes


def test_dry_run_nao_grava(tmp_path):
    rel = _importar(tmp_path, _meta(), [_rev("ana")], dry_run=True)
    assert rel["n_novas"] == 1 and not (tmp_path / "bruto").exists()


# --- dedupe ---------------------------------------------------------------

def test_review_id_repetido_no_arquivo_entra_uma_vez(tmp_path):
    rel = _importar(tmp_path, _meta(), [_rev("ana"), _rev("ana", texto="outra")])
    assert (rel["n_novas"], rel["n_duplicadas_no_arquivo"]) == (1, 1)
    _, rs = carregar("filme-x", raiz=tmp_path / "bruto")
    assert len(rs) == 1 and rs[0].texto.startswith("Texto de teste")   # a primeira vale


def _bruto_do_coletor(tmp_path, id_="viewing:777", url="https://letterboxd.com/ana/film/filme-x/"):
    antigo = ReviewBruta(id=id_, nivel=4.0, texto="Review do coletor antigo.", n_chars=25,
                         spoiler_flag=False, pagina_origem=3, url=url, autor_hash="h",
                         truncada=False, texto_completo=True, data="2026-09-01",
                         ordenacao_origem="by/added")
    meta_antigo = {"slug": "filme-x", "versao_coletor": "1.9.6", "ordenacao_usada": "by/added",
                   "orcamento_paginas_por_nivel": {"4.0": 3}, "histograma_bruto": {"4.0": 9}}
    persistir("filme-x", meta_antigo, [antigo], raiz=tmp_path / "bruto")
    return meta_antigo


def test_dedupe_contra_bruto_existente_por_review_id(tmp_path):
    antigo = ReviewBruta(id="/ana/film/filme-x/", nivel=4.0, texto="t", n_chars=1,
                         spoiler_flag=False, pagina_origem=1, url="", autor_hash="h",
                         truncada=False, texto_completo=True, data=None)
    persistir("filme-x", {"slug": "filme-x"}, [antigo], raiz=tmp_path / "bruto")
    rel = _importar(tmp_path, _meta(), [_rev("ana"), _rev("bia")])
    assert (rel["n_ja_existentes_por_id"], rel["n_novas"]) == (1, 1)


def test_dedupe_contra_bruto_do_coletor_por_url(tmp_path):
    # o id do coletor é `viewing:N`; só a URL casa com a da exportação manual
    _bruto_do_coletor(tmp_path)
    rel = _importar(tmp_path, _meta(), [_rev("ana"), _rev("bia")])
    assert (rel["n_ja_existentes_por_url"], rel["n_novas"]) == (1, 1)
    _, rs = carregar("filme-x", raiz=tmp_path / "bruto")
    assert [r.id for r in rs] == ["viewing:777", "/bia/film/filme-x/"]


def test_meta_do_coletor_nao_e_sobrescrito_na_mescla(tmp_path):
    antigo = _bruto_do_coletor(tmp_path)
    rel = _importar(tmp_path, _meta(), [_rev("bia")])
    assert rel["modo"] == "mescla"
    meta, _ = carregar("filme-x", raiz=tmp_path / "bruto")
    assert meta["orcamento_paginas_por_nivel"] == antigo["orcamento_paginas_por_nivel"]
    assert meta["versao_coletor"] == "1.9.6"
    assert meta["importacoes_manuais"][0]["origem"] == "importacao_manual"


# --- identidade -----------------------------------------------------------

def _ficha_com(**alt):
    def f(identidade):
        ficha, a, d = _ficha_ok(identidade)
        ficha.update(alt)
        return ficha, a, d
    return f


@pytest.mark.parametrize("ficha_fn,trecho", [
    (lambda i: (None, "TMDB: título não comprova", {"motivo": "titulo_divergente"}), "titulo_divergente"),
    (lambda i: (None, "TMDB: duração", {"motivo": "duracao_incompativel_com_longa"}), "duracao_incompativel"),
    (_ficha_com(duracao_min=39), "duração 39"),
    (_ficha_com(duracao_min=None), "duração None"),
    (_ficha_com(tmdb_id=999), "tmdb_id da ficha"),
    (_ficha_com(identidade={"ano_tmdb": 2005}), "ano do meta"),
])
def test_identidade_divergente_vai_para_quarentena_e_nao_importa(tmp_path, ficha_fn, trecho):
    with pytest.raises(IM.IdentidadeDivergente, match=trecho):
        _importar(tmp_path, _meta(), [_rev("ana")], ficha_fn=ficha_fn)
    assert not (tmp_path / "bruto").exists()
    q = tmp_path / "imp" / "_quarentena" / "filme-x"
    assert (q / "meta.json").exists() and (q / "reviews.jsonl").exists()
    assert trecho in json.loads((q / "motivo.json").read_text())["motivo"]


def test_duracao_exatamente_40_passa(tmp_path):
    _importar(tmp_path, _meta(), [_rev("ana")], ficha_fn=_ficha_com(duracao_min=40))


def test_ano_com_diferenca_de_1_passa(tmp_path):
    _importar(tmp_path, _meta(), [_rev("ana")],
              ficha_fn=_ficha_com(identidade={"ano_tmdb": 2000}))


def test_identidade_entregue_a_ficha_e_a_do_meta(tmp_path):
    vistas = []

    def f(identidade):
        vistas.append(identidade)
        return _ficha_ok(identidade)
    _importar(tmp_path, _meta(), [_rev("ana")], ficha_fn=f)
    assert vistas == [{"slug": "filme-x", "titulo": "Filme X", "ano": 1999,
                       "tmdb_id_letterboxd": 123, "fonte": "importacao_manual"}]


def test_nada_e_gravado_se_a_validacao_falha_antes_da_identidade(tmp_path):
    chamadas = []
    with pytest.raises(IM.ImportacaoRecusada):
        _importar(tmp_path, _meta(total_notas=1), [_rev("ana")],
                  ficha_fn=lambda i: chamadas.append(i) or _ficha_ok(i))
    assert chamadas == []   # nem consulta o TMDB com material recusado


# --- spoiler e seleção ----------------------------------------------------

def test_spoiler_e_gravado_e_a_selecao_exclui_como_sempre(tmp_path):
    textos = "x" * 200
    revs = [_rev("ana", 5.0, textos), _rev("bia", 5.0, textos, spoiler=True)]
    _importar(tmp_path, _meta(), revs)
    meta, rs = carregar("filme-x", raiz=tmp_path / "bruto")
    hist = {float(k): v for k, v in meta["histograma_bruto"].items()}
    sel = selecionar(rs, hist)
    ids = {r.id for b in sel.values() for n in b.niveis.values() for r in n.validas}
    assert ids == {"/ana/film/filme-x/"}
    assert sel["positivas"].niveis[5.0].motivos_descarte["spoiler"] == 1


# --- usuário repetido -----------------------------------------------------

def test_usuario_com_duas_reviews_entra_com_as_duas_e_e_reportado(tmp_path):
    revs = [_rev("seb", 4.5, sufixo="1/"), _rev("seb", 4.5), _rev("bia")]
    rel = _importar(tmp_path, _meta(), revs)
    assert rel["n_novas"] == 3     # o adaptador não inventa regra por autor
    assert set(rel["usuarios_repetidos"]) == {"seb"}
    assert len(rel["usuarios_repetidos"]["seb"]) == 2


def test_selecao_nao_tem_regra_por_autor():
    """Se este teste quebrar, alguém criou uma regra por autor: o relatório da
    importação manual precisa ser revisto (ela afirma que não existe)."""
    import inspect
    from espectro24 import selecao
    assert "autor" not in inspect.getsource(selecao).lower().replace("autor_hash", "")


# --- rede -----------------------------------------------------------------

def test_o_adaptador_nao_usa_rede_proprio(tmp_path, monkeypatch):
    _sem_rede(monkeypatch)
    _importar(tmp_path, _meta(), [_rev("ana")])   # ficha injetada: zero conexão


def test_o_adaptador_nao_importa_o_fetcher_do_letterboxd():
    src = (RAIZ / "scripts" / "importar_manual.py").read_text(encoding="utf-8")
    assert "fetcher" not in src.lower().replace("fetcher do letterboxd", "")
    assert "collect_all_levels" not in src


# --- países (ficha.paises) -------------------------------------------------

def test_paises_do_tmdb_vao_para_o_meta_e_para_a_ficha(tmp_path):
    rel = _importar(tmp_path, _meta(), [_rev("ana")])
    assert rel["paises"] == ["US", "GB"]
    meta, _ = carregar("filme-x", raiz=tmp_path / "bruto")
    assert meta["paises_tmdb"] == ["US", "GB"]
    ficha = IM.ficha_com_paises({"tmdb_id": 123, "titulo": "Filme X"}, meta)
    assert ficha["paises"] == ["US", "GB"] and ficha["titulo"] == "Filme X"


def test_ficha_sem_paises_no_meta_e_erro_nao_lista_vazia():
    with pytest.raises(IM.ImportacaoRecusada, match="sem `paises`"):
        IM.ficha_com_paises({"tmdb_id": 1}, {})


@pytest.mark.parametrize("ruim", [[], None, ["usa"], ["US", "US"], [None], "US"])
def test_paises_invalidos_recusam_o_arquivo_inteiro(tmp_path, ruim):
    with pytest.raises(IM.ImportacaoRecusada, match="production_countries"):
        _importar(tmp_path, _meta(), [_rev("ana")], paises_fn=lambda i: ruim)
    assert not (tmp_path / "bruto").exists()


def test_paises_so_sao_pedidos_depois_da_identidade_provada(tmp_path):
    pedidos = []
    with pytest.raises(IM.IdentidadeDivergente):
        _importar(tmp_path, _meta(), [_rev("ana")], ficha_fn=_ficha_com(duracao_min=10),
                  paises_fn=lambda i: pedidos.append(i) or ["US"])
    assert pedidos == []


def test_paises_do_tmdb_le_o_detalhe_na_ordem_e_cacheia(tmp_path, monkeypatch):
    chamadas = []

    class Resp:
        def raise_for_status(self): pass
        def json(self):
            return {"id": 77, "production_countries": [
                {"iso_3166_1": "FR", "name": "France"}, {"iso_3166_1": "IT", "name": "Italy"}]}

    class Sess:
        def get(self, url, **kw):
            chamadas.append(url)
            return Resp()

    monkeypatch.setenv("TMDB_API_KEY", "x")
    cache = tmp_path / "det"
    assert IM.paises_do_tmdb(77, cache=cache, session=Sess()) == ["FR", "IT"]
    assert IM.paises_do_tmdb(77, cache=cache, session=Sess()) == ["FR", "IT"]   # cache
    assert len(chamadas) == 1 and (cache / "77.json").exists()


def test_reimportar_o_mesmo_par_nao_duplica_o_registro_da_importacao(tmp_path):
    revs = [_rev("ana")]
    _importar(tmp_path, _meta(), revs)
    _importar(tmp_path, _meta(), revs)
    meta, _ = carregar("filme-x", raiz=tmp_path / "bruto")
    assert "importacoes_manuais" not in meta and meta["paises_tmdb"] == ["US", "GB"]


# --- CLI ------------------------------------------------------------------

def test_cli_recusa_com_codigo_2_e_mensagem(tmp_path, capsys):
    m, r = _escrever(tmp_path, _meta(total_notas=1), [_rev("ana")])
    assert IM.main(["--meta", str(m), "--reviews", str(r), "--dry-run"]) == 2
    assert "RECUSADO (nada gravado)" in capsys.readouterr().err


def test_ler_a_chave_do_tmdb_nao_despeja_o_env_no_ambiente(monkeypatch, tmp_path):
    """Regressão: `load_dotenv` poluía o ambiente e quebrava `test_provider`
    (detecção de provider pela ÚNICA chave presente) na suíte inteira."""
    import os
    for k in ("DEEPSEEK_API_KEY", "GEMINI_API_KEY", "FEATHERLESS_API_KEY"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.delenv("TMDB_API_KEY", raising=False)
    env = tmp_path / ".env"
    env.write_text("TMDB_API_KEY=abc\nDEEPSEEK_API_KEY=zzz\nGEMINI_API_KEY=yyy\n")
    monkeypatch.setattr(IM, "RAIZ", tmp_path)
    assert IM.chave_tmdb() == "abc"
    assert "DEEPSEEK_API_KEY" not in os.environ and "GEMINI_API_KEY" not in os.environ
    assert "TMDB_API_KEY" not in os.environ


# --------------------------------------------------------------------------
# formato espectro-export-v1 (docs/FORMATO_EXPORTACAO.md, aval do dono em 2026-12-06)
# --------------------------------------------------------------------------

HIST_V1 = {f"{n:.1f}": v for n, v in zip((0.5, 1, 1.5, 2, 2.5, 3, 3.5, 4, 4.5, 5), range(1, 11))}


def _meta_v1(**kw):
    m = {"formato": IM.FORMATO_V1, "slug": "filme-x", "titulo": "Filme X", "ano": 1999,
         "tmdb_id": 123, "histograma": dict(HIST_V1), "total_notas": 55,
         "coletado_em": "2026-12-10T14:31:12-03:00"}
    m.update(kw)
    return m


def _rev_v1(usuario="ana", **kw):
    return _rev(usuario=usuario, **kw)


def _importar_v1(tmp, meta, reviews, **kw):
    m, r = _escrever(tmp, meta, reviews, nome="filme-x")
    return IM.importar(m, r, raiz_bruto=tmp / "bruto", raiz_importacao=tmp / "imp",
                       ficha_fn=_ficha_ok, paises_fn=_paises_ok, **kw)


def test_v1_valido_importa_e_registra_o_formato(tmp_path):
    rel = _importar_v1(tmp_path, _meta_v1(), [_rev_v1("ana"), _rev_v1("bia", nota=2.5, data=None)])
    assert rel["n_novas"] == 2 and rel["formato"] == IM.FORMATO_V1
    meta, revs = carregar("filme-x", raiz=tmp_path / "bruto")
    assert meta["importacao_manual"]["formato"] == IM.FORMATO_V1
    assert [r.id for r in revs] == ["/ana/film/filme-x/", "/bia/film/filme-x/"]


def test_formato_desconhecido_recusa_e_diz_qual_veio(tmp_path):
    with pytest.raises(IM.ImportacaoRecusada, match="formato desconhecido 'espectro-export-v2'"):
        _importar_v1(tmp_path, _meta_v1(formato="espectro-export-v2"), [_rev_v1()])
    assert not (tmp_path / "bruto").exists()


def test_arquivo_sem_formato_segue_o_caminho_de_antes(tmp_path):
    """Os lotes antigos continuam importáveis: `"1"` no histograma, `""` na data, nota inteira."""
    rel = _importar(tmp_path, _meta(), [_rev(nota=3, data="")])
    assert rel["n_novas"] == 1 and "formato" not in rel


def test_v1_aceita_nivel_inteiro_sem_casa_decimal(tmp_path):
    """Exportador dos lotes 17-19: `"1"` em vez de `"1.0"` (aval do Pedro em 2026-12-15). O bruto sai igual."""
    rel = _importar_v1(tmp_path, _meta_v1(histograma=dict(HIST)), [_rev_v1()])
    assert rel["n_novas"] == 1 and rel["formato"] == IM.FORMATO_V1
    meta = json.loads((tmp_path / "bruto" / "filme-x" / "meta.json").read_text(encoding="utf-8"))
    assert meta["histograma_bruto"] == {f"{n:.1f}": v for n, v in zip(IM.NIVEIS, range(1, 11))}


@pytest.mark.parametrize("mudanca,trecho", [
    ({"exportador": "x"}, "campo desconhecido.*exportador"),
    ({"histograma": {("1.00" if k == "1.0" else k): v for k, v in HIST_V1.items()}}, "histograma no formato"),
    ({"histograma": {("01" if k == "1.0" else k): v for k, v in HIST_V1.items()}}, "histograma no formato"),
    ({"histograma": {**HIST_V1, "1": 0}}, "histograma no formato"),  # "1" e "1.0" juntos
    ({"histograma": {k: v for k, v in HIST_V1.items() if k != "0.5"}}, "histograma no formato"),
    ({"coletado_em": "2026-12-10"}, "sem hora e fuso"),
    ({"coletado_em": "2026-12-10T14:31:12"}, "sem hora e fuso"),
])
def test_v1_meta_estrito(tmp_path, mudanca, trecho):
    with pytest.raises(IM.ImportacaoRecusada, match=trecho):
        _importar_v1(tmp_path, _meta_v1(**mudanca), [_rev_v1()])
    assert not (tmp_path / "bruto").exists()


def _sem(r, campo):
    return {k: v for k, v in r.items() if k != campo}


@pytest.mark.parametrize("linha,trecho", [
    ({**_rev_v1(), "curtidas": 3}, "campo desconhecido.*curtidas"),
    ({**_sem(_rev_v1(), "review"), "texto": "t"}, "campo desconhecido.*texto"),
    (_rev_v1(review_id=1613592619), "caminho da url"),
    (_rev_v1(review_id="ana/film/filme-x/"), "caminho da url"),
    (_rev_v1(url="https://www.letterboxd.com/ana/film/filme-x/"), "url deve ser"),
    (_rev_v1(url="https://letterboxd.com/ana/film/filme-x/?x=1"), "url deve ser"),
    (_rev_v1(data=""), "data vazia"),
    (_rev_v1(nota=3), "nota sem casa decimal"),
])
def test_v1_review_estrita(tmp_path, linha, trecho):
    with pytest.raises(IM.ImportacaoRecusada, match=trecho):
        _importar_v1(tmp_path, _meta_v1(), [_rev_v1("bia"), linha])
    assert not (tmp_path / "bruto").exists()


def test_v1_continua_com_as_recusas_e_descartes_de_antes(tmp_path):
    with pytest.raises(IM.ImportacaoRecusada, match="outro usuário"):
        _importar_v1(tmp_path, _meta_v1(), [{**_rev_v1("ana"), "usuario": "Ana B"}])
    rel = _importar_v1(tmp_path, _meta_v1(), [_rev_v1("ana"), _rev_v1("bia", review="  ")])
    assert rel["n_linhas_descartadas"] == 1 and rel["n_novas"] == 1


def test_v1_pasta_com_outro_nome_que_o_slug_recusa(tmp_path):
    m, r = _escrever(tmp_path, _meta_v1(), [_rev_v1()], nome="outro")
    with pytest.raises(IM.ImportacaoRecusada, match="não é o slug"):
        IM.importar(m, r, raiz_bruto=tmp_path / "bruto", raiz_importacao=tmp_path / "imp",
                    ficha_fn=_ficha_ok, paises_fn=_paises_ok)


def _lote(tmp, filmes=("filme-x",), pastas=None, **kw):
    pasta = tmp / "lote10"
    pasta.mkdir()
    lote = {"formato": IM.FORMATO_V1, "lote": 10, "exportado_em": "2026-12-10T14:30:00-03:00",
            "filmes": list(filmes)}
    lote.update(kw)
    (pasta / "lote.json").write_text(json.dumps(lote), encoding="utf-8")
    for s in (pastas if pastas is not None else filmes):
        _escrever(pasta, _meta_v1(slug=s), [_rev_v1(slug=s)], nome=s)
    return pasta


def test_lote_valido_devolve_os_slugs_na_ordem_do_manifesto(tmp_path):
    assert IM.validar_lote(_lote(tmp_path, filmes=("b-filme", "a-filme"))) == ["b-filme", "a-filme"]


@pytest.mark.parametrize("kw,trecho", [
    ({"pastas": ("filme-x", "filme-y")}, r"fora do manifesto \['filme-y'\]"),
    ({"pastas": ()}, r"sem pasta \['filme-x'\]"),
    ({"formato": "espectro-export-v9"}, "formato desconhecido"),
    ({"extra": 1}, "campo desconhecido"),
    ({"exportado_em": "2026-12-10"}, "sem hora e fuso"),
    ({"filmes": ["filme-x", "filme-x"]}, "`filmes` inválido"),
    ({"lote": "10"}, "`lote` inválido"),
])
def test_lote_que_nao_confere_recusa_inteiro(tmp_path, kw, trecho):
    with pytest.raises(IM.ImportacaoRecusada, match=trecho):
        IM.validar_lote(_lote(tmp_path, **kw))


def test_lote_sem_manifesto_ou_com_meta_de_outro_formato_recusa(tmp_path):
    with pytest.raises(IM.ImportacaoRecusada, match="sem lote.json"):
        IM.validar_lote(tmp_path)
    pasta = _lote(tmp_path)
    m = json.loads((pasta / "filme-x" / "meta.json").read_text())
    del m["formato"]
    (pasta / "filme-x" / "meta.json").write_text(json.dumps(m))
    with pytest.raises(IM.ImportacaoRecusada, match="!= o do lote.json"):
        IM.validar_lote(pasta)


def test_cli_lote_com_um_filme_ruim_nao_grava_nenhum(tmp_path, monkeypatch, capsys):
    pasta = _lote(tmp_path, filmes=("a-filme", "b-filme"))
    (pasta / "b-filme" / "reviews.jsonl").write_text(
        json.dumps(_rev_v1(slug="b-filme", nota=3)) + "\n", encoding="utf-8")
    real, gravou = IM.importar, []

    def importar_sem_rede(meta, revs, *, dry_run=False, **k):
        rel = real(meta, revs, dry_run=dry_run, raiz_bruto=tmp_path / "bruto",
                   raiz_importacao=tmp_path / "imp", ficha_fn=_ficha_ok, paises_fn=_paises_ok)
        if not dry_run:
            gravou.append(rel["slug"])
        return rel
    monkeypatch.setattr(IM, "importar", importar_sem_rede)
    assert IM.main(["--lote", str(pasta)]) == 2
    assert gravou == [] and "nota sem casa decimal" in capsys.readouterr().err
    assert not (tmp_path / "bruto").exists()


def test_cli_lote_valido_grava_todos(tmp_path, monkeypatch):
    pasta = _lote(tmp_path, filmes=("a-filme", "b-filme"))
    real = IM.importar
    monkeypatch.setattr(IM, "importar", lambda m, r, *, dry_run=False, **k: real(
        m, r, dry_run=dry_run, raiz_bruto=tmp_path / "bruto", raiz_importacao=tmp_path / "imp",
        ficha_fn=_ficha_ok, paises_fn=_paises_ok))
    assert IM.main(["--lote", str(pasta)]) == 0
    assert sorted(p.name for p in (tmp_path / "bruto").iterdir()) == ["a-filme", "b-filme"]


# --- HTML no texto (decisão da master, 2026-12-14) -------------------------
# Casos reais do lote 10 (`Lotes Letterboxd/lote-10`): as reviews longas, que a listagem do Letterboxd
# recolhe (o `cortadas` do manifesto), vieram com o texto integral em HTML cru.

LOTE10_AIW = (  # /hbyd1634/film/avengers-infinity-war/
    "<p>On ne doit jamais occulter les mauvais coté de ce film : trop de blabla, aucun interet a ce que Hulk "
    "ne se transforme pas, les tribus du Wakanda ne servent qu&#039;a faire le nombre, les méchants qui bossent "
    "pour Thanos sont un peu en cartons...<br />Passé cela, ce film est exaltant et excitant pour tout fan de "
    "comics qui se respecte.<br />Le charisme et l&#039;aura de Thanos y est pour beaucoup.</p>")
LOTE10_AIW_TEXTO = (
    "On ne doit jamais occulter les mauvais coté de ce film : trop de blabla, aucun interet a ce que Hulk "
    "ne se transforme pas, les tribus du Wakanda ne servent qu'a faire le nombre, les méchants qui bossent "
    "pour Thanos sont un peu en cartons...\nPassé cela, ce film est exaltant et excitant pour tout fan de "
    "comics qui se respecte.\nLe charisme et l'aura de Thanos y est pour beaucoup.")
LOTE10_NWH = (  # trecho de /ece_ece/film/spider-man-no-way-home/: blockquote, <i>, <b>, &lt;3
    "<p>HE&#039;S A REALLY GOOD LAWYERRR smashed his twenty seconds of screentime &lt;3<br />i hadn&#039;t "
    "even realized</p><blockquote><p><i>so get on your phones, scour the internet, and... scooby-doo this "
    "shit</i></p></blockquote><p>can&#039;t believe this era was <b>5 YEARS AGO<br /></b>three spider-mans</p>")
LOTE10_NWH_TEXTO = (
    "HE'S A REALLY GOOD LAWYERRR smashed his twenty seconds of screentime <3\ni hadn't even realized\n"
    "so get on your phones, scour the internet, and... scooby-doo this shit\ncan't believe this era was "
    "5 YEARS AGO\nthree spider-mans")
LOTE10_LINK = (  # início de /amm1040/film/spider-man-no-way-home/1/
    "<p><b>Watch series: <a href=\"https://letterboxd.com/amm1040/tag/series:-stupid-fucking-mcu/diary/\" "
    "rel=\"nofollow\">The Stupid fucking MCU (I am also stupid for doing this)</a>, #36</b></p>")


@pytest.mark.parametrize("html,texto", [
    (LOTE10_AIW, LOTE10_AIW_TEXTO),
    (LOTE10_NWH, LOTE10_NWH_TEXTO),
    (LOTE10_LINK, "Watch series: The Stupid fucking MCU (I am also stupid for doing this), #36"),
    ("<p>uma estética <i>cozy</i>, mas</p><p>Y el &quot;quidditch&quot; &amp; tal</p>",
     "uma estética cozy, mas\nY el \"quidditch\" & tal"),
])
def test_html_vira_texto_puro_de_forma_deterministica(html, texto):
    assert IM.tem_html(html)
    assert IM.texto_de_html(html) == texto
    assert IM.texto_de_html(html) == IM.texto_de_html(html)
    assert not IM.RE_TAG.search(texto)


@pytest.mark.parametrize("plano", [
    "Texto de teste com bastante conteudo.", "amo <3 demais", "nota 4 > nota 3", "R&D sem ponto e vírgula",
    # texto do autor entre < > em brutos reais (varredura de 2026-12-14): não é HTML
    "*<waves hands vaguely at the distance>*", "<Todos moriremos>", "Que lindo <shrug>"])
def test_texto_sem_html_nao_e_tocado(plano, tmp_path):
    assert not IM.tem_html(plano)
    rel = _importar(tmp_path, _meta(), [_rev("ana", texto=plano)])
    assert rel["n_reviews_convertidas_de_html"] == 0
    _, reviews = carregar("filme-x", raiz=tmp_path / "bruto")
    assert reviews[0].texto == plano


def test_importacao_converte_antes_de_gravar_e_o_meta_conta(tmp_path):
    rel = _importar(tmp_path, _meta(), [_rev("ana", texto=LOTE10_AIW), _rev("bia", texto=LOTE10_NWH),
                                        _rev("cai")])
    assert rel["n_reviews_convertidas_de_html"] == 2
    meta, reviews = carregar("filme-x", raiz=tmp_path / "bruto")
    assert meta["importacao_manual"]["n_reviews_convertidas_de_html"] == 2
    por_id = {r.id.split("/")[1]: r for r in reviews}
    assert por_id["ana"].texto == LOTE10_AIW_TEXTO and por_id["ana"].n_chars == len(LOTE10_AIW_TEXTO)
    assert por_id["bia"].texto == LOTE10_NWH_TEXTO
    bruto = (tmp_path / "bruto" / "filme-x" / "reviews.jsonl").read_text(encoding="utf-8")
    assert "&#039;" not in bruto and "<p>" not in bruto and "<br" not in bruto


def test_tag_que_sobra_depois_da_conversao_recusa_o_arquivo(tmp_path):
    """`&lt;p&gt;` decodificado vira `<p>`: sobrou tag, o arquivo inteiro é recusado e nada é gravado."""
    with pytest.raises(IM.ImportacaoRecusada, match="sobrou tag HTML"):
        _importar(tmp_path, _meta(), [_rev("ana"), _rev("bia", texto="&lt;p&gt;oi&lt;/p&gt;")])
    assert not (tmp_path / "bruto" / "filme-x").exists()


def test_review_que_so_tinha_html_vazio_e_descartada(tmp_path):
    rel = _importar(tmp_path, _meta(), [_rev("ana"), _rev("bia", texto="<p></p><br />")])
    assert rel["n_novas"] == 1 and rel["n_linhas_descartadas"] == 1
