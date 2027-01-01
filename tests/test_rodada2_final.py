"""Rodada 2 — os 40 reservados, com filmes e textos SINTÉTICOS: nenhuma review reservada é lida aqui."""
import json
import random
import re
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

RAIZ = Path(__file__).resolve().parents[1]
FT = RAIZ / "scripts" / "finetune"
sys.path.insert(0, str(FT))

import rodada2_api as A  # noqa: E402
import rodada2_dev as D  # noqa: E402
import rodada2_final as F  # noqa: E402
import rodada2_piloto as P  # noqa: E402
import rodada2_testes as T  # noqa: E402

SHA_R2 = "d" * 64
FILMES = [f"filme-{i:02d}" for i in range(40)]
SEM_ANALISE = ("filme-07", "negativas")


# ---------------------------------------------------------------- mundo sintético

def _bruto(slug, bucket):
    return P.bucket_da_entrada({"bucket": bucket, "alvo": 40, "estado_piso": None,
                                "modo": "sem_analise" if (slug, bucket) == SEM_ANALISE else "normal",
                                "reviews": [{"viewing_id": f"{slug}-{bucket}-{i}", "rating": 3.0,
                                             "text": f"texto {i} de {slug}"} for i in range(3)]})


@pytest.fixture
def mundo(tmp_path, monkeypatch):
    """Um repositório git de verdade numa pasta temporária, com tudo o que `congelar` exige, commitado."""
    import comum as K
    repo = tmp_path / "repo"
    for mod, nomes in ((D, ("ARQ_LOG", "ARQ_MEDICOES", "ARQ_CANDIDATO", "ARQ_PREREGISTRO")),
                       (F, ("PASTA", "ARQ_PLANO", "ARQ_REVISAO", "ARQ_CRITERIO", "DIR_ENTRADA", "DIR_SINTESE", "LEITURA",
                            "CEGO", "ARQ_MONTAGEM", "ARQ_RESULTADO", "ARQ_DESVIOS"))):
        for n in nomes:
            monkeypatch.setattr(mod, n, repo / getattr(mod, n).relative_to(RAIZ))
    criterio = (RAIZ / "finetune" / "rodada2" / "CRITERIO_FINAL.md").read_bytes()
    F.ARQ_CRITERIO.parent.mkdir(parents=True)
    F.ARQ_CRITERIO.write_bytes(criterio)
    D.ARQ_PREREGISTRO.write_bytes((RAIZ / "finetune" / "rodada2" / "PREREGISTRO_DEV.md").read_bytes())
    for nome in ("ARQ_RESERVA", "ARQ_PLANO"):
        monkeypatch.setattr(T, nome, repo / f"{nome}.json")
    T.gravar(T.ARQ_RESERVA, {"reservados": FILMES, "dev": ["d1"]})
    prompts = {b: f"PROMPT {b}" for b in P.BUCKETS}
    T.gravar(T.ARQ_PLANO, {"sistemas_sha256": {"atual": {b: K.sha256_texto(t) for b, t in prompts.items()}}})
    T.gravar(D.ARQ_LOG, {"par_completo": True, "exportacoes": {"q6_k": {"gguf_ok": True, "sha256": SHA_R2}}})
    T.gravar(D.ARQ_MEDICOES, {"x": 1})
    T.gravar(D.ARQ_CANDIDATO, {"candidato": "r2_q6", "gguf_sha256": SHA_R2, "dataset_sha256": {"treino.jsonl": "e" * 64},
                               "requisito_minimo": {"cumpre": True}, "medicoes_sha256": D.sha_texto(D.ARQ_MEDICOES),
                               "preregistro_sha256": D.PREREGISTRO_SHA256})
    F.ARQ_REVISAO.parent.mkdir(parents=True, exist_ok=True)
    F.ARQ_REVISAO.write_text("# Revisão\n\nAPROVADO PARA ABRIR\n", encoding="utf-8")

    main_ = tmp_path / "main"
    (main_ / "docs").mkdir(parents=True)
    (main_ / "docs" / "LEITURA_TRAMA.md").write_text(
        "<!-- regua:inicio -->\nREGUA\n<!-- regua:fim -->\n<!-- gate:inicio -->\nGATE\n<!-- gate:fim -->\n", encoding="utf-8")
    for s in FILMES:
        d = main_ / "dados" / "bruto" / s
        d.mkdir(parents=True)
        T.gravar(d / "meta.json", {"identidade_letterboxd": {"titulo": f"Título {s}"}})
        (d / "reviews.jsonl").write_text("", encoding="utf-8")
    m = SimpleNamespace(repo=repo, main=main_, abertos=[], args=SimpleNamespace(main=str(main_), tokenizers=None))

    def buckets_do_filme(slug, _main):
        m.abertos.append(slug)
        return {b: _bruto(slug, b) for b in P.BUCKETS}
    monkeypatch.setattr(F, "prompts_atuais", lambda: prompts)
    monkeypatch.setattr(F, "buckets_do_filme", buckets_do_filme)
    monkeypatch.setattr(K, "carregar_tokenizer", lambda *_a: None)
    monkeypatch.setattr(K, "contar", lambda _t, s: len(s))
    monkeypatch.setattr(K, "prompt_sintese", lambda b: (prompts[b.nome], json.dumps([r.text for r in b.reviews_analisadas])))
    # os scripts desta worktree estão em outro repositório, e ainda podem não estar commitados durante o desenvolvimento
    original = D.exigir_commitado
    monkeypatch.setattr(D, "exigir_commitado", lambda arqs: original([x for x in arqs if Path(x).suffix != ".py"]))

    def git(*args):
        subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t", *args], check=True,
                       capture_output=True)
    m.commit = lambda: (git("add", "-A"), git("commit", "-qm", "x"))
    git("init", "-q")
    m.commit()
    return m


