"""Rodada 2, Fase 1 — só Featherless, kernel Q4 + Q6 e piloto cego: o que dá para conferir sem rede nem modelo."""
import ast
import hashlib
import json
import socket
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
FT = RAIZ / "scripts" / "finetune"
sys.path.insert(0, str(FT))

import reserva_avaliacao as RA  # noqa: E402
import rodada2_api as A  # noqa: E402
import rodada2_piloto as P  # noqa: E402

KQ, KT = FT / "kaggle" / "kernel_quant_r2", FT / "kaggle" / "kernel_treino"
PRECO = {A.MODELO: {"prompt": "0.000000225", "completion": "0.0000009"}}
MOD = {"id": A.MODELO, "pricing": {"prompt": "0.000000225", "completion": "0.0000009"}}


# ---------------------------------------------------------------- só Featherless

def test_so_a_chave_do_featherless_fica_no_ambiente():
    amb = {"DEEPSEEK_API_KEY": "x", "GEMINI_API_KEY_PROD": "x", "TMDB_API_KEY": "x", "PATH": "p"}
    A.limpar_ambiente(amb, {"DEEPSEEK_API_KEY": "y", "GEMINI_API_KEY": "y", "FEATHERLESS_API_KEY": "f"})
    assert amb == {"PATH": "p", "FEATHERLESS_API_KEY": "f"}
    with pytest.raises(SystemExit):
        A.limpar_ambiente({}, {"DEEPSEEK_API_KEY": "y"})
    with pytest.raises(SystemExit):
        A.limpar_ambiente({}, {"FEATHERLESS_API_KEY": "f", "FEATHERLESS_BASE_URL": "https://api.deepseek.com/v1"})


def test_rede_recusa_a_api_oficial(monkeypatch):
    monkeypatch.setattr(socket, "getaddrinfo", lambda host, *a, **k: ["ok", host])
    A.so_featherless_na_rede()
    assert socket.getaddrinfo(A.HOST, 443) == ["ok", A.HOST]
    for host in ("api.deepseek.com", b"api.deepseek.com", "generativelanguage.googleapis.com"):
        with pytest.raises(OSError, match="recusado"):
            socket.getaddrinfo(host, 443)


def test_nenhum_script_da_rodada2_chama_a_api_oficial():
    arqs = sorted(FT.glob("rodada2_*.py"))
    assert len(arqs) >= 3
    for arq in arqs:
        t = arq.read_text(encoding="utf-8")
        for proibido in ("api.deepseek.com", "deepseek_client", "deepseek-flash", "deepseek-v4-flash",
                         'provider="deepseek"', "provider='deepseek'"):
            assert proibido not in t, (arq.name, proibido)


def test_para_se_o_modelo_sair_mudar_de_preco_ou_a_resposta_vier_de_outro():
    assert A.conferir_catalogo([MOD, {"id": "outro"}], PRECO)["id"] == A.MODELO
    with pytest.raises(SystemExit, match="PARE"):
        A.conferir_catalogo([{**MOD, "id": "deepseek-ai/DeepSeek-V4.1-Flash-1214"}], PRECO)
    with pytest.raises(SystemExit, match="PARE"):
        A.conferir_catalogo([{**MOD, "pricing": {"prompt": "0.0000003", "completion": "0.0000009"}}], PRECO)
    for outro in (None, "", "deepseek-ai/DeepSeek-V4.1-Flash"):
        with pytest.raises(SystemExit, match="PARE"):
            A.conferir_modelo_efetivo(outro)
    assert A.TETO_USD == "3.00"


# ---------------------------------------------------------------- kernel Q4 + Q6

def _const(nome, arq=KQ / "exportar_quant.py"):
    for no in ast.parse(arq.read_text(encoding="utf-8")).body:
        if isinstance(no, ast.Assign) and any(getattr(t, "id", None) == nome for t in no.targets):
            return ast.literal_eval(no.value)
    raise KeyError(nome)


def _bloco(p):
    t = p.read_text(encoding="utf-8")
    return t[t.index("# >>> llama.cpp fixo"):t.index("# <<< llama.cpp fixo")]


