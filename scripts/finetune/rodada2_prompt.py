"""Rodada 2 — teste de um acréscimo ao prompt de síntese (24 buckets do piloto, lado API, teto de US$ 0,15).

O acréscimo vale SÓ para a rodada 2 (alvos, treino e inferência do modelo local). `src/` não muda: a produção segue
com `synthesize.build_system_prompt`. Definições e critério: `finetune/rodada2/prompt/CRITERIO_PROMPT.md`, commitado
antes de gerar.

    linha_de_base  (Mac, US$ 0)   mede as 24 saídas da API do piloto -> prompt/linha_de_base.json
    gerar          (Mac, PAGO)    as mesmas 24 entradas com a versão -> prompt/sintese/<versao>/
    medir          (Mac, US$ 0)   compara com a linha de base        -> prompt/medicoes_<versao>.json
"""
from __future__ import annotations

import argparse
import collections
import json
import re
import sys
import threading
import unicodedata
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import rodada2_piloto as P  # noqa: E402
import rodada2_testes as T  # noqa: E402
from rodada2_testes import agora, gravar, ler  # noqa: E402

PASTA = P.FINETUNE / "rodada2" / "prompt"
ARQ_BASE = PASTA / "linha_de_base.json"
TETO_TESTE_USD = 0.15                    # aprovado pelo dono em 2026-12-31, com a versão 2 (era 0,10)
PARALELAS = 3
ESTAGIO = "teste_prompt"
ANCORA = "\nFormato de saída (JSON puro):"

VERSOES = {"v1": """\
8. Escrita dos temas (vale para `tema` e `exemplo_parafraseado`; a `observacao_geral` não muda):
   - Comece cada exemplo pelo aspecto do filme de que o tema trata, não por quem opina. É PROIBIDO abrir com reviews, \
grupo, espectadores, pessoas, público ou críticas. Varie a construção das frases de um tema para outro.
   - A opinião continua sendo DESTE grupo: deixe isso claro dentro da frase, depois do aspecto, e nunca apresente a \
opinião como fato sobre o filme.
   - Cada tema trata de um assunto diferente. Não repita um tema nem divida o mesmo assunto em dois.
   - Não use palavra em inglês, nem forma adaptada do inglês, quando existir equivalente comum em português.
""",
            "v2": """\
8. Escrita dos temas (vale para `tema` e `exemplo_parafraseado`; a `observacao_geral` não muda):
   - Comece cada exemplo pelo aspecto do filme de que o tema trata, não por quem opina. É PROIBIDO abrir com reviews, grupo, espectadores, pessoas, público ou críticas. Varie a construção das frases de um tema para outro.
   - A opinião continua sendo DESTE grupo: deixe isso claro dentro da frase, depois do aspecto, variando a forma de dizer, e nunca apresente a opinião como fato sobre o filme.
   - Diga o que o grupo pensa, não quantos pensam nem com que frequência. É PROIBIDO escrever parte do grupo, parte das reviews, há quem, boa parte, alguns, muitos ou recorrente. Se as opiniões se dividem, descreva os dois lados sem dizer quantos estão em cada um.
   - Cada tema trata de um assunto diferente. Não repita um tema nem divida o mesmo assunto em dois.
   - Não use palavra em inglês, nem forma adaptada do inglês, quando existir equivalente comum em português.
"""}
MAX_VERSOES = 2


def system_rodada2(base: str, versao: str) -> str:
    """O prompt de produção com a instrução 8 entre a 7 e o formato de saída. Nada mais muda."""
    if base.count(ANCORA) != 1:
        raise SystemExit("o prompt de produção mudou: âncora do formato de saída não encontrada")
    return base.replace(ANCORA, VERSOES[versao] + ANCORA)


# =========================================================================== medidas (definidas antes de gerar)

