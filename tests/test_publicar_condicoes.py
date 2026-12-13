"""[v1.9.37] O ESCOPO do harness de PUBLICAÇÃO das condições, travado por teste.

Este é o harness que **escreve em `resultado/`** — o único do arco de
condições que faz isso. A versão de estudo (`gerar_condicoes.py`) recusava
`--saida` dentro de `resultado/`; aqui a trava **muda de lugar, não
desaparece**: passa a ser o CONTEÚDO.

Quatro travas:
  1. nenhum estágio a montante é alcançado (envenenamento + `assert hasattr`
     antes, para o trap não ficar vazio — lição da v1.9.25);
  2. rodar altera APENAS a chave `condicoes` — diff campo a campo;
  3. o harness RECUSA publicar condição que não passe em `validar()`;
  4. as seis condições retiradas do eixo `expectativa` não são publicadas.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "src"))
sys.path.insert(0, str(RAIZ / "scripts"))

from espectro24 import condicoes as C  # noqa: E402

SLUG = "the-godfather"


def _pc():
    import publicar_condicoes
    return publicar_condicoes


@pytest.fixture
def documento():
    caminho = RAIZ / "resultado" / f"{SLUG}.json"
    if not caminho.exists():
        pytest.skip(f"{SLUG} não publicado neste checkout")
    return json.loads(caminho.read_text(encoding="utf-8"))


@pytest.fixture
def origem(tmp_path, documento):
    """Um bloco `condicoes` válido, gerado pelo próprio código, sem LLM."""
    pc = _pc()
    idx = C.indexar(documento)
    sel = C.selecionar(idx)
    bloco = {
        "vale_a_pena": [], "talvez_evite": [],
        "ordem_colunas": C.ordem_das_colunas(idx),
        "peso": {l: C.peso_do_lado(idx, l) for l in C.LADOS},
        "peso_meio": C.peso_do_meio(idx),
        "origem": "llm",
    }
    # textos reais do que foi ao ar, incluindo UMA das seis retiradas
    textos = {
        "POS-A": "aprecia interpretações expressivas e complexas que conduzem "
                 "a transformação dos personagens",
        "NEG-A": "se cansa com narrativas de longa duração e ritmo arrastado",
        "NEG-B": "acha que o filme não merece tanto elogio quanto recebe",
    }
    for lado in C.LADOS:
        for t in sel[lado]:
            if t["id"] not in textos:
                continue
            bloco[lado].append({
                "texto": textos[t["id"]], "tema_origem": t["id"],
                "bucket_origem": t["bucket"], "tema_texto": t["tema"],
                "rotulo_forca": t["rotulo_forca"],
            })
    d = tmp_path / f"{SLUG}.json"
    d.write_text(json.dumps({"slug": SLUG, "condicoes": bloco},
                            ensure_ascii=False), encoding="utf-8")
    return tmp_path


@pytest.fixture
def sandbox(tmp_path, documento, monkeypatch):
    """Um `resultado/` de mentira, para o harness escrever sem tocar no repo."""
    dir_ = tmp_path / "resultado"
    dir_.mkdir()
    (dir_ / f"{SLUG}.json").write_text(
        json.dumps(documento, ensure_ascii=False, indent=2), encoding="utf-8")
    monkeypatch.setattr(_pc(), "RESULTADO_DIR", dir_)
    return dir_


# ===========================================================================
# (1) Nenhum estágio a montante
# ===========================================================================

def _explode(humano):
    def falha(*a, **kw):
        pytest.fail(f"o harness de publicação chamou {humano} — ele não pode "
                    f"rodar nenhum estágio a montante")
    return falha


def test_nao_chama_NENHUM_estagio_a_montante(sandbox, origem, monkeypatch):
    """A trava principal. Cada ponto de entrada vira `pytest.fail`; se o
    harness tocar em qualquer um deles, o teste diz QUAL.

    **`assert hasattr` ANTES de envenenar** — é a lição da v1.9.25: um trap
    montado sobre um atributo que não existe mais não protege nada e fica
    verde para sempre.
    """
    from espectro24 import (eixos, narrador, pipeline, rotulagem, selecao,
                            synthesize, veredito)

    proibidos = [
        (pipeline, "collect_all_levels", "coleta"),
        (pipeline, "run_pipeline", "pipeline completo"),
        (pipeline, "montar_eixos", "[D3]/eixos"),
        (pipeline, "montar_buckets", "montagem de buckets"),
        (selecao, "selecionar", "seleção downstream"),
        (synthesize, "synthesize_bucket", "síntese [D]"),
        (synthesize, "resposta", "qualquer chamada de LLM"),
        (synthesize, "cliente", "construção de cliente de LLM"),
        (eixos, "montar_bloco", "bloco de eixos"),
        (eixos, "carregar_classificacao", "leitura da classificação"),
        (rotulagem, "rotular_output", "[D3] rotulagem"),
        (narrador, "narrar", "narrativa [D2]"),
        (veredito, "gerar", "veredito [V]"),
        (C, "gerar", "geração de condições (o harness só PUBLICA)"),
    ]
    for modulo, nome, humano in proibidos:
        assert hasattr(modulo, nome), (
            f"{modulo.__name__}.{nome} não existe mais — este trap ficaria "
            f"VAZIO e verde para sempre. Atualize a lista, não a remova.")
        monkeypatch.setattr(modulo, nome, _explode(humano))

    r = _pc().publicar_um(SLUG, origem, dry_run=False)
    assert r["n"] >= 1


# ===========================================================================
# (2) Só a chave `condicoes` muda
# ===========================================================================

def test_publicar_altera_APENAS_a_chave_condicoes(sandbox, origem, documento):
    """**A fixture lê o `resultado/` real, que DEPOIS da publicação já tem o
    bloco.** Comparar contra a lista crua faria o teste passar antes de
    publicar e falhar depois, por motivo nenhum — a mesma armadilha que o
    teste equivalente do veredito já documenta."""
    antes = list(documento)
    _pc().publicar_um(SLUG, origem, dry_run=False)
    depois = json.loads((sandbox / f"{SLUG}.json").read_text(encoding="utf-8"))

    assert "condicoes" in depois
    assert set(depois) == set(documento) | {"condicoes"}
    if "condicoes" in documento:
        assert list(depois) == antes          # já publicado: ordem idêntica
    else:
        assert list(depois)[:-1] == antes     # entra no fim
        assert list(depois)[-1] == "condicoes"
    for chave in documento:
        if chave == "condicoes":
            continue                          # é a única que o harness escreve
        assert depois[chave] == documento[chave], (
            f"o harness alterou a chave {chave!r} — ele só pode escrever "
            f"`condicoes`")


@pytest.mark.parametrize("fim", ["", "\n"])
def test_preserva_o_fim_de_arquivo_do_original(sandbox, origem, fim):
    """O JSON republicado pelo CLI não tem `\\n` final; o de condições tinha.
    Trocar o fim de linha é diff sem conteúdo (mesma regra de
    `republicar_eixos`) — apareceu ao retirar os dois `expectativa` no ar."""
    alvo = sandbox / f"{SLUG}.json"
    alvo.write_text(alvo.read_text(encoding="utf-8").rstrip("\n") + fim,
                    encoding="utf-8")
    _pc().publicar_um(SLUG, origem, dry_run=False)
    texto = alvo.read_text(encoding="utf-8")
    assert texto.endswith("}" + fim) and not texto.endswith("}\n" + fim)


def test_dry_run_nao_escreve_nada(sandbox, origem, documento):
    _pc().publicar_um(SLUG, origem, dry_run=True)
    depois = json.loads((sandbox / f"{SLUG}.json").read_text(encoding="utf-8"))
    assert depois == documento


# ===========================================================================
# (3) A trava de CONTEÚDO — substitui a recusa de `--saida` do harness de estudo
# ===========================================================================

def test_recusa_publicar_condicao_invalida(sandbox, origem, tmp_path,
                                           documento):
    """A trava mudou de lugar: o harness de estudo recusava o DESTINO, este
    recusa o CONTEÚDO. Uma condição com algarismo (proibido em qualquer lugar
    do produto) reprova o FILME inteiro."""
    ruim = json.loads((origem / f"{SLUG}.json").read_text(encoding="utf-8"))
    ruim["condicoes"]["talvez_evite"][0]["texto"] = "se cansa com 3 horas de filme"
    (origem / f"{SLUG}.json").write_text(json.dumps(ruim, ensure_ascii=False),
                                         encoding="utf-8")

    with pytest.raises(_pc().CondicaoInvalida) as e:
        _pc().publicar_um(SLUG, origem, dry_run=False)
    assert "digito" in str(e.value)

    # e NADA foi escrito
    depois = json.loads((sandbox / f"{SLUG}.json").read_text(encoding="utf-8"))
    assert depois == documento


def test_recusa_bloco_vazio(sandbox, origem, documento):
    vazio = json.loads((origem / f"{SLUG}.json").read_text(encoding="utf-8"))
    vazio["condicoes"]["vale_a_pena"] = []
    vazio["condicoes"]["talvez_evite"] = []
    (origem / f"{SLUG}.json").write_text(json.dumps(vazio, ensure_ascii=False),
                                         encoding="utf-8")
    with pytest.raises(_pc().CondicaoInvalida):
        _pc().publicar_um(SLUG, origem, dry_run=False)


# ===========================================================================
# (4) As seis retiradas do eixo `expectativa`
# ===========================================================================

def test_as_seis_retiradas_nao_sao_publicadas(sandbox, origem):
    """`the-godfather` NEG-B (*Filme superestimado*) está na origem e NÃO pode
    sair do outro lado. §0, pendência editorial nomeada."""
    antes = json.loads((origem / f"{SLUG}.json").read_text(encoding="utf-8"))
    ids_antes = {c["tema_origem"] for l in C.LADOS for c in antes["condicoes"][l]}
    assert "NEG-B" in ids_antes, "a fixture precisa conter a condição retirada"

    _pc().publicar_um(SLUG, origem, dry_run=False)
    depois = json.loads((sandbox / f"{SLUG}.json").read_text(encoding="utf-8"))
    ids = {c["tema_origem"] for l in C.LADOS for c in depois["condicoes"][l]}
    assert "NEG-B" not in ids


# As oito da antiga lista literal (seis da FASE 1 + C030 e C134 do piloto).
# A lista saiu do código em 2026-09-15 (C14.16); fica aqui como gabarito.
OITO_DA_LISTA = {
    ("the-godfather", "NEG-B"),
    ("hereditary", "NEG-B"),
    ("interstellar", "NEG-B"),
    ("longlegs", "NEG-B"),
    ("parasite-2019", "NEG-C"),
    ("everything-everywhere-all-at-once", "NEG-F"),
    ("get-out-2017", "NEG-C"),
    ("whiplash-2014", "NEG-F"),
}


def _temas_retidos_no_catalogo():
    """`(slug, tema)` de todo tema de condição PEDIDO no catálogo que a regra
    retém — `get-out-2017` pelo lote corrigido, o único sem bloco publicado.

    [2026-09-16] A população é `resultado/*.json` — o catálogo PUBLICADO em
    que a medição foi feita —, não todo slug de `consenso.jsonl`. A expansão
    (ABERTO.md C18) pôs 44 filmes novos no consenso sem `resultado/<slug>.json`
    algum; ler o consenso aqui faria o teste correr atrás de um catálogo que
    ainda não existe e quebrar em `FileNotFoundError` a cada filme coletado,
    não a cada mudança real na regra. `resultado/*.json` é exatamente o
    universo que `_bloco_corrigido`/`CORRIGIDO` já assumia (só filmes
    publicados têm bloco a examinar) — a leitura antiga de `consenso.jsonl`
    era mais ampla do que o próprio corpo da função usava."""
    slugs = {p.stem for p in (RAIZ / "resultado").glob("*.json")}
    fora = set()
    for slug in slugs:
        doc = json.loads((RAIZ / "resultado" / f"{slug}.json").read_text(
            encoding="utf-8"))
        bloco = doc.get("condicoes")
        if bloco is None and (CORRIGIDO / f"{slug}.json").exists():
            bloco = _bloco_corrigido(slug)
        if not bloco:
            continue
        idx = C.indexar(doc)
        for lado in C.LADOS:
            for tid in (bloco.get("temas_pedidos") or {}).get(lado) or []:
                t = idx[tid]
                if _pc().EIXO_RETIDO_R13 in C.eixos_do_tema(doc, t["bucket"],
                                                            t["tema"]):
                    fora.add((slug, tid))
    return fora


def test_a_r13_e_REGRA_e_a_lista_literal_nao_existe_mais():
    """Decisão do dono (C14.16): a lista mantida à mão divergia em silêncio
    com o catálogo. Se ela voltar, volta o modo de falha dela."""
    assert not hasattr(_pc(), "RETIRADAS")
    assert _pc().EIXO_RETIDO_R13 == "expectativa"


def test_a_regra_reproduz_as_oito_da_lista_e_so_retem_as_tres_medidas():
    """Validação feita ANTES de a lista sair, travada no dado real: a regra
    retém as oito, e além delas exatamente os temas que a medição achou —
    dois no ar até 2026-09-15 e um nunca publicado. Um quarto é conversa,
    não surpresa: a classificação mudou por baixo de um filme.

    [2026-09-17, ABERTO.md B5] +3 depois da expansão de 44 filmes
    (`fight-club`/NEG-A, `gladiator-2000`/NEG-C, `the-truman-show`/NEG-C) —
    revelados pela publicação real das condições desses filmes, não erro:
    é a mesma medição, sobre um catálogo maior. O resultado esperado
    CRESCE para incluir a medição nova; a regra (R13 por eixo de origem,
    C14.16) não mudou uma linha.

    [2026-11-24, decisão do dono] +5 depois de os 29 filmes de 08/11 entrarem
    no catálogo versionado (`psycho`/NEG-B, `pulp-fiction`/NEG-A,
    `the-shawshank-redemption`/NEG-A, `harakiri`/NEG-B, `the-lion-king`/
    NEG-E). Diagnóstico (MEDIDO nos 5): em todos o tema é do eixo
    `expectativa` ("superestimado"), foi PEDIDO em `temas_pedidos` e a R13 o
    retém; NENHUMA condição publicada tem esse `tema_origem`. A regra foi
    cumprida no ar; o teste só não conhecia a medição nova. Igualdade
    exata, nada afrouxado.

    [2026-11-26, regeneração com a regra R2] +2 (`casablanca`/NEG-B,
    `seven-samurai`/NEG-E). Os dois filmes foram regenerados sem o resumo de
    trama (CHANGELOG v1.9.51) e a nova geração produziu, em cada um, um tema
    do eixo `expectativa` ("Expectativa versus realidade", "Superestimado").
    Mesmo diagnóstico dos anteriores, MEDIDO nos 2: o tema foi PEDIDO em
    `temas_pedidos`, a R13 o retém, e NENHUMA condição publicada tem esse
    `tema_origem` (casablanca publica POS-A/NEG-A; seven-samurai, POS-A/NEG-B).
    Igualdade exata: a regra não mudou uma linha, o catálogo mudou.

    [2026-11-30, publicação do C22] +1 (`full-metal-jacket`/NEG-F, o tema "Expectativa vs. realidade"). Mesmo
    diagnóstico, MEDIDO: o tema foi PEDIDO em `temas_pedidos`, a R13 o retém (eixo `expectativa`) e NENHUMA condição
    publicada do filme tem `tema_origem` NEG-F (`publicar_condicoes.aplicar_retiradas` retirou 1 condição).
    Igualdade exata: a regra não mudou uma linha, o catálogo mudou.

    [2026-12-02, lotes 5-7 importados à mão] +4 (`jurassic-park`/NEG-E "Nostalgia como único mérito",
    `spirited-away`/NEG-B, `the-matrix`/NEG-C e `toy-story`/NEG-E, os três "Superestimado…"). Mesmo diagnóstico,
    MEDIDO nos 4: eixo `expectativa`, o tema foi PEDIDO em `temas_pedidos`, a R13 o retém e NENHUMA condição
    publicada do filme tem esse `tema_origem`. Igualdade exata: a regra não mudou uma linha, o catálogo mudou.

    [2026-12-02, C22 pelo gate revisado] +1 (`spider-man-into-the-spider-verse`/NEG-B, o tema "Superestimado").
    Mesmo diagnóstico, MEDIDO: o tema foi PEDIDO em `temas_pedidos`, a R13 o retém (eixo `expectativa`) e NENHUMA
    condição publicada do filme tem `tema_origem` NEG-B (publica NEG-A, NEG-C e NEG-E, as que o dono leu).
    Igualdade exata: a regra não mudou uma linha, o catálogo mudou.

    [2026-12-06, lotes 8-9 importados à mão] +4 (`eternal-sunshine-of-the-spotless-mind`/NEG-F "Expectativa frustrada
    e hype excessivo", `finding-nemo`/NEG-A "Assistido excessivamente, perdendo o encanto" e POS-D "Conexão
    nostálgica e pessoal", `ratatouille`/NEG-D "Superestimado e não é um clássico"). Mesmo diagnóstico, MEDIDO nos 4:
    eixo `expectativa` (inclusive o POS-D), o tema foi PEDIDO em `temas_pedidos`, a R13 o retém e NENHUMA condição
    publicada do filme tem esse `tema_origem`. Igualdade exata: a regra não mudou uma linha, o catálogo mudou.

    [2026-12-13, lotes 10-13 importados à mão] +3 (`dead-poets-society`/NEG-B "Superestimado e hype excessivo",
    `good-will-hunting`/NEG-A "superestimado", `inside-out-2015`/POS-C "Público de todas as idades e apelo
    universal"). Mesmo diagnóstico, MEDIDO nos 3: eixo `expectativa`, o tema foi PEDIDO em `temas_pedidos`, a R13 o
    retém e NENHUMA condição publicada do filme tem esse `tema_origem`. Igualdade exata: a regra não mudou uma linha,
    o catálogo mudou."""
    if not (RAIZ / "resultado" / "votacao-3" / "consenso.jsonl").exists():
        pytest.skip("catálogo ausente neste checkout")
    retidos = _temas_retidos_no_catalogo()
    assert OITO_DA_LISTA <= retidos
    assert retidos - OITO_DA_LISTA == {
        ("talk-to-me-2022", "NEG-C"),
        ("spider-man-across-the-spider-verse", "POS-E"),
        ("mother-2017", "POS-C"),
        ("fight-club", "NEG-A"),
        ("gladiator-2000", "NEG-C"),
        ("the-truman-show", "NEG-C"),
        # os 29 de 08/11 (ver o docstring)
        ("psycho", "NEG-B"),
        ("pulp-fiction", "NEG-A"),
        ("the-shawshank-redemption", "NEG-A"),
        ("harakiri", "NEG-B"),
        ("the-lion-king", "NEG-E"),
        # a regeneração R2 de 26/11 (ver o docstring)
        ("casablanca", "NEG-B"),
        ("seven-samurai", "NEG-E"),
        # a publicação do C22 (síntese local, 2026-11-30; ver o docstring)
        ("full-metal-jacket", "NEG-F"),
        # os lotes 5-7 importados à mão (2026-12-02; ver o docstring)
        ("jurassic-park", "NEG-E"),
        ("spirited-away", "NEG-B"),
        ("the-matrix", "NEG-C"),
        ("toy-story", "NEG-E"),
        # a publicação do C22 pelo gate revisado (2026-12-02; ver o docstring)
        ("spider-man-into-the-spider-verse", "NEG-B"),
        # os lotes 8-9 importados à mão (2026-12-06; ver o docstring)
        ("eternal-sunshine-of-the-spotless-mind", "NEG-F"),
        ("finding-nemo", "NEG-A"),
        ("finding-nemo", "POS-D"),
        ("ratatouille", "NEG-D"),
        # os lotes 10-13 importados à mão (2026-12-13; ver o docstring)
        ("dead-poets-society", "NEG-B"),
        ("good-will-hunting", "NEG-A"),
        ("inside-out-2015", "POS-C"),
    }


def test_o_lote_do_piloto_sai_igual_sob_a_regra(capsys):
    """O dry-run do lote corrigido dava 134 condições e 2 retiradas (C030,
    C134) sob a lista; sob a regra dá o mesmo."""
    if not CORRIGIDO.exists():
        pytest.skip("lote corrigido do piloto ausente neste checkout")
    total = retiradas = 0
    for p in sorted(CORRIGIDO.glob("*.json")):
        r = _pc().publicar_um(p.stem, CORRIGIDO, dry_run=True)
        total += r["n"]
        retiradas += r["retiradas"]
    assert (total, retiradas) == (134, 2)


# Os dois itens que a lista incompleta deixou no ar, com o texto publicado.
NO_AR_ATE_2026_09_15 = {
    "talk-to-me-2022": ("talvez_evite", {
        "texto": "se frustra quando premissas promissoras se perdem em "
                 "subtramas mal exploradas",
        "tema_origem": "NEG-C", "bucket_origem": "negativas",
        "tema_texto": "Subaproveitamento do potencial da premissa",
        "rotulo_forca": "alguns"}),
    "spider-man-across-the-spider-verse": ("vale_a_pena", {
        "texto": "gosta de desfechos em aberto que criam forte expectativa "
                 "para continuações",
        "tema_origem": "POS-E", "bucket_origem": "positivas",
        "tema_texto": "Cliffhanger e expectativa pela continuação",
        "rotulo_forca": "alguns"}),
}


@pytest.mark.parametrize("slug", sorted(NO_AR_ATE_2026_09_15))
def test_os_dois_expectativa_que_estavam_no_ar_nao_publicam(
        tmp_path, monkeypatch, slug):
    """Decisão (a) do dono: se a R13 diz que `expectativa` não publica, eles
    não deveriam estar lá. Com a condição de volta na origem, a regra a tira
    — e nenhuma coluna fica vazia."""
    res = _sandbox_de(tmp_path, monkeypatch, slug)
    doc = json.loads((res / f"{slug}.json").read_text(encoding="utf-8"))
    bloco = json.loads(json.dumps(doc["condicoes"]))
    lado, cond = NO_AR_ATE_2026_09_15[slug]
    if cond["tema_origem"] not in {c["tema_origem"] for c in bloco[lado]}:
        bloco[lado].append(cond)
    r = _pc().publicar_um(slug, _origem_com(tmp_path, slug, bloco),
                          dry_run=False)
    assert r["retiradas"] == 1
    pub = json.loads((res / f"{slug}.json").read_text(encoding="utf-8"))
    assert cond["tema_origem"] not in {c["tema_origem"]
                                       for c in pub["condicoes"][lado]}
    assert all(pub["condicoes"][l] for l in C.LADOS)


EIXO_LIVRE_QUE_ESTAVA_NO_AR = {
    "im-still-here-2024": ("vale_a_pena", 3, {
        "texto": "se interessa por filmes com valor educativo voltados à preservação da memória",
        "tema_origem": "POS-E", "bucket_origem": "positivas",
        "tema_texto": "Valor histórico e educativo", "rotulo_forca": "muitos"}),
    "mother-2017": ("vale_a_pena", 0, {
        "texto": "se interessa por narrativas construídas como uma alegoria bíblica carregada de metáforas",
        "tema_origem": "POS-A", "bucket_origem": "positivas",
        "tema_texto": "Símbolos e metáforas religiosas", "rotulo_forca": "muitos"}),
}


@pytest.mark.parametrize("slug,tema", [("im-still-here-2024", "POS-E"),
                                       ("mother-2017", "POS-A")])
def test_tema_no_eixo_livre_tem_a_condicao_RETIRADA(tmp_path, monkeypatch, slug, tema):
    """Decisão do dono (2026-12-01; antes, decisão (b) de 2026-09-15, bloqueava o
    filme): tema no eixo `livre` tem a condição retirada, como na R13, e o filme
    segue com as restantes. Os dois casos reais do catálogo: o tema sai e nenhuma
    coluna esvazia.

    [2026-12-06] As duas saíram do ar (decisão do dono, CHANGELOG adendo 14); a
    amostra devolve a condição EXATA que estava no ar, na mesma posição, ao bloco
    atual. As asserções da regra são as mesmas."""
    res = _sandbox_de(tmp_path, monkeypatch, slug)
    doc = json.loads((res / f"{slug}.json").read_text(encoding="utf-8"))
    lado, i, cond = EIXO_LIVRE_QUE_ESTAVA_NO_AR[slug]
    assert tema not in {c["tema_origem"] for l in C.LADOS for c in doc["condicoes"][l]}
    doc["condicoes"][lado].insert(i, cond)
    assert tema in {c["tema_origem"] for l in C.LADOS
                    for c in doc["condicoes"][l]}
    assert _pc().motivos_de_retirada(slug, doc["condicoes"], doc)[tema] == "eixo_livre"
    out = _pc().publicar_um(slug, _origem_com(tmp_path, slug, doc["condicoes"]), dry_run=True)
    assert out["retiradas"] >= 1
    bloco, _ = _pc().aplicar_retiradas(slug, doc["condicoes"], doc)
    assert tema not in {c["tema_origem"] for l in C.LADOS for c in bloco[l]}
    assert all(bloco[l] for l in C.LADOS)


def test_tema_sem_eixo_em_TODAS_as_condicoes_retira_tudo_e_BLOQUEIA(sandbox, origem,
                                                                   monkeypatch):
    """A retirada não preenche nada: se todo tema cai em `livre`, o bloco fica
    sem condição e a trava de coluna vazia bloqueia o filme."""
    monkeypatch.setattr(C, "eixos_do_tema", lambda doc, b, t: [])
    with pytest.raises(_pc().CondicaoInvalida) as e:
        _pc().publicar_um(SLUG, origem, dry_run=True)
    assert "sem nenhuma condição" in str(e.value) or "coluna" in str(e.value)


def test_sem_eixo_com_bloco_eixos_incompleto_continua_BLOQUEANDO():
    """Sem as 10 linhas da taxonomia, "sem eixo" não prova `livre` (pode ser a
    linha `expectativa` faltando): falhar aberta não protege."""
    doc = {"slug": "x", "buckets": [{"bucket": "positivas", "temas": [
        {"tema": "T", "exemplo_parafraseado": "e", "mencoes_aproximadas": 3, "n_reviews_analisadas": 10}]}],
        "eixos": {"linhas": [{"eixo": "ritmo", "por_bucket": {}}]}}
    tid = next(iter(C.indexar(doc)))
    bloco = {"vale_a_pena": [{"texto": "t", "tema_origem": tid}], "talvez_evite": []}
    with pytest.raises(_pc().CondicaoInvalida) as e:
        _pc().motivos_de_retirada("x", bloco, doc)
    assert "taxonomia inteira" in str(e.value)


def test_tema_fora_do_indice_continua_BLOQUEANDO():
    doc = {"slug": "x", "buckets": [], "eixos": {"linhas": []}}
    with pytest.raises(_pc().CondicaoInvalida, match="fora do índice"):
        _pc().motivos_de_retirada("x", {"vale_a_pena": [{"texto": "t", "tema_origem": "POS-Z"}]}, doc)


# ===========================================================================
# (5) [piloto de expansão] Texto de AUTORIA HUMANA e "sem condição publicável"
# ===========================================================================

CORRIGIDO = (RAIZ / "docs" / "arquivo-de-estudos" / "revisao-condicoes"
             / "lote-piloto-18-corrigido")


def _sandbox_de(tmp_path, monkeypatch, slug):
    caminho = RAIZ / "resultado" / f"{slug}.json"
    if not caminho.exists():
        pytest.skip(f"{slug} não publicado neste checkout")
    dir_ = tmp_path / "resultado"
    dir_.mkdir(exist_ok=True)
    (dir_ / f"{slug}.json").write_text(caminho.read_text(encoding="utf-8"),
                                       encoding="utf-8")
    monkeypatch.setattr(_pc(), "RESULTADO_DIR", dir_)
    return dir_


def _origem_com(tmp_path, slug, bloco):
    d = tmp_path / "origem"
    d.mkdir(exist_ok=True)
    (d / f"{slug}.json").write_text(
        json.dumps({"slug": slug, "condicoes": bloco}, ensure_ascii=False),
        encoding="utf-8")
    return d


def _bloco_corrigido(slug):
    p = CORRIGIDO / f"{slug}.json"
    if not p.exists():
        pytest.skip("lote corrigido do piloto ausente neste checkout")
    return json.loads(p.read_text(encoding="utf-8"))["condicoes"]


def test_texto_humano_publica_com_AVISO_e_o_mesmo_texto_sem_origem_nao(
        tmp_path, monkeypatch):
    """C058 (`memories-of-murder` POS-A), texto do dono: "interpretações"
    por "atuações", "figuras" por "personagens" — a abstração que a R12 pede
    e a régua de prefixo reprova. Com a marca de autoria, publica e o aviso
    fica gravado na condição; SEM a marca, a mesma frase é recusada — é a
    trava inteira de sempre."""
    slug = "memories-of-murder"
    res = _sandbox_de(tmp_path, monkeypatch, slug)
    bloco = _bloco_corrigido(slug)
    c058 = next(c for c in bloco["vale_a_pena"] if c["tema_origem"] == "POS-A")
    assert c058["origem"] == "leitura_humana"

    r = _pc().publicar_um(slug, _origem_com(tmp_path, slug, bloco),
                          dry_run=False)
    assert r["avisos"] == {"POS-A": ["ancora_nao_verificavel"]}
    pub = json.loads((res / f"{slug}.json").read_text(encoding="utf-8"))
    gravada = next(c for c in pub["condicoes"]["vale_a_pena"]
                   if c["tema_origem"] == "POS-A")
    assert gravada["avisos"] == ["ancora_nao_verificavel"]

    del c058["origem"]
    with pytest.raises(_pc().CondicaoInvalida) as e:
        _pc().publicar_um(slug, _origem_com(tmp_path, slug, bloco),
                          dry_run=True)
    assert "ancora_nao_verificavel" in str(e.value)


@pytest.mark.parametrize("texto,flag", [
    ("aprecia interpretações fortes de 2 figuras complexas", "digito"),
    ('aprecia "interpretações fortes" de figuras complexas', "aspas"),
    ("aprecia interpretações fortes de figuras complexas e de conduta "
     "ambivalente num filme longo e muito escuro", "comprimento"),
    ("aprecia, como a maioria, interpretações fortes de figuras complexas",
     "quantidade_escrita"),
])
def test_texto_humano_continua_sob_os_validadores_EXATOS(
        tmp_path, monkeypatch, texto, flag):
    """A marca de autoria só tira da trava as flags LÉXICAS. Algarismo,
    aspas, comprimento, quantidade — reprovam o texto do dono como
    reprovam o do modelo."""
    slug = "memories-of-murder"
    _sandbox_de(tmp_path, monkeypatch, slug)
    bloco = _bloco_corrigido(slug)
    c = next(c for c in bloco["vale_a_pena"] if c["tema_origem"] == "POS-A")
    c["texto"] = texto
    with pytest.raises(_pc().CondicaoInvalida) as e:
        _pc().publicar_um(slug, _origem_com(tmp_path, slug, bloco),
                          dry_run=True)
    assert flag in str(e.value)


def test_recusa_do_dono_publica_e_recusa_invalida_bloqueia(tmp_path,
                                                          monkeypatch):
    """C051 (`hard-to-be-a-god` POS-C): recusa do dono, R2. Publica como
    `sem_condicao_publicavel`; com regra fora do conjunto fechado, o filme
    inteiro é recusado."""
    slug = "hard-to-be-a-god"
    res = _sandbox_de(tmp_path, monkeypatch, slug)
    bloco = _bloco_corrigido(slug)
    rec = bloco["sem_condicao_publicavel"]
    assert [(r["tema_origem"], r["regra"], r["origem"]) for r in rec] == [
        ("POS-C", "R2", "leitura_humana")]
    assert "POS-C" not in {c["tema_origem"] for c in bloco["vale_a_pena"]}

    _pc().publicar_um(slug, _origem_com(tmp_path, slug, bloco), dry_run=False)
    pub = json.loads((res / f"{slug}.json").read_text(encoding="utf-8"))
    assert pub["condicoes"]["sem_condicao_publicavel"][0]["motivo"]

    rec[0]["regra"] = "R9"
    with pytest.raises(_pc().CondicaoInvalida) as e:
        _pc().publicar_um(slug, _origem_com(tmp_path, slug, bloco),
                          dry_run=True)
    assert "recusa_regra_invalida" in str(e.value)


def test_par_recusado_precisa_estar_consolidado(tmp_path, monkeypatch):
    """C024 (`force-majeure-2014` NEG-E) foi FORÇADO por POS-B e o dono o
    recusou: POS-B publica com a marca `par_recusado`. Sem a marca, o
    bloco não está consolidado e o filme é recusado — a regra do par não
    depende de alguém lembrar de aplicá-la."""
    slug = "force-majeure-2014"
    _sandbox_de(tmp_path, monkeypatch, slug)
    bloco = _bloco_corrigido(slug)
    base = next(c for c in bloco["vale_a_pena"] if c["tema_origem"] == "POS-B")
    assert base["par_recusado"] == "NEG-E"
    _pc().publicar_um(slug, _origem_com(tmp_path, slug, bloco), dry_run=True)

    del base["par_recusado"]
    with pytest.raises(_pc().CondicaoInvalida) as e:
        _pc().publicar_um(slug, _origem_com(tmp_path, slug, bloco),
                          dry_run=True)
    assert "par não consolidado" in str(e.value)


def test_coluna_vazia_BLOQUEIA_o_filme(sandbox, origem):
    """Coluna vazia é decisão humana: o harness recusa, e o código não
    completa a coluna com outro tema."""
    b = json.loads((origem / f"{SLUG}.json").read_text(encoding="utf-8"))
    b["condicoes"]["vale_a_pena"] = []
    (origem / f"{SLUG}.json").write_text(json.dumps(b, ensure_ascii=False),
                                         encoding="utf-8")
    with pytest.raises(_pc().CondicaoInvalida) as e:
        _pc().publicar_um(SLUG, origem, dry_run=True)
    assert "VAZIA" in str(e.value)


def test_o_motivo_da_recusa_nao_vai_para_a_pagina():
    """O `motivo` fica no JSON de `resultado/` (material de revisão) e sai
    na geração do site — `frontend/build_data.py`, a única ponte entre os
    dois. A regra, o tema e a origem ficam: são proveniência."""
    sys.path.insert(0, str(RAIZ / "frontend"))
    import build_data
    data = {"condicoes": {"sem_condicao_publicavel": [
        {"tema_origem": "POS-C", "lado": "vale_a_pena", "regra": "R2",
         "motivo": "o tema relata dificuldade", "origem": "leitura_humana"}]}}
    build_data.sem_motivo_de_recusa(data)
    assert data["condicoes"]["sem_condicao_publicavel"] == [
        {"tema_origem": "POS-C", "lado": "vale_a_pena", "regra": "R2",
         "origem": "leitura_humana"}]
    assert "motivo" not in json.dumps(data)
    fonte = (RAIZ / "frontend" / "build_data.py").read_text(encoding="utf-8")
    assert "sem_motivo_de_recusa(data)" in fonte.split("def main")[1]
    assert "sem_condicao" not in (RAIZ / "frontend" / "js" / "filme.js"
                                  ).read_text(encoding="utf-8")


# [2026-12-06] Decisão do dono sobre as 12 condições que a trava `condicao_invertida` marcava no ar
# (`invertidas_no_ar.md`, ramo `finetune`): 11 S, retiradas pela REGRA (mesmo tratamento da R13), e 1 N (falso positivo).
# Gabarito do teste, não lista do código (C14.16).
ONZE_RETIRADAS_INVERTIDAS = {
    ("aladdin-2019", "NEG-B"), ("aladdin-2019", "NEG-F"), ("conclave", "NEG-D"),
    ("one-flew-over-the-cuckoos-nest", "NEG-D"), ("poor-things-2023", "NEG-F"),
    ("psycho", "NEG-D"), ("psycho", "NEG-F"), ("terminator-2-judgment-day", "NEG-C"),
    ("the-departed", "NEG-E"), ("the-intouchables", "NEG-F"), ("the-silence-of-the-lambs", "NEG-D"),
}


def _no_ar():
    for p in sorted((RAIZ / "frontend" / "data").glob("*.json")):
        alvo = RAIZ / "resultado" / p.name
        if not alvo.exists():
            continue
        doc = json.loads(alvo.read_text(encoding="utf-8"))
        if doc.get("condicoes"):
            yield p.stem, doc


def test_nenhuma_condicao_no_ar_e_invertida_e_as_onze_sairam():
    """Toda condição de "Talvez evite" no ar passa na trava (o falso positivo do dono incluído pela exceção), as
    onze marcadas S não estão no ar e a de shrek NEG-B, marcada N, está."""
    marcadas, no_ar = [], set()
    for slug, doc in _no_ar():
        for c in doc["condicoes"].get("talvez_evite") or []:
            no_ar.add((slug, c["tema_origem"]))
            if C.condicao_invertida({**c, "lado": "talvez_evite"}):
                marcadas.append((slug, c["tema_origem"], c["texto"]))
    assert marcadas == []
    assert not (ONZE_RETIRADAS_INVERTIDAS & no_ar)
    shrek = json.loads((RAIZ / "resultado" / "shrek.json").read_text(encoding="utf-8"))
    assert C.FALSOS_POSITIVOS_INVERTIDA <= {c["texto"] for c in shrek["condicoes"]["talvez_evite"]}


def test_a_invertida_e_retirada_pela_regra_como_na_r13():
    """Republicar o bloco com a condição invertida de volta: a regra a retira (motivo `condicao_invertida`), sem
    regerar nada; o falso positivo do dono não é retirado."""
    doc = json.loads((RAIZ / "resultado" / "conclave.json").read_text(encoding="utf-8"))
    bloco = json.loads(json.dumps(doc["condicoes"]))
    volta = {"texto": "aceita belos contrastes e boa ambientação, mesmo que o ritmo não os justifique",
             "tema_origem": "NEG-D", "bucket_origem": "negativas",
             "tema_texto": "Fotografia e estilo visuais", "rotulo_forca": "alguns"}
    bloco["talvez_evite"].append(volta)
    assert _pc().motivos_de_retirada("conclave", bloco, doc)["NEG-D"] == _pc().MOTIVO_INVERTIDA == "condicao_invertida"
    limpo, n = _pc().aplicar_retiradas("conclave", bloco, doc)
    assert n == 1 and limpo["talvez_evite"] == doc["condicoes"]["talvez_evite"]
    shrek = json.loads((RAIZ / "resultado" / "shrek.json").read_text(encoding="utf-8"))
    assert "NEG-B" not in _pc().motivos_de_retirada("shrek", shrek["condicoes"], shrek)


def test_nada_no_ar_seria_retirado_numa_republicacao():
    """[2026-12-06] Decisão do dono: as 2 condições de eixo `livre` que estavam no ar (im-still-here-2024 POS-E,
    mother-2017 POS-A) saíram pela regra já fechada, sem regeração. Daqui em diante o bloco no ar é ponto fixo da
    regra: nenhum motivo (R13, eixo `livre`, condição invertida) retira nada dele, e nenhuma coluna fica vazia."""
    pendentes = [(slug, t["tema_origem"], t["motivo"])
                 for slug, doc in _no_ar()
                 for t in _pc().condicoes_retiradas(slug, doc["condicoes"], doc)]
    assert pendentes == []
    for slug, doc in _no_ar():
        assert all(doc["condicoes"].get(l) for l in C.LADOS), slug
    for slug, tema in (("im-still-here-2024", "POS-E"), ("mother-2017", "POS-A")):
        doc = json.loads((RAIZ / "resultado" / f"{slug}.json").read_text(encoding="utf-8"))
        assert tema not in {c["tema_origem"] for l in C.LADOS for c in doc["condicoes"][l]}
