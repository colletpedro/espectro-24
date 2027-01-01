"""Rodada 2 — kernel de treino r2 e preparo do push: o que dá para conferir sem GPU, sem Kaggle e sem rede."""
import ast
import importlib.util
import json
import shutil
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

RAIZ = Path(__file__).resolve().parents[1]
KG = RAIZ / "scripts" / "finetune" / "kaggle"
sys.path.insert(0, str(KG))

import preparar_push_r2 as PP  # noqa: E402

R1, R2, QUANT = KG / "kernel_treino" / "treino.py", KG / "kernel_treino_r2" / "treino.py", KG / "kernel_quant_r2"
LOG_R1 = RAIZ / "finetune" / "kaggle" / "treino_saida_qwen3" / "treino" / "qwen3-8b-treinado__12288" / "log.json"
ADAPTADOR_R1 = {x["nome"]: x["sha256"] for x in json.loads(LOG_R1.read_text(encoding="utf-8"))["adaptador"]}


def carregar(arq):
    spec = importlib.util.spec_from_file_location("treino_r2_teste", arq)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture
def T(tmp_path, monkeypatch):
    antes = {k: v for k, v in __import__("os").environ.items()}
    mod = carregar(R2)
    import os
    for k in set(os.environ) - set(antes):                   # o kernel define HF_HOME etc. no import
        monkeypatch.delenv(k)
    mod.DATASET_SHA256, mod.N_TREINO, mod.N_VALIDACAO = "a" * 64, 40, 4
    mod.RAIZ_SAIDA = tmp_path / "working"
    mod.CHECKPOINTS = mod.RAIZ_SAIDA / "checkpoints"
    mod.SAIDA = mod.RAIZ_SAIDA / f"{mod.NOME}__{mod.SEQ}"
    mod.ENTRADA_KAGGLE = str(tmp_path / "input")
    return mod


# ---------------------------------------------------------------- mesma configuração da rodada 1

@pytest.mark.parametrize("nome", ["REPO", "REVISAO", "PACOTES_FIXOS", "PROJECOES", "PARTES", "SEQ", "CASAS_EMPATE",
                                  "TOL_REAVALIACAO"])
def test_constantes_do_treino_sao_as_da_rodada1(nome):
    a, b = (p.read_text(encoding="utf-8") for p in (R1, R2))
    assert PP.constante(a, nome) == PP.constante(b, nome)


def _chamadas(arq, nome):
    """As chamadas a `nome` no código, sem posição."""
    return [ast.dump(no) for no in ast.walk(ast.parse(arq.read_text(encoding="utf-8"))) if isinstance(no, ast.Call)
            and (getattr(no.func, "attr", None) or getattr(no.func, "id", None)) == nome]


def test_hiperparametros_e_chamadas_de_treino_sao_os_da_rodada1():
    a, b = (p.read_text(encoding="utf-8") for p in (R1, R2))
    assert PP._hiper(a) == PP._hiper(b) == json.loads(LOG_R1.read_text(encoding="utf-8"))["hiperparametros"]
    for nome in ("from_pretrained", "get_peft_model", "get_chat_template", "train_on_responses_only", "SFTTrainer",
                 "SFTConfig", "apply_chat_template"):
        assert _chamadas(R1, nome) == _chamadas(R2, nome) != [], nome
    # os argumentos do SFTConfig saem do `kw = dict(...)`
    kw = [[c for c in _chamadas(p, "dict") if "per_device_eval_batch_size" in c] for p in (R1, R2)]
    assert kw[0] == kw[1] and len(kw[0]) == 1


def test_treino_nao_compila_llama_cpp_nem_exporta_gguf():
    t = R2.read_text(encoding="utf-8")
    for x in ("save_pretrained_gguf", "cmake", "llama-quantize", "LLAMA_CPP_DIR"):
        assert x not in t


# ---------------------------------------------------------------- marcadores

def test_kernel_versionado_tem_marcador_e_aborta(T):
    mod = carregar(R2)
    with pytest.raises(SystemExit, match="DATASET_SHA256.*N_TREINO.*N_VALIDACAO"):
        mod.conferir_marcadores()
    T.conferir_marcadores()


