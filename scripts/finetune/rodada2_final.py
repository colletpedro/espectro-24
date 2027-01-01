"""Rodada 2 — os 40 filmes reservados: UMA execução. A regra é `CRITERIO_FINAL.md`; nada aqui a muda.

    congelar  (Mac)      confere a autorização, abre os reservados e congela tudo -> final/plano.json
    gerar     (Windows)  um lado local, retomável              -> final/sintese/<lado>/
    noite     (Windows)  os dois lados intercalados, com retomada automática limitada
    api       (Mac)      lado API dos 20 filmes, PAGO          -> final/sintese/api/
    montar    (Mac)      os dois documentos cegos              -> final/leitura/, final/cego/
    conferir  (Mac)      confere o formato das respostas, sem abrir o mapa
    avaliar   (Mac)      aplica o critério                     -> final/resultado.json

Documento 1 = r2 × r1 nos 40 (primário). Documento 2 = r2 × API em 20 deles (secundário e descritivo). Só `congelar`
lê as reviews dos reservados, e só depois de `exigir_abertura`. Os nomes dos lados não aparecem em `final/leitura/`.
**Para a leitura continuar cega, não abra `plano.json`, `sintese/` nem `cego/`.**
"""
from __future__ import annotations

import argparse
import collections
import csv
import json
import random
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import rodada2_dev as D  # noqa: E402
import rodada2_piloto as P  # noqa: E402
import rodada2_testes as T  # noqa: E402
from rodada2_testes import agora, gravar, ler  # noqa: E402

AQUI = Path(__file__).resolve().parent
PASTA = T.FINETUNE / "rodada2" / "final"
ARQ_PLANO = PASTA / "plano.json"
ARQ_REVISAO = PASTA / "REVISAO_ABERTURA.md"
ARQ_CRITERIO = T.FINETUNE / "rodada2" / "CRITERIO_FINAL.md"
CRITERIO_SHA256 = "53f85a850db9203be01f54f0da7dfbce7d11c47b718478bc6a8235a9b11443a3"      # o aprovado, commit 58380ed
LINHA_APROVADA = "APROVADO PARA ABRIR"
DIR_ENTRADA = PASTA / "entrada"
DIR_SINTESE = PASTA / "sintese"
LEITURA = PASTA / "leitura"
CEGO = PASTA / "cego"
ARQ_MONTAGEM = CEGO / "montagem.json"
ARQ_RESULTADO = PASTA / "resultado.json"
ARQ_DESVIOS = PASTA / "desvios_de_codigo.json"
# o código que gera, monta e avalia: congelado no plano
CODIGO = ("rodada2_final.py", "rodada2_dev.py", "rodada2_piloto.py", "rodada2_testes.py", "rodada2_api.py",
          "gerar_sintese_teste.py", "comum.py")
BUCKETS = P.BUCKETS
DOCS = {"1": ("r2", "r1"), "2": ("r2", "api")}               # o primeiro é sempre o r2: a pergunta é sobre ele
SEMENTE, N_BOOT = 20270103, 10_000
N_FILMES, N_FILMES_API = 40, 20
RAZAO_MIN_PCT = 85
ESTAGIO = "final_api"
QUEBRADA = "resposta quebrada duas vezes"                    # `rodada2_api.cliente_conferido`
MAX_ERROS_PERMANENTES = 3
HTTP_QUE_NAO_CONTA = {401, 402, 403, 404, 408, 409, 425, 429}             # conta, catálogo, fila ou tempo

ANALISE = {
    "unidade": "bucket; intervalo por bootstrap de FILME inteiro, percentis 2,5 e 97,5",
    "pontos": "r2 preferido = 1, empate = 0,5, outro lado preferido = 0; média sobre os buckets",
    "primario": "documento 1: passa se o limite inferior do IC 95% > 50% (estrito); só com todos os buckets resolvidos",
    "secundario": "documento 2: publicáveis do r2 ÷ publicáveis da API, nos mesmos buckets; passa se ≥ 85%",
    "descritivo": "documento 2: preferência r2 × API com IC 95%; sem aprovação",
    "sem_saida_valida": "não vai para a leitura; conta contra o lado que falhou (não preferido e não publicável; o outro "
                        "conta como preferido e publicável); os dois falhando = empate e nenhum publicável",
    "secundario_duas_versoes": "sai sempre nas duas contas: a da regra (falha conta contra quem falhou) e a só com os "
                               "buckets lidos. A conclusão usa a da regra, decidido aqui, antes de abrir os reservados",
    "assimetria_da_api": "os lados não têm as mesmas chances de refazer. A resposta da API com menos de 6 temas, ou com campo "
                         "que não é texto, é recusada e refeita uma vez; a do modelo local, não: menos de 6 temas vai para a "
                         "leitura como saiu. Favorece a API no documento 2; não afeta r2 × r1",
    "posicao": "sorteio balanceado por documento: cada lado é A em metade dos buckets (diferença máxima de 1)",
    "sem_analise": "bucket abaixo do piso de reviews: a produção não chama o modelo; fora dos dois lados e da conta",
    "interrupcao": "documento 2: só filmes lidos por inteiro, até o último filme lido na ordem do documento",
    "falha_de_execucao": "local: 2 quedas por memória ou 3 chamadas que falham com o servidor de pé = sem saída válida; "
                         "a chamada extra da guarda que falha conta como chamada que falha; API: resposta quebrada "
                         "refeita 1 vez e, se repetir, sem saída válida",
    "falha_da_api": "erro permanente do bucket = o servidor recusa o pedido (4xx) ou responde 200 com erro no lugar do "
                    "texto. Em 3 execuções separadas do mesmo bucket, também na chamada extra da guarda, ele fica sem saída "
                    "da API. Rede, tempo esgotado, fila e 5xx nunca contam: só são retomados. Nem o que é da conta, e não do "
                    "bucket: 401, 402, 403, 404, 408, 409, 425 e 429",
}


