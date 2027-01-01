"""Rodada 2 — alvos do SFT-r2 e limpeza: o que dá para conferir sem rede nem modelo."""
import collections
import json
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "scripts" / "finetune"))

import comum as K  # noqa: E402
import limpar_treino as L  # noqa: E402
import rodada2_alvos as R  # noqa: E402
import rodada2_limpeza as RL  # noqa: E402
import viabilidade_ollama as V  # noqa: E402


@pytest.mark.skipif(not R.MAIN_PADRAO.exists(), reason="sem a árvore de main (execucoes/, fora do git)")
def test_com_o_src_de_main():
    """`rodada2_alvos_main.py` num processo limpo, com o `src` de main."""
    r = subprocess.run([sys.executable, "-m", "pytest", "-q", "--noconftest", "-p", "no:cacheprovider",
                        str(RAIZ / "tests" / "rodada2_alvos_main.py")], cwd=RAIZ, capture_output=True, text=True,
                       env={k: v for k, v in os.environ.items() if "API_KEY" not in k})
    assert r.returncode == 0, r.stdout[-6000:] + r.stderr[-2000:]


# ---------------------------------------------------------------- filmes e plano

def test_recusa_todo_filme_proibido():
    fora = R.proibidos()
    assert {k: len(v) for k, v in fora.items() if k in ("reservados", "dev", "teste_rodada1")} == \
        {"reservados": 40, "dev": 10, "teste_rodada1": 30}
    assert fora["cautela"] == {"obsession-2025", "obsession-2026", "primetime-2026"}
    for v in fora.values():
        for s in v:
            with pytest.raises(SystemExit, match="proibidos"):
                R.recusar_proibidos({"treino": [s]})
    ok = R.permitidos()
    R.recusar_proibidos(ok)
    with pytest.raises(SystemExit, match="fora da lista"):
        R.recusar_proibidos({"treino": ["filme-desconhecido"]})
    with pytest.raises(SystemExit, match="fora da lista"):
        R.recusar_proibidos({"treino": ok["validacao"][:1]})


def test_plano_gravado_segue_o_preregistro():
    p = R.carregar_plano()
    itens = p["itens"]
    assert {c: len(v) for c, v in p["filmes"].items()} == R.N_FILMES
    assert len({x["id"] for x in itens}) == len(itens) and p["contagem"] == R.contar(itens)
    assert {x.stem for x in R.DIR_ENTRADA.glob("*.json")} == {x["id"] for x in itens}
    assert all(K.sha256_arquivo(R.DIR_ENTRADA / f"{x['id']}.json") == x["entrada_sha256"] for x in itens)
    orig = {(x["slug"], x["bucket"]): {r["viewing_id"] for r in R.ler(R.DIR_ENTRADA / f"{x['id']}.json")["reviews"]}
            for x in itens if x["tipo"] == "original"}
    assert len(orig) == 351
    extra = collections.Counter()
    for x in itens:
        if x["tipo"] == "original":
            continue
        extra[(x["slug"], x["bucket"])] += 1
        ids = {r["viewing_id"] for r in R.ler(R.DIR_ENTRADA / f"{x['id']}.json")["reviews"]}
        comuns = len(ids & orig[(x["slug"], x["bucket"])])
        assert x["conjunto"] == "treino" and len(ids) == x["n_reviews"] == 40 and comuns == x["n_sobrepostas"]
        if x["tipo"] == "reamostra_nova":
            assert comuns == 0 and x["novas_disponiveis"] >= 40
        else:
            assert 20 <= x["novas_disponiveis"] == x["n_novas"] < 40
    assert max(extra.values()) == 1


def test_plano_e_feito_uma_vez():
    r = subprocess.run([sys.executable, str(RAIZ / "scripts" / "finetune" / "rodada2_alvos.py"), "plano"],
                       capture_output=True, text=True, cwd=RAIZ,
                       env={k: v for k, v in os.environ.items() if "API_KEY" not in k})
    assert r.returncode != 0 and ("UMA vez" in r.stderr or not R.MAIN_PADRAO.exists())


