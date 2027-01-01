"""Rodada 2 — avaliação no dev: o que dá para conferir sem Ollama nem modelo."""
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "scripts" / "finetune"))

import rodada2_dev as D  # noqa: E402
import rodada2_piloto as P  # noqa: E402
import rodada2_testes as T  # noqa: E402

SHA = {"q6_k": "a" * 64, "q4_k_m": "b" * 64}


def _log(**k):
    return {"par_completo": True, "exportacoes": {q: {"gguf_ok": True, "sha256": s, "nome": q} for q, s in SHA.items()}, **k}


def test_gguf_do_r2_exige_par_completo_e_recusa_o_da_rodada_1(tmp_path, monkeypatch):
    monkeypatch.setattr(D, "ARQ_LOG", tmp_path / "log.json")
    T.gravar(D.ARQ_LOG, _log())
    assert D.gguf_r2("q6_k")["sha256"] == SHA["q6_k"]
    T.gravar(D.ARQ_LOG, _log(par_completo=False))
    with pytest.raises(SystemExit):
        D.gguf_r2("q6_k")
    velho = T.gguf_do_kernel("q6_k")["sha256"]
    T.gravar(D.ARQ_LOG, _log(exportacoes={"q6_k": {"gguf_ok": True, "sha256": velho}}))
    with pytest.raises(SystemExit, match="RODADA 1"):
        D.gguf_r2("q6_k")


def test_import_que_nao_confere_com_o_kernel_e_recusado(tmp_path, monkeypatch):
    monkeypatch.setattr(D, "ARQ_LOG", tmp_path / "log.json")
    monkeypatch.setattr(D, "DIR_IMPORTACAO", tmp_path)
    T.gravar(D.ARQ_LOG, _log())
    with pytest.raises(SystemExit, match="não foi importado"):
        D.origem_do_braco("r2", "q6_k")
    nome = D.MODELOS_R2["q6_k"]
    reg = {"nome_ollama": nome, "gguf_sha256": SHA["q6_k"], "create": {"rc": 0}}
    T.gravar(tmp_path / f"importar_{nome}.json", reg)
    assert D.origem_do_braco("r2", "q6_k") == {"nome_ollama": nome, "gguf_sha256": SHA["q6_k"]}
    T.gravar(tmp_path / f"importar_{nome}.json", {**reg, "gguf_sha256": "c" * 64})
    with pytest.raises(SystemExit, match="não confere"):
        D.origem_do_braco("r2", "q6_k")


def _bf(*temas, obs="Obs"):
    return {"temas": [{"tema": a, "exemplo_parafraseado": b} for a, b in temas], "observacao_geral": obs}


@pytest.mark.parametrize("reg,vale", [
    ({"ok": True, "json_parseia": True, "bucket_final": _bf(("Ritmo", "O ritmo é lento"))}, True),
    ({"ok": True, "json_parseia": True, "bucket_final": _bf(("Ritmo", "331"))}, False),
    ({"ok": True, "json_parseia": True, "bucket_final": _bf(("False", "O ritmo"))}, False),
    ({"ok": True, "json_parseia": True, "bucket_final": _bf()}, False),
    ({"ok": True, "json_parseia": False, "bucket_final": _bf(("Ritmo", "O ritmo"))}, False),
    ({"ok": False}, False)])
def test_saida_valida(reg, vale):
    assert D.saida_valida(reg) is vale