def test_push_recusa_marcador_no_codigo_ou_no_metadata(tmp_path):
    with pytest.raises(SystemExit, match="PREENCHER"):
        shutil.copy2(R2, tmp_path)
        PP.conferir_pronto(tmp_path)
    (tmp_path / "treino.py").unlink()
    shutil.copy2(KG / "kernel_treino_r2" / "kernel-metadata.json", tmp_path)
    with pytest.raises(SystemExit, match="USUARIO"):
        PP.conferir_pronto(tmp_path)


# ---------------------------------------------------------------- escolha da época

def _hist(sint, cond, ppe=10):
    h = []
    for i, (s, c) in enumerate(zip(sint, cond), 1):
        h += [{"step": i * ppe, "epoch": float(i), "loss": 1.0},
              {"step": i * ppe, "epoch": float(i), "eval_sintese_loss": s},
              {"step": i * ppe, "epoch": float(i), "eval_condicoes_loss": c}]
    return h


def test_so_a_perda_da_sintese_decide_a_epoca(T):
    curva = T.curva_de_validacao(_hist([0.57, 0.54, 0.55], [0.9, 0.8, 0.1]), 10)
    assert [x["epoca"] for x in curva] == [1, 2, 3] and curva[2]["eval_loss_condicoes"] == 0.1
    assert T.escolher(curva)["epoca"] == 2


def test_empate_na_quarta_casa_fica_com_menos_epocas(T):
    assert T.escolher(T.curva_de_validacao(_hist([0.6, 0.54004, 0.54001], [1, 1, 1]), 10))["epoca"] == 2


def test_avaliacao_no_meio_da_epoca_nao_entra_na_curva(T):
    h = _hist([0.57], [0.9]) + [{"step": 17, "epoch": 1.7, "eval_sintese_loss": 0.1}]
    assert [x["passo"] for x in T.curva_de_validacao(h, 10)] == [10]


def test_escolha_reproduz_a_da_rodada1(T):
    log = json.loads(LOG_R1.read_text(encoding="utf-8"))
    assert T.escolher(log["curva_validacao"]) == log["escolhida"]


def test_passos_por_epoca_conta_o_ultimo_lote_incompleto(T):
    assert [T.passos_por_epoca(n) for n in (140, 141, 420)] == [35, 36, 105]


# ---------------------------------------------------------------- callback: um laço com a ordem de eventos do Trainer

def simular(T, pasta, ppe, prazo=1e9, desde=0, segundo_por_passo=1.0, historico=()):
    """Ordem do transformers 5.17: on_step_end → (avalia, salva) a cada passo; no fim da época, e também quando o
    laço para no meio, `on_epoch_end` do DefaultFlowCallback (avalia e salva) e depois o nosso."""
    relogio = [0.0]
    cb = T.fabricar_controle(object, ppe, prazo, pasta, relogio=lambda: relogio[0])
    st = SimpleNamespace(global_step=desde, max_steps=3 * ppe)
    ct = SimpleNamespace(should_save=False, should_evaluate=False, should_log=False, should_training_stop=False)
    hist, salvos = list(historico), []

    def agir():
        if ct.should_evaluate:
            hist.append({"step": st.global_step, "epoch": st.global_step / ppe, "eval_sintese_loss": 0.5})
        if ct.should_save:
            salvos.append(st.global_step)
            fazer_checkpoint(T, pasta, st.global_step, hist)
            cb.on_save(None, st, ct)
        ct.should_save = ct.should_evaluate = ct.should_log = False
    cb.on_train_begin(None, st, ct)
    while st.global_step < st.max_steps and not ct.should_training_stop:
        while True:
            st.global_step += 1
            relogio[0] += segundo_por_passo
            if st.global_step >= st.max_steps:
                ct.should_training_stop = True
            cb.on_step_end(None, st, ct)
            agir()
            if ct.should_training_stop or st.global_step % ppe == 0:
                break
        ct.should_evaluate = ct.should_save = ct.should_log = True
        cb.on_epoch_end(None, st, ct)
        agir()
    return cb, st, hist, salvos