def test_paralelo_para_no_erro_grave_e_no_limite_de_erros():
    feitos = []

    def grave(x):
        if x == 2:
            raise SystemExit("PARE")
        feitos.append(x)
        return str(x), False
    with pytest.raises(SystemExit, match="PARE"):
        R.em_paralelo(list(range(50)), grave, 1)
    assert feitos == [0, 1]
    feitos.clear()
    with pytest.raises(SystemExit, match="PARADA"):
        R.em_paralelo(list(range(50)), lambda x: (feitos.append(x), (str(x), True))[1], 1)
    assert len(feitos) == R.MAX_ERROS


# ---------------------------------------------------------------- limpeza

class Enc:
    """Encoder falso e determinístico."""

    def _v(self, ts):
        m = np.array([[len(t) % 7 + 1, t.count("a") + 1, t.count("e") + 1] for t in ts], dtype=float)
        return m / np.linalg.norm(m, axis=1, keepdims=True)
    queries = passagens = _v


@pytest.fixture
def limpeza(tmp_path, monkeypatch):
    """Dois itens do mesmo bucket (original e reamostra, com reviews em comum) e um de validação."""
    itens = [dict(id=f"{s}__negativas__{t}", slug=s, bucket="negativas", conjunto=c, tipo=tipo) for s, t, c, tipo in (
        ("f", "s", "treino", "reamostra_sobreposta"), ("f", "o", "treino", "original"), ("v", "o", "validacao", "original"))]
    monkeypatch.setattr(R, "DIR_ENTRADA", tmp_path / "entrada")
    for nome, arq in (("ARQ_SAIDA", "saida.jsonl"), ("ARQ_CONTEXTO", "ctx.json"), ("ARQ_RESUMO", "resumo.json")):
        monkeypatch.setattr(RL, nome, tmp_path / arq)
    for it in itens:
        R.gravar(R.DIR_ENTRADA / f"{it['id']}.json", {"reviews": [
            {"viewing_id": f"r{i}", "rating": 1.5, "text": f"review {'ae' * i} do filme, boa de ler"} for i in range(8)]})
    sint = {it["id"]: {"bucket_final": {"temas": [{"tema": f"Tema {i}", "exemplo_parafraseado": "ae" * i}
                                                 for i in range(6)]}} for it in itens}
    pares = [p for s in ("f", "v") for p in
             RL.pares_do_filme([i for i in itens if i["slug"] == s], sint, Enc(), ["ref a", "ref e"])]
    return itens, pares, tmp_path


def test_ids_sao_unicos_por_item_e_os_campos_sao_os_da_rodada_1(limpeza):
    itens, pares, _ = limpeza
    RL.conferir_pares(pares, itens)
    assert len(pares) == 3 * 6 * 5 == len({p["id_par"] for p in pares}) and len({p["id_bullet"] for p in pares}) == 18
    with L.ARQ_ENTRADA.open(encoding="utf-8") as f:
        antigos = set(json.loads(f.readline()))
    assert antigos <= set(pares[0])
    with pytest.raises(SystemExit):
        RL.conferir_pares(pares[30:], itens)
    with pytest.raises(SystemExit):
        RL.conferir_pares(pares + pares[:1], itens)


def test_ordem_do_juiz_validacao_originais_reamostras(limpeza):
    assert [g for g, _ in RL.grupos(limpeza[1])] == ["validacao v", "originais f", "reamostras f"]


def _regs(pares, apoio=lambda p: True):
    return {p["id_par"]: {"apoio": apoio(p)} for p in pares}


@pytest.fixture
def apoio_falso(monkeypatch):
    monkeypatch.setattr(L, "_apoio", lambda reg, par: reg["apoio"] if reg else None)


def test_resumo_nao_aceita_pendente_como_limpo(limpeza, apoio_falso):
    itens, pares, _ = limpeza
    d = RL.resumir(pares, _regs(pares), itens)
    assert d["completo"] and len(d["limpos"]) == 3 and d["limpos_sha256"]
    f_o = "f__negativas__o"
    d = RL.resumir(pares, _regs([p for p in pares if p["id_bullet"] != f"alvo|{f_o}|3"]), itens)
    assert not d["completo"] and f_o not in d["limpos"] and d["limpos_sha256"] is None
    d = RL.resumir(pares, _regs(pares, lambda p: p["id_bullet"] != f"alvo|{f_o}|3"), itens)
    assert d["completo"] and d["limpos"] == ["f__negativas__s", "v__negativas__o"]
    ind = [{**p, "julgavel_estimado": p["id_bullet"] != f"alvo|{f_o}|0"} for p in pares]
    assert f_o not in RL.resumir(ind, _regs(pares), itens)["limpos"]