def _texto(lado, slug, bucket):
    """Texto único por lado, sem dizer o lado: o teste o reconhece pelo sha."""
    import hashlib
    return "frase " + hashlib.sha256(f"{lado}{slug}{bucket}".encode()).hexdigest()[:16].translate(
        str.maketrans("0123456789", "ghijklmnop"))


def _saidas(plano, falhas=()):
    for lado in ("r1", "r2", "api"):
        for p in plano["pares"]:
            if lado == "api" and p["slug"] not in plano["ordem"]["2"]:
                continue
            m = plano["modelos"][lado]
            reg = {"lado": lado, "slug": p["slug"], "bucket": p["bucket"], "user_sha256": p["user_sha256"], "ok": True,
                   "json_parseia": True, "tentativas": [], "bucket_final": {
                       "temas": [{"tema": "Ritmo", "exemplo_parafraseado": _texto(lado, p["slug"], p["bucket"])}],
                       "observacao_geral": "Observação"}}
            if lado == "api":
                reg.update(modelo=m["modelo"], tentativas=[{"modelo_efetivo": m["modelo"]}])
            else:
                reg.update(origem={"nome_ollama": m["nome_ollama"], "gguf_sha256": m["gguf_sha256"]}, num_ctx=p["num_ctx"],
                           maquina="pc", ollama_versao="0.30.1", src_sha256="s",
                           **{k: plano[f"{k}_local"] for k in ("amostragem", "seed", "num_predict")})
            if (lado, p["slug"], p["bucket"]) in falhas:
                reg.update(json_parseia=False, bucket_final={"temas": [], "observacao_geral": ""})
            T.gravar(F.arq_saida(lado, p), reg)


def _pronto(mundo, falhas=()):
    F.cmd_congelar(mundo.args)
    mundo.commit()
    plano = T.ler(F.ARQ_PLANO)
    _saidas(plano, falhas(plano) if callable(falhas) else falhas)
    return plano


def _responder(doc, fn, ate=None):
    """Escreve as respostas no formato do dono. `fn(item) -> (lado preferido ou 'empate', {lado: 'S' ou 'N…'})`."""
    itens = T.ler(F.CEGO / f"mapa_{doc}.json")["itens"]
    L = []
    for m in itens[:ate]:
        pref, pub = fn(m)
        letra = pref if pref == "empate" else "A" if m["A"] == pref else "B"
        L.append(f"{m['ordem']} | melhor {letra} | A {pub.get(m['A'], 'S')} | B {pub.get(m['B'], 'S')}")
    (F.LEITURA / f"respostas_{doc}.txt").write_text("FILME: x\n" + "\n".join(L) + "\n", encoding="utf-8")
    return itens


AVALIAR = SimpleNamespace(sem_documento_2=False)


# ---------------------------------------------------------------- abertura

@pytest.mark.parametrize("estraga,erro", [
    (lambda: F.ARQ_REVISAO.write_text("APROVADO PARA ABRIR com ressalvas\n", encoding="utf-8"), "linha exata"),
    (lambda: F.ARQ_REVISAO.unlink(), "falta"),
    (lambda: D.ARQ_CANDIDATO.unlink(), "falta"),
    (lambda: F.ARQ_CRITERIO.write_bytes(F.ARQ_CRITERIO.read_bytes() + b"\n"), "não é o aprovado"),
    (lambda: D.ARQ_PREREGISTRO.write_bytes(D.ARQ_PREREGISTRO.read_bytes() + b"mais\n"), "fixado no código"),
    (lambda: D.ARQ_PREREGISTRO.unlink(), "falta"),
    (lambda: T.gravar(D.ARQ_CANDIDATO, {**T.ler(D.ARQ_CANDIDATO), "preregistro_sha256": "x"}), "outro pré-registro"),
    (lambda: T.gravar(D.ARQ_MEDICOES, {"x": 2}), "medições"),
    (lambda: T.gravar(D.ARQ_CANDIDATO, {**T.ler(D.ARQ_CANDIDATO), "gguf_sha256": "f" * 64}), "log do kernel"),
    (lambda: T.gravar(D.ARQ_CANDIDATO, {**T.ler(D.ARQ_CANDIDATO), "dataset_sha256": {}}), "sha256"),
    (lambda: T.gravar(D.ARQ_CANDIDATO, {**T.ler(D.ARQ_CANDIDATO), "requisito_minimo": {"cumpre": False}}), "requisito"),
])
def test_sem_a_autorizacao_completa_nenhuma_review_e_lida(mundo, estraga, erro):
    estraga()
    mundo.commit()
    with pytest.raises(SystemExit, match=erro):
        F.cmd_congelar(mundo.args)
    assert mundo.abertos == [] and not F.ARQ_PLANO.exists() and not F.DIR_ENTRADA.exists()


