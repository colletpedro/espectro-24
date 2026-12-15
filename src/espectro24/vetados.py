"""Textos vetados por filme (trava da master, 2026-12-14).

Todo item rejeitado pela régua de spoiler (✗) ou substituído por `scripts/regenerar_item.py` (exemplo,
condição ou bucket) tem o texto antigo gravado em `dados/vetados/<slug>.json`, versionado:

    {"slug": "...", "vetados": [{"texto": "<PT>", "texto_en": "<EN>"|null, "campo": "...",
                                 "motivo": "...", "data": "AAAA-MM-DD", "commit": "<hash>"|null,
                                 "fonte": "..."}]}

`commit` é o commit em que o texto saiu de `resultado/<slug>.json` (null: nunca esteve publicado).

O build (`frontend/build_data.py`, `frontend/build_traducao_en.py`) e a montagem de publicação
(`aplicar_regeneracao_r2.montar_documento`, usada por `incorporar_importados.py`) RECUSAM o filme cujos
bullets ou condições, em PT ou em EN, sejam iguais a um texto vetado do mesmo filme, por igualdade
normalizada (minúsculas, espaços colapsados, sem espaço nas pontas). Caso real que motivou a trava:
o "arco trágico" de avengers-infinity-war, regenerado em 14/12, voltou quando uma regeneração de bucket
remontou o documento a partir das sínteses em cache.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
PASTA = RAIZ / "dados" / "vetados"


class TextoVetado(ValueError):
    """Um texto vetado do filme voltou ao documento a publicar."""


def normalizar(texto: str) -> str:
    return re.sub(r"\s+", " ", texto).strip().lower()


def carregar(slug: str, pasta: Path | None = None) -> list[dict]:
    arq = (pasta or PASTA) / f"{slug}.json"
    if not arq.exists():
        return []
    d = json.loads(arq.read_text(encoding="utf-8"))
    assert d.get("slug") == slug, f"{arq}: slug {d.get('slug')!r} != {slug!r}"
    return d["vetados"]


def textos_publicaveis(doc: dict) -> list[tuple[str, str]]:
    """(campo, texto) de tudo o que o documento leva à página: tema e exemplo de cada bucket analisado,
    observação geral e as condições dos dois lados."""
    saida = []
    for b in doc.get("buckets") or []:
        nome = b.get("bucket")
        for i, t in enumerate(b.get("temas") or []):
            for k in ("tema", "exemplo_parafraseado"):
                if isinstance(t.get(k), str):
                    saida.append((f"buckets[{nome}].temas[{i}].{k}", t[k]))
        if isinstance(b.get("observacao_geral"), str):
            saida.append((f"buckets[{nome}].observacao_geral", b["observacao_geral"]))
    cond = doc.get("condicoes") or {}
    for lado in ("vale_a_pena", "talvez_evite"):
        for i, c in enumerate(cond.get(lado) or []):
            if isinstance(c, dict) and isinstance(c.get("texto"), str):
                saida.append((f"condicoes.{lado}[{i}].texto", c["texto"]))
    return saida


def violacoes(slug: str, doc: dict, en: dict | None = None, pasta: Path | None = None) -> list[str]:
    """Mensagens (vazia = ok). `en` é o mapa PT -> EN que a página usaria (textos do filme + vocabulário)."""
    vet = carregar(slug, pasta)
    if not vet:
        return []
    por_pt = {normalizar(v["texto"]): v for v in vet}
    por_en = {normalizar(v["texto_en"]): v for v in vet if v.get("texto_en")}
    msgs = []
    for campo, texto in textos_publicaveis(doc):
        v = por_pt.get(normalizar(texto))
        if v:
            msgs.append(f"{slug}: {campo} (PT) é texto vetado ({v.get('motivo')}): {texto!r}")
        if en is not None and en.get(texto):
            t_en = en[texto]
            v = por_en.get(normalizar(t_en)) or por_pt.get(normalizar(t_en))
            if v:
                msgs.append(f"{slug}: {campo} (EN) é texto vetado ({v.get('motivo')}): {t_en!r}")
    return msgs


def conferir(slug: str, doc: dict, en: dict | None = None, pasta: Path | None = None) -> None:
    msgs = violacoes(slug, doc, en, pasta)
    if msgs:
        raise TextoVetado("filme recusado: texto vetado de volta\n  " + "\n  ".join(msgs))


def registrar(slug: str, texto: str, campo: str, motivo: str, fonte: str, *, texto_en: str | None = None,
              data: str | None = None, pasta: Path | None = None) -> bool:
    """Acrescenta um texto vetado (só cresce; o mesmo texto normalizado não entra duas vezes). Chamado por
    `scripts/regenerar_item.py` a cada item substituído. `commit` fica null: o texto sai do ar (se estava)
    no commit da publicação seguinte. Devolve True se acrescentou."""
    from datetime import date
    if not (texto or "").strip():
        return False
    pasta = pasta or PASTA
    arq = pasta / f"{slug}.json"
    doc = json.loads(arq.read_text(encoding="utf-8")) if arq.exists() else {
        "slug": slug, "_leia": "Textos vetados deste filme (trava da master, 2026-12-14; "
        "src/espectro24/vetados.py). Só cresce.", "vetados": []}
    if normalizar(texto) in {normalizar(v["texto"]) for v in doc["vetados"]}:
        return False
    doc["vetados"].append({"texto": texto, "texto_en": texto_en, "campo": campo, "motivo": motivo,
                           "data": data or date.today().isoformat(), "commit": None, "fonte": fonte})
    pasta.mkdir(parents=True, exist_ok=True)
    arq.write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return True