ABERTURA = re.compile(r"(as |os )?(reviews|este grupo|o grupo|espectadores|pessoas|cr[ií]tic[ao]s)", re.I)
ABERTURA_AMPLA = re.compile(
    r"((as|os|o|a|este|esta|estas|estes|parte d\w+|muit\w+|algu\w+|vári\w+|há|para|entre|aqui)\s+)*"
    r"(reviews?|resenhas?|grupo|recorte|conjunto|espectador\w*|pessoas?|público|cr[ií]tic\w+|comentários?|avaliaç\w+|quem|"
    r"se (aponta|menciona|diz)|(diz|menciona|aponta|critica|elogia)-se)\b", re.I)
ATRIBUICAO = re.compile(
    r"\b(reviews?|resenhas?|grupo|espectador\w*|pessoas|público|cr[ií]tic\w+|comentários|quem|"
    r"(é|são|foi|foram) \w*(vist|considerad|descrit|elogiad|criticad|apontad|citad|mencionad|percebid|lembrad|tratad|"
    r"destacad|celebrad|tid|lid)[oa]s?|recebe\w*|divide\w* opiniões|incomoda\w*|agrada\w*|desagrada\w*)\b", re.I)
VAZIAS = {"a", "o", "as", "os", "de", "do", "da", "dos", "das", "e", "em", "no", "na", "nos", "nas", "com", "sem", "ao",
          "a", "por", "para", "um", "uma"}
# Marcados pelo dono na leitura do piloto, mais "gags" e "hype", que o detector por dicionário não garante.
ANGLICISMOS_DO_DONO = re.compile(r"\b(novel|rewatch\w*|jazzy|male gaze|voz[- ]off|gags?|hype)\b", re.I)
# "review" é o termo do projeto (está no prompt e no site). Contá-lo faria o critério passar só por tirar as aberturas.
TERMO_DO_PROJETO = {"review", "reviews"}


def chave_do_tema(nome: str) -> frozenset:
    s = "".join(c for c in unicodedata.normalize("NFD", nome.lower()) if not unicodedata.combining(c))
    return frozenset(w for w in re.findall(r"[a-z0-9]+", s) if w not in VAZIAS)


def duplicados(nomes: list[str]) -> int:
    """Temas a mais com o mesmo nome no bucket (sem acento, caixa, ordem ou palavra vazia)."""
    return sum(n - 1 for n in collections.Counter(map(chave_do_tema, nomes)).values())


def anglicismos(texto: str, corretor, ingles: set[str]) -> list[str]:
    """Os que o dono marcou, mais toda palavra minúscula fora do dicionário pt-BR que está no dicionário inglês."""
    achados = [m.group(0).lower() for m in ANGLICISMOS_DO_DONO.finditer(texto)]
    resto = ANGLICISMOS_DO_DONO.sub(" ", texto)
    for w in re.findall(r"(?<![\w-])[a-zà-ÿ]{3,}(?![\w-])", resto):
        if w not in TERMO_DO_PROJETO and not corretor(w) and (w in ingles or w.rstrip("s") in ingles):
            achados.append(w)
    return achados


def medir_registros(regs: list[dict], corretor, ingles: set[str], tem_quantidade) -> dict:
    ab = amp = atr = qtd = temas_n = dup = json1 = json_ok = ok = 0
    ang, aberturas = collections.Counter(), collections.Counter()
    for r in regs:
        ok += r.get("ok") is True
        json_ok += r.get("json_parseia") is True
        json1 += bool(r.get("tentativas")) and json_valido(r["tentativas"][0].get("texto") or "")
        bf = r.get("bucket_final") or {}
        temas = bf.get("temas") or []
        temas_n += len(temas)
        dup += duplicados([t["tema"] for t in temas])
        for t in temas:
            e = t["exemplo_parafraseado"]
            ab += bool(ABERTURA.match(e))
            amp += bool(ABERTURA_AMPLA.match(e))
            atr += bool(ATRIBUICAO.search(e))
            qtd += bool(tem_quantidade(e))
            aberturas[" ".join(e.lower().split()[:2])] += 1
            ang.update(anglicismos(t["tema"] + " . " + e, corretor, ingles))
        ang.update(anglicismos(bf.get("observacao_geral") or "", corretor, ingles))
    return {"buckets": len(regs), "ok": ok, "json_final": json_ok, "json_1a_tentativa": json1, "temas": temas_n,
            "aberturas_com_formula": ab, "aberturas_com_formula_pct": round(100 * ab / max(temas_n, 1), 1),
            "temas_duplicados": dup, "anglicismos": sum(ang.values()), "anglicismos_lista": dict(ang.most_common()),
            "quantidade_depois_da_guarda": qtd,
            "descritivo": {"aberturas_ampla": amp, "com_atribuicao": atr, "aberturas_mais_comuns": aberturas.most_common(8)}}