def test_autorizacao_tem_de_estar_commitada(mundo):
    F.ARQ_REVISAO.write_text("outra\nAPROVADO PARA ABRIR\n", encoding="utf-8")
    with pytest.raises(SystemExit, match="difere do commitado"):
        F.cmd_congelar(mundo.args)
    mundo.commit()
    subprocess.run(["git", "-C", str(mundo.repo), "rm", "-q", "--cached", str(F.ARQ_REVISAO)], check=True)
    with pytest.raises(SystemExit, match="não está commitado"):
        F.cmd_congelar(mundo.args)
    assert mundo.abertos == []


def test_falta_de_arquivo_bruto_aparece_antes_de_abrir(mundo):
    (mundo.main / "dados" / "bruto" / FILMES[-1] / "reviews.jsonl").unlink()
    with pytest.raises(SystemExit, match="sem dados brutos"):
        F.cmd_congelar(mundo.args)
    assert mundo.abertos == []


def test_criterio_fixado_e_o_do_repositorio():
    assert D.sha_texto(F.ARQ_CRITERIO) == F.CRITERIO_SHA256


def test_plano_congela_tudo_e_so_uma_vez(mundo):
    pl = _pronto(mundo)
    assert len(pl["pares"]) == 119 and pl["sem_analise"] == [{"slug": "filme-07", "bucket": "negativas", "n_validas": 3}]
    assert sorted(pl["ordem"]["1"]) == FILMES and pl["ordem"]["1"] != FILMES
    d2 = pl["ordem"]["2"]
    assert len(set(d2)) == 20 and set(d2) < set(FILMES) and d2 != [f for f in pl["ordem"]["1"] if f in d2]
    assert set(pl["lado_a"]["1"].values()) == {"r1", "r2"} and set(pl["lado_a"]["2"].values()) == {"r2", "api"}
    assert pl["modelos"]["r2"]["gguf_sha256"] == SHA_R2 != pl["modelos"]["r1"]["gguf_sha256"]
    assert pl["titulos"]["filme-00"] == "Título filme-00"                 # sem resultado publicado: vem do bruto
    with pytest.raises(SystemExit, match="UMA vez"):
        F.cmd_congelar(mundo.args)


@pytest.mark.parametrize("n", [60, 119, 120])
def test_sorteio_do_lado_a_e_balanceado_fixo_e_sem_padrao(n):
    chaves = [f"f{i:03d}/b" for i in range(n)]
    for doc, lados in F.DOCS.items():
        a = F.sortear_lados(doc, chaves)
        v = [a[k] for k in chaves]
        assert set(v) == set(lados) and abs(v.count(lados[0]) - v.count(lados[1])) == n % 2
        assert a == F.sortear_lados(doc, reversed(chaves))                # não depende da ordem de entrada
        assert 0.3 * n < sum(x != y for x, y in zip(v, v[1:])) < 0.7 * n


def test_codigo_diferente_do_plano_para_em_todos_os_comandos(mundo, monkeypatch):
    assert {"rodada2_api.py", "gerar_sintese_teste.py", "comum.py", "rodada2_final.py"} <= set(F.CODIGO)
    _pronto(mundo)
    monkeypatch.setattr(F, "codigo_sha256", lambda: {n: "outro" if n == "comum.py" else h
                                                     for n, h in T.ler(F.ARQ_PLANO)["codigo_sha256"].items()})
    monkeypatch.setattr(D, "fora_do_claude", lambda: None)
    (F.LEITURA).mkdir(parents=True)
    (F.LEITURA / "respostas_2.txt").write_text("", encoding="utf-8")
    a = SimpleNamespace(main=str(mundo.main), env="x", lado="r1", sem_documento_2=False, codigo_mudou=None)
    for cmd in (F.cmd_gerar, F.cmd_noite, F.cmd_api, F.cmd_montar, F.cmd_avaliar):
        with pytest.raises(SystemExit, match="o código não é o do plano"):
            cmd(a)
    a.codigo_mudou = "  "
    with pytest.raises(SystemExit, match="o código não é o do plano"):
        F.cmd_montar(a)
    assert not F.ARQ_DESVIOS.exists()
    a.codigo_mudou = "correção do relatório"
    F.cmd_montar(a)
    F.plano_congelado(a, "montar")                                        # a mesma, de novo, não repete
    d = T.ler(F.ARQ_DESVIOS)
    assert len(d) == 1 and d[0]["motivo"] == a.codigo_mudou and d[0]["arquivos"] == {"comum.py": "outro"}