def test_retomada_tem_limite_e_so_vale_para_pausa():
    feitos = []

    def rodar():
        if len(feitos) < 3:
            feitos.append(1)
            raise D.Pausa("ram")
    D.retomar(rodar, lambda: len(feitos), 0)
    assert len(feitos) == 3
    n = []

    def parado():
        n.append(1)
        raise D.Pausa("ram")
    with pytest.raises(SystemExit, match="sem avanço"):
        D.retomar(parado, lambda: 0, 0)
    assert len(n) == D.MAX_SEM_AVANCO
    import subprocess
    for e in (RuntimeError("ollama serve não respondeu em 60 s"), subprocess.TimeoutExpired("ollama", 30)):
        sobe = [e]
        D.retomar(lambda: (_ for _ in ()).throw(sobe.pop()) if sobe else None, lambda: 0, 0)
        assert sobe == []
    with pytest.raises(RuntimeError, match="outro"):
        D.retomar(lambda: (_ for _ in ()).throw(RuntimeError("outro")), lambda: 0, 0)
    n.clear()

    def erro():
        n.append(1)
        raise SystemExit("PARE")
    with pytest.raises(SystemExit, match="^PARE$"):
        D.retomar(erro, lambda: 0, 0)
    assert len(n) == 1


# ---------------------------------------------------------------- gerar_fila com Ollama de mentira

@pytest.fixture
def maquina(tmp_path, monkeypatch):
    """Ollama, RAM e produção falsos. `m.acao(modelo)` decide o que cada chamada faz."""
    import viabilidade_ollama as V
    m = SimpleNamespace(ordem=[], parados=[], estourar=False, versao="ollama version is 0.30.1", vivo=True,
                        acao=lambda modelo: None)

    class Mon:
        def __init__(self, *_a, **_k):
            self.parar, self.pico = SimpleNamespace(set=lambda: None), {"ram_livre_min_gb": 3.0}
            self.estourou = False

        def start(self):
            self.estourou = m.estourar

        def join(self, timeout=None):
            pass
    carregados: list = []
    monkeypatch.setattr(V, "versao_ollama", lambda: m.versao)
    monkeypatch.setattr(V, "partida_limpa", lambda *_a: {"limpa": True})
    monkeypatch.setattr(V, "subir_ollama", lambda: SimpleNamespace(terminate=lambda: None))
    monkeypatch.setattr(V, "matar_ollama", lambda: None)
    monkeypatch.setattr(V, "Monitor", Mon)
    monkeypatch.setattr(V, "ollama_ps", lambda: list(carregados))
    import comum as K
    monkeypatch.setattr(K, "rodar_texto", lambda args, **k: (m.parados.append(args[-1]), carregados.clear()))
    monkeypatch.setattr(D, "_servidor_de_pe", lambda _V: m.vivo)
    monkeypatch.setattr(D, "conferir_entrada", lambda *a: SimpleNamespace(nome="negativas"))
    from espectro24 import synthesize as S
    monkeypatch.setattr(S, "build_system_prompt", lambda b: "S")

    def produzir(_b, modelo, _call):
        carregados[:] = [modelo]
        m.ordem.append(modelo)
        m.acao(modelo)
        return {"ok": True, "json_parseia": True, "bucket_final": _bf(("T", "texto"))}
    monkeypatch.setattr(P, "produzir", produzir)
    m.fila = [{"arq": tmp_path / f"{nome}-{i}.json", "pasta_entrada": tmp_path, "campos": {"lado": nome},
               "origem": {"nome_ollama": nome, "gguf_sha256": "x"},
               "p": {"slug": f"f{i}", "bucket": "negativas", "num_ctx": 8192, "user_sha256": "u"}}
              for nome in ("m1", "m2") for i in (1, 2)]
    m.args = SimpleNamespace(ram_partida_min_gb=6, espera_ram_s=0)
    return m


def test_fila_gera_retoma_e_descarrega_ao_trocar_de_modelo(maquina, capsys):
    D.gerar_fila(maquina.fila, {}, maquina.args, detalhe=False)
    assert maquina.ordem == ["m1", "m1", "m2", "m2"] and maquina.parados == ["m1"]
    tela = capsys.readouterr().out
    assert "gravado" in tela and "m1" not in tela and "ok True" not in tela
    D.gerar_fila(maquina.fila, {}, maquina.args)
    assert len(maquina.ordem) == 4                                        # nada refeito
    maquina.fila[0]["arq"].unlink()
    maquina.versao = "ollama version is 0.31.0"
    with pytest.raises(SystemExit, match="ollama_versao"):
        D.gerar_fila(maquina.fila, {}, maquina.args)
    maquina.versao = "Warning: could not connect\nclient version is 0.30.1"                # a mesma, com o servidor fora
    D.gerar_fila(maquina.fila, {}, maquina.args)
    assert len(maquina.ordem) == 5