def fazer_checkpoint(T, pasta, passo, hist=()):
    ck = pasta / f"checkpoint-{passo}"
    ck.mkdir(parents=True, exist_ok=True)
    for n in T.ARQUIVOS_CHECKPOINT:
        (ck / n).write_text("x")
    (ck / "trainer_state.json").write_text(json.dumps({"global_step": passo, "log_history": list(hist)}))
    return ck


def test_checkpoint_por_passo_e_por_epoca_sem_apagar_os_de_epoca(T, tmp_path):
    p = tmp_path / "ck"
    cb, st, hist, salvos = simular(T, p, ppe=105)
    assert salvos == [35, 70, 105, 140, 175, 210, 245, 280, 315] and not cb.interrompido
    assert sorted(T._checkpoints_em(p)) == [105, 210, 245, 280, 315]
    assert [x["passo"] for x in T.curva_de_validacao(hist, 105)] == [105, 210, 315]


def test_passo_de_checkpoint_que_cai_no_fim_da_epoca_salva_uma_vez_depois_de_avaliar(T, tmp_path):
    _, _, _, salvos = simular(T, tmp_path / "ck", ppe=70)
    assert salvos == [35, 70, 105, 140, 175, 210]
    h = json.loads((tmp_path / "ck" / "checkpoint-70" / "trainer_state.json").read_text())["log_history"]
    assert any("eval_sintese_loss" in x for x in h)


def test_prazo_para_no_passo_salva_e_nao_avalia_no_meio_da_epoca(T, tmp_path):
    p = tmp_path / "ck"
    cb, st, hist, salvos = simular(T, p, ppe=105, prazo=150)
    assert cb.interrompido and st.global_step == 150 and salvos[-1] == 150
    assert [h["step"] for h in hist] == [105]
    assert {105, 150} <= set(T._checkpoints_em(p))


def test_prazo_no_fim_da_epoca_avalia_e_no_ultimo_passo_termina(T, tmp_path):
    cb, st, hist, salvos = simular(T, tmp_path / "a", ppe=105, prazo=105)
    assert cb.interrompido and st.global_step == 105 and [h["step"] for h in hist] == [105] and salvos[-1] == 105
    cb, st, _, _ = simular(T, tmp_path / "b", ppe=10, prazo=30)
    assert not cb.interrompido and st.global_step == 30


def test_callback_recusa_total_de_passos_inesperado(T, tmp_path):
    cb = T.fabricar_controle(object, 10, 1e9, tmp_path)
    with pytest.raises(SystemExit, match="passos"):
        cb.on_train_begin(None, SimpleNamespace(max_steps=31), None)


# ---------------------------------------------------------------- retomada

def _anexo(T, tmp_path, ppe=10, prazo=25):
    """A saída de uma parte 1 cortada, como o Kaggle a anexa."""
    p = tmp_path / "input" / "notebooks" / "u" / "k" / "treino_r2" / "checkpoints"
    p.mkdir(parents=True)
    _, _, hist, _ = simular(T, p, ppe=ppe, prazo=prazo)
    (p / "identidade.json").write_text(json.dumps(T.identidade()))
    (p / "ordem.jsonl").write_text("".join(json.dumps({"passo": s, "exemplo": f"{s // ppe}-{s}"}) + "\n"
                                           for s in range(28)) + '{"passo": 2')
    return p, hist


def test_retoma_do_maior_passo_e_traz_as_epocas_e_a_curva(T, tmp_path, monkeypatch):
    monkeypatch.setattr(T, "PASSOS_CHECKPOINT", 4)
    _, antes = _anexo(T, tmp_path)
    r = T.preparar_retomada(10)
    assert r["passo"] == 25 and r["retomado_de"] == str(T.CHECKPOINTS / "checkpoint-25")
    assert sorted(T._checkpoints_em(T.CHECKPOINTS)) == [10, 20, 25]
    ordem = [json.loads(l)["passo"] for l in (T.CHECKPOINTS / "ordem.jsonl").read_text().splitlines()]
    assert ordem == list(range(25))                          # o que veio depois do checkpoint será refeito
    hist = json.loads((T.CHECKPOINTS / "checkpoint-25" / "trainer_state.json").read_text())["log_history"]
    _, st, hist, _ = simular(T, T.CHECKPOINTS, ppe=10, desde=25, historico=hist)
    assert [x["epoca"] for x in T.curva_de_validacao(hist, 10)] == [1, 2, 3] and st.global_step == 30
    assert {10, 20, 30} <= set(T._checkpoints_em(T.CHECKPOINTS))