# ---------------------------------------------------------------- geração

def test_fila_intercala_os_lados_com_a_mesma_configuracao():
    pl = {"pares": [{"slug": f"f{i}", "bucket": "negativas", "num_ctx": 8192 + 1024 * (i % 3)} for i in range(9)]}
    fila = F.fila_local(pl, {"r1": {"nome_ollama": "a"}, "r2": {"nome_ollama": "b"}})
    por = {l: [t["p"] for t in fila if t["campos"]["lado"] == l] for l in ("r1", "r2")}
    assert por["r1"] == por["r2"] and len(fila) == 18
    lados = [t["campos"]["lado"] for t in fila]
    assert sum(a != b for a, b in zip(lados, lados[1:])) == 3
    assert [t["p"] for t in F.fila_local(pl, {"r2": {}})] == por["r2"]


def test_lado_pago_nao_carrega_a_trava_de_rede():
    cod = ("import sys; sys.path.insert(0, %r); import rodada2_final as F, rodada2_api, comum; "
           "F.D.src_sha256(); assert '_guarda' not in sys.modules" % str(FT))
    subprocess.run([sys.executable, "-c", cod], check=True, cwd=RAIZ)


@pytest.fixture
def pago(mundo, monkeypatch):
    F.cmd_congelar(mundo.args)
    mundo.commit()
    guardados = {k: sys.modules.pop(k) for k in ("_guarda",) if k in sys.modules}
    monkeypatch.setattr(A, "preparar", lambda env: {})
    monkeypatch.setattr(A, "custo_por_estagio", lambda: {})
    monkeypatch.setattr(A, "conta", lambda e: {})
    monkeypatch.setattr(D, "conferir_entrada", lambda p, *a: p)
    yield T.ler(F.ARQ_PLANO)
    sys.modules.update(guardados)


def test_api_so_nos_20_filmes_e_falha_de_rede_retoma_sem_perder_resposta_paga(pago, monkeypatch):
    from espectro24 import synthesize as S
    feitos, cair = [], [True]
    monkeypatch.setattr(A, "chamar", lambda s, u, **k: {"texto": "t", "modelo_efetivo": A.MODELO, **k})
    monkeypatch.setattr(A, "cliente_conferido", lambda fazer, tent: lambda s, u, m: tent.append(fazer(s, u)))

    def produzir(p, _modelo, call):
        call("s", "u", None)
        if len(feitos) == 2 and cair[0]:
            cair[0] = False
            raise S.LLMError("rede")
        feitos.append(p)
        if len(feitos) == 5:
            raise S.LLMError(F.QUEBRADA + ": menos de 6 temas")
        return {"ok": True, "json_parseia": True, "bucket_final": {}}
    monkeypatch.setattr(P, "produzir", produzir)
    a = SimpleNamespace(env="x")
    with pytest.raises(S.LLMError, match="rede"):
        F.cmd_api(a)
    F.cmd_api(a)
    alvo = [p for p in pago["pares"] if p["slug"] in pago["ordem"]["2"]]
    assert feitos == alvo                                                 # cada bucket uma vez, só os dos 20 filmes
    r3, r5 = (T.ler(F.arq_saida("api", alvo[i])) for i in (2, 4))
    assert len(r3["tentativas_de_execucoes_interrompidas"]) == 1 and r3["ok"] is True
    assert r5["falha_definitiva"] is True and not D.saida_valida(r5) and r5["tentativas"][0]["estagio"] == F.ESTAGIO
    F.cmd_api(a)
    assert len(feitos) == len(alvo)