@pytest.mark.parametrize("campo,valor", [("origem", {"gguf_sha256": "velho"}), ("user_sha256", "z"), ("num_ctx", 1),
                                         ("amostragem", {}), ("seed", 0), ("num_predict", 1), ("maquina", "outra"),
                                         ("src_sha256", "z")])
def test_saida_velha_de_outro_modelo_ou_configuracao_para_a_fila(maquina, campo, valor):
    D.gerar_fila(maquina.fila, {}, maquina.args)
    arq = maquina.fila[2]["arq"]
    T.gravar(arq, {**T.ler(arq), campo: valor})
    with pytest.raises(SystemExit, match="gguf_sha256" if campo == "origem" else campo):
        D.gerar_fila(maquina.fila, {}, maquina.args)
    assert len(maquina.ordem) == 4


def test_falha_engolida_na_chamada_extra_nao_vira_resultado(maquina, monkeypatch):
    """O src engole o erro da chamada extra da guarda e devolve o bucket como pronto."""
    import gerar_sintese_teste as G
    from espectro24.local_ollama import LLMLocalFalhou
    cair = [True]

    def cliente(*_a):
        def call(s, _u, _m):
            if s == "extra" and cair[0]:
                raise LLMLocalFalhou("conexão recusada", 1.0)
            return "{}"
        return call
    monkeypatch.setattr(G, "cliente_registrado", cliente)

    def produzir(_b, _modelo, call):
        call("s", "u", None)
        try:
            call("extra", "u", None)
        except LLMLocalFalhou:
            pass
        return {"ok": True, "json_parseia": True, "bucket_final": _bf(("T", "texto"))}
    monkeypatch.setattr(P, "produzir", produzir)
    arq = maquina.fila[0]["arq"]
    with pytest.raises(D.Pausa, match="chamada ao Ollama falhou"):
        D.gerar_fila(maquina.fila, {}, maquina.args)
    r = T.ler(arq)
    assert r["ok"] is False and r["falhas_de_chamada"] == 1 and "recusada" in r["erro"] and not D.terminou(arq)
    cair[0] = False
    D.gerar_fila(maquina.fila, {}, maquina.args)
    assert T.ler(arq)["ok"] is True


def test_memoria_e_falha_de_chamada_tem_limite_e_servidor_morto_nao_conta(maquina):
    from espectro24.local_ollama import LLMLocalFalhou
    arq = maquina.fila[0]["arq"]
    maquina.estourar = True
    for n in (1, 2):
        with pytest.raises(D.Pausa, match="RAM"):
            D.gerar_fila(maquina.fila, {}, maquina.args)
        assert T.ler(arq)["ok"] is False and D.terminou(arq) is (n == 2)
    maquina.estourar = False

    def falha(_m):
        raise LLMLocalFalhou("HTTP 500", 1.0)
    maquina.acao, arq = falha, maquina.fila[1]["arq"]
    maquina.vivo = False
    for _ in range(4):
        with pytest.raises(D.Pausa):
            D.gerar_fila(maquina.fila, {}, maquina.args)
    assert not D.terminou(arq)
    maquina.vivo = True
    for n in range(1, D.MAX_FALHAS + 1):
        with pytest.raises(D.Pausa):
            D.gerar_fila(maquina.fila, {}, maquina.args)
        assert D.terminou(arq) is (n == D.MAX_FALHAS)


@pytest.mark.parametrize("cmd", [D.cmd_importar, D.cmd_gerar, D.cmd_noite, D.cmd_julgar])
def test_comandos_do_windows_recusam_rodar_no_claude_code(cmd, monkeypatch):
    monkeypatch.setenv("CLAUDECODE", "1")
    with pytest.raises(SystemExit, match="FORA"):
        cmd(None)