def test_retomada_ignora_checkpoint_quebrado(T, tmp_path):
    p, _ = _anexo(T, tmp_path)
    (p / "checkpoint-25" / "trainer_state.json").write_text('{"global_')
    r = T.preparar_retomada(10)
    assert r["passo"] == 20 and len(r["quebrados"]) == 1


def test_retomada_so_de_epoca(T, tmp_path):
    _anexo(T, tmp_path)
    T.preparar_retomada(10)
    assert T.preparar_retomada(10, so_epoca=True)["passo"] == 20
    assert sorted(T._checkpoints_em(T.CHECKPOINTS)) == [10, 20]


def test_sem_nada_anexado_comeca_do_zero(T):
    r = T.preparar_retomada(10)
    assert r["retomado_de"] is None and (T.CHECKPOINTS / "identidade.json").exists()


def test_retomada_recusa_outro_treino_anexo_sem_identidade_e_epoca_faltando(T, tmp_path):
    p, _ = _anexo(T, tmp_path)
    shutil.rmtree(p / "checkpoint-10")
    with pytest.raises(SystemExit, match="faltam"):
        T.preparar_retomada(10)
    (p / "identidade.json").write_text(json.dumps({**T.identidade(), "dataset_sha256": "b" * 64}))
    with pytest.raises(SystemExit, match="outro treino"):
        T.preparar_retomada(10)
    (p / "identidade.json").unlink()
    with pytest.raises(SystemExit, match="sem identidade"):
        T.preparar_retomada(10)


def test_ordem_acusa_repeticao_na_epoca_e_prova_a_cobertura(T, tmp_path):
    arq = tmp_path / "ordem.jsonl"
    o = T.Ordem(arq, 2)
    for passo in range(6):
        for k in (0, 1):
            o.registrar(passo, f"ex{(passo % 2) * 2 + k}")
    assert o.resumo(4) == {"exemplos_por_epoca": {1: 4, 2: 4, 3: 4}, "completa": True}
    assert T.Ordem(arq, 2).resumo(4)["completa"]             # sobrevive à retomada
    with pytest.raises(T.OrdemErrada):
        o.registrar(5, "ex0")


# ---------------------------------------------------------------- orquestrador

def _orquestrar(T, monkeypatch, tentativas, decorrido=0.0):
    """`tentativas`: (rc, estado, passo de onde partiu, checkpoints que deixa). N_TREINO 40: 10 passos por época."""
    args, fila, real = [], list(tentativas), T.time.time
    relogio = [0.0]
    monkeypatch.setattr(T.time, "time", lambda: real() + relogio[0])

    def rodar(cmd, **kw):
        args.append(cmd)
        assert 0 < kw["timeout"] <= 11 * 3600
        assert not (T.SAIDA / "log.json").exists()           # o log velho não se passa pelo desta tentativa
        rc, estado, partiu, cks = fila.pop(0)
        relogio[0] += decorrido
        for s in cks:
            fazer_checkpoint(T, T.CHECKPOINTS, s)
        if estado:
            T._json(T.SAIDA / "log.json", {"estado": estado, "erro": "E" if estado == "erro" else None,
                                           "retomada": None if partiu is None else {"passo": partiu}})
        if rc == "timeout":
            raise T.subprocess.TimeoutExpired(cmd, 1, output=b"fim")
        return SimpleNamespace(returncode=rc, stdout="", stderr="")
    monkeypatch.setattr(T, "_rodar", rodar)
    monkeypatch.setattr(T, "instalar", lambda: {"rc": 0})
    monkeypatch.setattr(T, "conferir_dataset", lambda: ([], {}, {}))
    T.orquestrar()
    return args, json.loads((T.RAIZ_SAIDA / "resumo.json").read_text())


@pytest.mark.parametrize("rc, estado", [(0, "incompleto, retomar"), ("timeout", "incompleto, retomar"), (1, "erro"),
                                        (0, "completo")])
