"""Rodada 2, Fase 0 — testes baratos (quantização e prompt): o que dá para conferir sem GPU nem Ollama."""
import ast
import hashlib
import json
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "scripts" / "finetune"))

import rodada2_testes as T  # noqa: E402

KQ = RAIZ / "scripts" / "finetune" / "kaggle" / "kernel_quant"
KT = RAIZ / "scripts" / "finetune" / "kaggle" / "kernel_treino"
LOG_R1 = RAIZ / "finetune" / "kaggle" / "treino_saida_qwen3" / "treino" / "qwen3-8b-treinado__12288" / "log.json"


def _bloco(p: Path) -> str:
    t = p.read_text(encoding="utf-8")
    return t[t.index("# >>> llama.cpp fixo"):t.index("# <<< llama.cpp fixo")]


def _const(nome: str, arq: Path = KQ / "exportar_quant.py"):
    for no in ast.parse(arq.read_text(encoding="utf-8")).body:
        if isinstance(no, ast.Assign) and any(getattr(t, "id", None) == nome for t in no.targets):
            return ast.literal_eval(no.value)
    raise KeyError(nome)


def test_bloco_llama_cpp_identico_ao_do_treino():
    assert _bloco(KQ / "exportar_quant.py") == _bloco(KT / "treino.py")


def test_mesmo_caminho_do_treino():
    for nome in ("REPO", "REVISAO", "PACOTES_FIXOS", "PROJECOES", "SEQ"):
        assert _const(nome) == _const(nome, KT / "treino.py")
    t = (KT / "treino.py").read_text(encoding="utf-8")
    lora = _const("LORA")
    assert f'"seed": {lora["seed"]}, "r": {lora["r"]}, "lora_alpha": {lora["lora_alpha"]}, ' \
           f'"lora_dropout": {lora["lora_dropout"]},' in t


def test_adaptador_e_q4_sao_os_da_rodada1():
    log = json.loads(LOG_R1.read_text(encoding="utf-8"))
    do_log = {a["nome"]: a["sha256"] for a in log["adaptador"]}
    esperado = _const("ADAPTADOR_SHA256")
    assert esperado == {k: do_log[k] for k in esperado}
    q4 = [g["sha256"] for g in log["gguf_arquivos"] if g["nome"].endswith(".gguf")]
    assert q4 == [_const("GGUF_Q4_RODADA1")] == [T.GGUF_Q4_RODADA1]
    assert log["escolhida"]["passo"] == 70


def test_kernel_anexa_a_saida_do_treino_e_nao_copia_o_q4():
    meta = json.loads((KQ / "kernel-metadata.json").read_text(encoding="utf-8"))
    assert meta["kernel_sources"] == ["USUARIO/espectro24-finetune-treino-qwen3"]
    assert meta["machine_shape"] == "NvidiaTeslaT4"
    assert _const("COPIAR") == {"q6_k", "q8_0"}
    assert _const("QUANTS") == ["q4_k_m", "q6_k", "q8_0"]


def test_system_do_treino_unico_por_bucket_e_diferente_do_atual():
    sis = T.sistemas_do_treino()
    assert sorted(sis) == sorted(T.BUCKETS)
    plano = json.loads(T.ARQ_PLANO.read_text(encoding="utf-8"))
    for b, s in sis.items():
        assert hashlib.sha256(s.encode()).hexdigest() == plano["sistemas_sha256"]["treino"][b]
        assert plano["sistemas_sha256"]["treino"][b] != plano["sistemas_sha256"]["atual"][b]
        assert "NÃO PODE" in plano["sistemas"]["atual"][b] and "NÃO PODE" not in s


def test_plano_so_tem_dev_e_nenhum_reservado():
    plano = json.loads(T.ARQ_PLANO.read_text(encoding="utf-8"))
    reserva = json.loads(T.ARQ_RESERVA.read_text(encoding="utf-8"))
    slugs = {p["slug"] for p in plano["pares"]}
    assert slugs == set(reserva["dev"]) == set(plano["dev"])
    assert not slugs & set(reserva["reservados"])
    assert len(plano["pares"]) == 30
    for p in plano["pares"]:
        arq = T.DIR_ENTRADA / f"{p['slug']}__{p['bucket']}.json"
        assert hashlib.sha256(arq.read_bytes()).hexdigest() == p["entrada_sha256"]


def test_recusa_reservado_e_fora_do_dev():
    reserva = json.loads(T.ARQ_RESERVA.read_text(encoding="utf-8"))
    with pytest.raises(SystemExit):
        T.recusar_fora_do_dev([reserva["reservados"][0]], reserva)
    with pytest.raises(SystemExit):
        T.recusar_fora_do_dev(["12-angry-men"], reserva)
    T.recusar_fora_do_dev(reserva["dev"][:2], reserva)


def test_modelfile_so_troca_o_from(tmp_path):
    g = tmp_path / "Qwen3-8B.Q6_K.gguf"
    g.write_bytes(b"")
    novo = T.modelfile_para(g).splitlines()
    velho = T.MODELFILE_RODADA1.read_text(encoding="utf-8").splitlines()
    dif = [(a, b) for a, b in zip(velho, novo) if a != b]
    assert len(novo) == len(velho) and dif == [("FROM Qwen3-8B.Q4_K_M.gguf", f"FROM {g.resolve()}")]


def test_revisor_exige_aval():
    with pytest.raises(SystemExit, match="aval"):
        T.cmd_revisor(type("A", (), {"aval_do_dono": False, "main": "."})())


def test_teto_do_revisor_e_o_do_aval():
    assert T.TETO_REVISOR_USD == "0.05"


def test_plano_continua_valido_com_a_reserva_v2():
    plano = json.loads(T.ARQ_PLANO.read_text(encoding="utf-8"))
    reserva = json.loads(T.ARQ_RESERVA.read_text(encoding="utf-8"))
    assert reserva["versao"] == 2 and sorted(reserva["dev"]) == sorted(plano["dev"])
    T.recusar_fora_do_dev({p["slug"] for p in plano["pares"]}, reserva)