def test_falha_de_rede_na_chamada_extra_da_guarda_nao_vira_resultado(pago, monkeypatch):
    """O src engole o erro da chamada extra e devolve o bucket como pronto; só a resposta quebrada pode terminar assim."""
    from espectro24 import synthesize as S
    temas = [{"tema": "T", "exemplo_parafraseado": "e"}] * 6
    bom = json.dumps({"temas": temas, "observacao_geral": "o"})
    extra: list = [S.LLMError("rede"), bom, '{"temas": []}', '{"temas": []}']
    n = [0]

    def chamar(s, _u, **k):
        n[0] += 1
        r = extra.pop(0) if s == "extra" and extra else bom
        if isinstance(r, Exception):
            raise r
        return {"texto": r, "modelo_efetivo": A.MODELO}
    monkeypatch.setattr(A, "chamar", chamar)

    def produzir(_p, _modelo, call):
        call("s", "u", None)
        try:
            call("extra", "u", None)
            fim = "aceito"
        except S.LLMError:
            fim = "recusado_erro_chamada"
        return {"ok": True, "json_parseia": True, "bucket_final": {}, "quantidade_fallback": fim}
    monkeypatch.setattr(P, "produzir", produzir)
    alvo = [p for p in pago["pares"] if p["slug"] in pago["ordem"]["2"]]
    with pytest.raises(S.LLMError, match="rede"):
        F.cmd_api(SimpleNamespace(env="x"))
    arq = F.arq_saida("api", alvo[0])
    assert T.ler(arq)["ok"] is False and not D.terminou(arq) and len(T.ler(arq)["tentativas"]) == 1
    F.cmd_api(SimpleNamespace(env="x"))
    assert T.ler(arq)["quantidade_fallback"] == "aceito" and T.ler(arq)["ok"] is True
    segundo = T.ler(F.arq_saida("api", alvo[1]))                          # quebrada duas vezes: vale o texto anterior
    assert segundo["ok"] is True and segundo["quantidade_fallback"] == "recusado_erro_chamada"


def _http(codigo):
    return type("APIStatusError", (Exception,), {"status_code": codigo})("corpo que ecoa a chave")


def test_erro_permanente_da_api_conta_em_3_execucoes_e_o_de_rede_nunca(pago, monkeypatch):
    from espectro24 import synthesize as S
    alvo = [p for p in pago["pares"] if p["slug"] in pago["ordem"]["2"]]
    arq, a = F.arq_saida("api", alvo[0]), SimpleNamespace(env="x")
    sem_texto = S.LLMRespostaComErro("deepseek devolveu resposta sem `choices`: recusado")
    que_nao_contam = [S.LLMTransportError("caiu"), S.LLMPrazoExcedido("tempo"), S.LLMSobrecarga("fila"), TimeoutError("x"),
                      S.LLMRespostaComErro("modelo efetivo sem preço: reserva retida"),
                      *(_http(c) for c in (500, 503, 401, 402, 403, 404, 408, 409, 425, 429))]
    fila = [*que_nao_contam, _http(400), que_nao_contam[0], sem_texto, que_nao_contam[5], _http(422)]
    conta = [0] * len(que_nao_contam) + [1, 1, 2, 2, 3]
    vezes = []

    def produzir(p, _modelo, call):
        if (p["slug"], p["bucket"]) == (alvo[0]["slug"], alvo[0]["bucket"]):
            vezes.append(1)
            raise fila[len(vezes) - 1]
        return {"ok": True, "json_parseia": True, "bucket_final": {}}
    monkeypatch.setattr(P, "produzir", produzir)
    for e, n in zip(fila[:-1], conta):
        with pytest.raises(type(e)):
            F.cmd_api(a)
        reg = T.ler(arq)
        assert reg["erros_permanentes"] == n and reg["ok"] is False and not D.terminou(arq)
    F.cmd_api(a)                                                          # a terceira não para: segue para os outros
    reg = T.ler(arq)
    assert reg["erros_permanentes"] == F.MAX_ERROS_PERMANENTES == 3 and reg["falha_definitiva"] is True
    assert reg["erro"] == "APIStatusError: HTTP 422" and not D.saida_valida(reg)
    assert all(D.terminou(F.arq_saida("api", p)) for p in alvo)
    F.cmd_api(a)
    assert len(vezes) == len(fila) and "3 execuções separadas" in pago["analise"]["falha_da_api"]


def test_erro_de_programa_no_lado_api_para_sempre(pago, monkeypatch):
    monkeypatch.setattr(P, "produzir", lambda *a: {}["bug"])
    for _ in range(4):
        with pytest.raises(KeyError):
            F.cmd_api(SimpleNamespace(env="x"))
    assert T.ler(next((F.DIR_SINTESE / "api").glob("*.json")))["erros_permanentes"] == 0


def test_mensagem_de_resposta_quebrada_e_a_da_porta_paga():
    from espectro24 import synthesize as S
    with pytest.raises(S.LLMError, match="^" + F.QUEBRADA):
        A.cliente_conferido(lambda s, u: {"texto": '{"temas": []}'}, [])("s", "u", None)


# ---------------------------------------------------------------- documentos cegos