def test_orquestrador_termina_sem_erro_e_diz_o_estado(T, monkeypatch, rc, estado):
    cks = [] if rc == 1 else [10]
    args, r = _orquestrar(T, monkeypatch, [(rc, estado, 0, cks)])
    assert len(args) == 1 and r["rc"] == rc and r["estado"] == estado


def test_ordem_errada_refaz_uma_vez_a_partir_da_epoca(T, monkeypatch):
    args, r = _orquestrar(T, monkeypatch, [(T.RC_ORDEM, "erro", 15, []), (0, "completo", 10, [20, 30])])
    assert "--so-epoca" not in args[0] and "--so-epoca" in args[1] and r["rc"] == 0
    args, r = _orquestrar(T, monkeypatch, [(T.RC_ORDEM, "erro", 15, []), (T.RC_ORDEM, "erro", 10, [20])])
    assert len(args) == 2 and r["tentativas"][-1]["decisao"] == "encerrar"


def test_falha_com_checkpoint_novo_refaz_e_registra(T, monkeypatch):
    args, r = _orquestrar(T, monkeypatch, [(1, "erro", 0, [7]), (0, "completo", 7, [10, 20, 30])])
    assert len(args) == 2 and r["rc"] == 0 and r["estado"] == "completo"
    t = r["tentativas"][0]
    assert (t["rc"], t["erro"], t["partiu_do_passo"], t["checkpoint_novo"], t["decisao"]) == \
        (1, "E", 0, 7, "refazer do passo 7")


def test_falha_refaz_no_maximo_duas_vezes(T, monkeypatch):
    args, r = _orquestrar(T, monkeypatch, [(1, "erro", 0, [7]), (-9, "incompleto, retomar", 7, [10]),
                                           (1, "erro", 10, [14]), (0, "completo", 14, [])])
    assert len(args) == 3 and r["rc"] == 1 and "já refeito 2" in r["tentativas"][-1]["decisao"]


@pytest.mark.parametrize("segunda", [(1, "erro", 7, []), (1, "erro", None, []), (-9, None, None, [])])
def test_falha_sem_checkpoint_novo_encerra(T, monkeypatch, segunda):
    args, r = _orquestrar(T, monkeypatch, [(1, "erro", 0, [7]), segunda])
    assert len(args) == 2 and "sem checkpoint novo" in r["tentativas"][-1]["decisao"]


def test_falha_com_checkpoint_novo_quebrado_nao_conta(T, monkeypatch):
    monkeypatch.setattr(T, "ARQUIVOS_CHECKPOINT", (*T.ARQUIVOS_CHECKPOINT, "falta.pt"))
    fazer = globals()["fazer_checkpoint"]

    def sem_um(T_, pasta, passo, hist=()):
        ck = fazer(T_, pasta, passo, hist)
        (ck / "falta.pt").unlink()
        return ck
    monkeypatch.setitem(globals(), "fazer_checkpoint", sem_um)
    args, r = _orquestrar(T, monkeypatch, [(1, "erro", 0, [7])])
    assert len(args) == 1 and "sem checkpoint novo" in r["tentativas"][0]["decisao"]


def test_falha_sem_tempo_encerra(T, monkeypatch):
    args, r = _orquestrar(T, monkeypatch, [(1, "erro", 0, [7])],
                          decorrido=T.LIMITE_INTERNO_S - T.MIN_PARA_REFAZER_S + 5)
    assert len(args) == 1 and r["tentativas"][0]["decisao"] == "encerrar: sem tempo"


def test_depois_da_ordem_errada_so_checkpoint_de_epoca_conta(T, monkeypatch):
    args, r = _orquestrar(T, monkeypatch, [(T.RC_ORDEM, "erro", 15, []), (1, "erro", 10, [17])])
    assert len(args) == 2 and "sem checkpoint novo" in r["tentativas"][-1]["decisao"]


# ---------------------------------------------------------------- avaliação antes do treino

class TorchFalso:
    """O mínimo de estado aleatório do torch."""
    def __init__(self):
        self.cpu, self.gpu = 1, [2]
        self.cuda = SimpleNamespace(get_rng_state_all=lambda: list(self.gpu),
                                    set_rng_state_all=lambda e: setattr(self, "gpu", list(e)))

    def get_rng_state(self):
        return self.cpu

    def set_rng_state(self, e):
        self.cpu = e


