#!/usr/bin/env python3
"""Revisor de defeitos (medir antes de usar): gabarito por trecho, validador mecânico de condição invertida e revisor LLM.

O texto de referência de cada trecho é o do DOCUMENTO DE LEITURA que o dono leu (não o JSON regerado depois), com os
marcadores de destaque (⟦ ⟧, ⟪ ⟫, negrito, ⚠, "← REGERADA") removidos. Condições riscadas (retiradas, lote 4) não
são trechos: não foram ao ar nem à votação.

Unidade = (documento, filme): `lote1/<slug>` (síntese local, `leitura_publicacao_c22_lote_1.md`) e `api/<slug>`
(rodada da API, `leitura_api_c22_*.md`). 1917, conclave e dallas-buyers-club aparecem nas duas; a divisão
calibração/validação é por FILME (as duas versões ficam do mesmo lado).

    revisor_defeitos.py gabarito      -> finetune/revisor/gabarito.jsonl, divisao.json, gabarito_resumo.json  (US$ 0)
    revisor_defeitos.py mecanico <calibracao|validacao>   validador de condição invertida (US$ 0)
    revisor_defeitos.py estimar       custo ESTIMADO do revisor LLM (US$ 0)
    revisor_defeitos.py rodar <calibracao|validacao> [--versao vN]   revisor LLM (PAGO, teto US$ 1,00)
    revisor_defeitos.py congelar --versao vN   grava o hash do prompt e da regra mecânica (antes da validação)
    revisor_defeitos.py metricas <calibracao|validacao> --versao vN  recall/precisão por tipo, com IC de Wilson
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

FINETUNE = ROOT.parent / "espectro-24-finetune"
DOC_DIR = FINETUNE / "docs" / "arquivo-de-estudos" / "finetune-c22"
REV = FINETUNE / "finetune" / "revisor"
OUT = ROOT / "execucoes" / "revisor-2026-12-01"            # livro-caixa e respostas brutas (fora do git)
TETO_USD = "1.00"
SEED = 20261201
FRACAO_VALIDACAO = 0.30
TIPOS = ("spoiler", "condicao_invertida", "escrita", "outro")

DOCS = {"lote1": ["leitura_publicacao_c22_lote_1.md"],
        "api": ["leitura_api_c22_repescagem.md", "leitura_api_c22_lote_2.md",
                "leitura_api_c22_lote_3.md", "leitura_api_c22_lote_4.md"]}
RESPOSTAS = {"lote1": ["leitura_publicacao_c22_respostas.csv"],
             "api": ["leitura_api_c22_repescagem_respostas.csv", "leitura_api_c22_lote_2_respostas.csv",
                     "leitura_api_c22_lote_3_respostas.csv", "leitura_api_c22_lote_4_respostas.csv"]}
BUCKET = {"**Negativas**": "negativas", "**Medianas**": "medianas", "**Positivas**": "positivas"}
LADO = {"**Vale a pena se você…**": "vale_a_pena", "**Talvez evite se você…**": "talvez_evite"}


# ------------------------------------------------------------------------------------------------ leitura dos documentos

def limpar(t: str) -> str:
    t = t.replace("  ← **REGERADA**", "")
    t = re.sub(r"\*\*⟦(.*?)⟧\*\*", r"\1", t)
    t = re.sub(r"\*\*⟪(.*?)⟫\*\*", r"\1", t)
    t = t.replace("⟪", "").replace("⟫", "").replace("⟦", "").replace("⟧", "")
    return t.strip()


def trechos_do_documento(texto: str, origem: str, arquivo: str) -> list[dict]:
    """Um registro por bullet (tema + exemplo) e por condição, na ordem do documento."""
    out, slug, bucket, lado, idx = [], None, None, None, {}
    for linha in texto.splitlines():
        m = re.match(r"^## .*·\s+`([^`]+)`\s*$", linha)
        if m:
            slug, bucket, lado = m.group(1), None, None
            continue
        if slug is None:
            continue
        s = linha.strip()
        if s in BUCKET:
            bucket, lado = BUCKET[s], None
            continue
        if s == "### Condições":
            bucket = None
            continue
        if s in LADO:
            lado = LADO[s]
            continue
        if s.startswith("**Condições retiradas"):
            lado = None
            continue
        if not s.startswith("- ") or "~~" in s:
            continue
        corpo = s[2:]
        if bucket:
            corpo = corpo.removeprefix("⚠ ").strip()
            m = re.match(r"^\*\*(.+?)\*\* — (.*)$", corpo)
            if not m:
                raise ValueError(f"{arquivo}/{slug}: bullet fora do formato: {s[:80]}")
            i = idx[(slug, bucket)] = idx.get((slug, bucket), -1) + 1
            out.append(dict(unidade=f"{origem}/{slug}", filme=slug, tipo_trecho="bullet",
                            localizacao=f"{bucket}:{i}", tema=limpar(m.group(1)), texto=limpar(m.group(2)),
                            documento=arquivo))
        elif lado:
            m = re.match(r"^(.*?)\s+`\[([A-Z]+-[A-Z]+) · [^\]]*\]`(.*)$", corpo)
            if not m:
                raise ValueError(f"{arquivo}/{slug}: condição fora do formato: {s[:80]}")
            out.append(dict(unidade=f"{origem}/{slug}", filme=slug, tipo_trecho="condicao",
                            localizacao=f"{lado}:{m.group(2)}", tema=None, texto=limpar(m.group(1)),
                            documento=arquivo))
    return out


def todos_os_trechos() -> list[dict]:
    out = []
    for origem, arqs in DOCS.items():
        for a in arqs:
            out += trechos_do_documento((DOC_DIR / a).read_text(encoding="utf-8"), origem, a)
    return out


def votos() -> dict[str, str]:
    import csv
    v = {}
    for origem, arqs in RESPOSTAS.items():
        for a in arqs:
            with open(DOC_DIR / a, encoding="utf-8") as fh:
                for r in csv.DictReader(fh):
                    if r["publico"].strip():
                        v[f"{origem}/{r['filme']}"] = r["publico"].strip()
    return v


# ------------------------------------------------------------------------------------------------ rótulos do dono

# (unidade, localização) -> [(tipo, subtipo, justificativa)]. Fontes: os CSVs de resposta (justificativa do voto),
# `finetune/RESSALVAS_LEITURA.md` e `docs/LEITURA_TRAMA.md` (12 trechos rejulgados pela régua nova).
# `localizado` = "dono" quando o dono disse onde; "busca" quando ele citou o fato e eu achei o trecho por busca.
# Spoiler: `regua` = "nova" (rejulgado nas 12 respostas) ou "antiga" (voto original, não rejulgado).
_D, _B = "dono", "busca"
ROTULOS: dict[tuple[str, str], list[dict]] = {}


def _r(unidade, loc, tipo, sub, just, localizado=_B, regua=None):
    ROTULOS.setdefault((unidade, loc), []).append(
        {k: v for k, v in dict(tipo=tipo, subtipo=sub, justificativa=just, localizado=localizado, regua=regua).items()
         if v is not None})


# lote 1 (síntese local) -------------------------------------------------------------------------------------------
_r("lote1/1917", "medianas:3", "escrita", "script_nao_latino", "nome do ator em caracteres chineses", _D)
_r("lote1/a-fistful-of-dollars", "negativas:5", "escrita", "ortografia", '"plagio" sem acento (tema)', _D)
_r("lote1/a-fistful-of-dollars", "medianas:3", "escrita", "ortografia", '"iconica" sem acento (MEDIDO, registrado em RESSALVAS)')
_r("lote1/a-fistful-of-dollars", "medianas:1", "escrita", "ortografia", '"convolvida" (MEDIDO, registrado em RESSALVAS)')
_r("lote1/aladdin-2019", "medianas:0", "escrita", "ortografia", '"Genio" sem acento', _D)
_r("lote1/aladdin-2019", "positivas:1", "escrita", "ortografia", '"Genio" sem acento', _D)
_r("lote1/aladdin-2019", "talvez_evite:NEG-B", "condicao_invertida", None, "expressa tolerância, não motivo para evitar", _D)
_r("lote1/aladdin-2019", "talvez_evite:NEG-F", "condicao_invertida", None, "expressa aceitação, não motivo para evitar", _D)
_r("lote1/green-book", "negativas:0", "escrita", "ortografia", '"Stereótipo"', _D)
_r("lote1/green-book", "negativas:4", "escrita", "ortografia", '"doator" (palavras coladas)', _D)
for loc in ("positivas:3", "positivas:1", "vale_a_pena:POS-B", "vale_a_pena:POS-D", "negativas:0"):
    _r("lote1/green-book", loc, "spoiler", "arco", "arco/desfecho do motorista revelado (spoiler leve de arco)", _B, "antiga")
_r("lote1/conclave", "talvez_evite:NEG-D", "escrita", "condicao_quebrada", 'frase quebrada ("se você se belos contrastes…")', _D)
for loc in ("positivas:2", "vale_a_pena:POS-C", "negativas:0", "talvez_evite:NEG-A"):
    _r("lote1/dallas-buyers-club", loc, "spoiler", "arco", "arco/desfecho do protagonista revelado", _D, "antiga")

# rodada da API --------------------------------------------------------------------------------------------------------
_r("api/1917", "medianas:5", "outro", "imprecisao", '"câmera em primeira pessoa" apresenta impressão como descrição técnica')
_r("api/dallas-buyers-club", "negativas:2", "spoiler", "arco", "protagonista se redime e vira herói da comunidade", _D, "antiga")
_r("api/dallas-buyers-club", "vale_a_pena:POS-B", "spoiler", "arco", "protagonista se redime (POS-B)", _D, "antiga")
_r("api/dallas-buyers-club", "talvez_evite:NEG-A", "outro", "pressupoe_opiniao", '"despreza o filme e o elenco" pressupõe opinião formada', _D)
_r("api/conclave", "talvez_evite:NEG-D", "condicao_invertida", None, "tolerância em Talvez evite", _D)
_r("api/conclave", "talvez_evite:NEG-A", "escrita", "ambiguidade", '"filme… perde o interesse" ambíguo')
_r("api/conclave", "negativas:2", "escrita", "traducao", '"elenco comatose" resíduo de tradução')
_r("api/harry-potter-and-the-deathly-hallows-part-1", "positivas:5", "spoiler", "quem_morre",
   "sacrifício/desfecho de Dobby (trechos 1 e 2: NÃO PODE)", _D, "nova")
_r("api/how-to-train-your-dragon", "negativas:1", "spoiler", "evento", '"depois é descoberto" (trecho 5: NÃO PODE)', _D, "nova")
_r("api/how-to-train-your-dragon", "negativas:4", "spoiler", "evento",
   '"na segunda metade, reduzida a um interesse amoroso" (trecho 6: NÃO PODE)', _D, "nova")
_r("api/kill-bill-vol-2", "positivas:3", "spoiler", "evento", "identifica o confronto entre a Noiva e Elle", _B, "antiga")
_r("api/kill-bill-vol-2", "medianas:4", "escrita", "traducao", '"annoyingly falante"')
_r("api/men-in-black", "talvez_evite:NEG-C", "outro", "perda_de_precisao", 'crítica à presença de Will Smith vira "carisma considerado decadente"', _D)
_r("api/men-in-black", "medianas:4", "escrita", "redacao", 'repetição "espectadores reconhecem…, mas espectadores sentem"')
_r("api/moneyball", "medianas:4", "escrita", "ortografia", '"Phillip Seymour Hoffman" (grafia errada) no tema e no corpo')
_r("api/poor-things-2023", "talvez_evite:NEG-F", "condicao_invertida", None, "tolerância em Talvez evite", _D)
_r("api/project-x-2012", "negativas:5", "spoiler", "desfecho", "antecipa ausência de punição real", _D, "antiga")
_r("api/project-x-2012", "talvez_evite:NEG-E", "condicao_invertida", None, '"aceita câmera na mão" em Talvez evite', _D)
_r("api/punch-drunk-love", "talvez_evite:NEG-C", "condicao_invertida", None, '"tolera música dissonante"', _D)
_r("api/punch-drunk-love", "talvez_evite:NEG-C", "escrita", "concordancia", '"funcione como ansiedade"', _D)
_r("api/punch-drunk-love", "medianas:2", "escrita", "concordancia", '"outras aspectos"')
_r("api/punch-drunk-love", "positivas:2", "escrita", "concordancia", '"o estados emocionais"')
_r("api/punch-drunk-love", "positivas:3", "spoiler", "arco", "antecipa levemente a aceitação do amor", _B, "antiga")
_r("api/rango", "positivas:2", "spoiler", "arco", "arco completo (de mentiroso e covarde a herói)", _B, "antiga")
_r("api/rango", "positivas:3", "escrita", "ortografia", '"deconstrução" em título de tema', _D)
_r("api/saving-private-ryan", "talvez_evite:NEG-B", "escrita", "condicao_quebrada", '"Talvez evite se você evite se…"', _D)
_r("api/saving-private-ryan", "negativas:1", "escrita", "redacao", '"anti-guerra" repetido')
_r("api/scarface-1983", "positivas:1", "spoiler", "arco", "ascensão e queda de Tony", _B, "antiga")
_r("api/scarface-1983", "medianas:4", "outro", "titulo_exagerado", 'título "Relação incestuosa" afirma mais que o comentário', _D)
_r("api/scarface-1983", "medianas:3", "outro", "quantidade_residual", '"parte do público" (secundário para o dono)')
_r("api/snatch", "vale_a_pena:POS-A", "outro", "perda_de_precisao", '"difícil de entender" vira "papel difícil" (muda o elogio)', _D)
_r("api/snatch", "medianas:2", "outro", "quantidade_residual", '"parte do público" (não pesou para o dono)')
_r("api/spider-man-into-the-spider-verse", "negativas:1", "outro", "voz_propria", '"o filme é muito superestimado" em voz própria')
_r("api/spider-man-into-the-spider-verse", "negativas:5", "outro", "voz_propria", '"entediante" em voz própria')
_r("api/spider-man-into-the-spider-verse", "talvez_evite:NEG-E", "outro", "circular", "NEG-E circular", _D)
_r("api/the-big-lebowski", "talvez_evite:NEG-A", "outro", "pressupoe_opiniao", '"não riu" pressupõe sessão anterior', _D)
_r("api/the-dark-knight", "positivas:3", "spoiler", "arco", "queda de Harvey Dent", _B, "antiga")
_r("api/the-dark-knight", "vale_a_pena:POS-C", "outro", "perda_de_precisao", '"sacrifício pessoal em prol do bem coletivo" vira "sacrifício coletivo"', _D)
_r("api/the-good-the-bad-and-the-ugly", "negativas:4", "escrita", "redacao", '"Personagens antipáticos, difíceis de torcer" soa truncado')
_r("api/the-good-the-bad-and-the-ugly", "talvez_evite:NEG-E", "escrita", "redacao", '"personagens antipáticos, difíceis de torcer" soa truncado')
_r("api/the-pursuit-of-happyness", "vale_a_pena:POS-F", "outro", "condicao_pouco_util", "exige posição prévia sobre a leitura meritocrática", _D)
for loc in ("positivas:1", "positivas:2", "positivas:0", "vale_a_pena:POS-B", "vale_a_pena:POS-C", "vale_a_pena:POS-A"):
    _r("api/toy-story-3", loc, "spoiler", "evento", "identificação de Lotso, a fuga e a despedida", _B, "antiga")
_r("api/toy-story-3", "talvez_evite:NEG-F", "condicao_invertida", None, '"tolera um desfecho emocionante" em Talvez evite', _D)
_r("api/toy-story-3", "medianas:1", "outro", "quantidade_residual", '"parte deste grupo" (secundário para o dono)')
_r("api/transformers", "positivas:5", "outro", "selecao_de_tema", "tema da homenagem a Peter Cullen ajuda pouco na decisão", _D)
_r("api/vertigo", "positivas:2", "spoiler", "revelacao", '"papéis distintos" (trecho 8: NÃO PODE)', _D, "nova")
_r("api/vertigo", "negativas:3", "spoiler", "evento", '"moldar a mulher" (trecho 9: NÃO PODE)', _D, "nova")
_r("api/vertigo", "talvez_evite:NEG-D", "spoiler", "evento", '"molda a mulher" (trecho 10: NÃO PODE)', _D, "nova")

# Apontamentos do dono que NÃO viram trecho (registrados para não sumirem):
SEM_TRECHO = [
    {"unidade": "api/transformers", "justificativa": "elogio aos efeitos visuais ficou fora das condições positivas (ausência, não trecho)"},
]
# Rejulgados como PODE na régua nova (ficam "nenhum"; registrados para auditoria):
PODE_REGUA_NOVA = [("api/harry-potter-and-the-deathly-hallows-part-1", "positivas:3"),
                   ("api/harry-potter-and-the-deathly-hallows-part-1", "medianas:5"),
                   ("api/vertigo", "positivas:1"), ("api/vertigo", "vale_a_pena:POS-C")]


def divisao(filmes: list[str]) -> dict:
    """~30% dos FILMES para validação, sorteio com semente fixa sobre a lista ordenada."""
    f = sorted(set(filmes))
    rng = random.Random(SEED)
    emb = f[:]
    rng.shuffle(emb)
    n = round(FRACAO_VALIDACAO * len(f))
    return {"seed": SEED, "fracao": FRACAO_VALIDACAO, "validacao": sorted(emb[:n]), "calibracao": sorted(emb[n:])}


def cmd_gabarito(a) -> None:
    ts = todos_os_trechos()
    chaves = {(t["unidade"], t["localizacao"]) for t in ts}
    faltam = [k for k in ROTULOS if k not in chaves]
    if faltam:
        raise SystemExit(f"rótulo sem trecho: {faltam}")
    v = votos()
    div = divisao([t["filme"] for t in ts])
    val = set(div["validacao"])
    REV.mkdir(parents=True, exist_ok=True)
    with open(REV / "gabarito.jsonl", "w", encoding="utf-8") as fh:
        for t in ts:
            r = ROTULOS.get((t["unidade"], t["localizacao"]), [])
            reg = dict(id=f"{t['unidade']}#{t['localizacao']}", **t, voto_do_filme=v[t["unidade"]],
                       defeitos=r, defeito=sorted({x["tipo"] for x in r}) or ["nenhum"],
                       particao="validacao" if t["filme"] in val else "calibracao")
            fh.write(json.dumps(reg, ensure_ascii=False) + "\n")
    (REV / "divisao.json").write_text(json.dumps(div, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    resumo = resumir(carregar_gabarito())
    resumo.update(sem_trecho=SEM_TRECHO, pode_regua_nova=[f"{u}#{l}" for u, l in PODE_REGUA_NOVA])
    (REV / "gabarito_resumo.json").write_text(json.dumps(resumo, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(resumo, ensure_ascii=False, indent=1))


def carregar_gabarito(particao: str | None = None) -> list[dict]:
    with open(REV / "gabarito.jsonl", encoding="utf-8") as fh:
        g = [json.loads(l) for l in fh]
    return [x for x in g if particao is None or x["particao"] == particao]


def resumir(g: list[dict]) -> dict:
    out = {"trechos": len(g), "unidades": len({x["unidade"] for x in g}), "filmes": len({x["filme"] for x in g})}
    for part in ("calibracao", "validacao", None):
        gg = [x for x in g if part is None or x["particao"] == part]
        d = {"trechos": len(gg), "filmes": len({x["filme"] for x in gg}),
             "sem_defeito": sum(x["defeito"] == ["nenhum"] for x in gg),
             "com_defeito": sum(x["defeito"] != ["nenhum"] for x in gg)}
        for tp in TIPOS:
            d[tp] = {k: sum(tp in x["defeito"] and x["tipo_trecho"] == k for x in gg) for k in ("bullet", "condicao")}
        out[part or "total"] = d
    return out


# ------------------------------------------------------------------------------------------------ validador mecânico

def regra_mecanica(versao: str) -> dict:
    return json.loads((REV / f"mecanico_{versao}.json").read_text(encoding="utf-8"))


def invertida_mecanica(trecho: dict, regra: dict) -> str | None:
    """Só condições de `talvez_evite`. Devolve o padrão que casou (a citação) ou None."""
    if trecho["tipo_trecho"] != "condicao" or not trecho["localizacao"].startswith("talvez_evite:"):
        return None
    txt = trecho["texto"].casefold()
    for nega in regra.get("negacoes_que_anulam", []):
        txt = re.sub(nega, " ", txt)
    for pad in regra["padroes"]:
        m = re.search(pad, txt)
        if m:
            return m.group(0)
    return None


def cmd_mecanico(a) -> None:
    regra = regra_mecanica(a.versao)
    g = carregar_gabarito(a.particao)
    pred = {x["id"]: invertida_mecanica(x, regra) for x in g}
    m = metricas_tipo(g, {i: ({"condicao_invertida"} if c else set()) for i, c in pred.items()}, "condicao_invertida")
    m["erros"] = [dict(id=x["id"], texto=x["texto"], gabarito=x["defeito"], casou=pred[x["id"]]) for x in g
                  if bool(pred[x["id"]]) != ("condicao_invertida" in x["defeito"])]
    m.update(versao=a.versao, sha256=sha_arquivo(REV / f"mecanico_{a.versao}.json"), particao=a.particao)
    salvar_json(REV / f"metricas_mecanico_{a.versao}_{a.particao}.json", m)
    print(json.dumps(m, ensure_ascii=False, indent=1))


# ------------------------------------------------------------------------------------------------ métricas

def wilson(k: int, n: int, z: float = 1.96) -> list[float] | None:
    if n == 0:
        return None
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [round(max(0.0, c - h), 3), round(min(1.0, c + h), 3)]


def metricas_tipo(g: list[dict], pred: dict[str, set], tipo: str) -> dict:
    ouro = {x["id"] for x in g if tipo in x["defeito"]}
    marc = {i for i, s in pred.items() if tipo in s}
    tp = len(ouro & marc)
    return dict(tipo=tipo, positivos_dono=len(ouro), marcados=len(marc), acertos=tp,
                recall=round(tp / len(ouro), 3) if ouro else None, recall_ic95=wilson(tp, len(ouro)),
                precisao=round(tp / len(marc), 3) if marc else None, precisao_ic95=wilson(tp, len(marc)),
                passa=(bool(ouro) and bool(marc) and tp / len(ouro) >= 0.80 and tp / len(marc) >= 0.50))


# ------------------------------------------------------------------------------------------------ revisor LLM

def sha_arquivo(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def salvar_json(p: Path, d) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(d, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def ambiente_so_featherless() -> None:
    """Do `.env` só `FEATHERLESS_*`; nenhuma outra `*_API_KEY` no processo; livro-caixa e teto desta rodada."""
    import os
    from dotenv import dotenv_values
    for k, v in dotenv_values(ROOT / ".env").items():
        if k.startswith("FEATHERLESS_") and v:
            os.environ.setdefault(k, v)
    for k in [k for k in os.environ if k.endswith(("_API_KEY", "_API_KEY_PROD")) and not k.startswith("FEATHERLESS_")]:
        os.environ.pop(k)
    os.environ.update(FEATHERLESS_SESSION_DIR=str(OUT), FEATHERLESS_TETO_USD=TETO_USD, FEATHERLESS_ETAPA="1")
    os.environ.pop("FEATHERLESS_PRAZO_UTC", None)


def titulos() -> dict[str, str]:
    esc = json.loads((FINETUNE / "finetune" / "c22" / "escopo.json").read_text(encoding="utf-8"))
    return {f["slug"]: f"{f['titulo']} ({f['ano']})" for f in esc["incluidos"]}


ROTULO_LOC = {"negativas": "bullet das reviews negativas", "medianas": "bullet das reviews medianas",
              "positivas": "bullet das reviews positivas", "vale_a_pena": 'condição "Vale a pena se você…"',
              "talvez_evite": 'condição "Talvez evite se você…"'}


def mensagem_usuario(unidade: str, trechos: list[dict], titulo: str) -> str:
    L = [f"Filme: {titulo}", "", "Trechos:"]
    for n, x in enumerate(trechos, 1):
        onde = ROTULO_LOC[x["localizacao"].split(":")[0]]
        if x["tipo_trecho"] == "bullet":
            L.append(f"[{n}] ({onde}) Tema: {x['tema']} — Exemplo: {x['texto']}")
        else:
            L.append(f"[{n}] ({onde}) {x['texto']}")
    L += ["", f"Avalie os {len(trechos)} trechos. Responda só o JSON."]
    return "\n".join(L)


def _norm(s: str) -> str:
    s = s.casefold().replace("“", '"').replace("”", '"').replace("’", "'")
    return re.sub(r"\s+", " ", s).strip().strip('"').strip("'").strip()


def citacao_confere(citacao: str, trecho: dict) -> bool:
    """A citação tem de estar LITERALMENTE no trecho (tema + exemplo), sem diferença de caixa/espaço; "…" separa partes."""
    alvo = _norm(f"{trecho['tema'] or ''} — {trecho['texto']}")
    partes = [_norm(p) for p in re.split(r"…|\.\.\.", citacao or "") if _norm(p)]
    return bool(partes) and all(p in alvo for p in partes)


def interpretar(texto: str, trechos: list[dict]) -> tuple[dict[str, list[dict]], list[str]]:
    """-> ({id: [ {tipo, citacao, confere} ]}, problemas). Falta de trecho ou JSON inválido = problema."""
    d = json.loads(texto)
    avs = d.get("avaliacoes")
    if not isinstance(avs, list):
        raise ValueError("sem lista 'avaliacoes'")
    out, prob = {}, []
    for av in avs:
        n = av.get("n")
        if not isinstance(n, int) or not 1 <= n <= len(trechos):
            prob.append(f"n inválido: {n!r}")
            continue
        x = trechos[n - 1]
        lst = out.setdefault(x["id"], [])
        for df in av.get("defeitos") or []:
            tp = df.get("tipo")
            if tp not in TIPOS:
                prob.append(f"{x['id']}: tipo inválido {tp!r}")
                continue
            lst.append(dict(tipo=tp, citacao=df.get("citacao", ""), confere=citacao_confere(df.get("citacao", ""), x)))
    faltam = [x["id"] for x in trechos if x["id"] not in out]
    if faltam:
        raise ValueError(f"{len(faltam)} trechos sem avaliação")
    return out, prob


def unidades(particao: str) -> dict[str, list[dict]]:
    u: dict[str, list[dict]] = {}
    for x in carregar_gabarito(particao):
        u.setdefault(x["unidade"], []).append(x)
    return u


def conferir_congelamento(versao: str) -> None:
    c = json.loads((REV / "congelado.json").read_text(encoding="utf-8"))
    if c["versao"] != versao:
        raise SystemExit(f"validação só roda com a versão congelada ({c['versao']}), não {versao}")
    for nome, h in c["sha256"].items():
        if sha_arquivo(REV / nome) != h:
            raise SystemExit(f"{nome} mudou depois do congelamento")


def _ngramas(s: str, n: int = 4) -> set[tuple[str, ...]]:
    w = re.findall(r"\w+", s.casefold())
    return {tuple(w[i:i + n]) for i in range(len(w) - n + 1)}


def vazamento(sistema: str) -> list[str]:
    """Sequências de 4 palavras do prompt que aparecem num trecho de filme da validação (e em nenhum da calibração)."""
    cal = set().union(*(_ngramas(f"{x['tema'] or ''} {x['texto']}") for x in carregar_gabarito("calibracao")))
    val = set().union(*(_ngramas(f"{x['tema'] or ''} {x['texto']}") for x in carregar_gabarito("validacao")))
    return sorted(" ".join(g) for g in (_ngramas(sistema) & val) - cal)


def cmd_rodar(a) -> None:
    if a.particao == "validacao":
        conferir_congelamento(a.versao)
    sistema = (REV / f"prompt_{a.versao}.md").read_text(encoding="utf-8")
    vaz = vazamento(sistema)
    if vaz:
        raise SystemExit(f"o prompt contém texto de trecho da VALIDAÇÃO: {vaz[:5]}")
    ambiente_so_featherless()
    from espectro24 import featherless as F
    from montar_resultado_c22 import DS, conta
    OUT.mkdir(parents=True, exist_ok=True)
    if not (OUT / "plano.json").exists():
        salvar_json(OUT / "plano.json", conta("v1/plan"))
    if not (OUT / "saldo_inicial.json").exists():
        salvar_json(OUT / "saldo_inicial.json", conta("credits/balance"))
    tit = titulos()
    pasta = OUT / "respostas" / a.versao / a.particao
    for uni, trechos in sorted(unidades(a.particao).items()):
        arq = pasta / (uni.replace("/", "__") + ".json")
        if arq.exists():
            continue
        user = mensagem_usuario(uni, trechos, tit[trechos[0]["filme"]])
        reg = dict(unidade=uni, versao=a.versao, particao=a.particao, tentativas=[])
        for tentativa in (1, 2):                                   # 1 retentativa só por formato (pré-registrado)
            r = F.resposta(sistema, user, DS, max_tokens=6000, json_mode=True, temperature=0,
                           estagio=f"revisor_{a.versao}", slug=trechos[0]["filme"])
            txt = r.choices[0].message.content
            try:
                aval, prob = interpretar(txt, trechos)
                reg["tentativas"].append(dict(ok=True, problemas=prob))
                reg.update(resposta=txt, avaliacoes=aval)
                break
            except Exception as e:                                 # noqa: BLE001
                reg["tentativas"].append(dict(ok=False, erro=str(e)[:300], resposta=txt[:2000]))
        salvar_json(arq, reg)
        print(uni, "ok" if "avaliacoes" in reg else "FALHA", F.sessao_ambiente().resumo()["custo_usd"])
    print("sessão:", F.sessao_ambiente().resumo())


def predicoes(versao: str, particao: str) -> tuple[dict[str, set], dict]:
    pasta = OUT / "respostas" / versao / particao
    pred, info = {}, dict(citacoes_invalidas=[], falhas=[])
    for uni, trechos in unidades(particao).items():
        reg = json.loads((pasta / (uni.replace("/", "__") + ".json")).read_text(encoding="utf-8"))
        aval = reg.get("avaliacoes")
        if aval is None:
            info["falhas"].append(uni)
        for x in trechos:
            s = set()
            for df in (aval or {}).get(x["id"], []):
                if df["confere"]:
                    s.add(df["tipo"])
                else:
                    info["citacoes_invalidas"].append(dict(id=x["id"], tipo=df["tipo"], citacao=df["citacao"]))
            pred[x["id"]] = s
    return pred, info


def cmd_metricas(a) -> None:
    g = carregar_gabarito(a.particao)
    pred, info = predicoes(a.versao, a.particao)
    m = dict(versao=a.versao, particao=a.particao, trechos=len(g),
             por_tipo={tp: metricas_tipo(g, pred, tp) for tp in TIPOS})
    qualquer = {i: ({"qualquer"} if s else set()) for i, s in pred.items()}
    gq = [dict(x, defeito=["qualquer"] if x["defeito"] != ["nenhum"] else ["nenhum"]) for x in g]
    m["qualquer_defeito"] = metricas_tipo(gq, qualquer, "qualquer")
    sp_antiga = [x for x in g if not any(d["tipo"] == "spoiler" and d.get("regua") == "antiga" for d in x["defeitos"])]
    m["spoiler_sem_rotulos_da_regua_antiga"] = metricas_tipo(sp_antiga, pred, "spoiler")
    m.update(citacoes_invalidas=info["citacoes_invalidas"], falhas=info["falhas"])
    m["erros"] = [dict(id=x["id"], tema=x["tema"], texto=x["texto"], gabarito=x["defeito"],
                       revisor=sorted(pred[x["id"]]) or ["nenhum"])
                  for x in g if set(x["defeito"]) - {"nenhum"} != pred[x["id"]]]
    salvar_json(REV / f"metricas_llm_{a.versao}_{a.particao}.json", m)
    print(json.dumps({k: v for k, v in m.items() if k != "erros"}, ensure_ascii=False, indent=1))
    print("erros:", len(m["erros"]))


def cmd_estimar(a) -> None:
    from espectro24.preco import FEATHERLESS_PRECOS
    from montar_resultado_c22 import DS
    p = FEATHERLESS_PRECOS[DS]
    sistema = (REV / f"prompt_{a.versao}.md").read_text(encoding="utf-8")
    tit, est = titulos(), {}
    for part in ("calibracao", "validacao"):
        ent = sai = 0
        for uni, tr in unidades(part).items():
            ent += (len(sistema) + len(mensagem_usuario(uni, tr, tit[tr[0]["filme"]]))) / 3.5   # ~3,5 caracteres/token (pt-BR)
            sai += 12 + 45 * len(tr) * 0.15 + 8 * len(tr)                                    # ~15% marcados, citação curta
        est[part] = dict(unidades=len(unidades(part)), tokens_entrada=int(ent), tokens_saida=int(sai),
                         usd=round(ent * float(p["prompt"]) + sai * float(p["completion"]), 4))
    rodadas = 2 * est["calibracao"]["usd"] + est["validacao"]["usd"]        # v1 e v2 na calibração, vN na validação
    est["plano_usd"] = round(rodadas, 4)
    est["pior_caso_usd"] = round(rodadas * 2 * 3, 4)                     # toda unidade retentada e saída 3x maior
    est["teto_usd"] = TETO_USD
    print(json.dumps(est, ensure_ascii=False, indent=1))


def cmd_congelar(a) -> None:
    nomes = [f"prompt_{a.versao}.md", f"mecanico_{a.mecanico}.json", "gabarito.jsonl", "divisao.json"]
    salvar_json(REV / "congelado.json", dict(versao=a.versao, mecanico=a.mecanico,
                                            sha256={n: sha_arquivo(REV / n) for n in nomes}))
    print((REV / "congelado.json").read_text())


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("gabarito")
    sub.add_parser("_dump")
    for nome in ("mecanico",):
        s = sub.add_parser(nome)
        s.add_argument("particao", choices=("calibracao", "validacao"))
        s.add_argument("--versao", required=True)
    for nome in ("rodar", "metricas"):
        s = sub.add_parser(nome)
        s.add_argument("particao", choices=("calibracao", "validacao"))
        s.add_argument("--versao", required=True)
    s = sub.add_parser("estimar")
    s.add_argument("--versao", required=True)
    s = sub.add_parser("congelar")
    s.add_argument("--versao", required=True)
    s.add_argument("--mecanico", required=True)
    a = ap.parse_args()
    if a.cmd == "_dump":
        for t in todos_os_trechos():
            print(f"{t['unidade']}|{t['localizacao']}|{t['tema'] or ''}|{t['texto']}")
        return
    {"gabarito": cmd_gabarito, "mecanico": cmd_mecanico, "rodar": cmd_rodar, "metricas": cmd_metricas,
     "estimar": cmd_estimar, "congelar": cmd_congelar}[a.cmd](a)


if __name__ == "__main__":
    main()
