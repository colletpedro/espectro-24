"""Popula `dados/vetados/<slug>.json` retroativamente (trava da master, 2026-12-14). Offline, sem LLM.

    python scripts/popular_vetados.py [--raiz-execucoes DIR ...] [--dry-run]

Fontes (só o que está registrado; nada é inferido de texto livre):
  1. `estado.json` → `itens_regerados` de cada execução (pastas `execucoes/` das worktrees):
     - `exemplo`: o `antes` do exemplo trocado por `regenerar_item.py exemplo`;
     - `condicao`: o `antes` da condição trocada por `regenerar_item.py condicao`;
     - `bucket` (e a 2ª regeneração descartada de avengers): o bucket ARQUIVADO (`arquivado_em`, e
       `anteriores/descartada_*`) — tema, exemplo e condições publicáveis que NÃO ficaram na versão final
       da execução (o que foi restaurado ou mantido não é vetado);
  2. `docs/LEITURA_TRAMA.md`: as linhas NÃO PODE do dono com o texto inteiro (trechos com "…" ficam de
     fora: igualdade de campo inteiro não os pegaria).
Execuções de filmes da lista C22 de 55 ficam de fora (C22 lacrada: conteúdo gerado dela não sai da
execução). `texto_en`: a tradução que o texto teve em `dados/traducao_en/<slug>.json` em qualquer versão
do git (`textos` ou `_orfaos`). `commit`: o último commit que tocou o texto em `resultado/<slug>.json`
(= o que o tirou), ou null se nunca foi publicado.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RAIZ / "src")]

from espectro24 import vetados as V  # noqa: E402
from espectro24.excecao_c22 import SLUGS as C22  # noqa: E402


def git(*args) -> str:
    return subprocess.run(["git", *args], cwd=RAIZ, capture_output=True, text=True, check=True).stdout


def ler(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def _itens_doc(doc: dict, conds: dict | None, buckets=None):
    """{(campo, texto)} de tema/exemplo (dos buckets pedidos) e condições publicáveis."""
    out = set()
    for b in doc.get("buckets") or []:
        if buckets and b["bucket"] not in buckets:
            continue
        for t in b.get("temas") or []:
            out.add((f"buckets[{b['bucket']}].tema", t["tema"]))
            out.add((f"buckets[{b['bucket']}].temas[{t['tema']}].exemplo_parafraseado", t["exemplo_parafraseado"]))
    for lado in ("vale_a_pena", "talvez_evite"):
        for c in (conds or {}).get(lado) or []:
            out.add((f"condicoes.{lado}[{c.get('tema_origem')}]", c["texto"]))
    return out


def _condicoes(pasta: Path):
    p = pasta / "condicoes" / "condicoes_publicaveis.json"
    return ler(p) if p.exists() else {}


def de_execucao(pasta: Path) -> list[dict]:
    est = ler(pasta / "estado.json")
    slug = est.get("slug") or pasta.name
    final = _itens_doc(ler(pasta / "bullets.json"), _condicoes(pasta)) if (pasta / "bullets.json").exists() else set()
    finais = {V.normalizar(t) for _, t in final}
    partes = pasta.resolve().parts
    exe = "/".join(partes[partes.index("execucoes"):])
    out = []
    for it in est.get("itens_regerados") or []:
        data = (it.get("em_utc") or "")[:10] or None
        if it["tipo"] == "exemplo" and it.get("antes") and it["antes"] != it.get("depois"):
            out.append(dict(texto=it["antes"], campo=f"buckets[{it['bucket']}].temas[{it['tema']}].exemplo_parafraseado",
                            motivo="substituído por regenerar_item (exemplo)", data=data, fonte=exe))
        elif it["tipo"] == "condicao" and it.get("antes") and it["antes"] != it.get("depois"):
            out.append(dict(texto=it["antes"], campo=f"condicoes.{it.get('lado')}[{it.get('tema_origem')}]",
                            motivo="substituído por regenerar_item (condição)", data=data, fonte=exe))
        elif it["tipo"] == "bucket" and it.get("arquivado_em"):
            arq = next((r / it["arquivado_em"] for r in (RAIZ, RAIZ.parent / "espectro-24")
                        if (r / it["arquivado_em"]).exists()), None)
            if arq is None:
                arq = pasta / "anteriores" / Path(it["arquivado_em"]).name
            if not (arq / "bullets.json").exists():
                print(f"  AVISO {slug}: arquivo do bucket não encontrado: {it['arquivado_em']}")
                continue
            antes = _itens_doc(ler(arq / "bullets.json"), _condicoes(arq), {it["bucket"]})
            for campo, texto in sorted(antes):
                if V.normalizar(texto) not in finais:
                    out.append(dict(texto=texto, campo=campo, motivo="substituído por regeneração de bucket "
                                    f"({it['bucket']})", data=data, fonte=f"{exe}/anteriores/{arq.name}"))
    for d in sorted((pasta / "anteriores").glob("descartada_*")) if (pasta / "anteriores").exists() else []:
        antes = _itens_doc(ler(d / "bullets.json"), _condicoes(d))
        for campo, texto in sorted(antes):
            if V.normalizar(texto) not in finais:
                out.append(dict(texto=texto, campo=campo, motivo="regeneração descartada (✗ pela régua)",
                                data=None, fonte=f"{exe}/anteriores/{d.name}"))
    for v in out:
        v["slug"] = slug
    return out


def veredito_vigente(celula: str) -> str:
    """O veredito em vigor de uma célula da coluna Régua: o último depois de "→" (revisão do dono, que
    mantém o original riscado: "~~NÃO PODE~~ (2026-12-01) → **PODE** — revisto pelo Pedro em 15/12/2026")."""
    ultimo = celula.split("→")[-1].replace("*", "").replace("~", "").strip()
    for v in ("NÃO PODE", "PODE"):
        if ultimo.startswith(v):
            return v
    raise ValueError(f"veredito ilegível na régua: {celula!r}")


def de_leitura_trama(arq: Path | None = None) -> list[dict]:
    """As linhas cujo veredito EM VIGOR é NÃO PODE, com o texto inteiro. Linha revista para PODE não entra."""
    out = []
    for l in (arq or RAIZ / "docs" / "LEITURA_TRAMA.md").read_text(encoding="utf-8").split("\n"):
        cols = [c.strip() for c in l.strip().strip("|").split("|")]
        if len(cols) != 6 or not cols[0].isdigit():
            continue
        if veredito_vigente(cols[4]) != "NÃO PODE":
            continue
        trecho = cols[3].strip('"')
        if "…" in trecho or "..." in trecho:
            continue
        out.append(dict(slug=cols[1], texto=trecho, campo=cols[2], motivo=f"régua de spoiler, NÃO PODE do dono "
                        f"(docs/LEITURA_TRAMA.md #{cols[0]}): {cols[5]}", data="2026-12-01",
                        fonte="docs/LEITURA_TRAMA.md"))
    return out


def traducoes_historicas(slug: str) -> dict:
    caminho = f"dados/traducao_en/{slug}.json"
    m = {}
    for h in git("log", "--format=%H", "--", caminho).split():
        try:
            d = json.loads(git("show", f"{h}:{caminho}"))
        except (subprocess.CalledProcessError, json.JSONDecodeError):
            continue
        for k in ("textos", "_orfaos"):
            for pt, en in (d.get(k) or {}).items():
                if en:
                    m.setdefault(pt, en)
    return m


def _campos(slug: str, ref: str) -> set[str]:
    try:
        doc = json.loads(git("show", f"{ref}:resultado/{slug}.json"))
    except (subprocess.CalledProcessError, json.JSONDecodeError):
        return set()
    return {V.normalizar(t) for _, t in V.textos_publicaveis(doc)}


def commit_de_saida(slug: str, texto: str) -> str | None:
    """O commit em que o texto deixou de ser um campo de `resultado/<slug>.json` (null: nunca foi, ou
    ainda é). `-S` acha os candidatos; a comparação é por campo inteiro, normalizada."""
    alvo = V.normalizar(texto)
    if alvo in _campos(slug, "HEAD"):
        return None
    agulha = json.dumps(texto, ensure_ascii=False)[1:-1]
    for h in git("log", "--format=%h", "-S", agulha, "--", f"resultado/{slug}.json").split():
        if alvo in _campos(slug, f"{h}^") and alvo not in _campos(slug, h):
            return h
    return None


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--raiz-execucoes", action="append", type=Path)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    raizes = a.raiz_execucoes or [RAIZ / "execucoes", RAIZ.parent / "espectro-24" / "execucoes"]
    vistos, todos, fora_c22 = set(), [], set()
    for r in raizes:
        for est in sorted(r.glob("**/estado.json")):
            pasta = est.parent
            if "anteriores" in pasta.parts or pasta.resolve() in vistos:
                continue
            vistos.add(pasta.resolve())
            e = ler(est)
            if not e.get("itens_regerados"):
                continue
            slug = e.get("slug") or pasta.name
            if slug in C22:
                fora_c22.add(slug)
                continue
            todos += de_execucao(pasta)
    todos += de_leitura_trama()
    por_slug = {}
    for v in todos:
        chave = V.normalizar(v["texto"] or "")
        if not chave:  # texto vazio não é veto
            continue
        lst = por_slug.setdefault(v["slug"], {})
        if chave not in lst:
            lst[chave] = v
    rel = {"filmes": {}, "fora_por_c22": sorted(fora_c22), "conflitos_com_o_publicado": []}
    for slug, itens in sorted(por_slug.items()):
        en = traducoes_historicas(slug)
        pub = RAIZ / "resultado" / f"{slug}.json"
        vet = []
        for v in sorted(itens.values(), key=lambda x: (x["data"] or "", x["campo"], x["texto"])):
            vet.append({"texto": v["texto"], "texto_en": en.get(v["texto"]), "campo": v["campo"],
                        "motivo": v["motivo"], "data": v["data"], "commit": commit_de_saida(slug, v["texto"]),
                        "fonte": v["fonte"]})
        doc = {"slug": slug, "_leia": "Textos vetados deste filme (trava da master, 2026-12-14; "
               "src/espectro24/vetados.py). Só cresce. Gerado por scripts/popular_vetados.py e "
               "acrescido a cada regeneração ou ✗.", "vetados": vet}
        if pub.exists():
            normal = {V.normalizar(v["texto"]) for v in vet}
            for campo, texto in V.textos_publicaveis(ler(pub)):
                if V.normalizar(texto) in normal:
                    rel["conflitos_com_o_publicado"].append((slug, campo, texto))
        rel["filmes"][slug] = len(vet)
        if not a.dry_run:
            V.PASTA.mkdir(parents=True, exist_ok=True)
            (V.PASTA / f"{slug}.json").write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n",
                                                  encoding="utf-8")
    print(json.dumps(rel, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