def _np_falso():
    import random
    r = random.Random(0)
    return SimpleNamespace(random=SimpleNamespace(get_state=r.getstate, set_state=r.setstate, sortear=r.random))


@pytest.mark.parametrize("falha", [False, True])
def test_avaliacao_inicial_repoe_o_estado_aleatorio(T, falha):
    import random
    torch, np = TorchFalso(), _np_falso()
    antes = (random.getstate(), np.random.get_state(), torch.cpu, list(torch.gpu))

    def evaluate():
        random.random(), np.random.sortear()
        torch.cpu, torch.gpu = 9, [9]
        if falha:
            raise RuntimeError("avaliação quebrou")
        return {"eval_sintese_loss": 1.5, "eval_condicoes_loss": 2.5, "eval_runtime": 3.0}
    tr = SimpleNamespace(evaluate=evaluate)
    chaves = [T.PERDA_QUE_DECIDE, T.PERDA_REGISTRADA]
    if falha:
        with pytest.raises(RuntimeError):
            T.avaliar_antes(tr, chaves, torch, np)
    else:
        assert T.avaliar_antes(tr, chaves, torch, np) == {"eval_sintese_loss": 1.5, "eval_condicoes_loss": 2.5}
    assert (random.getstate(), np.random.get_state(), torch.cpu, torch.gpu) == antes


@pytest.mark.parametrize("m", [{"eval_sintese_loss": 1.0}, {"eval_sintese_loss": 1.0, "eval_condicoes_loss": float("nan")}])
def test_avaliacao_inicial_aborta_sem_perda_valida(T, m):
    with pytest.raises(SystemExit, match="eval_condicoes_loss"):
        T.avaliar_antes(SimpleNamespace(evaluate=lambda: m), [T.PERDA_QUE_DECIDE, T.PERDA_REGISTRADA],
                        TorchFalso(), _np_falso())


def test_perda_inicial_nunca_entra_na_curva(T):
    h = [{"step": 0, "epoch": 0, "eval_sintese_loss": 0.01}] + _hist([0.57, 0.54, 0.55], [1, 1, 1])
    assert [x["epoca"] for x in T.curva_de_validacao(h, 10)] == [1, 2, 3]


def test_avaliacao_inicial_vem_antes_do_treino_e_so_na_partida_do_zero():
    f = next(no for no in ast.parse(R2.read_text(encoding="utf-8")).body if getattr(no, "name", "") == "treinar")
    se = next(no for no in ast.walk(f) if isinstance(no, ast.If) and "avaliar_antes" in ast.unparse(no.body))
    assert ast.unparse(se.test) == "not reg['retomada']['passo']"
    treino = next(no for no in ast.walk(f) if isinstance(no, ast.Call) and ast.unparse(no.func) == "tr.train")
    assert se.end_lineno < treino.lineno


def test_prazo_interno_cabe_no_corte_e_o_corte_no_limite_do_kaggle(T):
    assert T.LIMITE_INTERNO_S + 20 * 60 <= T.LIMITE_DURO_S < 12 * 3600


# ---------------------------------------------------------------- preparo do push

def dataset_falso(pasta, n=(6, 2)):
    pasta.mkdir()
    linhas = [{"id": f"{c}{i}", "conjunto": c, "slug": c, "tarefa": "sintese"}
              for c, k in zip(("treino", "validacao"), n) for i in range(k)]
    (pasta / "treino.jsonl").write_text("".join(json.dumps(l) + "\n" for l in linhas))
    (pasta / "tensores_base.json").write_text("{}")
    sha = PP.sha256(pasta / "treino.jsonl")
    (pasta / "treino.sha256").write_text(f"{sha}  treino.jsonl\n")
    (pasta / "meta.json").write_text(json.dumps({
        "treino_sha256": sha, "n_treino": n[0], "n_validacao": n[1],
        "filmes": {"treino": ["treino"], "validacao": ["validacao"], "proibidos": ["reservado"]},
        "base": {"tensores_sha256": PP.sha256(pasta / "tensores_base.json")}}))
    (pasta / "dataset-metadata.json").write_text(json.dumps({"id": "USUARIO/espectro24-finetune-treino-r2-dados"}))
    return sha


