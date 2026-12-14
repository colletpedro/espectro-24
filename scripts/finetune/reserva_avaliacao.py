"""Reserva da avaliação da rodada 2 (finetune/rodada2/AVALIACAO_RESERVADA.json).

Filmes reservados NUNCA entram em treino, calibração ou ajuste, em nenhum estágio.
Publicar um reservado pela API é permitido (o produto continua); ele só não pode
virar exemplo de treino. Todo script de montagem de dataset chama `recusar_reservados`.

Uso (gera o arquivo; idempotente com a mesma semente e as mesmas entradas):
    python scripts/finetune/reserva_avaliacao.py --gerar

Filmes "vistos como alvo por modelo local" = qualquer filme que passou por
treino, validação, teste, C22 (incluído ou excluído), dev da guarda ou as
medições da Fase 4. Só entram na reserva publicados pela API fora desse conjunto
(ou filmes ainda não publicados com corpus bruto, também fora desse conjunto).
"""
from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
FINETUNE = RAIZ / "finetune"
RESERVA = FINETUNE / "rodada2" / "AVALIACAO_RESERVADA.json"
# dados do produto ficam no checkout principal (dados/ não é versionado nesta worktree)
PRINCIPAL = Path("/Users/pedrocollet/Downloads/espectro-24")

SEMENTE = 20261207
N_PUBLICADOS_RESERVADOS = 20
N_A_GERAR = 10
N_DEV = 10
# fora da reserva por cautela (registro em FASE0.md): família obsession (ABERTO C13, corpus
# do curta × longa) e primetime-2026 (resultado não versionado no checkout principal)
EXCLUIR_DA_RESERVA = {"obsession-2025": "família obsession (ABERTO C13; excluído de todos os conjuntos)",
                      "obsession-2026": "família obsession (ABERTO C13)",
                      "primetime-2026": "resultado não versionado no checkout principal"}


def ler(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))


def vistos_por_modelo_local() -> dict[str, list[str]]:
    """slug -> lista de etapas em que um modelo local (ou a rodada 1) o usou como alvo."""
    visto: dict[str, list[str]] = {}

    def marca(slug: str, etapa: str) -> None:
        visto.setdefault(slug, []).append(etapa)

    split = ler(FINETUNE / "split.json")
    for conjunto in ("treino", "validacao", "teste"):
        for s in split[conjunto]:
            marca(s, f"rodada1-{conjunto}")
    c22 = ler(FINETUNE / "c22" / "escopo.json")
    for x in c22["incluidos"]:
        marca(x["slug"], "c22-incluido")
    for x in c22["excluidos"]:
        marca(x["slug"], "c22-excluido")
    for p in ler(FINETUNE / "guarda" / "dev_pares.json")["pares"]:
        marca(p["slug"], "guarda-dev")
    return visto


def ler_reservados(caminho: Path = RESERVA) -> set[str]:
    d = ler(caminho)
    return set(d["reservados"]) | set(d["dev"])


def recusar_reservados(slugs, contexto: str, caminho: Path = RESERVA) -> None:
    """Aborta se algum slug de `slugs` estiver reservado. Chamar antes de montar qualquer dataset."""
    if not caminho.exists():
        raise SystemExit(f"{contexto}: AVALIACAO_RESERVADA.json ausente; recusa montar dataset")
    reservados = ler_reservados(caminho)
    batida = sorted({s for s in slugs if s in reservados})
    if batida:
        raise SystemExit(f"{contexto}: filmes reservados para avaliação não podem entrar em treino: {batida}")


