"""Adaptador de importação MANUAL do Letterboxd -> `dados/bruto/<slug>/`.

O Letterboxd bloqueia a coleta automatizada; o dono exporta à mão, pelo
navegador, dois arquivos por filme:

    meta.json       slug, titulo, ano, tmdb_id, histograma, total_notas, coletado_em
    reviews.jsonl   review_id, url, usuario, nota, data, spoiler, review
                    (ou `texto`, formato dos lotes 8-9: o id vira o da url, o original vai ao meta)

Este script grava o MESMO formato que o coletor produz (`bruto.ReviewBruta` +
`meta.json`), então o resto do pipeline não sabe a diferença. **Nenhuma
requisição ao Letterboxd** — a única rede é o TMDB, pelo caminho normal da
ficha (`ficha.buscar_ficha`), para provar a identidade.

    python scripts/importar_manual.py --meta M.json --reviews R.jsonl [--dry-run]
    python scripts/importar_manual.py --pasta dados/importacao/boogie-nights
    python scripts/importar_manual.py --lote "Lotes Letterboxd/lote10" [--dry-run]

Formato `espectro-export-v1` (docs/FORMATO_EXPORTACAO.md, aval do dono em 2026-12-06): o meta
declara `formato` e o arquivo passa a ser ESTRITO (campo desconhecido, `texto`, id que não é o
caminho da url, `data: ""`, nota sem casa decimal, histograma sem as 10 chaves e `coletado_em`
sem hora e fuso recusam). Arquivo sem `formato` segue o caminho de antes, inalterado. `--lote`
confere o `lote.json` contra as pastas antes de importar qualquer filme.

Decisões (cada uma com a razão, para o dono poder discordar):

- **Recusa do arquivo INTEIRO** (nada é gravado) se faltar campo obrigatório,
  houver nota fora de 0,5-5,0 (ou fora da grade de meias-estrelas), histograma
  cuja soma não bata com `total_notas`, ou uma review cujo `review_id`/`url`
  aponte para OUTRO filme (arquivo misturado).
- **Identidade**: o `tmdb_id` do meta é conferido contra o TMDB por
  `buscar_ficha` (título por igualdade normalizada, duração >= 40 min) e o ano
  contra o do TMDB (tolerância de 1, a mesma da etapa 2). Divergência ->
  QUARENTENA (`dados/importacao/_quarentena/<slug>/`), nada vai para o bruto.
- **spoiler**: o coletor persistia `spoiler_flag` e NÃO excluía na coleta; quem
  exclui é `selecao.selecionar(excluir_spoiler=True)`, o default de produção.
  Aqui acontece o mesmo: o flag é gravado e a seleção decide. (Diferença que
  vale saber: no coletor o texto de uma review-spoiler era o placeholder do
  Letterboxd; na exportação manual vem o texto real. A seleção não o lê.)
- **data**: vem do DIÁRIO e pode não ser a data de publicação. O meta registra
  isso e o adaptador NÃO calcula `janela_temporal` nem `dias_por_100_paginas`.
- **pagina_origem**: não existe na exportação manual. Fica 1 (constante) e o
  meta diz que é "nao_aplicavel"; sem `orcamento_paginas_por_nivel` no meta a
  seleção não estratifica por profundidade.
- **Duplicata**: chave primária `review_id`; secundária `url` (o `id` do coletor
  é `viewing:<n>`, a `url` é a mesma da exportação — sem isso a dedupe contra o
  bruto antigo nunca casaria).
- **Países (`ficha.paises`)**: nem o coletor nem `buscar_ficha` preenchem — a
  lista (ISO 3166-1, ordem do TMDB) sempre veio de um passo EDITORIAL depois
  (`medir_editorial.py`, `preparar_publicacao_29.py`), lendo
  `production_countries` do detalhe do TMDB. Um filme importado sem esse passo
  chegava à publicação com `ficha.paises` vazio (e `test_paises_editorial`
  exige). Aqui o adaptador lê o MESMO detalhe (cache
  `dados/cache/_tmdb_detalhe/<id>.json`, o que o teste de países confere) e
  grava `paises_tmdb` no meta; `ficha_com_paises` o põe na ficha. TMDB sem
  país -> recusa clara.
- **Mesmo usuário, mais de uma review**: a seleção NÃO tem regra por autor
  (`autor_hash` só existe para medir diversidade). Todas são gravadas e o
  relatório lista os casos; nenhuma regra é inventada aqui.
"""
from __future__ import annotations

import argparse
import hashlib
import html.parser
import json
import re
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

RAIZ = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RAIZ / "src")]

from espectro24.atomico import escrever_atomico  # noqa: E402
from espectro24.bruto import (  # noqa: E402
    ReviewBruta, autor_hash, carregar, persistir)
from espectro24.buckets import NIVEIS  # noqa: E402

ORIGEM = "importacao_manual"
DURACAO_MIN_LONGA = 40
TOLERANCIA_ANO = 1
CAMPOS_META = ("slug", "titulo", "ano", "tmdb_id", "histograma",
               "total_notas", "coletado_em")
CAMPOS_REVIEW = ("review_id", "url", "usuario", "nota", "data", "spoiler",
                 "review")
RAIZ_IMPORTACAO = RAIZ / "dados" / "importacao"
RAIZ_BRUTO = RAIZ / "dados" / "bruto"
CACHE_FICHA = RAIZ / "dados" / "cache" / "ficha_importacao"
CACHE_DETALHE_TMDB = RAIZ / "dados" / "cache" / "_tmdb_detalhe"

_SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9\-_.]*$")

FORMATO_V1 = "espectro-export-v1"
FORMATOS_CONHECIDOS = (FORMATO_V1,)
CAMPOS_LOTE = ("formato", "lote", "exportado_em", "filmes")
URL_BASE = "https://letterboxd.com"


class LinhaDescartada(ValueError):
    """Defeito de exportação de UMA linha que a descarta sem recusar o arquivo (decisão do dono,
    2026-12-01): `review_id` fora do padrão `/<usuario>/film/<slug>/` (o exportador pôs um nome de
    exibição com "/") ou texto da review vazio. A linha não entra, o relatório e o meta a contam."""


class ImportacaoRecusada(ValueError):
    """O arquivo inteiro é recusado; nada é gravado."""


class IdentidadeDivergente(ImportacaoRecusada):
    """A identidade (TMDB) não confere: o material vai para a quarentena."""


# --------------------------------------------------------------------------
# normalização e validação (funções puras)
# --------------------------------------------------------------------------

# HTML no texto da review (decisão da master, 2026-12-14). O lote 10 trouxe as reviews longas — as que
# a listagem do Letterboxd recolhe, contadas como `cortadas` no manifesto — com o texto integral em HTML
# cru (`<p>`, `<br />`, `<i>`, `<a href=...>`, `&#039;`, `&quot;`). A review com HTML é convertida para
# texto puro ANTES de gravar o bruto, de forma determinística: `<p>` e `<br>` viram quebra de linha, as
# demais tags saem (o link fica só com o texto dele) e as entidades são decodificadas. Se, depois da
# conversão, sobrar qualquer tag (ex.: `&lt;p&gt;` decodificado), o arquivo é recusado.
# Só NOMES DE ELEMENTO HTML contam como tag: texto do autor entre sinais de menor e maior ("<shrug>",
# "<Todos moriremos>", "<waves hands vaguely at the distance>", achados na varredura de 2026-12-14) não é
# HTML e fica como está.
ELEMENTOS_HTML = ("a", "abbr", "b", "big", "blockquote", "br", "center", "cite", "code", "del", "div", "em",
                  "font", "h1", "h2", "h3", "h4", "h5", "h6", "hr", "i", "iframe", "img", "ins", "li", "ol",
                  "p", "pre", "q", "s", "small", "span", "strike", "strong", "sub", "sup", "table", "td",
                  "th", "tr", "u", "ul")
RE_TAG = re.compile(r"</?(?:" + "|".join(ELEMENTOS_HTML) + r")(?:\s[^<>]*)?/?>", re.IGNORECASE)
RE_ENTIDADE = re.compile(r"&(?:#[0-9]+|#[xX][0-9A-Fa-f]+|[A-Za-z][A-Za-z0-9]{1,31});")


class _TextoDeHtml(html.parser.HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.partes: list[str] = []

    def handle_starttag(self, tag, attrs):
        if tag in ("p", "br"):
            self.partes.append("\n")

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)

    def handle_data(self, data):
        self.partes.append(data)


def tem_html(texto: str) -> bool:
    return bool(RE_TAG.search(texto) or RE_ENTIDADE.search(texto))


def texto_de_html(texto: str) -> str:
    """Texto puro de uma review em HTML. Função pura e determinística."""
    conv = _TextoDeHtml()
    conv.feed(texto)
    conv.close()
    return "".join(conv.partes).strip()


def normalizar_slug(valor: str) -> str:
    """`/film/boogie-nights/` -> `boogie-nights` (também aceita URL completa)."""
    if not isinstance(valor, str) or not valor.strip():
        raise ImportacaoRecusada(f"slug ausente ou vazio: {valor!r}")
    s = valor.strip()
    s = re.sub(r"^https?://[^/]+", "", s)
    partes = [p for p in s.split("?")[0].split("#")[0].split("/") if p]
    if len(partes) == 2 and partes[0] == "film":
        partes = partes[1:]
    if len(partes) != 1 or partes[0] == "film" or not _SLUG_RE.match(partes[0]):
        raise ImportacaoRecusada(f"slug não normalizável: {valor!r}")
    return partes[0]


def _nota_valida(n) -> float:
    if isinstance(n, bool) or not isinstance(n, (int, float)):
        raise ImportacaoRecusada(f"nota não numérica: {n!r}")
    f = float(n)
    if not (0.5 <= f <= 5.0):
        raise ImportacaoRecusada(f"nota fora de 0,5-5: {n!r}")
    if f not in NIVEIS:
        raise ImportacaoRecusada(f"nota fora da grade de meias-estrelas: {n!r}")
    return f


