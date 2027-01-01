"""Rodada 2 — ÚNICA porta para chamada paga: Featherless, um modelo só (decisões do dono, 2026-12-30).

- A API oficial da DeepSeek está excluída. `preparar` tira do processo toda chave que não seja do Featherless,
  e `so_featherless_na_rede` recusa qualquer outro host.
- Todo alvo, par e lado API sai do MESMO id (`MODELO`). `conferir_catalogo` PARA se ele sair do catálogo ou mudar
  de preço; `chamar` PARA se a resposta vier de outro id.
- Teto da Fase 1: US$ 3,00, num livro-caixa só (`execucoes/rodada2-fase1/`, fora do git), que reserva o pior caso.
"""
from __future__ import annotations

import collections
import json
import os
import socket
from decimal import Decimal
from pathlib import Path
from urllib.parse import urlparse

RAIZ = Path(__file__).resolve().parents[2]
MODELO = "deepseek-ai/DeepSeek-V4.1-Flash-1017"
HOST = "api.featherless.ai"
TETO_USD = "3.00"
SESSAO = RAIZ / "execucoes" / "rodada2-fase1"


class Pare(SystemExit):
    pass


def _de_featherless(nome: str) -> bool:
    return nome.startswith("FEATHERLESS_")


def limpar_ambiente(ambiente, valores: dict) -> None:
    """Só a chave e a URL do Featherless ficam; qualquer outra chave de API sai do processo."""
    for k in [k for k in ambiente if "API_KEY" in k and not _de_featherless(k)]:
        del ambiente[k]
    for k in ("FEATHERLESS_API_KEY", "FEATHERLESS_BASE_URL"):
        if valores.get(k):
            ambiente[k] = valores[k]
    if not ambiente.get("FEATHERLESS_API_KEY"):
        raise Pare("FEATHERLESS_API_KEY ausente")
    host = urlparse(ambiente.get("FEATHERLESS_BASE_URL") or f"https://{HOST}/v1").hostname
    if host != HOST:
        raise Pare(f"FEATHERLESS_BASE_URL aponta para {host}, não para {HOST}")


def so_featherless_na_rede() -> None:
    original = getattr(socket.getaddrinfo, "_original", socket.getaddrinfo)

    def getaddrinfo(host, *a, **k):
        nome = host.decode() if isinstance(host, bytes) else host
        if nome != HOST:
            raise OSError(f"rodada 2: host recusado: {nome}")
        return original(host, *a, **k)
    getaddrinfo._original = original
    socket.getaddrinfo = getaddrinfo


def conta(endpoint: str) -> dict:
    import requests
    r = requests.get(f"https://{HOST}/{endpoint}", timeout=60,
                     headers={"Authorization": "Bearer " + os.environ["FEATHERLESS_API_KEY"]})
    r.raise_for_status()
    return r.json()


def conferir_catalogo(catalogo: list[dict], precos: dict) -> dict:
    achados = [m for m in catalogo if m.get("id") == MODELO]
    if len(achados) != 1:
        raise Pare(f"PARE: {MODELO} não está no catálogo do Featherless")
    m = achados[0]
    p = precos[MODELO]
    atual = {k: str(m["pricing"][k]) for k in ("prompt", "completion")}
    if any(Decimal(atual[k]) != Decimal(p[k]) for k in atual):
        raise Pare(f"PARE: o preço de {MODELO} mudou: {atual}, tabela {p}")
    return {"id": m["id"], "created": m.get("created"), "model_class": m.get("model_class"),
            "preco_usd_por_token": atual, "concurrency_cost": m.get("concurrency_cost")}