def test_saida_cortada_ou_com_separador_de_linha_volta_a_ser_legivel(tmp_path):
    arq = tmp_path / "s.jsonl"
    boa = json.dumps({"id_par": "a", "trecho": "um\u2028dois"}, ensure_ascii=False)
    arq.write_text(boa + "\n" + boa[:20], encoding="utf-8")
    assert RL.consertar_saida(arq) is True
    assert RL.C._ler_jsonl(arq) == [json.loads(boa)]
    antes = arq.read_bytes()
    assert RL.consertar_saida(arq) is False and arq.read_bytes() == antes
    assert json.loads(RL.linha({"t": "a\u2028b"})) == {"t": "a\u2028b"} and len(RL.linha({"t": "a\u2028b"}).splitlines()) == 1


@pytest.fixture
def windows(limpeza, apoio_falso, monkeypatch):
    """O laço `noite` inteiro, com juiz e Ollama falsos."""
    itens, pares, tmp = limpeza
    ev = []
    monkeypatch.delenv("CLAUDECODE", raising=False)
    monkeypatch.setattr(RL, "ARQ_META", tmp / "meta.json")
    R.gravar(RL.ARQ_META, {"entrada_sha256": "x"})
    monkeypatch.setattr(RL, "carregar_entrada", lambda: pares)
    monkeypatch.setattr(RL, "cmd_resumir", lambda a: ev.append("resumir"))
    monkeypatch.setattr(V, "matar_ollama", lambda: ev.append("matar"))
    monkeypatch.setattr(V, "subir_ollama", lambda: ev.append("subir"))
    monkeypatch.setattr(V, "ws_ollama_gb", lambda: None)
    monkeypatch.setattr(L.J, "_exigir_modelo", lambda: None)
    monkeypatch.setattr(L.J, "_exigir_ambiente", lambda: None)
    monkeypatch.setattr(RL.time, "sleep", lambda s: None)
    monkeypatch.setattr(L, "medir_contexto", lambda ps, arq, **k: (ev.append("medir"), R.gravar(
        arq, {"config_sha256": L.HASH_CONGELADO, "cabe": True, **k})))
    monkeypatch.setattr(L, "_registros", lambda s=None: {r["id_par"]: r for r in RL.C._ler_jsonl(s) if r["ok"]})
    monkeypatch.setattr(L.J, "_chamador", lambda **k: lambda s, u: {"texto": "ok"})
    registrar = L.GuardaDeLatencia.registrar            # o juiz falso leva microssegundos: tempo fixo, guarda real
    monkeypatch.setattr(L.GuardaDeLatencia, "registrar", lambda self, s: registrar(self, 1.0))
    plano_de_falhas = collections.deque()

    ruins = set()
    monkeypatch.setattr(RL, "servidor_responde", lambda: True)

    def rodar(lote, saida, chamar, **_):
        falha = plano_de_falhas.popleft() if plano_de_falhas else None
        if isinstance(falha, BaseException):
            raise falha
        for p in lote:
            chamar("s", "u")
            with Path(saida).open("a", encoding="utf-8") as f:
                f.write(json.dumps({"id_par": p["id_par"], "ok": falha is None and p["id_par"] not in ruins,
                                    "apoio": True}) + "\n")
        return {"rodados": len(lote), "falhas": len(lote) if falha else sum(p["id_par"] in ruins for p in lote)}
    monkeypatch.setattr(L.J, "rodar", rodar)
    a = SimpleNamespace(horas=None, latencia_fator=4.0, latencia_janela=20)
    return SimpleNamespace(ev=ev, falhas=plano_de_falhas, a=a, pares=pares, ruins=ruins)


def test_noite_mede_julga_e_resume(windows):
    RL.cmd_noite(windows.a)
    assert windows.ev == ["matar", "subir", "medir", "matar", "resumir"] and len(RL.C._ler_jsonl(RL.ARQ_SAIDA)) == 18