def validar_histograma(hist, total_notas) -> dict[str, int]:
    """Normaliza as chaves para a forma do coletor (`"1.0"`) e confere a soma."""
    if not isinstance(hist, dict) or not hist:
        raise ImportacaoRecusada("histograma ausente ou vazio")
    if isinstance(total_notas, bool) or not isinstance(total_notas, int) or total_notas <= 0:
        raise ImportacaoRecusada(f"total_notas inválido: {total_notas!r}")
    saida: dict[str, int] = {}
    for k, v in hist.items():
        try:
            nivel = float(k)
        except (TypeError, ValueError):
            raise ImportacaoRecusada(f"histograma com chave inválida: {k!r}")
        if nivel not in NIVEIS:
            raise ImportacaoRecusada(f"histograma com nível inexistente: {k!r}")
        if isinstance(v, bool) or not isinstance(v, int) or v < 0:
            raise ImportacaoRecusada(f"histograma com contagem inválida em {k!r}: {v!r}")
        chave = str(nivel)
        if chave in saida:
            raise ImportacaoRecusada(f"histograma com nível repetido: {k!r}")
        saida[chave] = v
    for n in NIVEIS:
        saida.setdefault(str(n), 0)
    soma = sum(saida.values())
    if soma != total_notas:
        raise ImportacaoRecusada(
            f"histograma não bate com total_notas: soma={soma} total_notas={total_notas}")
    return {str(n): saida[str(n)] for n in NIVEIS}


def validar_meta(meta) -> dict:
    """Devolve o meta normalizado (slug limpo, histograma na forma do coletor)."""
    if not isinstance(meta, dict):
        raise ImportacaoRecusada("meta.json não é um objeto")
    formato = _formato_declarado(meta, "meta.json")
    if formato == FORMATO_V1:
        _sem_campo_desconhecido(meta, CAMPOS_META + ("formato",), "meta.json")
        _histograma_v1(meta.get("histograma"))
        _iso_com_hora_e_fuso(meta.get("coletado_em"), "meta.json: coletado_em")
    faltando = [c for c in CAMPOS_META if meta.get(c) in (None, "", {})]
    if faltando:
        raise ImportacaoRecusada(f"meta.json sem campo obrigatório: {', '.join(faltando)}")
    slug = normalizar_slug(meta["slug"])
    if not isinstance(meta["titulo"], str) or not meta["titulo"].strip():
        raise ImportacaoRecusada("titulo inválido")
    try:
        ano = int(meta["ano"])
        tmdb_id = int(str(meta["tmdb_id"]).strip())
    except (TypeError, ValueError):
        raise ImportacaoRecusada(f"ano/tmdb_id não numéricos: {meta['ano']!r}/{meta['tmdb_id']!r}")
    if not (1880 <= ano <= 2100) or tmdb_id <= 0:
        raise ImportacaoRecusada(f"ano/tmdb_id fora do plausível: {ano}/{tmdb_id}")
    try:
        datetime.fromisoformat(str(meta["coletado_em"]))
    except ValueError:
        raise ImportacaoRecusada(f"coletado_em não é ISO-8601: {meta['coletado_em']!r}")
    saida = {
        "slug": slug, "titulo": meta["titulo"].strip(), "ano": ano,
        "tmdb_id": tmdb_id, "coletado_em": str(meta["coletado_em"]),
        "total_notas": meta["total_notas"],
        "histograma": validar_histograma(meta["histograma"], meta["total_notas"]),
    }
    if formato:
        saida["formato"] = formato
    return saida


def _formato_declarado(obj: dict, onde: str) -> str | None:
    """`None` quando o arquivo não declara formato (caminho de antes); versão desconhecida recusa."""
    if "formato" not in obj:
        return None
    f = obj["formato"]
    if f not in FORMATOS_CONHECIDOS:
        raise ImportacaoRecusada(
            f"{onde}: formato desconhecido {f!r} (conhecidos: {', '.join(FORMATOS_CONHECIDOS)})")
    return f


def _sem_campo_desconhecido(obj: dict, permitidos: tuple, onde: str) -> None:
    extras = sorted(set(obj) - set(permitidos))
    if extras:
        raise ImportacaoRecusada(f"{onde}: campo desconhecido no formato {FORMATO_V1}: "
                                 f"{', '.join(extras)}")


def _histograma_v1(hist) -> None:
    """v1: as 10 chaves, nenhuma faltando nem repetida. Cada nível com uma casa decimal (`"1.0"`); o nível
    inteiro também vale sem casa (`"1"`), forma do exportador dos lotes 17-19 (aval do Pedro em 2026-12-15).
    `"1.00"`, `"01"` ou `"1"` e `"1.0"` juntos continuam recusando."""
    esperadas = [f"{n:.1f}" for n in NIVEIS]
    aceitas = {f"{n:.1f}": f"{n:.1f}" for n in NIVEIS} | {f"{int(n)}": f"{n:.1f}" for n in NIVEIS if n == int(n)}
    if not isinstance(hist, dict) or any(k not in aceitas for k in hist) or \
            sorted(aceitas[k] for k in hist) != sorted(esperadas):
        recebidas = sorted(hist) if isinstance(hist, dict) else hist
        raise ImportacaoRecusada(f"meta.json: histograma no formato {FORMATO_V1} exige as chaves "
                                 f"{esperadas} (nível inteiro também sem casa: \"1\"); veio {recebidas!r}")


def _iso_com_hora_e_fuso(valor, onde: str) -> None:
    try:
        d = datetime.fromisoformat(str(valor))
    except ValueError:
        raise ImportacaoRecusada(f"{onde} não é ISO-8601: {valor!r}")
    if "T" not in str(valor) or d.tzinfo is None:
        raise ImportacaoRecusada(f"{onde} sem hora e fuso (formato {FORMATO_V1}): {valor!r}")