# ---------------------------------------------------------------- medidas

def _campos(**k):
    return {(f"f{i}", b): {"buckets": 1, "validos": 1, "bullets": 6, "invalida": 0, "nao_latina": 0, "anglicismos": 0, "parede_s": 1.0,
                           **{c: (v(i) if callable(v) else v) for c, v in k.items()}}
            for i in range(10) for b in D.BUCKETS}


def test_comparacao_pareada_diz_o_lado_ruim():
    pytest.importorskip("numpy")
    base = _campos()
    pior = D.comparar(base, _campos(anglicismos=2), "anglicismos")
    assert pior["diferenca"] == 2 and pior["ic95"] == [2, 2] and pior["leitura_do_segundo"] == "pior"
    assert D.comparar(_campos(anglicismos=2), base, "anglicismos")["leitura_do_segundo"] == "melhor"
    assert D.comparar(base, _campos(bullets=5), "temas_por_bucket")["leitura_do_segundo"] == "pior"      # menos é pior
    misto = D.comparar(base, _campos(anglicismos=lambda i: 3 if i == 0 else 0), "anglicismos")
    assert misto["leitura_do_segundo"] == "sem diferença demonstrada" and misto["ic95"][0] == 0
    assert D.comparar(base, _campos(parede_s=9.0), "tempo_s")["leitura_do_segundo"] == "descritiva"
    assert D.comparar(base, base, "bullets_sem_apoio") is None
    assert D.comparar(base, _campos(anglicismos=lambda i: i), "anglicismos") == \
        D.comparar(base, _campos(anglicismos=lambda i: i), "anglicismos")
    # o par é mantido: diferença constante entre filmes muito diferentes não tem incerteza
    a, b = _campos(anglicismos=lambda i: 10 * i), _campos(anglicismos=lambda i: 10 * i + 1)
    assert D.comparar(a, b, "anglicismos")["ic95"] == [1, 1]


@pytest.mark.parametrize("invalidas,nl,cumpre", [(0, 0, True), (2, 1, True), (3, 0, False), (0, 2, False)])
def test_requisito_minimo(invalidas, nl, cumpre):
    d = _campos()
    for n, x in enumerate(d.values()):
        x["invalida"], x["nao_latina"] = int(n < invalidas), int(n < nl)
    assert D.requisito_minimo(d)["cumpre"] is cumpre
    d.popitem()
    assert D.requisito_minimo(d)["cumpre"] is False                       # faltou bucket


def _f():
    S = SimpleNamespace(_parse_sintese=json.loads, _construir_temas=lambda d, n: [
        SimpleNamespace(exemplo_antes_da_guarda=None, **t) for t in d["temas"]])
    return SimpleNamespace(S=S, GQ=SimpleNamespace(tem_quantidade=lambda s: "muitos" in s), corretor=lambda w: w != "xyzt",
                           conhecidas=set(), ingles={"cult"}, VE=SimpleNamespace(
        validar_ortografia=lambda d, c, k: [{"palavras": ["xyzt"]}] if "xyzt" in json.dumps(d) else [],
        validar_script=lambda d: ["я"] if "я" in json.dumps(d, ensure_ascii=False) else []))