def test_noite_retoma_depois_de_latencia_e_de_servidor_caido(windows, monkeypatch):
    windows.falhas.extend([L.LatenciaAnomala(99, 10, 4, 20), "falha", "falha"])
    respostas = collections.deque([False, False])
    monkeypatch.setattr(RL, "servidor_responde", lambda: respostas.popleft() if respostas else True)
    RL.cmd_noite(windows.a)
    assert windows.ev.count("subir") == 4 and windows.ev[-1] == "resumir" and len(L._registros(RL.ARQ_SAIDA)) == 18


@pytest.mark.parametrize("n", [1, 6])
def test_par_que_falha_sempre_e_pulado_e_a_fila_segue(windows, capsys, limpeza, n):
    """1 par: nenhuma retomada. Os 6 primeiros pares da validação (o 1º grupo): reinicia e, mesmo assim, não trava."""
    ruins = sorted(p["id_par"] for p in windows.pares if p["conjunto"] == "validacao" and p["rank"] == 1)[:n]
    windows.ruins.update(ruins)
    RL.cmd_noite(windows.a)
    saida = capsys.readouterr().out
    assert "noite: fim" in saida and all(f"(fica pendente): {p}" in saida for p in ruins)
    assert windows.ev.count("subir") == (1 if n == 1 else 1 + RL.MAX_FALHAS_PAR)
    regs = L._registros(RL.ARQ_SAIDA)
    assert len(regs) == 18 - n and not set(ruins) & set(regs)
    falhas = collections.Counter(r["id_par"] for r in RL.C._ler_jsonl(RL.ARQ_SAIDA) if not r["ok"])
    assert set(falhas.values()) == {RL.MAX_FALHAS_PAR}
    d = RL.resumir(windows.pares, regs, limpeza[0])
    assert d["pendentes"] == ["v__negativas__o"] and not d["completo"] and d["limpos_sha256"] is None


def test_noite_desiste_no_limite_e_para_no_prazo(windows, capsys):
    windows.falhas.extend(L.LatenciaAnomala(99, 10, 4, 20) for _ in range(20))
    RL.cmd_noite(windows.a)
    assert windows.ev.count("subir") == RL.MAX_RETOMADAS + 1 and "limite de retomadas" in capsys.readouterr().out
    windows.falhas.clear()
    windows.a.horas = -1        # já vencido: o relógio do Windows anda de ~15 ms, e um prazo de microssegundos não vence na hora
    RL.cmd_noite(windows.a)
    assert "prazo esgotado" in capsys.readouterr().out and not L._registros(RL.ARQ_SAIDA)


def test_noite_nao_insiste_se_o_contexto_nao_cabe(windows, monkeypatch):
    def nao_cabe(*a, **k):
        raise SystemExit(1)
    monkeypatch.setattr(L, "medir_contexto", nao_cabe)
    RL.cmd_noite(windows.a)
    assert windows.ev == ["matar", "subir", "matar", "resumir"]


def test_juiz_nao_roda_dentro_do_claude_code(monkeypatch):
    monkeypatch.setenv("CLAUDECODE", "1")
    for f in (RL.cmd_medir_contexto, RL.cmd_julgar, RL.cmd_noite):
        with pytest.raises(SystemExit, match="FORA"):
            f(None)


def test_referencia_em_disco_da_os_mesmos_vetores(tmp_path, monkeypatch):
    import encoder_e5 as E5
    chamadas = []

    class Falso(Enc):
        _dir = Path("snapshot")

        def queries(self, ts):
            chamadas.append(len(ts))
            return self._v(ts)
    monkeypatch.setattr(E5.Encoder, "do_disco", classmethod(lambda cls: Falso()))
    textos = ["ae", "bcd", "ae", "aaaa"]
    a, b = (RL.encoder_com_referencia(textos, tmp_path) for _ in range(2))
    assert chamadas == [3] and (a.queries(textos) == Enc().queries(textos)).all()
    assert (a.queries(textos) == b.queries(textos)).all() and chamadas == [3]
    RL.encoder_com_referencia(textos[:2], tmp_path)
    assert chamadas == [3, 2]


def test_limpeza_da_rodada_1_continua_igual():
    """Os parâmetros novos de `limpar_treino` não mudam a leitura da rodada 1."""
    antigo = json.loads((L.DIR / "resumo.json").read_text(encoding="utf-8"))
    est = L.estado_dos_bullets(L.C._ler_jsonl(L.ARQ_ENTRADA), L._registros())
    assert dict(collections.Counter(e["estado"] for e in est.values())) == antigo["estados_bullets"]