# =========================================================================== sorteios (fixados pela semente)

def sortear_lados(doc: str, chaves) -> dict[str, str]:
    """{"filme/bucket": lado A}. Balanceado: cada lado é A em metade dos buckets do documento (diferença máxima de 1)."""
    g, k = random.Random(f"{SEMENTE}:A:{doc}"), sorted(chaves)
    lados = g.sample(DOCS[doc], 2)                                        # com total ímpar, quem leva o a mais
    a = [lados[i % 2] for i in range(len(k))]
    g.shuffle(a)
    return dict(zip(k, a))


def ordens(filmes: list[str]) -> dict[str, list[str]]:
    """{documento: filmes na ordem de leitura}. Os 20 do documento 2 saem dos 40, com sorteio e ordem próprios."""
    f = sorted(filmes)
    return {"1": random.Random(f"{SEMENTE}:ordem:1").sample(f, len(f)),
            "2": random.Random(f"{SEMENTE}:filmes:2").sample(f, min(N_FILMES_API, len(f)))}


# =========================================================================== congelar (Mac)

def exigir_abertura() -> dict:
    """As condições do pré-registro para abrir os reservados. Nada das reviews é tocado antes de isto passar."""
    if ARQ_PLANO.exists():
        raise SystemExit(f"{ARQ_PLANO} já existe: os reservados são abertos UMA vez")
    D.exigir_preregistro()
    D.exigir_commitado([D.ARQ_CANDIDATO, D.ARQ_MEDICOES, D.ARQ_LOG, ARQ_REVISAO, ARQ_CRITERIO, T.ARQ_RESERVA,
                        T.ARQ_PLANO, *(AQUI / n for n in CODIGO)])
    if D.sha_texto(ARQ_CRITERIO) != CRITERIO_SHA256:
        raise SystemExit("PARE: CRITERIO_FINAL.md não é o aprovado em 2027-01-01")
    if LINHA_APROVADA not in ARQ_REVISAO.read_text(encoding="utf-8").splitlines():
        raise SystemExit(f"PARE: {ARQ_REVISAO.name} sem a linha exata `{LINHA_APROVADA}`")
    c = ler(D.ARQ_CANDIDATO)
    shas = [c.get("gguf_sha256"), *(c.get("dataset_sha256") or {"": None}).values()]
    if not all(re.fullmatch(r"[0-9a-f]{64}", s or "") for s in shas):
        raise SystemExit("PARE: candidato.json sem o sha256 do GGUF ou do dataset")
    if c["candidato"] != D.CANDIDATO or c["requisito_minimo"].get("cumpre") is not True:
        raise SystemExit("PARE: o candidato não cumpriu o requisito mínimo do dev")
    if c.get("preregistro_sha256") != D.PREREGISTRO_SHA256:
        raise SystemExit("PARE: o candidato foi escolhido com outro pré-registro")
    if c["medicoes_sha256"] != D.sha_texto(D.ARQ_MEDICOES):
        raise SystemExit("PARE: as medições do dev mudaram depois da escolha do candidato")
    if c["gguf_sha256"] != D.gguf_r2("q6_k")["sha256"]:
        raise SystemExit("PARE: o GGUF do candidato não é o do log do kernel")
    return c


def prompts_atuais() -> dict[str, str]:
    from espectro24.synthesize import build_system_prompt
    return {b: build_system_prompt(b) for b in BUCKETS}


def buckets_do_filme(slug: str, main_: Path) -> dict:
    """A coleta vem do `meta.json` do bruto, como no dev: 3 reservados não têm resultado publicado."""
    from espectro24.prosa_local import _buckets_do_bruto
    bruto = main_ / "dados" / "bruto"
    return {b.nome: b for b in _buckets_do_bruto(slug, ler(bruto / slug / "meta.json"), bruto)}


def titulo(slug: str, main_: Path) -> str:
    pub = main_ / "resultado" / f"{slug}.json"
    if pub.exists():
        return ler(pub)["ficha"]["titulo"]
    return ler(main_ / "dados" / "bruto" / slug / "meta.json")["identidade_letterboxd"]["titulo"]