def test_m1_antes_sai_da_primeira_resposta_crua_que_parseia(monkeypatch):
    import rodada2_prompt as R
    monkeypatch.setattr(R, "json_valido", lambda t: t.startswith("{"))
    cru = json.dumps({"temas": [{"tema": "A", "exemplo_parafraseado": "muitos dizem"},
                                {"tema": "B", "exemplo_parafraseado": "o ritmo xyzt"}]})
    reg = {"bucket": "negativas", "ok": True, "json_parseia": True, "parede_s": 2.0, "n_chamadas": 2,
           "tentativas": [{"texto": "quebrado"}, {"texto": cru}, {"texto": json.dumps({"temas": []})}],
           "bucket_final": _bf(("A", "Reviews dizem"), ("A", "o ritmo xyzt"))}
    x = D.medir_bucket(reg, _f())
    assert (x["m1_antes"], x["bullets_crus"], x["m1_depois"], x["bullets"]) == (1, 2, 0, 2)
    assert (x["json_1a_ruim"], x["palavras_fora"], x["duplicados"], x["aberturas"], x["invalida"]) == (1, 1, 1, 1, 0)
    ruim = D.medir_bucket({**reg, "bucket_final": _bf(("я", "0"))}, _f())
    assert (ruim["invalida"], ruim["bullets"], ruim["nao_latina"]) == (1, 0, 1)
    # saída inválida não entra em nenhuma medida de texto, nem no denominador
    assert all(ruim[k] == 0 for k in ("validos", "m1_antes", "bullets_crus", "palavras_fora", "duplicados", "anglicismos"))
    vazio = D.medir_bucket({"bucket": "negativas", "ok": False, "fora_por_memoria": True}, _f())
    assert (vazio["invalida"], vazio["bullets_crus"], vazio["nao_latina"]) == (1, 0, 0)
    ag = D.agregar({("f", "negativas"): x, ("f", "medianas"): vazio})
    assert ag["taxas"]["saida_invalida"] == 0.5 and ag["taxas"]["temas_por_bucket"] == 2 and "bullets_sem_apoio" not in ag["taxas"]


@pytest.mark.parametrize("cru,tem", [('{"temas": [{"tema": "ритя"', 1), ('{"tema": "\\u044f"', 1), ('{"temas": [', 0)])
def test_letra_nao_latina_no_texto_cru_de_json_invalido(cru, tem, monkeypatch):
    import rodada2_prompt as R
    monkeypatch.setattr(R, "json_valido", lambda t: False)
    reg = {"bucket": "negativas", "ok": True, "json_parseia": False, "tentativas": [{"texto": "{"}, {"texto": cru}],
           "bucket_final": {"temas": [], "observacao_geral": "Falha ao obter JSON válido do LLM."}}
    x = D.medir_bucket(reg, _f())
    assert (x["invalida"], x["nao_latina"]) == (1, tem)
    valida = {**reg, "json_parseia": True, "bucket_final": _bf(("T", "texto"))}
    assert D.medir_bucket(valida, _f())["nao_latina"] == 0                # na válida vale o texto final


def test_medir_recusa_saida_que_nao_e_do_plano(tmp_path, monkeypatch):
    monkeypatch.setattr(D, "DIR_SINTESE", tmp_path)
    monkeypatch.setattr(D, "gguf_r2", lambda q: {"sha256": SHA[q]})
    plano = D._plano_dev()
    for br, (rod, q) in D.BRACOS.items():
        sha = T.gguf_do_kernel(q)["sha256"] if rod == "r1" else SHA[q]
        for p in plano["pares"]:
            T.gravar(D._arq(br, p), {**{k: p[k] for k in ("slug", "bucket", "user_sha256", "num_ctx")},
                                     **{k: plano[k] for k in ("amostragem", "seed", "num_predict")},
                                     "origem": {"gguf_sha256": sha}, "maquina": "pc", "ollama_versao": "1", "src_sha256": "s"})
    D.conferir_bracos(plano)
    arq = D._arq("r2_q6", plano["pares"][4])
    bom = T.ler(arq)
    for k, v, erro in (("origem", {"gguf_sha256": SHA["q4_k_m"]}, "gguf_sha256"), ("num_ctx", 1, "num_ctx"),
                       ("seed", 1, "seed"), ("maquina", "outra", "mesma máquina"), ("maquina", None, "mesma máquina")):
        T.gravar(arq, {**bom, k: v})
        with pytest.raises(SystemExit, match=erro):
            D.conferir_bracos(plano)