def preparar(env_do_main: Path) -> dict:
    """Ambiente, rede, catálogo e livro-caixa. Devolve o registro (sem chave) da conferência."""
    from dotenv import dotenv_values
    limpar_ambiente(os.environ, dict(dotenv_values(env_do_main)))
    so_featherless_na_rede()
    from espectro24.preco import FEATHERLESS_PRECOS
    modelo = conferir_catalogo(conta("v1/models")["data"], FEATHERLESS_PRECOS)
    SESSAO.mkdir(parents=True, exist_ok=True)
    plano, saldo = conta("v1/plan"), conta("credits/balance")
    for nome, d in (("plano.json", plano), ("saldo_inicial.json", saldo)):
        if not (SESSAO / nome).exists():
            (SESSAO / nome).write_text(json.dumps(d, indent=1) + "\n", encoding="utf-8")
    os.environ.update(FEATHERLESS_SESSION_DIR=str(SESSAO), FEATHERLESS_TETO_USD=TETO_USD, FEATHERLESS_ETAPA="1")
    for k in ("FEATHERLESS_PRAZO_UTC", "FEATHERLESS_CONCURRENCY_UNITS"):
        os.environ.pop(k, None)
    return {"modelo": modelo, "plano_nome_na_api": plano.get("name"), "saldo_usd": saldo.get("balance_usd")}


def conferir_modelo_efetivo(efetivo: str | None) -> str:
    if efetivo != MODELO:
        raise Pare(f"PARE: a resposta veio de {efetivo!r}, não de {MODELO}")
    return efetivo


def chamar(system: str, user: str, *, estagio: str, slug: str, bucket: str | None = None) -> dict:
    """Uma chamada, com os parâmetros da produção. O id que o servidor declara volta em `modelo_efetivo`."""
    from espectro24 import featherless as F
    from espectro24.config import LLM_MAX_TOKENS
    r = F.resposta(system, user, MODELO, max_tokens=LLM_MAX_TOKENS, json_mode=True,
                   estagio=estagio, slug=slug, bucket=bucket)
    return {"texto": r.choices[0].message.content or "", "modelo_pedido": MODELO,
            "modelo_efetivo": conferir_modelo_efetivo(getattr(r, "model", None)),
            "finish_reason": r.choices[0].finish_reason,
            "uso": {"prompt_tokens": r.usage.prompt_tokens, "completion_tokens": r.usage.completion_tokens}}


N_TEMAS = 6


def motivo_quebrada(dados) -> str | None:
    """Regra aprovada pelo dono (2026-12-31): menos de 6 temas, ou campo de texto que não é texto (ausente e vazio
    contam). Mais de 6 temas passa: a produção já corta."""
    if not isinstance(dados, dict):
        return "não é um objeto"
    temas = dados.get("temas")
    if not isinstance(temas, list) or len(temas) < N_TEMAS:
        return f"menos de {N_TEMAS} temas"
    if not all(isinstance(t, dict) for t in temas):
        return "tema que não é objeto"

    def texto(v) -> bool:
        return isinstance(v, str) and bool(v.strip())
    if not all(texto(t.get(k)) for t in temas for k in ("tema", "exemplo_parafraseado")):
        return "campo de tema que não é texto"
    return None if texto(dados.get("observacao_geral")) else "observacao_geral que não é texto"


def cliente_conferido(fazer, registro: list):
    """`client_call` para `synthesize_bucket`. Resposta quebrada é refeita UMA vez; se repetir, levanta `LLMError`:
    na chamada principal o bucket fica sem saída (nunca vira alvo), na chamada extra da guarda vale o texto anterior.
    JSON que não parseia segue para a retentativa da produção. Tudo fica em `registro`, com o motivo da recusa."""
    from espectro24 import synthesize as S

    def call(system, user, _modelo):
        for _ in range(2):
            r = fazer(system, user)
            try:
                motivo = motivo_quebrada(S._parse_llm_json(r["texto"]))
            except ValueError:
                motivo = None
            registro.append({**r, "recusada": motivo})
            if motivo is None:
                return r["texto"]
        raise S.LLMError(f"resposta quebrada duas vezes: {motivo}")
    return call


def custo_por_estagio(uso_jsonl: Path | None = None) -> dict:
    out: dict = collections.defaultdict(lambda: {"chamadas": 0, "custo_usd": 0.0, "sem_custo": 0})
    arq = uso_jsonl or SESSAO / "uso.jsonl"
    for l in arq.read_text(encoding="utf-8").splitlines() if arq.exists() else []:
        r = json.loads(l)
        e = out[r["estagio"]]
        e["chamadas"] += 1
        if r.get("custo_usd") is None:
            e["sem_custo"] += 1
        else:
            e["custo_usd"] = round(e["custo_usd"] + r["custo_usd"], 9)
    return dict(out)