def test_documentos_nao_tem_pista_de_origem(mundo, capsys):
    pl = _pronto(mundo, lambda pl: {("r2", pl["ordem"]["2"][0], "medianas"), ("api", pl["ordem"]["2"][1], "positivas")})
    capsys.readouterr()
    F.cmd_montar(mundo.args)
    tela = capsys.readouterr().out
    arqs = sorted(F.LEITURA.iterdir())
    assert [x.name for x in arqs] == ["documento_1.md", "documento_2.md", "respostas_1.csv", "respostas_2.csv"]
    pista = re.compile(r"\br1\b|\br2\b|\bapi\b|\bq[468]|gguf|qwen|deepseek|featherless|ollama|\blocal\b|rodada|treinad|"
                       r"sha256|falh|inv[aá]lid|sem sa[ií]da|semente|\bmapa\b|json|d{64}", re.I)
    for nome, texto in [("tela", tela)] + [(x.name, x.read_text(encoding="utf-8")) for x in arqs]:
        assert not pista.search(texto), (nome, pista.search(texto))
    for doc, lados in F.DOCS.items():
        texto = (F.LEITURA / f"documento_{doc}.md").read_text(encoding="utf-8")
        mapa = T.ler(F.CEGO / f"mapa_{doc}.json")
        assert len(mapa["itens"]) + len(mapa["resolvidos"]) == sum(p["slug"] in pl["ordem"][doc] for p in pl["pares"])
        assert [m["ordem"] for m in mapa["itens"]] == list(range(1, len(mapa["itens"]) + 1))
        for m in mapa["itens"]:
            a, b = re.split(r"\n#{2,3} ", texto.split(f"\n### {m['ordem']}. ")[1])[0].split("**Versão B**")
            assert _texto(m["A"], m["filme"], m["bucket"]) in a and _texto(m["B"], m["filme"], m["bucket"]) in b
            assert {m["A"], m["B"]} == set(lados)
            # tirando o texto de cada lado, as duas versões são idênticas
            limpo = [x.replace(_texto(m[l], m["filme"], m["bucket"]), "") for x, l in ((a, "A"), (b, "B"))]
            assert limpo[0].split("**Versão A**")[1].split("---")[0].strip() == limpo[1].split("---")[0].strip()
    with pytest.raises(SystemExit, match="UMA vez"):
        F.cmd_montar(mundo.args)


def test_documento_nao_muda_conforme_quem_falhou():
    pl = {"ordem": {"1": ["f"]}, "titulos": {"f": "F"}, "pares": [{"slug": "f", "bucket": b} for b in P.BUCKETS],
          "lado_a": {"1": {f"f/{b}": "r1" for b in P.BUCKETS}}}

    def doc(ruim):
        regs = {(l, "f", b): {"ok": (l, b) != (ruim, "medianas"), "json_parseia": True, "bucket_final": {
            "temas": [{"tema": "Ritmo", "exemplo_parafraseado": "igual"}], "observacao_geral": "o"}}
            for l in ("r1", "r2") for b in P.BUCKETS}
        return F.documento(pl, "1", regs, "REGUA")
    (a, _, ra), (b, _, rb) = doc("r1"), doc("r2")
    assert a == b and ra[0]["pontos_r2"] == 1 and rb[0]["pontos_r2"] == 0


def test_resolver_falha_conta_contra_quem_falhou():
    r = lambda *ruins: tuple(F.resolver_falha(list(ruins), ("r2", "api")).values())
    assert r("r2") == (0.0, False, True) and r("api") == (1.0, True, False) and r("r2", "api") == (0.5, False, False)


def test_montar_recusa_lado_incompleto_ou_configuracao_diferente(mundo):
    pl = _pronto(mundo)
    arq = F.arq_saida("r1", pl["pares"][0])
    bom = T.ler(arq)
    for ruim, erro in (({**bom, "ok": False}, "não terminou"), ({**bom, "ollama_versao": "9"}, "mesma máquina"), ({**bom, "maquina": "outra"}, "mesma máquina"),
                       ({**bom, "maquina": None}, "mesma máquina"), ({**bom, "seed": 1}, "seed"),
                       ({**bom, "user_sha256": "z"}, "user_sha256"),
                       ({**bom, "origem": {"gguf_sha256": SHA_R2}}, "gguf_sha256")):
        T.gravar(arq, ruim)
        with pytest.raises(SystemExit, match=erro):
            F.cmd_montar(mundo.args)
    assert not F.LEITURA.exists()


# ---------------------------------------------------------------- respostas

def test_linhas_do_dono_no_piloto_sao_lidas():
    texto = (P.LEITURA / "resposta_do_dono.txt").read_text(encoding="utf-8")
    r = F.ler_respostas(texto, 24)
    assert len(r) == 24 and sum(x["publicavel_A"] for x in r.values()) == 23 and not r[14]["publicavel_A"]
    assert r[14]["defeitos_A"] == ["escrita", "spoiler"] and r[3]["defeitos_B"] == ["generico"] and r[5]["melhor"] == "A"