def test_kernel_exporta_e_guarda_q4_e_q6_sem_q8():
    t = (KQ / "exportar_quant.py").read_text(encoding="utf-8")
    assert _const("QUANTS") == ["q4_k_m", "q6_k"]
    assert "q8_0" not in t and "COPIAR" not in t and 'elif ex["gguf_ok"]' not in t
    for nome in ("REPO", "REVISAO", "PACOTES_FIXOS", "PROJECOES", "SEQ"):
        assert _const(nome) == _const(nome, KT / "treino.py")
    assert _bloco(KQ / "exportar_quant.py") == _bloco(KT / "treino.py")
    assert _const("ADAPTADOR_SHA256") == _const("ADAPTADOR_SHA256", FT / "kaggle" / "kernel_quant" / "exportar_quant.py")
    meta = json.loads((KQ / "kernel-metadata.json").read_text(encoding="utf-8"))
    assert meta["id"] == "USUARIO/espectro24-finetune-quant-r2-qwen3" and meta["is_private"] is True


def test_par_completo_exige_os_dois_arquivos():
    arv = ast.parse((KQ / "exportar_quant.py").read_text(encoding="utf-8"))
    f = next(n for n in arv.body if isinstance(n, ast.FunctionDef) and n.name == "par_completo")
    ns = {"QUANTS": ["q4_k_m", "q6_k"]}
    exec(compile(ast.Module([f], []), "k", "exec"), ns)
    ok = {"gguf_ok": True, "sha256": "a", "copiado_sha256": "a"}
    assert ns["par_completo"]({"q4_k_m": ok, "q6_k": ok}) is True
    assert ns["par_completo"]({"q6_k": ok}) is False
    assert ns["par_completo"]({"q4_k_m": {**ok, "copiado_sha256": "b"}, "q6_k": ok}) is False


# ---------------------------------------------------------------- piloto

def _plano():
    return json.loads(P.ARQ_PLANO.read_text(encoding="utf-8"))


def test_plano_so_tem_filme_elegivel_e_nunca_visto():
    pl = _plano()
    r = json.loads(RA.RESERVA.read_text(encoding="utf-8"))
    vistos = RA.vistos_por_modelo_local()
    assert len(pl["filmes"]) == P.N_FILMES and len(pl["pares"]) == 3 * P.N_FILMES
    for s in pl["elegiveis"]:
        assert s not in vistos and s not in r["reservados"] and s not in r["dev"]
    gab = {json.loads(l)["filme"] for l in (P.FINETUNE / "revisor" / "gabarito.jsonl").open(encoding="utf-8")}
    assert not gab & set(pl["elegiveis"])
    for p in pl["pares"]:
        arq = P.DIR_ENTRADA / f"{p['slug']}__{p['bucket']}.json"
        assert hashlib.sha256(arq.read_bytes()).hexdigest() == p["entrada_sha256"]


def test_piloto_recusa_reservado_dev_c22_e_rodada1():
    r = json.loads(RA.RESERVA.read_text(encoding="utf-8"))
    split = json.loads((P.FINETUNE / "split.json").read_text(encoding="utf-8"))
    c22 = json.loads((P.FINETUNE / "c22" / "escopo.json").read_text(encoding="utf-8"))
    for s in (r["reservados"][0], r["dev"][0], split["treino"][0], split["teste"][0], c22["incluidos"][0]["slug"],
              "obsession-2025"):
        with pytest.raises(SystemExit):
            P.recusar_inelegivel([s])
    P.recusar_inelegivel(_plano()["filmes"])


def _reg(texto, **k):
    return {"ok": True, "json_parseia": True, "bucket_final": {
        "temas": [{"tema": "T", "exemplo_parafraseado": texto}], "observacao_geral": "O"}, **k}


def test_documento_nao_revela_a_origem_e_tira_bucket_sem_um_lado():
    pl = {"filmes": ["f1", "f2"], "titulos": {"f1": "Um", "f2": "Dois"}}
    regs = {(l, f, b): _reg(f"txt-{l[:1]}-{f}-{b}") for l in ("local", "api") for f in pl["filmes"] for b in P.BUCKETS}
    regs[("local", "f2", "medianas")]["ok"] = False
    doc, mapa, fora = P.documento(pl, regs, "REGUA")
    assert len(mapa) == 5 and [m["ordem"] for m in mapa] == [1, 2, 3, 4, 5]
    assert fora == [{"filme": "f2", "bucket": "medianas", "lado_sem_saida": ["local"]}]
    assert not any(x in doc.lower() for x in ("featherless", "deepseek", "qwen", "local", " api", "mapa"))
    for m in mapa:
        a = doc.split(f"### {m['ordem']}. ")[1].split("**Versão B**")[0]
        assert f"txt-{m['A'][:1]}-{m['filme']}-{m['bucket']}" in a
        assert f"txt-{m['B'][:1]}-" not in a


def _linha(**k):
    return {**dict.fromkeys(P.COLUNAS, ""), "ordem": "1", "filme": "f", "bucket": "medianas", **k}