def _review_v1(linha: dict, n_linha: int) -> None:
    """As regras do v1 que o caminho antigo tolera. O resto da validação é a mesma."""
    _sem_campo_desconhecido(linha, CAMPOS_REVIEW, f"linha {n_linha}")
    rid, url = linha.get("review_id"), linha.get("url")
    if not isinstance(rid, str) or not rid.startswith("/") or not rid.endswith("/"):
        raise ImportacaoRecusada(
            f"linha {n_linha}: review_id no formato {FORMATO_V1} é o caminho da url "
            f"(/usuario/film/slug/): {rid!r}")
    if url != URL_BASE + rid:
        raise ImportacaoRecusada(
            f"linha {n_linha}: url deve ser {URL_BASE!r} + review_id ({url!r} x {rid!r})")
    if linha.get("data") == "":
        raise ImportacaoRecusada(f"linha {n_linha}: data vazia (no formato {FORMATO_V1}, use null)")
    nota = linha.get("nota")
    if not isinstance(nota, float):
        raise ImportacaoRecusada(
            f"linha {n_linha}: nota sem casa decimal (formato {FORMATO_V1}): {nota!r}")


def _data_valida(d) -> str | None:
    """`null` é aceito (a chave TEM de existir): a exportação traz `data: null` nas reviews sem data
    de diário (~2,5% no lote 2026); `ReviewBruta.data` já é opcional, nada na seleção a lê, e o
    meta registra quantas ficaram sem data (`reviews_sem_data`).

    A string VAZIA (`""`, exatamente) vale `null` — decisão do dono (2026-12-01): os lotes 5-7
    trazem `""` onde os anteriores traziam `null` (8 a 35 por arquivo), mesma semântica. Qualquer
    outro texto que não é AAAA-MM-DD válida (espaços inclusive) continua recusando o arquivo."""
    if d is None or d == "":
        return None
    if not isinstance(d, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", d):
        raise ImportacaoRecusada(f"data fora do formato AAAA-MM-DD: {d!r}")
    try:
        datetime.strptime(d, "%Y-%m-%d")
    except ValueError:
        raise ImportacaoRecusada(f"data inexistente: {d!r}")
    return d


_URL_REVIEW_RE = re.compile(r"https?://(?:www\.)?letterboxd\.com(/[^/]+/film/[^/]+/(?:\d+/)?)")


def _normalizar_export_2026_12(linha: dict, n_linha: int,
                               ids_exportados: dict | None) -> dict:
    """Formato do exportador dos lotes 8-9 (decisão do dono, 2026-12-06): o texto vem em `texto` (era
    `review`) e o `review_id` vem como número (lote 8) ou como `usuario/film/slug/` sem a barra
    inicial (lote 9). Só a linha que traz `texto` entra aqui; o formato antigo segue intacto.

    O id passa a ser DERIVADO da `url` (`/usuario/film/slug/[n/]`, o mesmo padrão de antes); o
    original fica em `ids_exportados` (vai para o meta). Um `review_id` textual que não bate com a
    url, um id de outro tipo, `review` e `texto` juntos ou uma url fora do padrão recusam o arquivo."""
    if "texto" not in linha:
        return linha
    if "review" in linha:
        raise ImportacaoRecusada(f"linha {n_linha}: `review` e `texto` na mesma linha")
    url = linha.get("url")
    m = _URL_REVIEW_RE.fullmatch(url.strip()) if isinstance(url, str) else None
    if not m:
        raise ImportacaoRecusada(f"linha {n_linha}: url fora do padrão de review: {url!r}")
    canonico = m.group(1)
    original = linha.get("review_id")
    if isinstance(original, bool) or not isinstance(original, (int, str)):
        raise ImportacaoRecusada(f"linha {n_linha}: review_id de tipo inválido: {original!r}")
    if isinstance(original, int):
        if original <= 0:
            raise ImportacaoRecusada(f"linha {n_linha}: review_id numérico inválido: {original!r}")
    elif "/" + original.strip().lstrip("/") != canonico:
        raise ImportacaoRecusada(
            f"linha {n_linha}: review_id não confere com a url ({original!r} x {canonico!r})")
    if ids_exportados is not None and original != canonico:
        ids_exportados[canonico] = original
    nova = {k: v for k, v in linha.items() if k != "texto"}
    nova["review"] = linha["texto"]
    nova["review_id"] = canonico
    return nova


def validar_review(linha: dict, n_linha: int, slug: str,
                   ids_exportados: dict | None = None,
                   formato: str | None = None,
                   convertidas: list | None = None) -> ReviewBruta:
    if not isinstance(linha, dict):
        raise ImportacaoRecusada(f"linha {n_linha}: não é um objeto")
    if formato == FORMATO_V1:
        _review_v1(linha, n_linha)
    else:
        linha = _normalizar_export_2026_12(linha, n_linha, ids_exportados)
    faltando = [c for c in CAMPOS_REVIEW if c not in linha or (linha[c] is None and c != "data")]
    if faltando:
        raise ImportacaoRecusada(f"linha {n_linha}: sem campo obrigatório: {', '.join(faltando)}")
    if isinstance(linha["review"], str) and not linha["review"].strip():
        raise LinhaDescartada("review_vazia")
    for c in ("review_id", "url", "usuario", "review"):
        if not isinstance(linha[c], str) or not linha[c].strip():
            raise ImportacaoRecusada(f"linha {n_linha}: campo {c!r} vazio ou não textual")
    if not isinstance(linha["spoiler"], bool):
        raise ImportacaoRecusada(f"linha {n_linha}: spoiler não booleano: {linha['spoiler']!r}")
    try:
        nota = _nota_valida(linha["nota"])
        data = _data_valida(linha["data"])
    except ImportacaoRecusada as e:
        raise ImportacaoRecusada(f"linha {n_linha}: {e}")
    rid = linha["review_id"].strip()
    # O film-slug está em `/<usuario>/film/<slug>/[n/]`; arquivo com review de
    # outro filme é arquivo misturado, não material parcial.
    m = re.fullmatch(r"/([^/]+)/film/([^/]+)/(?:\d+/)?", rid)
    if not m:
        raise LinhaDescartada("review_id_fora_do_padrao")
    if m.group(2) != slug:
        raise ImportacaoRecusada(
            f"linha {n_linha}: review_id de outro filme ({m.group(2)!r} != {slug!r})")
    if m.group(1) != linha["usuario"].strip():
        raise ImportacaoRecusada(
            f"linha {n_linha}: review_id de outro usuário ({m.group(1)!r} != {linha['usuario']!r})")
    texto = linha["review"]
    if tem_html(texto):
        texto = texto_de_html(texto)
        if convertidas is not None:
            convertidas.append(rid)
    if RE_TAG.search(texto):
        raise ImportacaoRecusada(
            f"linha {n_linha}: sobrou tag HTML depois da conversão ({RE_TAG.search(texto).group(0)!r})")
    if not texto.strip():
        raise LinhaDescartada("review_vazia")
    return ReviewBruta(
        id=rid, nivel=nota, texto=texto, n_chars=len(texto),
        spoiler_flag=linha["spoiler"], pagina_origem=1,
        url=linha["url"].strip(), autor_hash=autor_hash(linha["usuario"].strip()),
        truncada=False, texto_completo=True, data=data,
        ordenacao_origem=ORIGEM)


def ler_reviews(caminho: Path, slug: str,
                descartes: list[dict] | None = None,
                ids_exportados: dict | None = None,
                formato: str | None = None,
                convertidas: list | None = None) -> list[ReviewBruta]:
    """Lê o jsonl INTEIRO. Linha corrompida recusa o arquivo (aqui NÃO se ignora
    linha ruim em silêncio: o material é pequeno e foi feito à mão). A exceção
    estreita é `LinhaDescartada`: a linha sai e vai para `descartes` (linha e
    motivo), que o relatório e o meta contam.

    As linhas são separadas SÓ por "\n": `str.splitlines()` também parte em
    U+2028/U+2029/U+0085, que o JSON permite cru dentro de uma string (o lote 6
    e o 7 trazem U+2028 no texto de uma review) e partia uma linha válida."""
    brutas: list[ReviewBruta] = []
    texto = Path(caminho).read_text(encoding="utf-8")
    n = 0
    for i, linha in enumerate(texto.split("\n"), 1):
        if not linha.strip():
            continue
        n += 1
        try:
            obj = json.loads(linha)
        except ValueError as e:
            raise ImportacaoRecusada(f"linha {i}: JSON inválido ({e})")
        try:
            brutas.append(validar_review(obj, i, slug, ids_exportados, formato, convertidas))
        except LinhaDescartada as e:
            if descartes is not None:
                descartes.append({"linha": i, "motivo": str(e)})
    if not brutas:
        raise ImportacaoRecusada("reviews.jsonl sem nenhuma review")
    return brutas


def usuarios_repetidos(caminho: Path) -> dict[str, list[dict]]:
    """`{usuario: [{review_id, nota, n_chars, spoiler}, ...]}` só dos repetidos."""
    por: dict[str, list[dict]] = {}
    for linha in Path(caminho).read_text(encoding="utf-8").split("\n"):
        if not linha.strip():
            continue
        o = json.loads(linha)
        por.setdefault(o["usuario"], []).append(
            {"review_id": o["review_id"], "nota": o["nota"],
             "n_chars": len(o["review"] if "review" in o else o["texto"]), "spoiler": o["spoiler"]})
    return {u: v for u, v in por.items() if len(v) > 1}


def sha256_arquivo(p: Path) -> str:
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


# --------------------------------------------------------------------------
# identidade (TMDB, pelo caminho normal da ficha)
# --------------------------------------------------------------------------

FichaFn = Callable[[dict], tuple]


def chave_tmdb() -> str:
    """A chave do TMDB, do ambiente ou do `.env`. Lê SÓ essa chave: `load_dotenv`
    despejaria no ambiente do processo as de todos os providers, e quem importa
    este módulo (testes, outros scripts) herdaria isso."""
    import os
    from dotenv import dotenv_values
    chave = os.environ.get("TMDB_API_KEY") or dotenv_values(RAIZ / ".env").get("TMDB_API_KEY")
    if not chave:
        raise ImportacaoRecusada("TMDB_API_KEY ausente: identidade não verificável")
    return chave


def ficha_normal(identidade: dict) -> tuple:
    """`buscar_ficha` com a identidade do meta — o MESMO caminho de produção."""
    from espectro24.ficha import buscar_ficha
    return buscar_ficha(identidade["titulo"], identidade["ano"], CACHE_FICHA,
                        api_key=chave_tmdb(), identidade=identidade)


PaisesFn = Callable[[int], list]


def validar_paises(paises, tmdb_id) -> list[str]:
    """Lista de códigos ISO 3166-1 alfa-2, sem repetição; vazia é recusa."""
    if (not isinstance(paises, list) or not paises
            or not all(isinstance(p, str) and re.fullmatch(r"[A-Z]{2}", p) for p in paises)
            or len(set(paises)) != len(paises)):
        raise ImportacaoRecusada(
            f"TMDB {tmdb_id}: production_countries ausente/inválido ({paises!r}); "
            "a ficha não pode ser publicada sem `paises`")
    return list(paises)


def paises_do_tmdb(tmdb_id: int, *, cache: Path | None = None, session=None) -> list[str]:
    """`production_countries` do detalhe do TMDB (cache `_tmdb_detalhe`, o que
    `test_paises_editorial` confere), como lista ISO na ordem do TMDB."""
    cache = Path(cache) if cache else CACHE_DETALHE_TMDB
    arq = cache / f"{tmdb_id}.json"
    if arq.exists():
        det = json.loads(arq.read_text(encoding="utf-8"))
    else:
        import requests
        chave = chave_tmdb()
        r = (session or requests).get(
            f"https://api.themoviedb.org/3/movie/{tmdb_id}",
            params={"api_key": chave, "language": "en-US"}, timeout=30)
        r.raise_for_status()
        det = r.json()
        if int(det.get("id") or 0) != int(tmdb_id):
            raise ImportacaoRecusada(f"TMDB devolveu outro id ({det.get('id')}) para {tmdb_id}")
        cache.mkdir(parents=True, exist_ok=True)
        arq.write_text(json.dumps(det, ensure_ascii=False, indent=2), encoding="utf-8")
    return validar_paises([c.get("iso_3166_1") for c in det.get("production_countries") or []],
                          tmdb_id)


def ficha_com_paises(ficha: dict, meta_bruto: dict) -> dict:
    """A ficha com `paises` do meta do bruto. Falta de `paises_tmdb` é erro, não
    lista vazia: publicar sem país é exatamente o que este passo existe para evitar."""
    paises = validar_paises(meta_bruto.get("paises_tmdb"), ficha.get("tmdb_id"))
    return {**ficha, "paises": paises}


def identidade_do_import(meta: dict) -> dict:
    return {"slug": meta["slug"], "titulo": meta["titulo"], "ano": meta["ano"],
            "tmdb_id_letterboxd": meta["tmdb_id"], "fonte": ORIGEM}


def verificar_identidade(meta: dict, ficha_fn: FichaFn) -> dict:
    """Levanta `IdentidadeDivergente` se o TMDB não comprovar a obra.

    Confere (1) título e duração >= 40 min, dentro de `buscar_ficha`, e
    (2) duração e ano de novo aqui, de forma independente: quem importa não
    confia só no `None`/dict de um chamador.
    """
    ident = identidade_do_import(meta)
    ficha, aviso, descarte = ficha_fn(ident)
    if ficha is None:
        motivo = (descarte or {}).get("motivo") or "ficha_indisponivel"
        raise IdentidadeDivergente(f"{motivo}: {aviso}")
    if int(ficha.get("tmdb_id") or 0) != meta["tmdb_id"]:
        raise IdentidadeDivergente(
            f"tmdb_id da ficha ({ficha.get('tmdb_id')}) != meta ({meta['tmdb_id']})")
    dur = ficha.get("duracao_min")
    if dur is None or dur < DURACAO_MIN_LONGA:
        raise IdentidadeDivergente(f"duração {dur!r} < {DURACAO_MIN_LONGA} min")
    ano_tmdb = ((ficha.get("identidade") or {}).get("ano_tmdb")
                or ficha.get("ano"))
    if ano_tmdb is None or abs(int(ano_tmdb) - meta["ano"]) > TOLERANCIA_ANO:
        raise IdentidadeDivergente(
            f"ano do meta ({meta['ano']}) vs TMDB ({ano_tmdb}): diferença > {TOLERANCIA_ANO}")
    return ficha


# --------------------------------------------------------------------------
# importação
# --------------------------------------------------------------------------

def _agora() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _meta_do_bruto(meta: dict, brutas: list[ReviewBruta], arquivos: dict,
                   resumo: dict, agora: str) -> dict:
    por_nivel: dict[str, int] = {}
    for r in brutas:
        por_nivel[str(r.nivel)] = por_nivel.get(str(r.nivel), 0) + 1
    return {
        "slug": meta["slug"],
        "coletado_em": meta["coletado_em"],
        "versao_coletor": ORIGEM,
        "ordenacao_usada": ORIGEM,
        "histograma_bruto": meta["histograma"],
        "total_notas": meta["total_notas"],
        "contagem_bruta_por_nivel": dict(sorted(por_nivel.items(), key=lambda kv: float(kv[0]))),
        "ano_lancamento": meta["ano"],
        "ano_fonte": ORIGEM,
        "identidade_letterboxd": identidade_do_import(meta),
        "importacao_manual": {
            "origem": ORIGEM,
            "importado_em": agora,
            "arquivos": arquivos,
            **resumo,
            "data_semantica": "diario: pode NAO ser a data de publicacao da review",
            "reviews_sem_data": sum(1 for r in brutas if r.data is None),
            "janela_temporal": "nao_calculada (depende de data)",
            "pagina_origem": "nao_aplicavel: constante 1, sem estratificacao por profundidade",
            "ordenacao_do_export": "desconhecida (o arquivo nao a declara)",
            "texto": "integral declarado pelo exportador (truncada=false)",
            "spoiler": "flag gravado; a exclusao e da selecao (excluir_spoiler=True)",
            "identidade": "tmdb_id do meta conferido no TMDB por buscar_ficha",
        },
    }


def importar(arq_meta: Path, arq_reviews: Path, *,
             raiz_bruto: Path = RAIZ_BRUTO,
             raiz_importacao: Path = RAIZ_IMPORTACAO,
             ficha_fn: FichaFn = ficha_normal,
             paises_fn: PaisesFn = paises_do_tmdb,
             dry_run: bool = False,
             agora: str | None = None) -> dict:
    """Importa UM filme. Devolve o relatório; levanta `ImportacaoRecusada`.

    Ordem: valida tudo (sem tocar o disco) -> confere identidade (TMDB) ->
    grava. Qualquer recusa antes da gravação deixa `dados/bruto` intacto.
    """
    arq_meta, arq_reviews = Path(arq_meta), Path(arq_reviews)
    try:
        bruto_meta = json.loads(arq_meta.read_text(encoding="utf-8"))
    except ValueError as e:
        raise ImportacaoRecusada(f"meta.json inválido: {e}")
    meta = validar_meta(bruto_meta)
    slug = meta["slug"]
    descartes: list[dict] = []
    ids_exportados: dict = {}
    formato = meta.get("formato")
    if formato == FORMATO_V1 and arq_meta.parent.name != slug and arq_meta.name == "meta.json":
        raise ImportacaoRecusada(
            f"pasta {arq_meta.parent.name!r} não é o slug do meta ({slug!r})")
    convertidas: list[str] = []
    brutas = ler_reviews(arq_reviews, slug, descartes, ids_exportados, formato, convertidas)

    ids_no_arquivo: dict[str, ReviewBruta] = {}
    duplicadas_no_arquivo = 0
    for r in brutas:
        if r.id in ids_no_arquivo:
            duplicadas_no_arquivo += 1
            continue
        ids_no_arquivo[r.id] = r
    unicas = list(ids_no_arquivo.values())

    try:
        verificar_identidade(meta, ficha_fn)
    except IdentidadeDivergente as e:
        if not dry_run:
            destino = Path(raiz_importacao) / "_quarentena" / slug
            destino.mkdir(parents=True, exist_ok=True)
            shutil.copy2(arq_meta, destino / "meta.json")
            shutil.copy2(arq_reviews, destino / "reviews.jsonl")
            escrever_atomico(destino / "motivo.json", json.dumps(
                {"motivo": str(e), "em": agora or _agora()}, ensure_ascii=False, indent=2) + "\n")
        raise

    # só depois da identidade provada: país de obra não comprovada não interessa
    paises = validar_paises(paises_fn(meta["tmdb_id"]), meta["tmdb_id"])

    meta_antigo, existentes = carregar(slug, raiz=raiz_bruto)
    ids_existentes = {r.id for r in existentes}
    urls_existentes = {r.url for r in existentes if r.url}
    novas: list[ReviewBruta] = []
    ja_por_id = ja_por_url = 0
    for r in unicas:
        if r.id in ids_existentes:
            ja_por_id += 1
        elif r.url in urls_existentes:
            ja_por_url += 1
        else:
            novas.append(r)

    agora = agora or _agora()
    arquivos = {"meta": {"nome": arq_meta.name, "sha256": sha256_arquivo(arq_meta)},
                "reviews": {"nome": arq_reviews.name, "sha256": sha256_arquivo(arq_reviews)}}
    resumo = {"n_linhas_arquivo": len(brutas) + len(descartes),
              "n_linhas_descartadas": len(descartes),
              "linhas_descartadas": descartes,
              "n_duplicadas_no_arquivo": duplicadas_no_arquivo,
              "n_ja_existentes_por_id": ja_por_id,
              "n_ja_existentes_por_url": ja_por_url,
              "n_novas": len(novas),
              "n_reviews_convertidas_de_html": len(convertidas)}
    if formato:
        resumo["formato"] = formato
    if ids_exportados:
        # formato dos lotes 8-9: id derivado da url; o original do exportador fica registrado
        resumo["review_id"] = "derivado da url (o exportador trouxe outro id)"
        resumo["review_ids_exportados"] = ids_exportados

    novo_meta = _meta_do_bruto(meta, unicas, arquivos, resumo, agora)
    novo_meta["paises_tmdb"] = paises
    modo = "novo"
    if meta_antigo:
        # Já existe bruto deste filme (coletor ou importação anterior): o meta
        # existente NÃO é sobrescrito — ele descreve a coleta que gerou aquelas
        # reviews (orçamento de páginas, ordenação). A importação entra como
        # bloco aditivo; a mesma dupla de arquivos (mesmos sha256) não é
        # registrada duas vezes.
        modo = "mescla"
        anteriores = list(meta_antigo.get("importacoes_manuais") or [])
        ja_vistos = [a.get("arquivos") for a in anteriores]
        if isinstance(meta_antigo.get("importacao_manual"), dict):
            ja_vistos.append(meta_antigo["importacao_manual"].get("arquivos"))
        novo_meta = dict(meta_antigo)
        novo_meta["paises_tmdb"] = paises
        if arquivos not in ja_vistos:
            novo_meta["importacoes_manuais"] = anteriores + [
                _meta_do_bruto(meta, unicas, arquivos, resumo, agora)["importacao_manual"]]

    relatorio = {
        "slug": slug, "modo": modo, "dry_run": dry_run, **resumo,
        "n_total_apos": len(existentes) + len(novas),
        "usuarios_repetidos": usuarios_repetidos(arq_reviews),
        "paises": paises,
        "spoilers_no_arquivo": sum(1 for r in unicas if r.spoiler_flag),
        "arquivos": arquivos,
    }
    if not dry_run:
        persistir(slug, novo_meta, novas, raiz=raiz_bruto)
    return relatorio


def validar_lote(pasta: Path) -> list[str]:
    """Confere `lote.json` contra as pastas do lote; devolve os slugs na ordem do manifesto.
    Pasta sobrando ou faltando, manifesto fora do v1 ou pasta sem os dois arquivos recusam o lote
    INTEIRO, antes de qualquer filme ser importado."""
    pasta = Path(pasta)
    arq = pasta / "lote.json"
    if not arq.exists():
        raise ImportacaoRecusada(f"{pasta}: sem lote.json")
    try:
        lote = json.loads(arq.read_text(encoding="utf-8"))
    except ValueError as e:
        raise ImportacaoRecusada(f"lote.json inválido: {e}")
    if not isinstance(lote, dict):
        raise ImportacaoRecusada("lote.json não é um objeto")
    if _formato_declarado(lote, "lote.json") is None:
        raise ImportacaoRecusada("lote.json sem `formato`")
    _sem_campo_desconhecido(lote, CAMPOS_LOTE, "lote.json")
    faltando = [c for c in CAMPOS_LOTE if c not in lote]
    if faltando:
        raise ImportacaoRecusada(f"lote.json sem campo obrigatório: {', '.join(faltando)}")
    if isinstance(lote["lote"], bool) or not isinstance(lote["lote"], int) or lote["lote"] <= 0:
        raise ImportacaoRecusada(f"lote.json: `lote` inválido: {lote['lote']!r}")
    _iso_com_hora_e_fuso(lote["exportado_em"], "lote.json: exportado_em")
    filmes = lote["filmes"]
    if (not isinstance(filmes, list) or not filmes
            or not all(isinstance(s, str) and _SLUG_RE.match(s) for s in filmes)
            or len(set(filmes)) != len(filmes)):
        raise ImportacaoRecusada(f"lote.json: `filmes` inválido: {filmes!r}")
    pastas = {p.name for p in pasta.iterdir() if p.is_dir() and not p.name.startswith(".")}
    sobrando, ausentes = sorted(pastas - set(filmes)), sorted(set(filmes) - pastas)
    if sobrando or ausentes:
        raise ImportacaoRecusada(
            f"lote.json não confere com as pastas: fora do manifesto {sobrando}, "
            f"sem pasta {ausentes}")
    for s in filmes:
        for nome in ("meta.json", "reviews.jsonl"):
            if not (pasta / s / nome).is_file():
                raise ImportacaoRecusada(f"{s}: falta {nome}")
        try:
            m = json.loads((pasta / s / "meta.json").read_text(encoding="utf-8"))
        except ValueError as e:
            raise ImportacaoRecusada(f"{s}/meta.json inválido: {e}")
        if not isinstance(m, dict) or m.get("formato") != lote["formato"]:
            raise ImportacaoRecusada(
                f"{s}/meta.json: formato {m.get('formato') if isinstance(m, dict) else None!r} "
                f"!= o do lote.json ({lote['formato']!r})")
    return list(filmes)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--pasta", help="pasta com meta.json e reviews.jsonl")
    ap.add_argument("--lote", help="pasta de lote com lote.json (formato espectro-export-v1)")
    ap.add_argument("--meta")
    ap.add_argument("--reviews")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    if a.lote:
        return _main_lote(Path(a.lote), a.dry_run)
    if a.pasta:
        meta, revs = Path(a.pasta) / "meta.json", Path(a.pasta) / "reviews.jsonl"
    elif a.meta and a.reviews:
        meta, revs = Path(a.meta), Path(a.reviews)
    else:
        ap.error("informe --pasta ou --meta e --reviews")
    try:
        rel = importar(meta, revs, dry_run=a.dry_run)
    except IdentidadeDivergente as e:
        print(f"QUARENTENA: {e}", file=sys.stderr)
        return 3
    except ImportacaoRecusada as e:
        print(f"RECUSADO (nada gravado): {e}", file=sys.stderr)
        return 2
    print(json.dumps(rel, ensure_ascii=False, indent=2))
    return 0


def _main_lote(pasta: Path, dry_run: bool) -> int:
    """Confere o manifesto e valida TODOS os filmes sem gravar; só então grava (fora do dry-run).
    Um filme recusado deixa o lote inteiro sem gravar."""
    try:
        slugs = validar_lote(pasta)
        for s in slugs:
            importar(pasta / s / "meta.json", pasta / s / "reviews.jsonl", dry_run=True)
    except IdentidadeDivergente as e:
        print(f"QUARENTENA (lote não gravado): {e}", file=sys.stderr)
        return 3
    except ImportacaoRecusada as e:
        print(f"RECUSADO (lote não gravado): {e}", file=sys.stderr)
        return 2
    rels = [importar(pasta / s / "meta.json", pasta / s / "reviews.jsonl", dry_run=dry_run)
            for s in slugs]
    print(json.dumps(rels, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