def cmd_congelar(a) -> None:
    import comum as K
    candidato = exigir_abertura()
    import c22
    import gerar_sintese_teste as G
    import rodada2_api as A
    T.preferir_src_main()
    main_, reserva = Path(a.main), ler(T.ARQ_RESERVA)
    filmes = sorted(reserva["reservados"])
    if len(set(filmes)) != N_FILMES or set(filmes) & set(reserva["dev"]):
        raise SystemExit(f"a reserva não tem {N_FILMES} filmes separados do dev")
    # tudo que pode faltar é conferido ANTES de ler a primeira review
    atual = prompts_atuais()
    sistemas = {b: K.sha256_texto(t) for b, t in atual.items()}
    if sistemas != ler(T.ARQ_PLANO)["sistemas_sha256"]["atual"]:
        raise SystemExit("o prompt não é o atual de produção (o do dev): confira o --main")
    faltam = [s for s in filmes for n in ("meta.json", "reviews.jsonl")
              if not (main_ / "dados" / "bruto" / s / n).exists()]
    if faltam:
        raise SystemExit(f"sem dados brutos: {sorted(set(faltam))}")
    if not (main_ / "docs" / "LEITURA_TRAMA.md").exists():
        raise SystemExit("o --main não tem docs/LEITURA_TRAMA.md")
    tok, src = K.carregar_tokenizer(G.TOKENIZER, a.tokenizers), D.src_sha256()
    titulos, modelo_r1 = {s: titulo(s, main_) for s in filmes}, T.gguf_do_kernel("q6_k")["sha256"]

    pares, sem_analise = [], []
    for slug in filmes:
        bs = buckets_do_filme(slug, main_)
        if sorted(bs) != sorted(BUCKETS):
            raise SystemExit(f"{slug}: buckets {sorted(bs)}, esperados os 3")
        for nome in BUCKETS:
            b = bs[nome]
            if b.modo == "sem_analise":
                sem_analise.append({"slug": slug, "bucket": nome, "n_validas": b.n_validas})
                continue
            s, u = K.prompt_sintese(b)
            d = c22.entrada_do_bucket(slug, b)
            if s != atual[nome] or K.prompt_sintese(P.bucket_da_entrada(d))[1] != u:
                raise SystemExit(f"{slug}/{nome}: a entrada congelada não reproduz o prompt")
            d["user_sha256"] = K.sha256_texto(u)
            arq = DIR_ENTRADA / f"{slug}__{nome}.json"
            gravar(arq, d)
            tk = K.contar(tok, K.chat("qwen", s, u, None))
            pares.append({"slug": slug, "bucket": nome, "n_reviews": len(d["reviews"]), "tokens_prompt": tk,
                          "num_ctx": G.num_ctx_da_chamada(tk), "user_sha256": d["user_sha256"],
                          "entrada_sha256": D.sha_texto(arq)})
    ordem = ordens(filmes)
    gravar(ARQ_PLANO, {
        "gerado_por": "scripts/finetune/rodada2_final.py congelar", "criado_em": agora(), "commit_main": P.COMMIT_MAIN,
        "criterio_sha256": CRITERIO_SHA256, "revisao_sha256": D.sha_texto(ARQ_REVISAO),
        "candidato_sha256": D.sha_texto(D.ARQ_CANDIDATO), "dataset_sha256": candidato["dataset_sha256"],
        "reserva_sha256": D.sha_texto(T.ARQ_RESERVA), "codigo_sha256": codigo_sha256(),
        "sistemas_sha256": sistemas, "src_sha256": src,
        "regua_sha256": K.sha256_texto(regua(main_)),
        "modelos": {"r1": {"nome_ollama": T.MODELOS["q6_k"], "gguf_sha256": modelo_r1, "quant": "q6_k"},
                    "r2": {"nome_ollama": D.MODELOS_R2["q6_k"], "gguf_sha256": candidato["gguf_sha256"], "quant": "q6_k"},
                    "api": {"modelo": A.MODELO}},
        "amostragem_local": G.AMOSTRAGEM, "seed_local": G.SEED, "num_predict_local": G.TETO_SAIDA,
        "semente": SEMENTE, "reamostras": N_BOOT, "analise": ANALISE, "filmes": filmes, "titulos": titulos,
        "ordem": ordem, "lado_a": {doc: sortear_lados(doc, [f"{p['slug']}/{p['bucket']}" for p in pares
                                                            if p["slug"] in ordem[doc]]) for doc in DOCS},
        "sem_analise": sem_analise, "pares": pares})
    print(f"plano: {len(filmes)} filmes · {len(pares)} buckets · {len(sem_analise)} sem análise · num_ctx máx. "
          f"{max(p['num_ctx'] for p in pares)} · sha256 {D.sha_texto(ARQ_PLANO)}\nCommite final/ antes de gerar.")


def codigo_sha256() -> dict[str, str]:
    return {n: D.sha_texto(AQUI / n) for n in CODIGO}


def plano_congelado(a, comando: str) -> dict:
    """O plano commitado, com o código dele. Código diferente PARA; com `--codigo-mudou "motivo"` segue, e o motivo fica
    gravado em `desvios_de_codigo.json`, que vai inteiro para o resultado."""
    D.exigir_commitado([ARQ_PLANO])
    plano, atual = ler(ARQ_PLANO), codigo_sha256()
    difere = {n: atual.get(n) for n, h in plano["codigo_sha256"].items() if atual.get(n) != h}
    if difere:
        motivo = (getattr(a, "codigo_mudou", None) or "").strip()
        if not motivo:
            raise SystemExit(f"PARE: o código não é o do plano: {sorted(difere)}. Se a mudança é mesmo necessária: "
                             '--codigo-mudou "motivo"')
        desvios = ler(ARQ_DESVIOS) if ARQ_DESVIOS.exists() else []
        novo = {"comando": comando, "motivo": motivo, "arquivos": difere}
        if novo not in [{k: d[k] for k in novo} for d in desvios]:
            gravar(ARQ_DESVIOS, [*desvios, {**novo, "ts": agora()}])
    return plano


# =========================================================================== gerar (Windows)

def arq_saida(lado: str, p: dict) -> Path:
    return DIR_SINTESE / lado / f"{p['slug']}__{p['bucket']}.json"