def test_hashes_nao_dependem_do_fim_de_linha(tmp_path, monkeypatch):
    plano = D._plano_dev()
    crlf = lambda arq: arq.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
    (tmp_path / "plano.json").write_bytes(crlf(T.ARQ_PLANO))
    (tmp_path / "pre.md").write_bytes(crlf(D.ARQ_PREREGISTRO))
    assert D.sha_texto(tmp_path / "pre.md") == D.PREREGISTRO_SHA256       # e o texto do repositório é o fixado
    monkeypatch.setattr(T, "ARQ_PLANO", tmp_path / "plano.json")
    assert D._plano_dev() == plano
    import comum as K
    from espectro24 import synthesize as S
    p = plano["pares"][0]
    nome = f"{p['slug']}__{p['bucket']}.json"
    (tmp_path / nome).write_bytes(crlf(T.DIR_ENTRADA / nome))
    monkeypatch.setattr(S, "build_system_prompt", lambda b: "S")
    b = D.conferir_entrada(p, tmp_path, {p["bucket"]: K.sha256_texto("S")})
    assert len(b.reviews_analisadas) == p["n_reviews"]
    (tmp_path / "plano.json").write_bytes(crlf(T.ARQ_PLANO) + b" ")
    with pytest.raises(SystemExit, match="pré-registro"):
        D._plano_dev()


def test_medir_e_candidato_exigem_o_preregistro_fixado(monkeypatch, tmp_path):
    monkeypatch.setattr(D, "exigir_commitado", lambda arqs: None)
    monkeypatch.setattr(D, "ARQ_PREREGISTRO", tmp_path / "p.md")
    D.ARQ_PREREGISTRO.write_text("outro", encoding="utf-8")
    for cmd in (D.cmd_medir, D.cmd_candidato):
        with pytest.raises(SystemExit, match="fixado no código"):
            cmd(None)


def test_pares_do_juiz_usam_a_cota_congelada_e_separam_os_bracos():
    import limpar_treino as L
    ent = {"negativas": {"reviews": [{"viewing_id": str(i), "rating": 1.0, "text": f"review {i}"} for i in range(6)]}}

    def recuperar(bl, revs):
        return [{"id_bullet": b["id_bullet"], "top": [{"rank": n + 1, "id": r.id, "sim": .5, "score": .1}
                                                      for n, r in enumerate(revs[("f", "negativas")][:5])]} for b in bl]
    bons = {"negativas": _bf(("A", "a"), ("B", "b"))}
    ps = D.pares_do_juiz("f", {br: bons for br in D.JULGADOS}, ent, recuperar, L.J, L.C)
    assert len(ps) == 20 and len({p["id_par"] for p in ps}) == 20 and all(p["julgavel_estimado"] for p in ps)
    est = L.estado_dos_bullets(ps, {})
    assert len(est) == 4 and {k.split("|")[0] for k in est} == set(D.JULGADOS)
    assert all(e["proximo"]["rank"] == 1 for e in est.values())
    assert D.pares_do_juiz("f", {"r1_q6": {}}, ent, recuperar, L.J, L.C) == []


