#!/usr/bin/env python3
"""C22, gate revisado, passo 4: os 8 filmes que ficaram N são regerados pela API COM a correção na origem.

Decisão do dono (2026-12-02/03). Os 8 N do voto da reclassificação (`reclassificacao_19.md`, ramo `finetune`) passam de
novo por síntese + rotulagem + condições, pelo MESMO caminho da rodada `c22_api.py` (DeepSeek-V4.1-Flash-1017 na
Featherless, a MESMA amostra do C22 conferida por `viewing_id`, a mesma classificação), agora com:
  - a régua de spoiler do dono no prompt de síntese (`synthesize.build_system_prompt`, instrução 1);
  - a flag `condicao_invertida` nas condições (retry direcionado; se persistir, a condição não vai ao ar).
A rodada anterior (`execucoes/c22-api-2026-12-01/`) fica intocada. Livro-caixa NOVO, teto US$ 1,00.

O documento de leitura destaca, sem reprovar nada:
  ⟦assim⟧  palavra de quantidade (guarda);  ⟪assim⟫  palavra que o dicionário pt-BR não conhece;
  ⟨assim⟩  trecho que o revisor LLM congelado (prompt v2, NEGATIVO na validação) apontou. Só destaca.

    c22_regeracao.py estimar     US$ 0: custo ESTIMADO pelo uso REAL destes 8 na rodada anterior
    c22_regeracao.py preparar    plano, saldo inicial, invariantes, manifesto de resultado/*.json (início)
    c22_regeracao.py rodar       síntese + rotulagem + condições (PAGO, sob o teto); retoma por checkpoint
    c22_regeracao.py validar     validadores de publicação + escrita -> final/
    c22_regeracao.py revisor     revisor LLM congelado sobre os trechos dos 8 (PAGO, mesmo livro-caixa) -> marcas ⟨⟩
    c22_regeracao.py leitura     documento de leitura + CSV de respostas (ramo `finetune`; CSV nunca sobrescrito)
    c22_regeracao.py relatorio   custo real por estágio, saldo final, manifesto de resultado/*.json (fim)
"""
from __future__ import annotations

import argparse
import collections
import csv
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

import c22_api as A  # noqa: E402
import montar_resultado_c22 as M  # noqa: E402

OUT = ROOT / "execucoes" / "c22-regeracao-2026-12-03"
TETO_USD = "1.00"
ANTERIOR = ROOT / "execucoes" / "c22-api-2026-12-01"
SLUGS = ("harry-potter-and-the-deathly-hallows-part-1", "how-to-train-your-dragon", "project-x-2012",
         "punch-drunk-love", "saving-private-ryan", "toy-story-3", "scarface-1983", "the-dark-knight")
REV = M.FINETUNE / "finetune" / "revisor"
VERSAO_REVISOR = "v2"
DOC_NOME = "leitura_regeracao_c22"
MOTIVO_N = {   # o motivo do N na reclassificação (reclassificacao_19.md), para o dono ler o antes ao lado do agora
    "harry-potter-and-the-deathly-hallows-part-1": "spoiler concreto (régua: trechos 1 e 2, o destino do elfo)",
    "how-to-train-your-dragon": "spoiler concreto (régua: trechos 5 e 6, \"depois é descoberto\", \"na segunda metade\")",
    "project-x-2012": "spoiler de desfecho (ficam sem punição) e condição invertida NEG-E (\"aceita câmera na mão\")",
    "punch-drunk-love": "condição invertida NEG-C (\"tolera música dissonante\")",
    "saving-private-ryan": "condição NEG-B quebrada (\"Talvez evite se você evite se…\")",
    "toy-story-3": "condição invertida NEG-F (\"tolera um desfecho emocionante\") e spoiler (a revelação do vilão)",
    "scarface-1983": "spoiler de arco (\"de imigrante a poderoso criminoso e sua queda inevitável\")",
    "the-dark-knight": "spoiler de destino (\"a queda de Harvey Dent\")",
}