def fila_local(plano: dict, origens: dict) -> list[dict]:
    """Por num_ctx, com os dois lados em cada grupo e a ordem deles alternada: mesma máquina, mesma noite, mesma
    configuração, e poucas trocas de modelo."""
    grupos = collections.defaultdict(list)
    for p in plano["pares"]:
        grupos[p["num_ctx"]].append(p)
    fila = []
    for i, ctx in enumerate(sorted(grupos)):
        for lado in (("r1", "r2") if i % 2 == 0 else ("r2", "r1")):
            fila += [{"arq": arq_saida(lado, p), "p": p, "pasta_entrada": DIR_ENTRADA, "origem": origens[lado],
                      "campos": {"lado": lado}}
                     for p in sorted(grupos[ctx], key=lambda p: (p["slug"], p["bucket"])) if lado in origens]
    return fila


def _gerar(a, lados: tuple) -> None:
    import gerar_sintese_teste as G
    plano = plano_congelado(a, "gerar")
    origens = {l: D.origem_do_braco(l, "q6_k") for l in lados}
    for l, o in origens.items():
        m = plano["modelos"][l]
        if (o["nome_ollama"], o["gguf_sha256"]) != (m["nome_ollama"], m["gguf_sha256"]):
            raise SystemExit(f"{l}: o modelo importado não é o do plano")
    if (G.AMOSTRAGEM, G.SEED, G.TETO_SAIDA) != tuple(plano[k] for k in ("amostragem_local", "seed_local",
                                                                       "num_predict_local")):
        raise SystemExit("a amostragem do código não é a do plano")
    conferir_src(plano)
    D.gerar_fila(fila_local(plano, origens), plano["sistemas_sha256"], a, detalhe=False)


def conferir_src(plano: dict) -> None:
    aqui = D.src_sha256()
    difere = [f for f, s in plano["src_sha256"].items() if aqui.get(f) != s]
    if difere:
        raise SystemExit(f"o src deste checkout não é o do plano (rode o bloco 0): {difere[:5]}")


def cmd_gerar(a) -> None:
    D.fora_do_claude()
    import _guarda  # noqa: F401  (só loopback, nenhuma chave no ambiente)
    _gerar(a, (a.lado,))


def cmd_noite(a) -> None:
    D.fora_do_claude()
    import _guarda  # noqa: F401
    pares = plano_congelado(a, "gerar")["pares"]
    D.retomar(lambda: _gerar(a, ("r1", "r2")),
              lambda: sum(D.terminou(arq_saida(l, p)) for l in ("r1", "r2") for p in pares))
    print("noite completa: os dois lados", flush=True)


# =========================================================================== api (Mac, PAGO)

def erro_permanente(e: Exception) -> bool:
    """O servidor recusou ESTE pedido. Na dúvida, não: o bucket só é retomado e nada conta contra a API."""
    from espectro24 import synthesize as S
    http = getattr(e, "status_code", None)
    if http is not None:
        return 400 <= http < 500 and http not in HTTP_QUE_NAO_CONTA
    return isinstance(e, S.LLMRespostaComErro) and "modelo efetivo" not in str(e)


def cmd_api(a) -> None:
    import comum as K
    T.preferir_src_main()
    import rodada2_api as A
    from espectro24 import synthesize as S
    plano = plano_congelado(a, "api")
    if plano["modelos"]["api"]["modelo"] != A.MODELO:
        raise SystemExit("o modelo da API não é o do plano")
    conferir_src(plano)
    if "_guarda" in sys.modules:
        raise SystemExit("a trava sem rede (`_guarda`) está carregada: o lado pago não pode importar c22 nem G")
    pares = [p for p in plano["pares"] if p["slug"] in plano["ordem"]["2"]]
    entradas = [(p, D.conferir_entrada(p, DIR_ENTRADA, plano["sistemas_sha256"])) for p in pares]
    conf = A.preparar(Path(a.env))
    for n, (p, b) in enumerate(entradas, 1):
        arq = arq_saida("api", p)
        if D.terminou(arq):
            continue
        antes, tent, erros = (ler(arq) if arq.exists() else {}), [], []
        reg = {"lado": "api", "modelo": A.MODELO, "slug": p["slug"], "bucket": p["bucket"],
               "user_sha256": p["user_sha256"], "ts": agora(), "ok": False,
               "erros_permanentes": antes.get("erros_permanentes", 0)}

        def fazer(system, user, p=p):
            r = A.chamar(system, user, estagio=ESTAGIO, slug=p["slug"], bucket=p["bucket"])
            return {"system_sha256": K.sha256_texto(system), **r}
        try:
            reg.update(P.produzir(b, A.MODELO, A.cliente_conferido(D.vigiar(fazer, erros), tent)))
            if erros:                                                     # engolida na chamada extra da guarda
                reg["ok"] = False
                raise erros[0]
        except Exception as e:
            http = getattr(e, "status_code", None)                        # o corpo HTTP não é gravado: pode ecoar a chave
            reg["erro"] = f"{type(e).__name__}: " + (f"HTTP {http}" if http else str(e)[:500])
            if not (isinstance(e, S.LLMError) and str(e).startswith(QUEBRADA)):
                reg["erros_permanentes"] += erro_permanente(e)
                if reg["erros_permanentes"] < MAX_ERROS_PERMANENTES:
                    raise                                                 # rode de novo: retoma deste bucket
            reg["falha_definitiva"] = True
        finally:                                                          # resposta paga nunca se perde
            reg.update(tentativas=tent, n_chamadas=len(tent),
                       tentativas_de_execucoes_interrompidas=antes.get("tentativas_de_execucoes_interrompidas", [])
                       + antes.get("tentativas", []))
            gravar(arq, reg)
        print(f"[{n}/{len(entradas)}] {p['slug']}/{p['bucket']}: gravado", flush=True)
    gravar(PASTA / "custo_api.json", {"ts": agora(), "conferencia": conf, "teto_fase1_usd": A.TETO_USD,
                                      "por_estagio": A.custo_por_estagio(),
                                      "saldo_depois_usd": A.conta("credits/balance").get("balance_usd")})
    print((PASTA / "custo_api.json").read_text(encoding="utf-8"))