@pytest.mark.parametrize("k,esperado", [
    (dict(melhor="A", publicavel_A="S", publicavel_B="N", defeito_B="spoiler"), ("A", "par_defeito")),
    (dict(melhor="b", publicavel_A="S", publicavel_B="s"), ("B", "par_preferencia")),
    (dict(melhor="empate", publicavel_A="S", publicavel_B="S"), (None, "empate")),
    (dict(melhor="A", publicavel_A="N", publicavel_B="N"), (None, "melhor_nao_publicavel")),
    (dict(melhor="A", publicavel_A="S", publicavel_B="N", defeito_A="genérico + escrita"),
     (None, "melhor_com_spoiler_ou_escrita")),
    (dict(melhor="A", publicavel_A="S", publicavel_B="N", defeito_A="invenção"), ("A", "par_defeito")),
])
def test_regra_resposta_para_par(k, esperado):
    assert P.par_da_resposta(P.ler_resposta(_linha(**k))) == esperado


def test_resposta_em_branco_nao_conta_e_pela_metade_e_erro():
    assert P.ler_resposta(_linha()) is None
    for k in (dict(melhor="A"), dict(melhor="C", publicavel_A="S", publicavel_B="S"),
              dict(melhor="A", publicavel_A="S", publicavel_B="S", defeito_A="feio")):
        with pytest.raises(SystemExit):
            P.ler_resposta(_linha(**k))


def test_resumo_abre_por_origem_e_mede_pares_por_hora():
    mapa = {("f", "negativas"): {"A": "local", "B": "api"}, ("f", "medianas"): {"A": "api", "B": "local"},
            ("g", "negativas"): {"A": "api", "B": "local"}}
    resp = [P.ler_resposta(_linha(bucket="negativas", melhor="A", publicavel_A="S", publicavel_B="N", defeito_B="spoiler")),
            P.ler_resposta(_linha(melhor="A", publicavel_A="S", publicavel_B="S")),
            P.ler_resposta(_linha(filme="g", bucket="negativas", melhor="empate", publicavel_A="S", publicavel_B="S"))]
    r = P.resumir(resp, mapa, {"f": 30.0})
    assert r["pares_uteis"] == 2 and r["pares_uteis_por_hora"] == 4.0
    assert r["preferencia_por_origem"] == {"local": 1, "api": 1, "empate": 1}
    assert r["por_origem"]["api"]["defeitos"] == {"spoiler": 1} and r["por_origem"]["api"]["publicavel"] == 2
    assert P.minutos("23:50", "00:10") == 20


def test_gerar_local_recusa_rodar_dentro_do_claude_code(monkeypatch):
    monkeypatch.setenv("CLAUDECODE", "1")
    with pytest.raises(SystemExit, match="FORA"):
        P.cmd_gerar(None)


def test_funcoes_do_lado_pago_sao_iguais_as_da_fase_local_e_nao_carregam_a_trava():
    import inspect
    import subprocess
    import c22
    import gerar_sintese_teste as G

    def corpo(f):
        no = ast.parse(inspect.getsource(f)).body[0]
        if ast.get_docstring(no):
            no.body = no.body[1:]
        return [ast.dump(x) for x in no.body]
    assert corpo(P.bucket_da_entrada) == corpo(c22.bucket_da_entrada)
    assert corpo(P.bucket_final) == corpo(G.bucket_final)
    # processo limpo: conferir a entrada de um par não instala `_guarda`
    cod = ("import sys; sys.path.insert(0, %r); import rodada2_piloto as P, rodada2_api, comum; "
           "P.bucket_da_entrada(P.ler(next(P.DIR_ENTRADA.glob('*.json')))); assert '_guarda' not in sys.modules" % str(FT))
    subprocess.run([sys.executable, "-c", cod], check=True, cwd=RAIZ)


def test_csv_salvo_por_excel_em_portugues_e_lido_igual(tmp_path):
    linhas = [",".join(P.COLUNAS), '1,f,medianas,A,S,N,,,spoiler,"morre, não é?"']
    a, b = tmp_path / "a.csv", tmp_path / "b.csv"
    a.write_text("\n".join(linhas) + "\n", encoding="utf-8")
    b.write_bytes((";".join(P.COLUNAS) + "\r\n1;f;medianas;A;S;N;;;spoiler;morre, não é?\r\n").encode("cp1252"))
    assert P.ler_csv(a) == P.ler_csv(b) and len(P.ler_csv(a)) == 1
    assert P.minutos("10:00:00", "10:12:00") == 12