def log_completo(sha):
    log = json.loads(LOG_R1.read_text(encoding="utf-8"))
    t, q = R2.read_text(encoding="utf-8"), (QUANT / "exportar_quant.py").read_text(encoding="utf-8")
    return {"estado": "completo", "modelo": PP.NOME, "dataset": {"sha256_lido": sha},
            "hiperparametros": json.loads(json.dumps(PP._hiper(t))), "projecoes": PP.constante(t, "PROJECOES"),
            "pacotes": PP.constante(t, "PACOTES_FIXOS"), "repo_confirmado": log["repo_confirmado"],
            "reavaliacao": {"confere": True}, "ordem": {"completa": True},
            "llama_cpp_da_base": PP.constante(q, "LLAMA_CPP_COMMIT"),
            "adaptador": [{"nome": n, "sha256": ("c" * 64 if n == "adapter_model.safetensors" else s)}
                          for n, s in ADAPTADOR_R1.items()]}


@pytest.fixture
def ds(tmp_path):
    return tmp_path / "ds", dataset_falso(tmp_path / "ds")


def _versionados():
    return {p: p.read_bytes() for d in (KG / "kernel_treino_r2", QUANT) for p in d.glob("*.*")}


def test_preparar_treino_preenche_sem_tocar_no_versionado(ds, tmp_path, monkeypatch):
    antes, out = _versionados(), tmp_path / "push"
    PP.main(["treino", "--dataset", str(ds[0]), "--saida", str(out)])
    t = (out / "treino.py").read_text(encoding="utf-8")
    assert [PP.constante(t, n) for n in ("DATASET_SHA256", "N_TREINO", "N_VALIDACAO")] == [ds[1], 6, 2]
    m = json.loads((out / "kernel-metadata.json").read_text())
    assert m["id"] == "pedrocollet1/espectro24-finetune-treino-r2-qwen3" and m["kernel_sources"] == []
    assert m["dataset_sources"] == ["pedrocollet1/espectro24-finetune-treino-r2-dados"] and m["is_private"]
    assert _versionados() == antes
    # o kernel gerado aceita este dataset e recusa outro
    mod = carregar(out / "treino.py")
    mod.ENTRADA_KAGGLE = str(ds[0].parent / "ds")
    assert mod.conferir_dataset()[2]["n"] == {"treino": 6, "validacao": 2}
    with (ds[0] / "treino.jsonl").open("a") as f:
        f.write("\n")
    with pytest.raises(SystemExit, match="não é o do meta"):
        mod.conferir_dataset()


def test_preparar_treino_recusa_dataset_que_nao_bate(ds, tmp_path):
    meta = json.loads((ds[0] / "meta.json").read_text())
    (ds[0] / "meta.json").write_text(json.dumps({**meta, "n_treino": 7}))
    with pytest.raises(SystemExit, match="contagens"):
        PP.main(["treino", "--dataset", str(ds[0]), "--saida", str(tmp_path / "x")])


def test_kernel_recusa_filme_proibido_ou_nos_dois_conjuntos(ds, tmp_path):
    PP.main(["treino", "--dataset", str(ds[0]), "--saida", str(tmp_path / "push")])
    mod = carregar(tmp_path / "push" / "treino.py")
    mod.ENTRADA_KAGGLE = str(ds[0])
    meta = json.loads((ds[0] / "meta.json").read_text())
    for filmes in ({**meta["filmes"], "proibidos": ["treino"]}, {**meta["filmes"], "validacao": ["treino"]}):
        (ds[0] / "meta.json").write_text(json.dumps({**meta, "filmes": filmes}))
        with pytest.raises(SystemExit, match="proibido"):
            mod.conferir_dataset()