# =========================================================================== montar (Mac)

def regua(main_: Path) -> str:
    trama = (main_ / "docs" / "LEITURA_TRAMA.md").read_text(encoding="utf-8")
    return P.entre_marcas(trama, "regua") + "\n\n" + P.entre_marcas(trama, "gate")


def instrucoes(doc: str, n: int) -> list[str]:
    parar = (f"São {n} buckets, e **todos** precisam de resposta. Divida em quantas sessões quiser." if doc == "1" else
             f"São {n} buckets. Se precisar parar antes do fim, pare no fim de um filme: só filmes completos contam.")
    return [f"# Leitura cega — documento {doc} de 2", "",
            "Cada bucket tem duas versões, **A** e **B**, da mesma amostra de reviews. A posição foi sorteada bucket a "
            "bucket: A num bucket não tem relação com A no seguinte.", "",
            "Responda no chat, uma linha por bucket, neste formato:", "",
            "```", '1 | melhor A | A S escrita "trecho" | B S', '2 | melhor empate | A S | B N spoiler+escrita "trecho" / "outro trecho"',
            "```", "",
            "- **Número:** o do título do bucket.",
            "- **melhor:** A, B ou empate. Qual versão você prefere que o leitor veja.",
            "- **S ou N em cada versão:** publicável ou não, cada uma por si, pela regra abaixo.",
            f"- **Defeito (se houver), logo depois do S ou N:** {', '.join(P.DEFEITOS)}. Mais de um: separe com `+`. "
            "Com S é ressalva; com N é o que reprovou.",
            "- **Trecho:** as palavras do defeito, entre aspas. Não use `|` dentro dele.",
            "- Onde a regra abaixo fala na coluna `ressalva`, use o defeito e o trecho.", "",
            f"Leia na ordem. {parar} Não precisa anotar tempo.", ""]


def resolver_falha(ruins: list[str], lados: tuple[str, str]) -> dict:
    """Bucket que não vai para a leitura: conta contra quem falhou. Campos sempre do ponto de vista do r2 e do outro."""
    r2, outro = (l not in ruins for l in lados)
    return {"pontos_r2": 0.5 if r2 == outro else float(r2), "publicavel_r2": r2, "publicavel_outro": outro}


def documento(plano: dict, doc: str, regs: dict, texto_regua: str) -> tuple[str, list[dict], list[dict]]:
    """(markdown, itens lidos, resolvidos por falha). O markdown não diz a origem nem que houve falha."""
    lados, corpo, itens, resolvidos = DOCS[doc], [], [], []
    tem = {(p["slug"], p["bucket"]) for p in plano["pares"]}
    for slug in plano["ordem"][doc]:
        do_filme = []
        for bucket in (b for b in BUCKETS if (slug, b) in tem):
            r = {l: regs[(l, slug, bucket)] for l in lados}
            ruins = [l for l in lados if not D.saida_valida(r[l])]
            if ruins:
                resolvidos.append({"filme": slug, "bucket": bucket, "lado_sem_saida": ruins,
                                   **resolver_falha(ruins, lados)})
                continue
            la = plano["lado_a"][doc][f"{slug}/{bucket}"]
            lb = next(l for l in lados if l != la)
            itens.append({"ordem": len(itens) + 1, "filme": slug, "bucket": bucket, "A": la, "B": lb})
            do_filme += [f"### {len(itens)}. {bucket.capitalize()}", "", "**Versão A**", ""] \
                + P.bloco(r[la]["bucket_final"]) + ["**Versão B**", ""] + P.bloco(r[lb]["bucket_final"])
        if do_filme:
            corpo += [f"## {plano['titulos'][slug]}", ""] + do_filme + ["---", ""]
    return "\n".join([*instrucoes(doc, len(itens)), texto_regua, "", "---", "", *corpo]) + "\n", itens, resolvidos


def _gravar_csv(arq: Path, linhas) -> None:
    arq.parent.mkdir(parents=True, exist_ok=True)
    with arq.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, P.COLUNAS, restval="", extrasaction="ignore")
        w.writeheader()
        w.writerows(linhas)