@pytest.fixture
def candidato(tmp_path, monkeypatch):
    """Dataset, log do treino e log da exportação coerentes; `conferir_log_do_treino` e `conferir_dataset` são os reais."""
    import hashlib
    sys.path.insert(0, str(RAIZ / "scripts" / "finetune" / "kaggle"))
    import preparar_push_r2 as PP
    for nome, arq in (("ARQ_LOG", "log.json"), ("ARQ_MEDICOES", "m.json"), ("ARQ_CANDIDATO", "c.json")):
        monkeypatch.setattr(D, nome, tmp_path / arq)
    monkeypatch.setattr(D, "exigir_preregistro", lambda: None)
    treino, quant = ((d / n).read_text(encoding="utf-8") for d, n in ((PP.KERNEL_TREINO, "treino.py"),
                                                                     (PP.KERNEL_QUANT, "exportar_quant.py")))
    ada = {n: hashlib.sha256(n.encode()).hexdigest() for n in PP.ARQS_ADAPTADOR}
    ds = tmp_path / "ds"
    ds.mkdir()

    def dataset(slug):
        t = "".join(json.dumps({"slug": slug, "conjunto": c}) + "\n" for c in ("treino", "validacao"))
        (ds / "treino.jsonl").write_bytes(t.encode())
        sha = PP.sha256(ds / "treino.jsonl")
        (ds / "treino.sha256").write_text(f"{sha}  treino.jsonl\n")
        (ds / "tensores_base.json").write_text("{}")
        (ds / "dataset-metadata.json").write_text("{}")
        T.gravar(ds / "meta.json", {"treino_sha256": sha, "n_treino": 1, "n_validacao": 1,
                                    "base": {"tensores_sha256": PP.sha256(ds / "tensores_base.json")}})
        T.gravar(tmp_path / "treino.json", {
            "estado": "completo", "reavaliacao": {"confere": True}, "ordem": {"completa": True}, "modelo": PP.NOME,
            "dataset": {"sha256_lido": sha}, "hiperparametros": PP._hiper(treino), "escolhida": {"epoca": 2},
            "projecoes": PP.constante(quant, "PROJECOES"), "pacotes": PP.constante(quant, "PACOTES_FIXOS"),
            "repo_confirmado": {"id": PP.constante(quant, "REPO"), "sha": PP.constante(quant, "REVISAO")},
            "llama_cpp_da_base": PP.constante(quant, "LLAMA_CPP_COMMIT"),
            "adaptador": [{"nome": n, "sha256": h} for n, h in ada.items()]})
        return sha
    c = SimpleNamespace(dataset=dataset, sha=dataset("x"), log=tmp_path / "treino.json", ada=ada, pasta=ds,
                        args=SimpleNamespace(dataset=ds, log_treino=tmp_path / "treino.json"),
                        med={"juiz": "completo", "preregistro_sha256": D.PREREGISTRO_SHA256,
                             "requisito_minimo": {"cumpre": True}})
    T.gravar(D.ARQ_LOG, _log(adaptador={"sha256_lidos": ada}))
    T.gravar(D.ARQ_MEDICOES, c.med)
    return c


def test_candidato_grava_a_procedencia_conferida(candidato):
    D.cmd_candidato(candidato.args)
    c = T.ler(D.ARQ_CANDIDATO)
    assert c["gguf_sha256"] == SHA["q6_k"] and c["dataset_sha256"] == {"treino.jsonl": candidato.sha}
    assert c["adaptador_sha256"] == candidato.ada and c["epoca_escolhida"] == {"epoca": 2}
    with pytest.raises(SystemExit, match="UMA vez"):
        D.cmd_candidato(candidato.args)


@pytest.mark.parametrize("muda,erro", [
    (lambda c: T.gravar(D.ARQ_MEDICOES, {**c.med, "requisito_minimo": {"cumpre": False}}), "requisito mínimo"),
    (lambda c: T.gravar(D.ARQ_MEDICOES, {**c.med, "juiz": "NÃO"}), "juiz"),
    (lambda c: T.gravar(D.ARQ_MEDICOES, {**c.med, "preregistro_sha256": "x"}), "pré-registro"),
    (lambda c: c.dataset(T.ler(T.ARQ_RESERVA)["reservados"][0]), "reservados"),
    (lambda c: c.dataset(T.ler(T.ARQ_RESERVA)["dev"][0]), "reservados"),
    (lambda c: c.dataset(None), "sem `slug`"),
    (lambda c: T.gravar(c.pasta / "meta.json", {**T.ler(c.pasta / "meta.json"), "treino_sha256": "f" * 64}), "meta.json"),
    (lambda c: T.gravar(c.log, {**T.ler(c.log), "dataset": {"sha256_lido": "f" * 64}}), "dataset diferente"),
    (lambda c: T.gravar(D.ARQ_LOG, _log(adaptador={"sha256_lidos": {**c.ada, "tokenizer.json": "0"}})), "adaptador exportado"),
])
def test_candidato_recusa(candidato, muda, erro):
    muda(candidato)
    with pytest.raises(SystemExit, match=erro):
        D.cmd_candidato(candidato.args)
    assert not D.ARQ_CANDIDATO.exists()