@pytest.mark.parametrize("linha", [
    "1 | melhor A | A S", "1 | melhor A", "1 | melhor | A S | B S", "1 | melhor C | A S | B S", "1 | A | A S | B S",
    "1 | melhor A | A | B S", "1 | melhor A | A S | B", "1 | melhor A | A S escrita \"x | B S", "melhor A | A S | B S",
    "1 | melhor A | A S feio \"x\" | B S", "1 | melhor A | A S escrita trecho sem aspas | B S",
    "1 | melhor A | A S | B S | C S", "1 | melhor A | B S | A S", "1 | melhor A | A S \"trecho sem defeito\" | B S",
    "1 | melhor A | A SN | B S", "acho que o primeiro é melhor", "0 | melhor A | A S | B S", "9 | melhor A | A S | B S",
    "1 | melhor A | A S | B S\n1 | melhor B | A S | B S"])
def test_linha_pela_metade_ou_ambigua_e_erro(linha):
    with pytest.raises(SystemExit):
        F.ler_respostas(linha, 5)


# ---------------------------------------------------------------- avaliação, de ponta a ponta

def test_ponta_a_ponta_com_falhas_dos_dois_lados(mundo, capsys):
    pytest.importorskip("numpy")
    falhas = lambda pl: {("r2", pl["ordem"]["2"][0], "medianas"), ("r1", "filme-03", "positivas"),
                         ("api", pl["ordem"]["2"][1], "positivas")}
    pl = _pronto(mundo, falhas)
    F.cmd_montar(mundo.args)
    with pytest.raises(SystemExit, match="respostas_2"):
        F.cmd_avaliar(AVALIAR)
    _responder("1", lambda m: ("r2", {"r1": 'N escrita "x"'}), ate=100)
    _responder("2", lambda m: ("api", {}))
    with pytest.raises(SystemExit, match="não está commitado"):
        F.cmd_avaliar(AVALIAR)
    mundo.commit()
    with pytest.raises(SystemExit, match="documento 1 inteiro"):
        F.cmd_avaliar(AVALIAR)
    assert not F.ARQ_RESULTADO.exists()
    i1 = _responder("1", lambda m: ("r2", {"r1": 'N escrita "x"'}))
    with pytest.raises(SystemExit, match="respostas_1.txt difere do commitado"):
        F.cmd_avaliar(AVALIAR)
    mundo.commit()
    capsys.readouterr()
    F.cmd_conferir(SimpleNamespace(doc="1"))
    assert f"{len(i1)} de {len(i1)}" in capsys.readouterr().out
    F.cmd_avaliar(AVALIAR)
    r = T.ler(F.ARQ_RESULTADO)
    prim, duas, desc = r["primario_r2_x_r1"], r["secundario_publicaveis"], r["descritivo_r2_x_api"]
    sec, lidos = duas["regra_do_criterio"], duas["so_buckets_lidos"]
    assert prim["buckets"] == 119 and prim["r2_preferido"] == 118 and prim["outro_preferido"] == 1 and prim["passa"] is True
    assert prim["resolvidos_por_falha"] == 2 and r["defeitos_documento_1"]["outro"] == {"escrita": len(i1)}
    n2 = sum(p["slug"] in pl["ordem"]["2"] for p in pl["pares"])
    assert sec["buckets"] == n2 and sec["r2"] == sec["api"] == n2 - 1 and sec["passa"] is True
    assert lidos["buckets"] == n2 - 2 and lidos["passa"] is True
    assert duas["a_conclusao_usa"] == "regra_do_criterio" and duas["as_duas_concordam"] is True
    ass = r["assimetria_da_api"]                                          # as saídas falsas têm 1 tema
    assert "recusada e refeita" in ass["declaracao"] and ass["saidas_validas_com_menos_de_6_temas"]["api"] == n2 - 1
    assert ass["buckets_da_api_com_resposta_recusada"] == 0
    assert not any("posic" in k or "lado_a" in k for k in r)
    assert desc["r2_preferido"] == 1 and desc["ic95"][1] < 0.5 and desc["filmes_completos"] == 20
    assert r["conclusao"] == F.CONCLUSOES[(True, True)] and r["desvios_de_codigo"] == []
    linhas = P.ler_csv(F.LEITURA / "respostas_1.csv")
    assert len(linhas) == len(i1) and linhas[0]["melhor"] in "AB" and linhas[0]["filme"] == i1[0]["filme"]
    with pytest.raises(SystemExit, match="já existe"):
        F.cmd_avaliar(AVALIAR)


@pytest.mark.parametrize("qual", ["montagem", "saida"])
def test_avaliar_exige_montagem_e_saidas_commitadas(mundo, qual):
    pl = _pronto(mundo)
    F.cmd_montar(mundo.args)
    for d in F.DOCS:
        _responder(d, lambda m: ("r2", {}))
    mundo.commit()
    arq = {"montagem": F.ARQ_MONTAGEM, "saida": F.arq_saida("api", next(
        p for p in pl["pares"] if p["slug"] in pl["ordem"]["2"]))}[qual]
    subprocess.run(["git", "-C", str(mundo.repo), "rm", "-q", "--cached", str(arq)], check=True)
    with pytest.raises(SystemExit, match=f"{arq.name} não está commitado"):
        F.cmd_avaliar(AVALIAR)