def conferir_saidas(plano: dict) -> dict:
    """{(lado, filme, bucket): registro}. Todos terminados, com a amostra, os modelos e a configuração do plano."""
    regs, execucoes = {}, set()
    for lado in ("r1", "r2", "api"):
        for p in plano["pares"]:
            if lado == "api" and p["slug"] not in plano["ordem"]["2"]:
                continue
            arq, onde = arq_saida(lado, p), f"{p['slug']}/{p['bucket']}"
            if not D.terminou(arq):
                raise SystemExit(f"{onde}: há um lado que ainda não terminou")
            if D.sha_texto(DIR_ENTRADA / f"{p['slug']}__{p['bucket']}.json") != p["entrada_sha256"]:
                raise SystemExit(f"{onde}: a entrada mudou desde o plano")
            r, m = ler(arq), plano["modelos"][lado]
            if lado == "api":
                ruins = [k for k in ("slug", "bucket", "user_sha256") if r.get(k) != p[k]] \
                    + (["modelo"] if r.get("modelo") != m["modelo"] else []) \
                    + ["modelo_efetivo" for t in r["tentativas"] if t["modelo_efetivo"] != m["modelo"]]
            else:
                ruins = D.divergencias(r, p, m["gguf_sha256"], {k: plano[f"{k}_local"] for k in (
                    "amostragem", "seed", "num_predict")})
                execucoes.add(D.execucao(r))
            if ruins:
                raise SystemExit(f"{onde}: um lado não é o do plano: {sorted(set(ruins))}")
            regs[(lado, p["slug"], p["bucket"])] = r
    if len(execucoes) != 1 or None in next(iter(execucoes)):
        raise SystemExit("os lados locais não rodaram na mesma máquina, Ollama e src")
    return regs


def congelados(plano: dict) -> list[Path]:
    """Tudo que não pode mudar entre a montagem e a avaliação."""
    arqs = [ARQ_PLANO] + [arq_saida(l, p) for l in ("r1", "r2", "api") for p in plano["pares"]
                          if l != "api" or p["slug"] in plano["ordem"]["2"]]
    return arqs + [x for d in DOCS for x in (LEITURA / f"documento_{d}.md", CEGO / f"mapa_{d}.json")]


def _hashes(plano: dict) -> dict[str, str]:
    return {a.relative_to(PASTA).as_posix(): D.sha_texto(a) for a in congelados(plano)}


def cmd_montar(a) -> None:
    import comum as K
    if ARQ_MONTAGEM.exists():
        raise SystemExit(f"{ARQ_MONTAGEM} já existe: os documentos são montados UMA vez")
    plano = plano_congelado(a, "montar")
    regs, texto_regua = conferir_saidas(plano), regua(Path(a.main))
    if K.sha256_texto(texto_regua) != plano["regua_sha256"]:
        raise SystemExit("a régua mudou desde o plano")
    for doc in DOCS:
        texto, itens, resolvidos = documento(plano, doc, regs, texto_regua)
        LEITURA.mkdir(parents=True, exist_ok=True)
        (LEITURA / f"documento_{doc}.md").write_bytes(texto.encode("utf-8"))
        _gravar_csv(LEITURA / f"respostas_{doc}.csv", itens)
        gravar(CEGO / f"mapa_{doc}.json", {"itens": itens, "resolvidos": resolvidos})
        print(f"documento {doc}: {len(itens)} buckets para ler")           # nada sobre falhas: diria algo da origem
    gravar(ARQ_MONTAGEM, {"ts": agora(), "sha256": _hashes(plano)})
    print("respostas do dono: cole as linhas em leitura/respostas_1.txt e leitura/respostas_2.txt")


# =========================================================================== respostas

LINHA = re.compile(r"(\d+)\s*\|\s*melhor\s+(A|B|empate)\s*\|\s*A\s+([SN])((?:\s[^|]*)?)\|\s*B\s+([SN])((?:\s[^|]*)?)", re.I)
DEFEITO = re.compile(r"([^\W\d_]+(?:\+[^\W\d_]+)*)(?:\s+([\"“«].*))?", re.S)


def ler_linha(linha: str) -> dict:
    """Uma linha do formato do documento, ou erro. Nada é completado por palpite."""
    m = LINHA.fullmatch(linha.strip())
    if not m:
        raise SystemExit(f"linha fora do formato: {linha.strip()!r}")
    campos = {"ordem": m[1], "melhor": m[2], "publicavel_A": m[3], "publicavel_B": m[5]}
    for l, resto in (("A", m[4].strip()), ("B", m[6].strip())):
        d = DEFEITO.fullmatch(resto) if resto else None
        if resto and (not d or resto.count('"') % 2):
            raise SystemExit(f"bucket {m[1]}, versão {l}: defeito fora do formato: {resto!r}")
        campos[f"defeito_{l}"], campos[f"trecho_{l}"] = (d[1], d[2] or "") if d else ("", "")
    return {**P.ler_resposta(campos), "ordem": int(m[1]), "linha": campos}


def ler_respostas(texto: str, n_itens: int) -> dict[int, dict]:
    """{número: resposta}. Linha vazia e linha `FILME: …` são ignoradas; número repetido ou inexistente é erro."""
    out: dict[int, dict] = {}
    for linha in texto.splitlines():
        if not linha.strip() or re.match(r"\s*FILME\s*:", linha, re.I):
            continue
        r = ler_linha(linha)
        if r["ordem"] in out or not 1 <= r["ordem"] <= n_itens:
            raise SystemExit(f"bucket {r['ordem']}: número repetido ou que não existe no documento")
        out[r["ordem"]] = r
    return out


def _respostas(doc: str, n: int) -> dict[int, dict]:
    arq = LEITURA / f"respostas_{doc}.txt"
    return ler_respostas(arq.read_text(encoding="utf-8-sig"), n) if arq.exists() else {}