def _tercis(valores: dict[str, int]) -> dict[str, int]:
    ordenados = sorted(valores, key=lambda s: (valores[s], s))
    n = len(ordenados)
    return {s: (i * 3) // n + 1 for i, s in enumerate(ordenados)}


def _alocar(estratos: dict[tuple, list[str]], total: int) -> dict[tuple, int]:
    """Maior resto: cota proporcional ao tamanho de cada estrato, soma == total."""
    n = sum(len(v) for v in estratos.values())
    exato = {k: total * len(v) / n for k, v in estratos.items()}
    cota = {k: int(x) for k, x in exato.items()}
    faltam = total - sum(cota.values())
    por_resto = sorted(estratos, key=lambda k: (exato[k] - cota[k], k), reverse=True)
    for k in por_resto[:faltam]:
        cota[k] += 1
    return cota


def sortear(candidatos: list[str], perfil: dict, n_reviews: dict, total: int, semente: int) -> list[dict]:
    tercil = _tercis({s: n_reviews[s] for s in candidatos})
    estratos: dict[tuple, list[str]] = {}
    for s in candidatos:
        # 'etapa2' no consenso = recepção ainda não classificada (não é um perfil)
        grupo = perfil.get(s, "sem_perfil")
        estratos.setdefault((grupo, tercil[s]), []).append(s)
    for k in estratos:
        estratos[k].sort()
    cota = _alocar(estratos, total)
    rng = random.Random(semente)
    escolhidos = []
    for k in sorted(estratos):
        for s in rng.sample(estratos[k], cota[k]):
            escolhidos.append({"slug": s, "perfil_grupo": k[0], "tercil_corpus": k[1],
                               "n_reviews": n_reviews[s]})
    return sorted(escolhidos, key=lambda x: x["slug"])


def gerar(publicados_path: Path, bruto_dir: Path, consenso_path: Path) -> dict:
    pub = set(ler(publicados_path)["slugs"])
    brutos = sorted(d.name for d in bruto_dir.iterdir() if (d / "reviews.jsonl").exists())
    n_reviews = {}
    for s in brutos:
        with (bruto_dir / s / "reviews.jsonl").open(encoding="utf-8") as f:
            n_reviews[s] = sum(1 for _ in f)
    perfil: dict[str, str] = {}
    for linha in consenso_path.read_text(encoding="utf-8").splitlines():
        r = json.loads(linha)
        perfil.setdefault(r["slug"], r["perfil"])

    visto = vistos_por_modelo_local()
    livres = [s for s in brutos if s not in visto]
    pool_pub = sorted(s for s in livres if s in pub and s not in EXCLUIR_DA_RESERVA)
    pool_nao_pub = sorted(s for s in livres if s not in pub and s not in EXCLUIR_DA_RESERVA)

    reservados_pub = sortear(pool_pub, perfil, n_reviews, N_PUBLICADOS_RESERVADOS, SEMENTE)
    # pool menor que a cota: reserva todo o pool (o tamanho efetivo fica registrado)
    reservados_gerar = sortear(pool_nao_pub, perfil, n_reviews, min(N_A_GERAR, len(pool_nao_pub)), SEMENTE + 1)
    usados = {x["slug"] for x in reservados_pub + reservados_gerar}
    restantes = [s for s in pool_pub if s not in usados]
    dev = random.Random(SEMENTE + 2).sample(restantes, N_DEV)

    return {
        "versao": 1,
        "criado_em": "2026-12-07",
        "semente": SEMENTE,
        "regra": ("filme reservado nunca entra em treino, calibração ou ajuste, em nenhum estágio; "
                  "todo script de montagem de dataset recusa reservado (recusar_reservados). "
                  "Publicar reservado pela API é permitido: ele só não pode entrar em treino."),
        "poder": {
            "fonte": "finetune/poder.md (MEDIDO na rodada 1, ESTIMADO no cálculo)",
            "icc_referencia": 0.023,
            "base_sem_apoio": 0.022,
            "bullets_por_filme": 18,
            "alfa": 0.05,
            "poder": 0.80,
            "menor_aumento_detectavel_pp": {"20_filmes": 5.3, "25_filmes": 4.6, "30_filmes": 4.0},
            "tamanho_escolhido": len(reservados_pub) + len(reservados_gerar),
        },
        "vistos_por_modelo_local": {"n": len(visto), "etapas_usadas_como_criterio": [
            "rodada1-treino", "rodada1-validacao", "rodada1-teste", "c22-incluido", "c22-excluido", "guarda-dev"]},
        "pool_publicados_nunca_vistos": {"n": len(pool_pub), "slugs": pool_pub},
        "pool_nao_publicados_com_corpus_nunca_vistos": {"n": len(pool_nao_pub), "slugs": pool_nao_pub},
        "reservados_publicados_api": reservados_pub,
        "reservados_a_gerar": reservados_gerar,
        "reservados": sorted(usados),
        "dev": dev,
        "livres_nao_reservados": sorted(set(restantes) - set(dev)),
        "excluidos_da_reserva": EXCLUIR_DA_RESERVA,
        "perfil_fonte": "resultado/votacao-3/consenso_verificado.jsonl (primeiro perfil por slug)",
    }


# --- v2 (decisão do dono, 2026-12-14): reserva de 23 para 40 -------------------------------------------
N_TOTAL_V2 = 40
CRIADO_V1, CRIADO_V2 = "2026-12-07", "2026-12-14"
LOTES_10_13 = ("avengers-infinity-war", "coco-2017", "dead-poets-society", "die-hard",
               "elite-squad-the-enemy-within", "gone-girl", "good-will-hunting", "inside-out-2015",
               "pirates-of-the-caribbean-the-curse-of-the-black-pearl", "shrek-2", "spider-man-no-way-home",
               "taxi-driver", "the-batman", "the-conjuring", "the-devil-wears-prada", "the-hangover",
               "the-sixth-sense", "the-terminator", "up")   # 4be0914 / manifesto lotes-10-13-2026-12-07


def ampliar(v1: dict, raiz_main: Path, commit_main: str) -> dict:
    """v2: mantém os 23 da v1 e o dev; sorteia N_TOTAL_V2 − 23 entre os 21 livres da v1 e os 19 dos lotes
    10-13, com a MESMA semente e a mesma estratificação (perfil do consenso × tercil de n_reviews,
    tercis calculados entre os candidatos), alocação pelo maior resto. Recusa candidato visto por modelo
    local, já reservado/dev ou não publicado."""
    pub = set(ler(raiz_main / "dados" / "publicados.json")["slugs"])
    candidatos = sorted(set(v1["livres_nao_reservados"]) | set(LOTES_10_13))
    visto = vistos_por_modelo_local()
    ja = set(v1["reservados"]) | set(v1["dev"])
    ruins = {s: m for s, m in ((s, [k for k, c in (("visto", s in visto), ("ja_reservado", s in ja),
                                                   ("nao_publicado", s not in pub)) if c]) for s in candidatos) if m}
    if ruins or len(candidatos) != 40:
        raise SystemExit(f"candidatos inválidos para a v2: {ruins} (n={len(candidatos)})")
    n_reviews = {}
    for s in candidatos:
        with (raiz_main / "dados" / "bruto" / s / "reviews.jsonl").open(encoding="utf-8") as f:
            n_reviews[s] = sum(1 for _ in f)
    perfil: dict[str, str] = {}
    for linha in (raiz_main / "resultado" / "votacao-3" / "consenso_verificado.jsonl").read_text(
            encoding="utf-8").split("\n"):
        if linha.strip():
            r = json.loads(linha)
            perfil.setdefault(r["slug"], r["perfil"])
    novos = sortear(candidatos, perfil, n_reviews, N_TOTAL_V2 - len(v1["reservados"]), SEMENTE)
    d = json.loads(json.dumps(v1))
    novos_slugs = {x["slug"] for x in novos}
    d["versao"] = 2
    d["criado_em"] = CRIADO_V1
    d["ampliado_em"] = CRIADO_V2
    d["reservados_publicados_api"] = sorted(d["reservados_publicados_api"] + novos, key=lambda x: x["slug"])
    d["reservados"] = sorted(set(d["reservados"]) | novos_slugs)
    d["livres_nao_reservados"] = sorted(set(candidatos) - novos_slugs)
    d["reservado_desde"] = {s: (CRIADO_V2 if s in novos_slugs else CRIADO_V1)
                            for s in sorted(set(d["reservados"]) | set(d["dev"]))}
    d["poder"]["tamanho_escolhido"] = len(d["reservados"])
    d["poder"]["preferencia_cega_v2"] = {
        "fonte": "finetune/rodada2/FASE0.md §8.2 (ESTIMADO): teste do sinal, 20% de empates, DEFF por filme",
        "menor_desvio_detectavel_pp_40_filmes": {"sintese_icc_0_a_0.2": [14.3, 16.2],
                                                 "condicoes_icc_0_a_0.2": [9.4, 13.0]}}
    d["ampliacao_v2"] = {
        "decisao": "dono, 2026-12-14: aumentar para 40, mesma semente e estratificação",
        "candidatos": candidatos, "n_candidatos": len(candidatos), "sorteados": sorted(novos_slugs),
        "semente": SEMENTE, "fonte_dados": {"commit_main": commit_main,
                                            "arquivos": ["dados/publicados.json", "dados/bruto/*/reviews.jsonl",
                                                         "resultado/votacao-3/consenso_verificado.jsonl"]},
        "recepcao": "todo o pool entre 3,74 e 4,59 estrelas (média do histograma do Letterboxd, v1); "
                    "limitação declarada no TCC"}
    return d


def auditar_candidatos(pastas: list[Path], caminho: Path = RESERVA) -> dict:
    """Quais registros de `dados_candidatos/*/pares_candidatos*.jsonl` têm filme reservado ou dev.
    Só relata: nenhum registro é editado (são de outra frente). A guarda que vale é `recusar_reservados`
    no montador do dataset."""
    d = ler(caminho)
    res, dev = set(d["reservados"]), set(d["dev"])
    out = {}
    for pasta in pastas:
        for arq in sorted(pasta.glob("*/pares_candidatos*.jsonl")):
            slugs = {json.loads(l)["slug"] for l in arq.read_text(encoding="utf-8").split("\n") if l.strip()}
            out[f"{pasta}/{arq.parent.name}/{arq.name}"] = {
                "filmes": len(slugs), "reservados": sorted(slugs & res), "dev": sorted(slugs & dev)}
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--gerar", action="store_true")
    ap.add_argument("--auditar", nargs="+", type=Path, metavar="PASTA_DADOS_CANDIDATOS",
                    help="relata registros candidatos com filme reservado ou dev (não edita nada)")
    ap.add_argument("--ampliar-v2", nargs=2, metavar=("RAIZ_MAIN", "COMMIT_MAIN"),
                    help="v2: 23 → 40 (árvore de origin/main extraída por git archive, e o commit dela)")
    ap.add_argument("--saida", type=Path, default=RESERVA)
    a = ap.parse_args()
    if a.ampliar_v2:
        v1 = ler(RESERVA)
        if v1.get("versao") != 1:
            raise SystemExit(f"a reserva já está na versão {v1.get('versao')}")
        d = ampliar(v1, Path(a.ampliar_v2[0]), a.ampliar_v2[1])
        a.saida.write_text(json.dumps(d, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({"reservados": len(d["reservados"]), "sorteados": d["ampliacao_v2"]["sorteados"]},
                         ensure_ascii=False))
        return
    if a.auditar:
        print(json.dumps(auditar_candidatos(a.auditar), ensure_ascii=False, indent=1))
        return
    if not a.gerar:
        ap.error("use --gerar ou --auditar")
    d = gerar(PRINCIPAL / "dados" / "publicados.json",
              PRINCIPAL / "dados" / "bruto",
              PRINCIPAL / "resultado" / "votacao-3" / "consenso_verificado.jsonl")
    a.saida.parent.mkdir(parents=True, exist_ok=True)
    a.saida.write_text(json.dumps(d, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"reservados_publicados": len(d["reservados_publicados_api"]),
                      "reservados_a_gerar": len(d["reservados_a_gerar"]),
                      "dev": len(d["dev"]),
                      "pool_publicados": d["pool_publicados_nunca_vistos"]["n"],
                      "pool_nao_publicados": d["pool_nao_publicados_com_corpus_nunca_vistos"]["n"]},
                     ensure_ascii=False))


if __name__ == "__main__":
    sys.exit(main())