def test_entradas_do_dev_continuam_as_do_plano():
    plano = D._plano_dev()
    assert len(plano["pares"]) == 30 and len(plano["dev"]) == 10
    for p in plano["pares"]:
        assert D.sha_texto(T.DIR_ENTRADA / f"{p['slug']}__{p['bucket']}.json") == p["entrada_sha256"]


def test_julgar_para_no_primeiro_apoio_mede_o_contexto_e_termina(tmp_path, monkeypatch):
    import limpar_treino as L
    import viabilidade_ollama as V
    for n in ("ARQ_JUIZ_ENTRADA", "ARQ_JUIZ_META", "ARQ_JUIZ_CONTEXTO", "ARQ_JUIZ_SAIDA"):
        monkeypatch.setattr(D, n, tmp_path / n)
    monkeypatch.setattr(L, "ARQ_SAIDA", L.ARQ_SAIDA)                      # repõe o da rodada 1 no fim
    monkeypatch.setattr(V, "subir_ollama", lambda: SimpleNamespace(terminate=lambda: None))
    monkeypatch.setattr(V, "matar_ollama", lambda: None)
    monkeypatch.setattr(L.J, "_exigir_modelo", lambda: None)
    monkeypatch.setattr(L.J, "_chamador", lambda **k: lambda s, u: {"prompt_eval_count": 900})
    pares = [{"id_par": f"{br}|f|negativas|{i}|{k}", "id_bullet": f"{br}|f|negativas|{i}", "lado": br, "slug": "f",
              "bucket": "negativas", "i": i, "tema": "T", "exemplo": "E", "review_id": str(k), "rank": k + 1, "nivel": 1.0,
              "texto": "o ritmo deste filme é muito lento", "julgavel_estimado": True, "chars_prompt": 100}
             for br in D.JULGADOS for i in range(2) for k in range(5)]
    D.ARQ_JUIZ_ENTRADA.write_bytes("".join(json.dumps(p) + "\n" for p in pares).encode())
    T.gravar(D.ARQ_JUIZ_META, {"entrada_sha256": D.sha_texto(D.ARQ_JUIZ_ENTRADA)})
    chamados = []

    def rodar(lote, saida, _chamar, **_k):
        with open(saida, "a", encoding="utf-8") as f:
            for p in lote:
                chamados.append(p["id_par"])
                sim = p["i"] == 0 and p["rank"] == 2                      # o bullet 0 tem apoio no 2º posto; o 1, nunca
                f.write(json.dumps({"ok": True, "config_sha256": L.HASH_CONGELADO, "id_par": p["id_par"],
                                    "trecho": p["texto"] if sim else "", "apoia_ideia_principal": sim,
                                    "evidencia_clara": sim}) + "\n")
    monkeypatch.setattr(L.J, "rodar", rodar)
    D._julgar_uma_vez(L, D._pares_julgaveis(L))
    assert len(chamados) == len(set(chamados)) == 2 * (2 + 5) and T.ler(D.ARQ_JUIZ_CONTEXTO)["cabe"] is True
    c = D._juiz_por_bucket()
    assert {k: dict(v) for k, v in c.items()} == {(br, "f", "negativas"): {"com_apoio": 1, "sem_apoio": 1}
                                                  for br in D.JULGADOS}
    D.ARQ_JUIZ_SAIDA.unlink()
    monkeypatch.setattr(L.J, "rodar", lambda *a, **k: None)
    with pytest.raises(D.Pausa, match="sem veredito"):
        D._julgar_uma_vez(L, D._pares_julgaveis(L))
    D.ARQ_JUIZ_ENTRADA.write_bytes(b"{}\n")
    with pytest.raises(SystemExit, match="entrada do juiz mudou"):
        D._pares_julgaveis(L)