def cmd_conferir(a) -> None:
    n = len(P.ler_csv(LEITURA / f"respostas_{a.doc}.csv"))
    r = _respostas(a.doc, n)
    print(f"documento {a.doc}: {len(r)} de {n} respondidos · faltam {[i for i in range(1, n + 1) if i not in r]}")


# =========================================================================== avaliar (Mac)

def pontuar(mapa: dict, respostas: dict[int, dict]) -> dict[tuple, dict]:
    """{(filme, bucket): pontos e publicáveis, do ponto de vista do r2}: lidos e resolvidos por falha."""
    out = {(x["filme"], x["bucket"]): {**x, "lido": False} for x in mapa["resolvidos"]}
    for m in mapa["itens"]:
        r = respostas.get(m["ordem"])
        if r is None:
            continue
        l2 = "A" if m["A"] == "r2" else "B"
        lo = "B" if l2 == "A" else "A"
        out[(m["filme"], m["bucket"])] = {
            "lido": True, "pontos_r2": 0.5 if r["melhor"] == "EMPATE" else float(r["melhor"] == l2),
            "publicavel_r2": r[f"publicavel_{l2}"], "publicavel_outro": r[f"publicavel_{lo}"],
            "defeitos_r2": r[f"defeitos_{l2}"], "defeitos_outro": r[f"defeitos_{lo}"]}
    return out


def preferencia(pontos: dict[tuple, dict]) -> dict:
    """Média dos pontos do r2 e IC 95% por bootstrap de filme inteiro."""
    import numpy as np
    filmes = sorted({f for f, _ in pontos})
    soma = np.array([sum(x["pontos_r2"] for (s, _), x in pontos.items() if s == f) for f in filmes])
    n = np.array([sum(s == f for s, _ in pontos) for f in filmes])
    W = D.pesos_por_filme(len(filmes), SEMENTE, N_BOOT)
    lo, hi = np.percentile((W @ soma) / (W @ n), [2.5, 97.5])
    v = [x["pontos_r2"] for x in pontos.values()]
    return {"filmes": len(filmes), "buckets": len(v), "r2_preferido": v.count(1.0), "empates": v.count(0.5),
            "outro_preferido": v.count(0.0), "preferencia_r2": float(sum(v) / len(v)), "ic95": [float(lo), float(hi)]}


def publicaveis(pontos) -> dict:
    """Mesmos buckets nos dois lados: a razão das taxas é a razão das contagens. Conta em inteiros."""
    xs = list(pontos)
    r2, api = (sum(bool(x[k]) for x in xs) for k in ("publicavel_r2", "publicavel_outro"))
    return {"buckets": len(xs), "r2": r2, "api": api, "razao": r2 / api if api else None,
            "passa": 100 * r2 >= RAZAO_MIN_PCT * api if api else None}


def filmes_completos(mapa: dict, respostas: dict, ordem: list[str]) -> list[str]:
    """Filmes lidos por inteiro, até o último filme com resposta. Filme só com falhas não precisa de leitura."""
    por = collections.defaultdict(list)
    for m in mapa["itens"]:
        por[m["filme"]].append(m["ordem"] in respostas)
    tocados = [i for i, f in enumerate(ordem) if any(por[f])]
    fim = len(ordem) if all(all(v) for v in por.values()) else max(tocados, default=-1) + 1
    return [f for f in ordem[:fim] if all(por[f])]


def refeitas(plano: dict) -> dict:
    """O tamanho da assimetria: quantas respostas da API foram recusadas, e quantas saídas ficaram com menos de 6 temas."""
    import rodada2_api as A
    regs = {l: [ler(arq_saida(l, p)) for p in plano["pares"] if l != "api" or p["slug"] in plano["ordem"]["2"]]
            for l in ("r1", "r2", "api")}
    return {"buckets_da_api_com_resposta_recusada": sum(any(t.get("recusada") for t in r["tentativas"]) for r in regs["api"]),
            "saidas_validas_com_menos_de_6_temas": {
                l: sum(D.saida_valida(r) and len(r["bucket_final"]["temas"]) < A.N_TEMAS for r in rs)
                for l, rs in regs.items()}}


CONCLUSOES = {(True, True): "a rodada 2 melhorou o modelo e o texto é publicável",
              (True, False): "melhorou, mas não o bastante para publicar",
              (False, True): "publicável, sem melhora demonstrada sobre o r1",
              (False, False): "resultado negativo, reportado como é"}


def _defeitos(pontos) -> dict:
    return {l: dict(collections.Counter(d for x in pontos for d in x.get(f"defeitos_{l}", []))) for l in ("r2", "outro")}


