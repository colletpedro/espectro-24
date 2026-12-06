#!/usr/bin/env python3
"""[v1.9.37] PUBLICA o bloco `condicoes` em `resultado/<slug>.json`.

**A diferença para `gerar_condicoes.py`, e ela é o ponto deste arquivo.**
Aquele é o harness de ESTUDO: ele **recusa** `--saida` dentro de
`resultado/`, porque o §0 exige leitura humana de 100% antes de publicar e um
harness capaz de gravar por default tornaria trivial pular essa etapa.

A leitura aconteceu. Este harness publica — então **a trava muda de lugar,
não desaparece**:

  · lá, a trava era o destino (`resultado/` proibido);
  · aqui, a trava é o CONTEÚDO: nenhuma condição é escrita sem passar por
    `condicoes.validar()`, e nenhum bloco é escrito se alguma condição dele
    falhar. O harness **recusa o filme inteiro** e diz qual condição e qual
    flag.

**[piloto de expansão] Texto de AUTORIA HUMANA** (`origem: "leitura_humana"`
na condição) passa só pelos validadores EXATOS; os LÉXICOS viram AVISO,
gravado na própria condição (`avisos`) e impresso. A régua e a razão estão
em `condicoes.FLAGS_LEXICAS`. Texto do modelo continua sob a trava inteira.

**[piloto de expansão] "Sem condição publicável"** (`sem_condicao_publicavel`)
é conferido pela mesma trava: tema do lado certo, regra do conjunto fechado,
motivo curto, par consolidado (`condicoes.inconsistencias_de_recusa`). E
**coluna vazia é BLOQUEIO do filme** — decisão humana, nunca preenchida por
código.

**Isto NÃO é republicar o filme.** Nenhum estágio a montante roda: sem
coleta, sem seleção, sem síntese, sem [D3], sem rotulagem, sem veredito, sem
narrativa, sem TMDB, sem histograma. O harness lê o JSON que já está em
disco, lê o bloco `condicoes` já gerado e conferido, valida, e escreve **uma
única chave**. Travado por `tests/test_publicar_condicoes.py`, com a mesma
técnica que pegou o footgun de republicação: envenenar os pontos de entrada
com `pytest.fail` e rodar de verdade.

**AS CONDIÇÕES DO EIXO `expectativa` NÃO SÃO PUBLICADAS** (§0, pendência
editorial nomeada; R13 do relatório de revisão). **Por REGRA, desde
2026-09-15** (`ABERTO.md` C14.16, decisão do dono): retém a condição cujo
tema de origem [D3] pôs em `expectativa`, lido do bloco `eixos` do próprio
filme (`condicoes.eixos_do_tema`, a régua do relatório). Até então era uma
lista literal de 8 itens; com 300 filmes ela divergia em silêncio, e o modo
de falha dela é publicar o que a R13 proíbe. O da regra é reter o que a [D3]
classificou mal — ausência, nunca publicação indevida. Validada antes de a
lista sair: reproduz os 8, e retém mais 2 que estavam no ar
(`talk-to-me-2022` NEG-C, `spider-man-across-the-spider-verse` POS-E).

**Tema no eixo `livre` tem a condição RETIRADA** (decisão do dono,
2026-12-01, `ABERTO.md`; antes, desde 2026-09-15, bloqueava o filme). O bloco
`eixos` traz as 10 linhas da taxonomia sempre; tema que não aparece em
nenhuma delas é o que a rotulagem [D3] pôs em `livre` (rótulo explícito,
tema esquecido ou rótulo fora da taxonomia, que `rotulagem._valido` converte
em `livre`). Mesmo tratamento das retiradas pela R13: a condição sai, o
filme segue com as restantes, e coluna vazia continua BLOQUEIO. Continua
BLOQUEANDO: tema fora do índice e bloco `eixos` sem as linhas da taxonomia
inteira (aí "sem eixo" não prova `livre`).

Uso:
    python scripts/publicar_condicoes.py --de /tmp/cond --todos --dry-run
    python scripts/publicar_condicoes.py --de /tmp/cond --todos
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "src"))

from espectro24 import condicoes as C  # noqa: E402

RESULTADO_DIR = RAIZ / "resultado"
CHAVE = "condicoes"

# §0 — o eixo cujas condições a R13 retém. Regra, não lista: ver o topo.
EIXO_RETIDO_R13 = "expectativa"


class CondicaoInvalida(Exception):
    """Uma condição que não passa em `validar()`. Reprova o FILME inteiro —
    publicar as boas e calar as ruins deixaria o bloco incompleto sem que
    nada na página dissesse isso."""


MOTIVO_R13 = "r13_expectativa"
MOTIVO_LIVRE = "eixo_livre"
# [2026-12-06] Decisão do dono: condição de "Talvez evite" que a trava `condicoes.condicao_invertida` marca sai do ar
# com o mesmo tratamento da R13 — retirada, sem regeração nem substituição. REGRA, não lista: os falsos positivos que
# o dono decidiu ficam em `condicoes.FALSOS_POSITIVOS_INVERTIDA`.
MOTIVO_INVERTIDA = "condicao_invertida"


def motivos_de_retirada(slug: str, bloco: dict, doc: dict) -> dict[str, str]:
    """`{tema_origem: motivo}` das condições do bloco que NÃO são publicadas:
    `r13_expectativa` (tema em `EIXO_RETIDO_R13`) ou `eixo_livre` (tema em
    nenhuma linha do bloco `eixos`, decisão do dono de 2026-12-01). Tema fora
    do índice, ou sem eixo num bloco `eixos` incompleto, levanta
    `CondicaoInvalida` — bloqueia o filme. Também `condicao_invertida`: a trava
    `condicoes.condicao_invertida` marca a condição (decisão do dono de 2026-12-06)."""
    from espectro24.taxonomia import EIXOS
    idx = C.indexar(doc)
    linhas = {l.get("eixo") for l in (doc.get("eixos") or {}).get("linhas") or []}
    completo = set(EIXOS) <= linhas
    motivos: dict[str, str] = {}
    for lado in C.LADOS:
        for c in bloco.get(lado) or []:
            tid = c.get("tema_origem")
            t = idx.get(tid)
            if t is None:
                raise CondicaoInvalida(f"{slug} [{tid}]: tema fora do índice do documento. BLOQUEIO do filme.")
            eixos = C.eixos_do_tema(doc, t["bucket"], t["tema"])
            if not eixos:
                if not completo:
                    raise CondicaoInvalida(
                        f"{slug} [{tid}]: tema sem eixo e bloco `eixos` sem as linhas da taxonomia inteira — "
                        "não dá para saber se é `livre` ou `expectativa`. BLOQUEIO do filme; decisão humana.")
                motivos[tid] = MOTIVO_LIVRE
            elif EIXO_RETIDO_R13 in eixos:
                motivos[tid] = MOTIVO_R13
            elif C.condicao_invertida({**c, "lado": lado}):
                motivos[tid] = MOTIVO_INVERTIDA
    return motivos


def retidas_pela_r13(slug: str, bloco: dict, doc: dict) -> set[str]:
    """Os `tema_origem` das condições do bloco que a R13 retém (eixo `expectativa`)."""
    return {t for t, m in motivos_de_retirada(slug, bloco, doc).items() if m == MOTIVO_R13}


def condicoes_retiradas(slug: str, bloco: dict, doc: dict) -> list[dict]:
    """O que `aplicar_retiradas` tira, com lado, texto e motivo (para o registro e o documento de leitura)."""
    motivos = motivos_de_retirada(slug, bloco, doc)
    return [{"lado": lado, "tema_origem": c.get("tema_origem"), "texto": c.get("texto"),
             "motivo": motivos[c.get("tema_origem")]}
            for lado in C.LADOS for c in bloco.get(lado) or [] if c.get("tema_origem") in motivos]


def aplicar_retiradas(slug: str, bloco: dict, doc: dict) -> tuple[dict, int]:
    """Tira do bloco as condições retidas (R13, eixo `livre` e condição invertida), sem tocar em mais nada."""
    retidas = set(motivos_de_retirada(slug, bloco, doc))
    bloco = json.loads(json.dumps(bloco))          # cópia, não muta a origem
    n = 0
    for lado in C.LADOS:
        antes = bloco.get(lado) or []
        depois = [c for c in antes if c.get("tema_origem") not in retidas]
        n += len(antes) - len(depois)
        bloco[lado] = depois
    return bloco, n


def validar_bloco(slug: str, bloco: dict, idx: dict) -> dict[str, list[str]]:
    """A trava de conteúdo. Levanta na primeira condição inválida.

    Devolve os AVISOS por tema (`{tema_origem: [flag léxica]}`) — só existem
    em texto de autoria humana; em texto do modelo a flag léxica é trava.
    """
    avisos: dict[str, list[str]] = {}
    for lado in C.LADOS:
        for c in bloco.get(lado) or []:
            cond = {"lado": lado, "texto": c.get("texto"),
                    "tema_origem": c.get("tema_origem"),
                    "origem": c.get("origem")}
            flags, av = C.validar_com_avisos(cond, idx)
            if flags:
                raise CondicaoInvalida(
                    f"{slug} [{c.get('tema_origem')}] {flags}: "
                    f"{c.get('texto')!r}")
            if av:
                avisos[c.get("tema_origem")] = av
    problemas = C.inconsistencias_de_recusa(bloco, idx)
    if problemas:
        raise CondicaoInvalida(f"{slug}: " + "; ".join(problemas))
    if not any(bloco.get(l) for l in C.LADOS):
        raise CondicaoInvalida(f"{slug}: bloco sem nenhuma condição")
    for lado in C.LADOS:
        if not bloco.get(lado):
            raise CondicaoInvalida(
                f"{slug}: coluna `{lado}` VAZIA — bloqueio do filme, decisão "
                "humana (o código não completa a coluna com outro tema)")
    return avisos


def publicar_um(slug: str, origem: Path, *, dry_run: bool) -> dict:
    alvo = RESULTADO_DIR / f"{slug}.json"
    original = alvo.read_text(encoding="utf-8")
    doc = json.loads(original)
    bruto = json.loads((origem / f"{slug}.json").read_text(encoding="utf-8"))
    bloco, n_retiradas = aplicar_retiradas(slug, bruto[CHAVE], doc)

    avisos = validar_bloco(slug, bloco, C.indexar(doc))
    # O aviso fica REGISTRADO na condição publicada: é a trilha de que a
    # frase passou por decisão humana contra uma régua léxica.
    for lado in C.LADOS:
        for c in bloco.get(lado) or []:
            if c.get("tema_origem") in avisos:
                c["avisos"] = avisos[c["tema_origem"]]

    n = sum(len(bloco.get(l) or []) for l in C.LADOS)
    if not dry_run:
        # A chave entra no FIM, estatuto aditivo (ficha §3[F], distribuição
        # §3[G]) — a ordem das chaves de topo existentes não se mexe.
        doc[CHAVE] = bloco
        # Preserva o fim de arquivo do original (mesma regra de
        # `republicar_eixos.aplicar`): o JSON republicado pelo CLI não tem
        # `\n` final, e trocá-lo seria diff sem conteúdo.
        fim = "\n" if original.endswith("\n") else ""
        alvo.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + fim,
                        encoding="utf-8")
    return {"slug": slug, "n": n, "retiradas": n_retiradas, "avisos": avisos,
            "sem_condicao": len(bloco.get("sem_condicao_publicavel") or [])}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--de", required=True,
                    help="diretório com os JSONs já gerados e conferidos")
    ap.add_argument("--slug", action="append")
    ap.add_argument("--todos", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    origem = Path(args.de)
    slugs = args.slug or []
    if args.todos:
        slugs = sorted(f.stem for f in origem.glob("*.json")
                       if f.name != "_resumo.json")
    if not slugs:
        raise SystemExit("nada a fazer: use --todos ou --slug")

    total = retiradas = 0
    for slug in slugs:
        r = publicar_um(slug, origem, dry_run=args.dry_run)
        total += r["n"]
        retiradas += r["retiradas"]
        marca = "  (-%d retirada)" % r["retiradas"] if r["retiradas"] else ""
        if r["sem_condicao"]:
            marca += f"  ({r['sem_condicao']} sem condição publicável)"
        print(f"{slug:40} {r['n']:2} condições{marca}", flush=True)
        for tema, av in sorted(r["avisos"].items()):
            print(f"{'':40}    AVISO léxico, texto humano [{tema}]: {av}")
    print(f"\n{'[DRY-RUN] ' if args.dry_run else ''}"
          f"{len(slugs)} filmes · {total} condições publicadas · "
          f"{retiradas} retiradas")


if __name__ == "__main__":
    main()