def json_valido(texto: str) -> bool:
    from espectro24 import synthesize as S
    try:
        return S._estrutura_de_temas_valida(S._parse_llm_json(texto))
    except ValueError:
        return False


def julgar(novo: dict, base: dict) -> dict:
    """O critério do dono (2026-12-31). Passa só se todas as linhas passarem."""
    c = {"aberturas_ate_30pct": novo["temas"] > 0 and novo["aberturas_com_formula"] <= 0.30 * novo["temas"],
         "duplicados_nao_aumentam": novo["temas_duplicados"] <= base["temas_duplicados"],
         "anglicismos_nao_aumentam": novo["anglicismos"] <= base["anglicismos"],
         "json_nao_piora": novo["json_final"] >= base["json_final"]
         and novo["json_1a_tentativa"] >= base["json_1a_tentativa"],
         "temas_nao_pioram": novo["temas"] >= base["temas"],
         "quantidade_nao_piora": novo["quantidade_depois_da_guarda"] <= base["quantidade_depois_da_guarda"]}
    return {"criterios": c, "passa": all(c.values())}


def buckets_da_leitura(filmes: list[str]) -> list[dict]:
    """Um bucket por filme, na ordem do plano, com o lado A sorteado. Fixado antes de gerar."""
    import random
    out = []
    for slug in filmes:
        g = random.Random(f"{P.SEMENTE}:prompt:{slug}")
        out.append({"filme": slug, "bucket": g.choice(P.BUCKETS), "A": g.choice(("antigo", "novo"))})
    return out


def _medidores(main_: Path):
    T.preferir_src_main()
    from espectro24 import guarda_quantidade as GQ
    from espectro24 import validacao_escrita as VE
    cor = VE.corretor_pt_br(main_)
    ingles = {w.strip().lower() for w in open("/usr/share/dict/words", encoding="utf-8")}
    return cor, ingles, GQ.tem_quantidade


def _medir_pasta(pasta: Path, main_: Path) -> dict:
    cor, ingles, q = _medidores(main_)
    return medir_registros([ler(pasta / f"{p['slug']}__{p['bucket']}.json") for p in ler(P.ARQ_PLANO)["pares"]],
                           cor, ingles, q)


# =========================================================================== geração paga

def gasto_do_teste(por_estagio: dict) -> float:
    if any(v["sem_custo"] for k, v in por_estagio.items() if k.startswith(ESTAGIO)):
        raise SystemExit("PARE: chamada do teste sem custo confirmado")
    return sum(v["custo_usd"] for k, v in por_estagio.items() if k.startswith(ESTAGIO))


def pior_caso(texto: str, preco: dict, max_tokens: int) -> float:
    """1 token a cada 2 caracteres de entrada e a saída inteira."""
    return len(texto) / 2 * float(preco["prompt"]) + max_tokens * float(preco["completion"])


class Caixa:
    """Teto do teste com chamadas em paralelo: cada uma reserva o pior caso antes de sair. Chamada que falha fica
    contada pelo pior caso."""

    def __init__(self, gasto: float, preco: dict, max_tokens: int):
        self.gasto, self.preco, self.max_tokens = gasto, preco, max_tokens
        self.reservado, self.cond = 0.0, threading.Condition()

    def chamar(self, texto: str, fazer) -> dict:
        pior = pior_caso(texto, self.preco, self.max_tokens)
        with self.cond:
            while self.gasto + self.reservado + pior > TETO_TESTE_USD:
                if self.reservado <= 1e-12:
                    raise SystemExit(f"PARE: a próxima chamada pode passar do teto de US$ {TETO_TESTE_USD:.2f}")
                self.cond.wait()
            self.reservado += pior
        custo = pior
        try:
            r = fazer()
            custo = (r["uso"]["prompt_tokens"] * float(self.preco["prompt"])
                     + r["uso"]["completion_tokens"] * float(self.preco["completion"]))
            return r
        finally:
            with self.cond:
                self.reservado -= pior
                self.gasto += custo
                self.cond.notify_all()