def sha_texto(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def prompts_sintese() -> dict[str, str]:
    from espectro24 import synthesize as S
    return {b: sha_texto(S.build_system_prompt(b)) for b in M.BUCKETS}


def usar_esta_rodada() -> None:
    """Reaponta `c22_api` (e, por ele, o montador) para esta pasta, este teto e estes 8 filmes."""
    A.OUT = OUT
    A.TETO_USD = TETO_USD
    A.slugs_api = lambda: list(SLUGS)
    A.PROVENIENCIA_API.update(
        rodada=OUT.name,
        substitui="síntese da rodada c22-api-2026-12-01 (N do dono; preservada em execucoes/)",
        correcao_na_origem="régua de spoiler do dono no prompt de síntese + flag condicao_invertida (2026-12-03)",
        prompt_sintese_sha256=prompts_sintese())
    A.usar_esta_rodada()


# ----------------------------------------------------------------------------------------------- estimativa

def _uso(pasta: Path) -> list[dict]:
    p = pasta / "uso.jsonl"
    return [json.loads(l) for l in p.read_text().splitlines()] if p.exists() else []


def cmd_estimar(a) -> None:
    """ESTIMADO (US$ 0): o custo REAL destes 8 na rodada anterior (mesma amostra, mesmo modelo, mesmo código), por
    estágio; pior caso = o maior filme × 8 × 2 (retry de condição e fallback a mais) + revisor com retentativa."""
    por = collections.defaultdict(lambda: collections.defaultdict(float))
    for r in _uso(ANTERIOR):
        if r.get("slug") in SLUGS:
            por[r["slug"]][r.get("estagio") or "?"] += r.get("custo_usd") or 0.0
    falta = [s for s in SLUGS if s not in por]
    if falta:
        raise SystemExit(f"sem uso registrado na rodada anterior: {falta}")
    por_filme = {s: round(sum(v.values()), 6) for s, v in por.items()}
    rev = [r.get("custo_usd") or 0.0 for r in _uso(ROOT / "execucoes" / "revisor-2026-12-01")
           if str(r.get("estagio", "")).startswith("revisor_")]
    rev_media, rev_max = sum(rev) / len(rev), max(rev)
    media = sum(por_filme.values()) + rev_media * len(SLUGS)
    pior = max(por_filme.values()) * len(SLUGS) * 2 + rev_max * len(SLUGS) * 2
    saida = {"etiqueta": "ESTIMADO", "base": "uso real destes 8 em execucoes/c22-api-2026-12-01 (MEDIDO lá)",
             "por_filme_rodada_anterior_usd": por_filme,
             "por_estagio_rodada_anterior_usd": {e: round(sum(por[s][e] for s in SLUGS), 6)
                                                 for e in sorted({e for v in por.values() for e in v})},
             "revisor_por_filme_usd": {"media": round(rev_media, 6), "max": round(rev_max, 6), "chamadas_no_historico": len(rev)},
             "total_esperado_usd": round(media, 4), "total_pior_caso_usd": round(pior, 4),
             "teto_usd": float(TETO_USD), "passa_do_teto": pior > float(TETO_USD)}
    OUT.mkdir(parents=True, exist_ok=True)
    M.salvar(OUT / "estimativa.json", saida)
    print(json.dumps(saida, ensure_ascii=False, indent=1))
    if saida["passa_do_teto"]:
        raise SystemExit("estimativa passa do teto: PARE")


# ----------------------------------------------------------------------------------------------- rodada

def cmd_preparar(a) -> None:
    usar_esta_rodada()
    M.salvar(OUT / "prompts_sintese.json", {"sha256": prompts_sintese(), "utc": datetime.now(timezone.utc).isoformat()})
    A.cmd_preparar(a)


def cmd_rodar(a) -> None:
    usar_esta_rodada()
    gravado = M.ler(OUT / "prompts_sintese.json")["sha256"]
    if gravado != prompts_sintese():
        raise SystemExit("o prompt de síntese mudou depois do `preparar`: PARE")
    alvo = a.slugs or list(SLUGS)
    fora = [s for s in alvo if s not in SLUGS]
    if fora:
        raise SystemExit(f"fora do escopo: {fora}")
    for s in alvo:
        M.rodar_filme(s)


def cmd_validar(a) -> None:
    usar_esta_rodada()
    a.slugs = a.slugs or list(SLUGS)
    M.cmd_validar(a)


def cmd_relatorio(a) -> None:
    usar_esta_rodada()
    A.cmd_relatorio(a)


# ----------------------------------------------------------------------------------------------- revisor (só destaca)

def trechos_do_final(slug: str, doc: dict) -> list[dict]:
    """Os trechos que o dono lê (bullet = tema + exemplo; condição), no formato do revisor de defeitos."""
    out = []
    for b in M.BUCKETS:
        bk = next(x for x in doc["buckets"] if x["bucket"] == b)
        for i, t in enumerate(bk["temas"]):
            out.append(dict(id=f"{slug}#{b}:{i}", filme=slug, tipo_trecho="bullet", localizacao=f"{b}:{i}",
                            tema=t["tema"], texto=t["exemplo_parafraseado"]))
    for lado in ("vale_a_pena", "talvez_evite"):
        for c in doc["condicoes"].get(lado) or []:
            out.append(dict(id=f"{slug}#{lado}:{c['tema_origem']}", filme=slug, tipo_trecho="condicao",
                            localizacao=f"{lado}:{c['tema_origem']}", tema=None, texto=c["texto"]))
    return out


def cmd_revisor(a) -> None:
    """O revisor LLM CONGELADO (prompt v2, `congelado.json` conferido), uma chamada por filme, neste livro-caixa.
    Resultado NEGATIVO na validação: aqui ele só produz destaques ⟨⟩ para o dono, nunca reprova."""
    import revisor_defeitos as R
    R.conferir_congelamento(VERSAO_REVISOR)
    usar_esta_rodada()
    M.ambiente()
    from espectro24 import featherless as F
    sistema = (REV / f"prompt_{VERSAO_REVISOR}.md").read_text(encoding="utf-8")
    tit = R.titulos()
    pasta = OUT / "revisor"
    for s in SLUGS:
        fin = OUT / "final" / f"{s}.json"
        arq = pasta / f"{s}.json"
        if not fin.exists() or arq.exists():
            continue
        trechos = trechos_do_final(s, M.ler(fin))
        user = R.mensagem_usuario(s, trechos, tit[s])
        reg = dict(slug=s, versao=VERSAO_REVISOR, sha256_final=M.sha(fin), tentativas=[])
        for _ in (1, 2):
            r = F.resposta(sistema, user, M.DS, max_tokens=6000, json_mode=True, temperature=0,
                           estagio=f"revisor_{VERSAO_REVISOR}", slug=s)
            txt = r.choices[0].message.content
            try:
                aval, prob = R.interpretar(txt, trechos)
                reg["tentativas"].append(dict(ok=True, problemas=prob))
                reg.update(avaliacoes=aval)
                break
            except Exception as e:  # noqa: BLE001
                reg["tentativas"].append(dict(ok=False, erro=str(e)[:300], resposta=txt[:2000]))
        M.salvar(arq, reg)
        print(s, "ok" if "avaliacoes" in reg else "FALHA", F.sessao_ambiente().resumo()["custo_usd"], flush=True)


# ----------------------------------------------------------------------------------------------- leitura

def _marcas_revisor(slug: str) -> dict[str, list[dict]]:
    p = OUT / "revisor" / f"{slug}.json"
    if not p.exists():
        return {}
    reg = M.ler(p)
    if reg.get("sha256_final") != M.sha(OUT / "final" / f"{slug}.json"):
        raise SystemExit(f"{slug}: o final mudou depois do revisor")
    return {k: [d for d in v if d["confere"]] for k, v in (reg.get("avaliacoes") or {}).items()}


def marcar_revisor(texto: str, defeitos: list[dict]) -> str:
    """Envolve em ⟨⟩ cada parte citada pelo revisor (a citação confere literalmente, sem caixa/espaço)."""
    import re
    for d in defeitos:
        for parte in [p.strip() for p in re.split(r"…|\.\.\.", d["citacao"]) if p.strip()]:
            m = re.search(r"(?<!\w)" + re.escape(parte).replace(r"\ ", r"\s+") + r"(?!\w)", texto, flags=re.IGNORECASE)
            if m and "⟨" not in m.group(0):
                texto = f"{texto[:m.start()]}⟨{m.group(0)}⟩{texto[m.end():]}"
    return texto


def cmd_leitura(a) -> None:
    import leitura_api_c22 as LA
    import leitura_publicacao_c22 as L
    from espectro24 import validacao_escrita as VE
    usar_esta_rodada()
    tit = {f["slug"]: f"{f['titulo']} ({f['ano']})" for f in M.ler(M.ESCOPO)["incluidos"]}
    valid = {l["slug"]: l for l in M.ler(OUT / "validacao.json")["filmes"]}
    corretor = VE.corretor_pt_br()
    csv_nome = f"{DOC_NOME}_respostas.csv"
    Lh = LA.cabecalho("regeração dos 8 N com a correção na origem", csv_nome)
    Lh[0] = "# Leitura do dono — regeração dos 8 N (síntese pela API com a régua no prompt)"
    Lh[-2:-2] = [
        "**⟨assim⟩** = trecho que o revisor LLM congelado apontou; o tipo vem no fim da linha, em ⟨revisor: …⟩. **Ele só destaca:** foi "
        "NEGATIVO na validação (spoiler: achou metade; condição invertida: 1 acerto para cada 3 marcas), então "
        "trecho sem ⟨⟩ pode ter defeito e trecho com ⟨⟩ pode estar certo. Quem decide é a sua leitura.", "",
        "**O que mudou nesta rodada:** a régua de spoiler entrou no prompt de síntese, e condição de \"Talvez evite\" "
        "com verbo de tolerância (aceita, tolera, releva…) é regerada e, se persistir, não vai ao ar (aparece riscada "
        "abaixo do filme). A amostra de reviews é a mesma de antes.", ""]
    dentro, fora, revisor_resumo = [], {}, {}
    for s in SLUGS:
        fin = OUT / "final" / f"{s}.json"
        if not fin.exists():
            fora[s] = valid.get(s, {}).get("problemas", ["não validado"])
            continue
        d = M.ler(fin)
        desc = {p for o in VE.validar_ortografia(d, corretor, VE.conhecidas_do_filme(d["ficha"], L._bruto(s)))
                for p in o["palavras"]}
        rev = _marcas_revisor(s)
        revisor_resumo[s] = collections.Counter(x["tipo"] for v in rev.values() for x in v)
        bloco = LA.filme(d, tit[s], desc, nota=f"N na reclassificação: {MOTIVO_N[s]}.")
        bloco = _aplicar_revisor(bloco, s, d, rev)
        bloco[-2:-2] = _descartadas(s)
        Lh += bloco
        dentro.append(s)
    destino = L.DOC_DIR / f"{DOC_NOME}.md"
    destino.write_text("\n".join(Lh) + "\n", encoding="utf-8")
    arq = L.DOC_DIR / csv_nome
    if not arq.exists():                                       # as respostas do dono nunca são sobrescritas
        with open(arq, "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(["filme", "publico", "ressalva"])
            for s in dentro:
                w.writerow([s, "", ""])
    resumo = {"documento": str(destino), "csv": str(arq), "no_documento": dentro, "fora": fora,
              "revisor_marcas": {s: dict(c) for s, c in revisor_resumo.items()}}
    M.salvar(OUT / "leitura.json", resumo)
    print(json.dumps(resumo, ensure_ascii=False, indent=1))


def _aplicar_revisor(linhas: list[str], slug: str, doc: dict, rev: dict[str, list[dict]]) -> list[str]:
    """Põe ⟨⟩ no texto já marcado de cada bullet/condição apontado (casando pelo texto original do trecho)."""
    trechos = {x["id"]: x for x in trechos_do_final(slug, doc)}
    out = []
    for ln in linhas:
        for tid, defeitos in rev.items():
            if not defeitos:
                continue
            x = trechos.get(tid)
            if x is None:
                continue
            chave = x["texto"][:25]
            if chave and chave in _sem_marcas(ln):
                tipos = sorted({d["tipo"] for d in defeitos})
                ln = marcar_revisor(ln, defeitos) + f"  ⟨revisor: {', '.join(tipos)}⟩"
        out.append(ln)
    return out


def _sem_marcas(s: str) -> str:
    for c in ("**⟦", "⟧**", "**⟪", "⟫**", "⟦", "⟧", "⟪", "⟫"):
        s = s.replace(c, "")
    return s


def _descartadas(slug: str) -> list[str]:
    """As condições que a flag nova (ou outra trava) tirou, e as retiradas por R13/eixo `livre`."""
    est = M.ler(OUT / slug / "estado.json")
    cond = M.ler(OUT / slug / "condicoes" / "condicoes.json")
    out = []
    for x in cond.get("descartadas") or []:
        rot = {"vale_a_pena": "Vale a pena se você…", "talvez_evite": "Talvez evite se você…"}[x["lado"]]
        out.append(f"- ~~{x['texto']}~~  `[{x['tema_origem']} · {rot}]` — descartada: {', '.join(x['flags'])}")
    for r in est.get("condicoes_retiradas") or []:
        rot = {"vale_a_pena": "Vale a pena se você…", "talvez_evite": "Talvez evite se você…"}[r["lado"]]
        out.append(f"- ~~{r['texto']}~~  `[{r['tema_origem']} · {rot}]` — retirada: {r['motivo']}")
    return (["**Condições que não vão ao ar (só para você saber o que saiu)**", ""] + out + [""]) if out else []


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    for nome, fn in (("estimar", cmd_estimar), ("preparar", cmd_preparar), ("rodar", cmd_rodar),
                     ("validar", cmd_validar), ("revisor", cmd_revisor), ("leitura", cmd_leitura),
                     ("relatorio", cmd_relatorio)):
        s = sub.add_parser(nome)
        s.add_argument("slugs", nargs="*")
        s.set_defaults(fn=fn)
    a = ap.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