def analisar(plano: dict, mapas: dict, resp: dict) -> dict:
    faltam = [m["ordem"] for m in mapas["1"]["itens"] if m["ordem"] not in resp["1"]]
    if faltam:
        raise SystemExit(f"o primário só é calculado com o documento 1 inteiro; faltam {len(faltam)}: {faltam}")
    p1 = pontuar(mapas["1"], resp["1"])
    if set(p1) != {(p["slug"], p["bucket"]) for p in plano["pares"]}:
        raise SystemExit("o primário não cobre todos os buckets do plano")
    prim = preferencia(p1)
    prim["passa"] = prim["ic95"][0] > 0.5 + 1e-9
    out = {"primario_r2_x_r1": {**prim, "resolvidos_por_falha": len(mapas["1"]["resolvidos"])},
           "defeitos_documento_1": _defeitos(p1.values())}
    completos = filmes_completos(mapas["2"], resp["2"], plano["ordem"]["2"]) if resp["2"] else []
    p2 = {k: x for k, x in pontuar(mapas["2"], resp["2"]).items() if k[0] in completos}
    if not p2:
        return {**out, "secundario_publicaveis": None, "descritivo_r2_x_api": None,
                "conclusao": "incompleta: o documento 2 não tem nenhum filme lido por inteiro"}
    sec = publicaveis(p2.values())
    lidos = publicaveis(x for x in p2.values() if x["lido"])
    out.update(secundario_publicaveis={"regra_do_criterio": sec, "so_buckets_lidos": lidos,
                                       "a_conclusao_usa": "regra_do_criterio",
                                       "as_duas_concordam": sec["passa"] == lidos["passa"]},
               descritivo_r2_x_api={**preferencia(p2), "filmes_completos": len(completos),
                                    "filmes_do_plano": len(plano["ordem"]["2"]),
                                    "respostas_de_filme_incompleto_fora_da_conta": sum(
                                        m["ordem"] in resp["2"] and m["filme"] not in completos
                                        for m in mapas["2"]["itens"]),
                                    "referencia": "no piloto, a API foi preferida ao r1 em 22 de 24 (92%)"},
               defeitos_documento_2=_defeitos(p2.values()),
               conclusao=CONCLUSOES[(prim["passa"], sec["passa"])] if sec["passa"] is not None
               else "incompleta: nenhum texto da API foi publicável, e a razão não existe")
    return out


def cmd_avaliar(a) -> None:
    if ARQ_RESULTADO.exists():
        raise SystemExit(f"{ARQ_RESULTADO} já existe")
    if not (LEITURA / "respostas_2.txt").exists() and not a.sem_documento_2:
        raise SystemExit("falta respostas_2.txt. Avaliar agora mostraria a origem dos textos do documento 1, e os do r2 "
                         "voltam no documento 2. Se a segunda leitura não vai acontecer, use --sem-documento-2")
    plano = plano_congelado(a, "avaliar")
    respostas = [f for d in DOCS for f in [LEITURA / f"respostas_{d}.txt"] if d == "1" or f.exists()]
    esperado, atual = ler(ARQ_MONTAGEM)["sha256"], _hashes(plano)
    if esperado != atual:
        raise SystemExit(f"mudou depois da montagem: {sorted(k for k in esperado | atual if esperado.get(k) != atual.get(k))}")
    D.exigir_commitado([ARQ_MONTAGEM, *respostas, *congelados(plano), *([ARQ_DESVIOS] if ARQ_DESVIOS.exists() else [])])
    mapas = {d: ler(CEGO / f"mapa_{d}.json") for d in DOCS}
    resp = {d: _respostas(d, len(mapas[d]["itens"])) for d in DOCS}
    res = analisar(plano, mapas, resp)
    for d in DOCS:
        _gravar_csv(LEITURA / f"respostas_{d}.csv",
                    [{**resp[d].get(m["ordem"], {}).get("linha", {}), **{k: m[k] for k in ("ordem", "filme", "bucket")}}
                     for m in mapas[d]["itens"]])
    gravar(ARQ_RESULTADO, {"gerado_por": "scripts/finetune/rodada2_final.py avaliar", "ts": agora(),
                           "criterio_sha256": plano["criterio_sha256"], "plano_sha256": D.sha_texto(ARQ_PLANO),
                           "respostas_sha256": {f.name: D.sha_texto(f) for f in respostas},
                           "desvios_de_codigo": ler(ARQ_DESVIOS) if ARQ_DESVIOS.exists() else [],
                           "assimetria_da_api": {"declaracao": plano["analise"]["assimetria_da_api"], **refeitas(plano)},
                           "sem_analise": plano["sem_analise"], **res})
    print(ARQ_RESULTADO.read_text(encoding="utf-8"))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("congelar")
    c.add_argument("--tokenizers", type=Path, default=None)
    g, n = sub.add_parser("gerar"), sub.add_parser("noite")
    g.add_argument("--lado", required=True, choices=("r1", "r2"))
    for x in (g, n):
        D.argumentos_de_ram(x)
    api = sub.add_parser("api")
    api.add_argument("--env", required=True, help=".env com FEATHERLESS_* (só elas são usadas)")
    for x in (c, api, sub.add_parser("montar")):
        x.add_argument("--main", required=True, help=f"árvore de main em {P.COMMIT_MAIN}")
    sub.add_parser("conferir").add_argument("--doc", required=True, choices=sorted(DOCS))
    av = sub.add_parser("avaliar")
    av.add_argument("--sem-documento-2", action="store_true")
    for x in (g, n, api, sub.choices["montar"], av):
        x.add_argument("--codigo-mudou", metavar="MOTIVO", help="segue com código diferente do plano; o motivo é gravado")
    a = ap.parse_args()
    import comum as K
    if getattr(a, "main", None):
        T.SRC_MAIN = (Path(a.main) / "src").resolve()
    if a.cmd == "congelar" and a.tokenizers is None:
        a.tokenizers = K.TOKENIZERS_DIR_PADRAO
    {"congelar": cmd_congelar, "gerar": cmd_gerar, "noite": cmd_noite, "api": cmd_api, "montar": cmd_montar,
     "conferir": cmd_conferir, "avaliar": cmd_avaliar}[a.cmd](a)


if __name__ == "__main__":
    main()