def cmd_gerar(a) -> None:
    if not a.aval_do_dono:
        raise SystemExit("PARE: gerar é pago e o texto da mudança precisa do aval do dono (--aval-do-dono)")
    import comum as K
    T.preferir_src_main()
    import rodada2_api as A
    from espectro24 import synthesize as S
    from espectro24.config import LLM_MAX_TOKENS
    from espectro24.preco import FEATHERLESS_PRECOS
    if not ARQ_BASE.exists():
        raise SystemExit("rode linha_de_base antes")
    plano = ler(P.ARQ_PLANO)
    P.recusar_inelegivel(plano["filmes"])
    entradas = [(p, P.conferir_entrada(p, plano)) for p in plano["pares"]]        # confere contra o prompt de produção
    print(A.preparar(Path(a.env)), flush=True)
    producao = S.build_system_prompt
    S.build_system_prompt = lambda b: system_rodada2(producao(b), a.versao)       # só neste processo
    estagio = f"{ESTAGIO}_{a.versao}"
    caixa = Caixa(gasto_do_teste(A.custo_por_estagio()), FEATHERLESS_PRECOS[A.MODELO], LLM_MAX_TOKENS)

    def um(p, b) -> str:
        arq = PASTA / "sintese" / a.versao / f"{p['slug']}__{p['bucket']}.json"
        if arq.exists() and ler(arq).get("ok") is True:
            return f"{p['slug']}/{p['bucket']}: já feito"
        tent: list = []

        def call(system, user, _m):
            r = caixa.chamar(system + user, lambda: A.chamar(system, user, estagio=estagio, slug=p["slug"],
                                                             bucket=p["bucket"]))
            tent.append({"system_sha256": K.sha256_texto(system), **r})
            return r["texto"]
        reg = {"lado": "api", "versao": a.versao, "modelo": A.MODELO, "slug": p["slug"], "bucket": p["bucket"],
               "user_sha256": p["user_sha256"], "ts": agora()}
        try:
            reg.update(P.produzir(b, A.MODELO, call))
        finally:
            reg["tentativas"], reg["n_chamadas"] = tent, len(tent)
            gravar(arq, reg)
        return f"{p['slug']}/{p['bucket']}: {len(tent)} chamada(s)"

    with ThreadPoolExecutor(PARALELAS) as ex:
        futuros = [ex.submit(um, p, b) for p, b in entradas]
        try:
            for n, f in enumerate(as_completed(futuros), 1):
                print(f"[{n}/{len(futuros)}] {f.result()}", flush=True)
        except BaseException:
            ex.shutdown(wait=True, cancel_futures=True)
            raise
    gravar(PASTA / f"custo_{a.versao}.json", {"ts": agora(), "por_estagio": A.custo_por_estagio()})


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    for nome in ("linha_de_base", "gerar", "medir"):
        s = sub.add_parser(nome)
        s.add_argument("--main", required=True, type=Path)
        if nome != "linha_de_base":
            s.add_argument("--versao", choices=sorted(VERSOES), required=True)
        if nome == "gerar":
            s.add_argument("--env", required=True)
            s.add_argument("--aval-do-dono", action="store_true")
    a = ap.parse_args()
    T.SRC_MAIN = (a.main / "src").resolve()
    if a.cmd == "gerar":
        return cmd_gerar(a)
    if a.cmd == "linha_de_base":
        out = _medir_pasta(P.DIR_SINTESE / "api", a.main)
        gravar(ARQ_BASE, out)
    else:
        novo, base = _medir_pasta(PASTA / "sintese" / a.versao, a.main), ler(ARQ_BASE)
        out = {"versao": a.versao, "ts": agora(), "medidas": novo, "linha_de_base": base, **julgar(novo, base)}
        gravar(PASTA / f"medicoes_{a.versao}.json", out)
    print(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