@pytest.mark.parametrize("qual", ["mapa", "documento", "saida", "plano"])
def test_avaliar_recusa_se_algo_mudou_depois_da_montagem(mundo, qual):
    pl = _pronto(mundo)
    F.cmd_montar(mundo.args)
    for d in F.DOCS:
        _responder(d, lambda m: ("r2", {}))
    mundo.commit()
    arq = {"mapa": F.CEGO / "mapa_2.json", "documento": F.LEITURA / "documento_1.md",
           "saida": F.arq_saida("r1", pl["pares"][5]), "plano": F.ARQ_PLANO}[qual]
    arq.write_text(arq.read_text(encoding="utf-8") + " ", encoding="utf-8")
    mundo.commit()                                                        # commitar a mudança não a torna aceita
    with pytest.raises(SystemExit, match="mudou depois da montagem"):
        F.cmd_avaliar(AVALIAR)
    assert not F.ARQ_RESULTADO.exists()


def test_interrupcao_no_documento_2_usa_so_filmes_completos(mundo):
    pytest.importorskip("numpy")
    pl = _pronto(mundo, lambda pl: {("r2", pl["ordem"]["2"][-1], b) for b in P.BUCKETS})     # último filme só com falhas
    F.cmd_montar(mundo.args)
    _responder("1", lambda m: ("empate", {}))
    itens = T.ler(F.CEGO / "mapa_2.json")["itens"]
    ordem = pl["ordem"]["2"]
    tres = sum(m["filme"] in ordem[:3] for m in itens)
    _responder("2", lambda m: ("r2", {"r2": "N spoiler"}), ate=tres + 1)                     # 3 filmes e um pedaço
    mundo.commit()
    F.cmd_avaliar(AVALIAR)
    r = T.ler(F.ARQ_RESULTADO)
    assert r["descritivo_r2_x_api"]["filmes_completos"] == 3 and r["descritivo_r2_x_api"]["buckets"] == tres
    assert r["descritivo_r2_x_api"]["respostas_de_filme_incompleto_fora_da_conta"] == 1
    assert r["primario_r2_x_r1"]["passa"] is False and r["secundario_publicaveis"]["regra_do_criterio"]["passa"] is False
    assert r["conclusao"] == F.CONCLUSOES[(False, False)]


def test_sem_documento_2_so_com_pedido_explicito(mundo):
    pytest.importorskip("numpy")
    _pronto(mundo)
    F.cmd_montar(mundo.args)
    _responder("1", lambda m: ("r1", {}))
    mundo.commit()
    F.cmd_avaliar(SimpleNamespace(sem_documento_2=True))
    r = T.ler(F.ARQ_RESULTADO)
    assert r["primario_r2_x_r1"]["preferencia_r2"] == 0 and r["conclusao"].startswith("incompleta")


def _pontos(vals):
    return {(f"f{i:02d}", b): {"pontos_r2": v} for i, f in enumerate(vals) for b, v in zip(P.BUCKETS, f)}


def test_primario_e_estrito_e_reamostra_filme_inteiro():
    pytest.importorskip("numpy")
    empate = F.preferencia(_pontos([(.5, .5, .5)] * 40))
    assert empate["ic95"] == [.5, .5] and empate["empates"] == 120         # > 50% é estrito: não passaria
    # mesma média, mas concentrada em filmes inteiros: o intervalo é mais largo
    junto = F.preferencia(_pontos([(1, 1, 1)] * 24 + [(0, 0, 0)] * 16))
    misto = F.preferencia(_pontos([(1, 1, 0)] * 32 + [(1, 0, 0)] * 8))
    assert junto["preferencia_r2"] == misto["preferencia_r2"] == .6
    assert junto["ic95"][0] < .5 < misto["ic95"][0]


@pytest.mark.parametrize("r2,api,passa", [(85, 100, True), (84, 100, False), (51, 60, True), (50, 60, False), (3, 0, None)])
def test_secundario_razao_de_publicaveis(r2, api, passa):
    n = max(r2, api)
    assert F.publicaveis([{"publicavel_r2": i < r2, "publicavel_outro": i < api} for i in range(n)])["passa"] is passa


def test_poder_bate_com_a_simulacao_do_criterio():
    """65% de preferência, 40 filmes, icc 0: o critério aprovado prevê ~90%; 50% passa em ~3%."""
    np = pytest.importorskip("numpy")
    g = random.Random(1)
    W = D.pesos_por_filme(40, 1, 1000)

    def taxa(x, n=400):
        s = np.array([[sum(g.random() < x for _ in range(3)) for _ in range(40)] for _ in range(n)])
        return float((np.percentile(s @ W.T / 120, 2.5, axis=1) > .5 + 1e-9).mean())
    assert taxa(.5) < .07 and taxa(.65) > .8