def test_preparar_continuacao_anexa_a_parte_anterior_em_outro_kernel(ds, tmp_path):
    log = tmp_path / "log.json"
    log.write_text(json.dumps({**log_completo(ds[1]), "estado": "incompleto, retomar"}))
    base = ["treino", "--dataset", str(ds[0])]
    PP.main([*base, "--saida", str(tmp_path / "p2"), "--parte", "2", "--continuar-de", str(log)])
    m = json.loads((tmp_path / "p2" / "kernel-metadata.json").read_text())
    assert m["id"].endswith("-r2-qwen3-p2") and m["kernel_sources"] == ["pedrocollet1/espectro24-finetune-treino-r2-qwen3"]
    assert m["title"].replace(" ", "-") == m["id"].split("/")[1]
    with pytest.raises(SystemExit, match="pede os dois"):
        PP.main([*base, "--saida", str(tmp_path / "x"), "--parte", "2"])
    log.write_text(json.dumps(log_completo(ds[1])))
    with pytest.raises(SystemExit, match="completo"):
        PP.main([*base, "--saida", str(tmp_path / "y"), "--parte", "2", "--continuar-de", str(log)])
    log.write_text(json.dumps({**log_completo("d" * 64), "estado": "incompleto, retomar"}))
    with pytest.raises(SystemExit, match="outro dataset"):
        PP.main([*base, "--saida", str(tmp_path / "z"), "--parte", "2", "--continuar-de", str(log)])


def test_preparar_exportar_gera_o_kernel_do_adaptador_r2(ds, tmp_path):
    antes, log = _versionados(), tmp_path / "log.json"
    log.write_text(json.dumps(log_completo(ds[1])))
    out = tmp_path / "exp"
    PP.main(["exportar", "--dataset", str(ds[0]), "--log", str(log), "--saida", str(out)])
    t, v = ((p / "exportar_quant.py").read_text(encoding="utf-8") for p in (out, QUANT))
    assert PP.constante(t, "NOME") == "qwen3-8b-treinado-r2"
    assert PP.constante(t, "ADAPTADOR_SHA256")["adapter_model.safetensors"] == "c" * 64
    assert set(PP.constante(t, "ADAPTADOR_SHA256")) == set(PP.constante(v, "ADAPTADOR_SHA256"))
    assert PP.constante(t, "GGUF_Q4_RODADA1") is None
    m = json.loads((out / "kernel-metadata.json").read_text())
    assert m["kernel_sources"] == ["pedrocollet1/espectro24-finetune-treino-r2-qwen3"]
    assert m["id"] == "pedrocollet1/espectro24-finetune-quant-r2-qwen3"
    assert _versionados() == antes
    # fora as três constantes e a mensagem, o código é o versionado
    for nome in ("NOME", "ADAPTADOR_SHA256", "GGUF_Q4_RODADA1"):
        t, v = PP.trocar(t, nome, 0), PP.trocar(v, nome, 0)
    assert t == v.replace("não é o da rodada 1", "não é o do log do treino r2")


@pytest.mark.parametrize("muda, erro", [
    ({"estado": "incompleto, retomar"}, "estado"), ({"reavaliacao": {"confere": False}}, "reavaliação"),
    ({"ordem": {"completa": False}}, "cada época"), ({"modelo": "qwen3-8b-treinado"}, "modelo"),
    ({"dataset": {"sha256_lido": "d" * 64}}, "dataset"), ({"hiperparametros": {"r": 32}}, "hiperparâmetros"),
    ({"projecoes": ["q_proj"]}, "projeções"), ({"repo_confirmado": {"id": "x", "sha": "y"}}, "revisão"),
    ({"llama_cpp_da_base": "x"}, "llama.cpp"), ({"adaptador": []}, "sem sha256"),
    ({"adaptador": [{"nome": n, "sha256": s} for n, s in ADAPTADOR_R1.items()]}, "rodada 1")])
def test_exportar_recusa_log_que_nao_bate(ds, tmp_path, muda, erro):
    log = tmp_path / "log.json"
    log.write_text(json.dumps({**log_completo(ds[1]), **muda}))
    with pytest.raises(SystemExit, match=erro):
        PP.main(["exportar", "--dataset", str(ds[0]), "--log", str(log), "--saida", str(tmp_path / "e")])


def test_saida_nunca_e_a_pasta_versionada(ds):
    with pytest.raises(SystemExit, match="versionados"):
        PP.main(["treino", "--dataset", str(ds[0]), "--saida", str(KG / "kernel_treino_r2")])
