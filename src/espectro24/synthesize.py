"""[D] Síntese temática por bucket via LLM (SPEC §D).

Prompt fixo reproduz §D LITERALMENTE e é BYTE-IDÊNTICO entre providers — só o
transporte (client_call) muda. v1.1.2: o prompt passou a ser PARAMETRIZADO
POR BUCKET (preâmbulo de papel com nome + intervalo de notas), não mais uma
string única — a parametrização é por bucket, nunca por modelo/provider.

Contrato formal do cliente injetável (v1.1.1):
    client_call(system: str, user: str, model: str) -> str
Qualquer implementação (Anthropic, Gemini, mock de teste) deve respeitar essa
assinatura. `synthesize_bucket` faz parsing defensivo (strip de fences,
try/except) com 1 retentativa sobre o texto devolvido, independente do
provider.

v1.1.2 — motivação das validações pós-parsing (ver `resultado/comparacao/
COMPARACAO.md`): rodando o MESMO prompt sobre o MESMO corpus, o flash-lite (a)
gerou uma `observacao_geral` do bucket NEGATIVAS dizendo "a maioria dos
críticos considera o filme um fracasso" — generalizando um recorte filtrado
por construção (só as notas baixas) para a opinião geral do filme; e o
2.5-flash (b) usou frases entre aspas em `exemplo_parafraseado`, violando a
regra de paráfrase (citação literal, ainda que traduzida). O preâmbulo de
papel ataca (a) na raiz (o modelo agora sabe que só vê um recorte enviesado);
as validações pós-parsing abaixo são rede de segurança/telemetria para os dois
problemas, não a defesa principal.
"""
from __future__ import annotations

import difflib
import json
import os
import random
import re
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

from .config import (
    BUCKETS,
    BUCKET_ALVO,
    CIRCUITO_ARQUIVO,
    CIRCUITO_LIMIAR_SOBRECARGAS,
    CIRCUITO_REABERTURA_S,
    CIRCUITO_SALDO_REABERTURA_S,
    DEEPSEEK_BALANCE_TIMEOUT_S,
    DEEPSEEK_BALANCE_URL,
    FALLBACK_CONTEUDO_MAX_TOKENS_JSON,
    FALLBACK_CONTEUDO_MODELO,
    FALLBACK_CONTEUDO_PROVIDER,
    LLM_MAX_TENTATIVAS,
    LLM_BACKOFF_BASE_SEGUNDOS,
    LLM_BACKOFF_INDISPONIVEL_S,
    LLM_BACKOFF_JITTER,
    LLM_PRAZO_PAREDE_S,
    LLM_RETENTATIVAS_INDISPONIVEL,
    LLM_MAX_TOKENS,
    LLM_TIMEOUT_MS,
    MAX_TEMAS,
    MODELO_POR_ESTAGIO,
    MODEL_DEFAULT,
    PROSA_MAX_TOKENS,
    PROSA_THINKING_BUDGET,
    PROVIDER_DEFAULT_MODELS,
    PROVIDER_ENV_KEYS,
    PROVIDER_POR_ESTAGIO,
    nota_para_url,
)
from . import quantificador as _q
from .guarda_quantidade import reescrever as reescrever_quantidade, tem_quantidade
from .models import BucketResult, Tema


def _intervalo_bucket(bucket_nome: str) -> str:
    """Ex.: 'negativas' -> '0.5–2.5 estrelas'."""
    niveis = BUCKETS[bucket_nome]
    lo, hi = min(niveis), max(niveis)
    return f"{nota_para_url(lo)}–{nota_para_url(hi)} estrelas"


def build_system_prompt(bucket_nome: str) -> str:
    """Monta o prompt fixo (SPEC §D). Parametrizado por BUCKET (preâmbulo de
    papel: nome + intervalo de notas) — NÃO por provider/modelo, que
    continuam recebendo texto byte-idêntico para o mesmo bucket.

    v1.1.2: preâmbulo novo antes das instruções invariantes, atacando na raiz
    o erro de enquadramento observado na comparação de modelos (ver docstring
    do módulo) — o modelo precisa saber que só está vendo um recorte
    enviesado por construção, não a recepção geral do filme.
    """
    intervalo = _intervalo_bucket(bucket_nome)
    return f"""\
Você é uma etapa de um pipeline que agrega reviews de usuários de um filme \
do Letterboxd. O pipeline separa as reviews em três faixas de nota ANTES \
desta etapa (negativas, medianas, positivas); você está recebendo \
EXCLUSIVAMENTE a faixa "{bucket_nome}" ({intervalo}) — um recorte enviesado \
POR CONSTRUÇÃO, que NÃO representa a recepção geral do filme.

Sua função é descrever o que ESTE grupo específico de reviews diz. Outros \
módulos do pipeline cuidam das outras faixas de nota; o usuário final verá \
as três análises lado a lado, cada uma rotulada com sua faixa.

Consequência explícita: é PROIBIDO generalizar para "os críticos", "a \
maioria", "o consenso" ou "a recepção do filme". A `observacao_geral` deve \
se referir sempre a ESTE grupo (ex.: "as reviews {bucket_nome} apontam...", \
"este grupo destaca..."), nunca ao filme em termos absolutos.

Instruções fixas (invariáveis):
1. Anti-spoiler: descreva as críticas em nível temático (ritmo, atuações, \
fotografia, roteiro em termos abstratos). É PROIBIDO mencionar eventos da \
trama, destinos de personagens, reviravoltas ou o final, mesmo que as reviews \
os mencionem. Régua (vale para temas e exemplos):
   - NÃO PODE: fato concreto de trama depois da premissa: evento, conteúdo de \
revelação ou reviravolta, quem morre, quem vence, o que o personagem faz no \
clímax ou no final.
   - PODE: premissa (o que uma sinopse ou trailer conta), tom, gênero, temas, \
atuações; qualificações abstratas do final ou do arco (final emocionante, o \
desfecho surpreende, há uma jornada de transformação); opinião sobre a \
abordagem do filme.
   - Teste em uma linha: a frase conta O QUE ACONTECE ou só COMO O FILME É? \
Se conta o que acontece, reescreva em termos de como o filme é.
   - Eufemismo não salva: dizer o destino sem a palavra (desfecho doloroso de \
um personagem, momento que leva às lágrimas por causa do que acontece com ele) \
é o mesmo que dizer.
   - Marcador de tempo da trama (depois, na segunda metade, no final, acaba \
por) transforma avaliação em fato de trama: não use.
   - Pista sobre identidade, papel duplo ou reviravolta também é revelação.
2. `exemplo_parafraseado` é paráfrase, NUNCA citação literal de nenhuma review.
3. Temas ordenados por `mencoes_aproximadas` decrescente; no máximo {MAX_TEMAS} \
temas por bucket; não invente temas de menção única, salvo se o bucket tiver \
menos de 5 reviews.
4. As reviews podem estar em qualquer idioma; sua saída é SEMPRE em pt-BR.
5. Responda APENAS o JSON, sem preâmbulo, sem cercas de código.
6. É PROIBIDO usar aspas (simples, duplas ou angulares) dentro de \
`exemplo_parafraseado` — nunca cite nem reproduza um trecho entre aspas, \
mesmo traduzido; reescreva sempre em terceira pessoa, com suas próprias \
palavras.
7. Reforço de idioma: TODOS os campos de texto da saída devem estar em \
pt-BR, incluindo os NOMES DOS TEMAS — nunca deixe um tema em inglês ou \
outro idioma, mesmo que a review de origem esteja nesse idioma.

Formato de saída (JSON puro):
{{
  "bucket": "<nome>",
  "temas": [
    {{
      "tema": "<curto>",
      "mencoes_aproximadas": <int>,
      "n_reviews_analisadas": <int>,
      "exemplo_parafraseado": "<paráfrase>"
    }}
  ],
  "observacao_geral": "<1-2 frases>"
}}"""


# Reforço anexado ao prompt SOMENTE na retentativa de validação (idioma
# e/ou escopo) — v1.1.2 §D.
_REFORCO_VALIDACAO = """

REFORÇO CRÍTICO — sua resposta anterior violou uma regra fixa; corrija AGORA:
- Se usou qualquer palavra/frase fora de pt-BR (inclusive nos nomes dos \
temas): reescreva TUDO em português do Brasil.
- Se a `observacao_geral` generalizou para "os críticos", "a maioria", "o \
consenso" ou "a recepção do filme": reescreva se referindo apenas a ESTE \
grupo de reviews (a faixa de nota analisada), nunca ao filme como um todo."""

# Fallback da guarda de quantidade (2026-11-23): UMA nova chamada do bucket quando, depois da
# reescrita determinística, ainda sobrou expressão de quantidade da lista congelada do M1.
_REFORCO_QUANTIDADE = """

REFORÇO — na resposta anterior, algum `exemplo_parafraseado` (ou nome de tema) usou expressão
de quantidade vaga ("muitos", "alguns", "vários", "a maioria", "poucos", "frequentemente",
"a metade", "quase todos"...). Refaça a MESMA resposta: os mesmos temas, na mesma quantidade e
na mesma ordem, o mesmo sentido, descrevendo o que os espectadores dizem SEM dizer quantos
dizem. Não introduza número nem porcentagem."""
















class LLMError(RuntimeError):
    pass


class LLMTransportError(LLMError):
    """[v1.9.24, §3[D]] Erro de TRANSPORTE do LLM que sobreviveu a
    `LLM_MAX_TENTATIVAS` retentativas dentro de `resposta()`.

    Herda de `LLMError` (não de uma classe nova e desconectada) para que um
    chamador que já trate `LLMError` — a exceção geral do adaptador —
    continue tratando esta sem precisar de um `except` adicional. Nunca é
    levantada para erro de conteúdo/autenticação/cota/parâmetro inválido:
    esses sobem imediatamente, sem retentar (ver `_erros_transporte_llm`).
    """


class LLMIndisponivel(LLMError):
    """[2026-09-14] O provider NÃO PROCESSOU a chamada — sobrecarga declarada
    no corpo, ou prazo de parede estourado. Classe própria porque o
    tratamento é outro: é estado da FILA, não da rede, e retentar em 2 s não
    adianta (ver `LLM_RETENTATIVAS_INDISPONIVEL`). A mensagem é sempre o
    motivo real — é ela que vai para o registro de falha e para a marca
    `verificacao_pendente`."""


class LLMSobrecarga(LLMIndisponivel):
    """HTTP 200 sem `choices` com o corpo de erro de FILA do DeepSeek
    (`"We were unable to start processing your request within the
    900-second timeout limit..."`). Medido em 2026-09-14: ~900 s de espera
    por chamada, e ele não chega como 5xx — sem esta classe, virava
    `TypeError` no acesso a `choices[0]`."""


class LLMPrazoExcedido(LLMIndisponivel):
    """A tentativa passou de `LLM_PRAZO_PAREDE_S`. A chamada continua numa
    thread em segundo plano e a resposta, se vier, é descartada."""


class LLMCircuitoAberto(LLMIndisponivel):
    """[2026-09-15] O disjuntor do DeepSeek está aberto: a chamada NEM SAIU.
    Levantada antes da retentativa — falhar rápido é o objetivo inteiro. A
    mensagem começa com `circuito_aberto:`, que é o motivo que o registro de
    falha e a marca `verificacao_pendente` carregam."""


class LLMSaldoEsgotado(LLMIndisponivel):
    """[2026-09-16] A conta do DeepSeek não tem crédito: `402 Insufficient
    Balance`. Irmã de `LLMCircuitoAberto`, e DISTINTA dela de propósito — as
    duas barram tráfego, mas por motivos que se resolvem de formas opostas.

    Fila cheia (`LLMSobrecarga`) passa sozinha em minutos; saldo zerado não
    passa até alguém depositar. Quem trata a exceção precisa saber qual das
    duas é: a de saldo manda PARAR o lote, a de fila manda esperar a sonda.
    A mensagem começa com `saldo_esgotado:`, que é o motivo que vai para o
    registro de falha."""


class LLMRespostaComErro(LLMError):
    """HTTP 200 sem `choices` e com OUTRO erro no corpo — não é a assinatura
    de fila, então não é retentado: a mensagem real sobe para o chamador."""


class ProviderError(RuntimeError):
    """Erro na seleção/resolução de provider (chave ausente/ambígua, nome inválido)."""


# --- Adaptadores de provider (contrato: (system, user, model) -> str) ---

def anthropic_client_call(system: str, user: str, model: str,
                          max_tokens: int = LLM_MAX_TOKENS) -> str:
    import anthropic

    key = os.environ.get(PROVIDER_ENV_KEYS["anthropic"])
    if not key:
        raise LLMError(f"{PROVIDER_ENV_KEYS['anthropic']} não definida no ambiente.")
    client = anthropic.Anthropic(api_key=key)
    resp = client.messages.create(
        model=model,
        max_tokens=max_tokens,
        system=system,
        messages=[{"role": "user", "content": user}],
    )
    return "".join(block.text for block in resp.content if block.type == "text")


def anthropic_client_call_prosa(system: str, user: str, model: str) -> str:
    """Variante de PROSA (§D2 narrador / §E2 editor) — v1.6.0: só o teto de
    saída muda (`PROSA_MAX_TOKENS`). O Anthropic não compartilha orçamento
    entre raciocínio e resposta como o Gemini, então não há budget a fixar."""
    return anthropic_client_call(system, user, model, max_tokens=PROSA_MAX_TOKENS)


def gemini_supports_thinking(model: str) -> bool:
    """Família gemini-2.5+ suporta `ThinkingConfig`; gemini-2.0 e anteriores
    não têm o mecanismo de thinking e podem rejeitar o parâmetro.

    Heurística: extrai a versão major.minor do nome do modelo
    (`gemini-2.5-flash` -> (2,5), `gemini-2.0-flash` -> (2,0)) e compara com
    (2,5). Nome sem versão reconhecível (formato inesperado/futuro) ->
    conservador, assume que NÃO suporta (não arrisca passar um parâmetro que
    pode ser rejeitado por um modelo desconhecido).
    """
    m = re.match(r"gemini-(\d+)\.(\d+)", model)
    if not m:
        return False
    major, minor = int(m.group(1)), int(m.group(2))
    return (major, minor) >= (2, 5)


def gemini_client_call(system: str, user: str, model: str) -> str:
    """Adaptador Gemini via google-genai, usando modo JSON nativo.

    O parsing defensivo (fences/try-except) e a retentativa continuam vivendo
    em `synthesize_bucket` — response_mime_type="application/json" reduz a
    chance de precisar deles, mas não os torna dispensáveis (o modelo ainda
    pode devolver um JSON sintaticamente inválido ou fora do schema).

    thinking_budget=0 — CONDICIONAL ao modelo (v1.1.1, comparação de
    modelos): modelos gemini-2.5-* gastam tokens de "thinking" do MESMO
    orçamento de max_output_tokens, ANTES de gerar a resposta visível.
    Medido ao vivo: no bucket real "negativas" (50 reviews, maior do
    sistema), thinking sozinho consumiu 7679/8000 tokens, cortando o JSON no
    meio (finish_reason=MAX_TOKENS) mesmo com um teto generoso — o consumo
    escala com o tamanho do prompt e não é previsível de antemão. Para uma
    tarefa de extração estruturada como esta (não raciocínio livre), desligar
    thinking resolve a causa raiz em vez de perseguir um teto de tokens
    maior. MAS `ThinkingConfig` é específico da família 2.5+ — passá-lo para
    gemini-2.0-flash (sem mecanismo de thinking) pode ser rejeitado pela API;
    por isso o parâmetro só é incluído quando `gemini_supports_thinking(model)`.
    """
    return _gemini_call(system, user, model, max_output_tokens=LLM_MAX_TOKENS,
                        thinking_budget=0, json_mode=True)


def gemini_client_call_prosa(system: str, user: str, model: str) -> str:
    """Variante de PROSA (§D2 narrador / §E2 editor) — v1.6.0.

    Reverte o `thinking_budget=0` da v1.2.x para um budget FIXO
    (`PROSA_THINKING_BUDGET`) com teto de saída folgado
    (`PROSA_MAX_TOKENS`). O diagnóstico v2 mostrou que o truncamento que
    motivou desligar thinking vinha do raciocínio SEM TETO competindo com a
    resposta pelo mesmo orçamento — com budget fixo, 4/4 chamadas
    terminaram em STOP (ver comentário em `config.py`).
    """
    return _gemini_call(system, user, model,
                        max_output_tokens=PROSA_MAX_TOKENS,
                        thinking_budget=PROSA_THINKING_BUDGET, json_mode=True)


def _saldo_gemini_esgotado(e: BaseException) -> bool:
    """[2026-09-27] O 402 do GEMINI: `ClientError` com `code == 402`
    ("Your prepayment credits are depleted"). O SDK do Gemini expõe o status
    em `code`, não em `status_code` como o da OpenAI/DeepSeek — por isso o
    disjuntor de saldo (C18) não o via, e as 11 substitutas do bloco 4 viraram
    `ok: False`, gravadas como julgamento do modelo, e o bloco foi commitado
    com incompletas. Mesma política da C18: 402 é estado da CONTA."""
    return getattr(e, "code", None) == 402 or "prepayment credits are depleted" \
        in str(e).lower()


def _abrir_disjuntor_de_saldo_gemini(e: BaseException) -> "LLMSaldoEsgotado":
    _parada_por_saldo.set()
    return LLMSaldoEsgotado(f"saldo_esgotado: gemini — {str(e)[:200]}")


def _http_options_gemini(timeout_ms: int):
    """`HttpOptions` do cliente Gemini. Com `ESPECTRO24_GEMINI_IPV4=1` no
    ambiente, o httpx do SDK sai só por IPv4 (`local_address="0.0.0.0"`).

    Por que existe (2026-09-23, exceção C22, blocos 2-6): a rota IPv6 desta
    máquina parou (`curl -6` estoura; `-4` responde em 0,4 s) e o httpx, sem
    "happy eyeballs", tenta IPv6 primeiro — cada chamada ao SDK passou a
    levar ~10 min até cair no IPv4. É contorno de AMBIENTE, no processo, sem
    mexer na rede da máquina; sem a variável, a chamada é a de sempre."""
    from google.genai import types

    kw = {"timeout": timeout_ms}
    if os.environ.get("ESPECTRO24_GEMINI_IPV4") == "1":
        import httpx
        kw["client_args"] = {"transport": httpx.HTTPTransport(local_address="0.0.0.0")}
    return types.HttpOptions(**kw)


def _gemini_resposta(system: str, user: str, model: str, *,
                     max_output_tokens: int, json_mode: bool,
                     thinking_budget: int = PROSA_THINKING_BUDGET,
                     service_tier: str | None = None,
                     timeout_ms: int = LLM_TIMEOUT_MS):
    """Resposta INTEIRA do Gemini (com `usage_metadata`), não só o texto.

    Espelho de `deepseek_resposta` — existe pela mesma razão registrada na
    v1.9.4: sem acesso aos contadores, um chamador que precise de custo
    reimplementa o transporte e perde os parâmetros que o adaptador fixa.

    **v1.9.25: é AQUI que a retentativa de transporte vive** para o Gemini,
    e desde esta versão este é o ÚNICO transporte do provider — `_gemini_call`
    delega para cá em vez de duplicá-lo (ver a docstring dele).

    TIMEOUT (v1.6.0): sem ele o SDK bloqueia INDEFINIDAMENTE. Observado ao
    vivo — um processo ficou 67 minutos parado, 0% de CPU, dormindo num
    socket, sem nunca voltar nem falhar. Um timeout transforma "trava para
    sempre" em "erro que o chamador vê" — e, desde a v1.9.24, em erro que a
    retentativa reconhece como transporte.

    `service_tier`/`timeout_ms` (2026-09-22): só a exceção dos 55 os passa
    (`resposta_json_gemini`, camada Flex). `None` não envia o campo — todo
    outro estágio segue byte a byte a chamada de antes.
    """
    from google import genai
    from google.genai import types

    _exigir_chave("gemini")
    client = genai.Client(
        api_key=os.environ[PROVIDER_ENV_KEYS["gemini"]],
        http_options=_http_options_gemini(timeout_ms),
    )
    config_kwargs = dict(system_instruction=system,
                         max_output_tokens=max_output_tokens)
    if service_tier is not None:
        config_kwargs["service_tier"] = service_tier
    if json_mode:
        config_kwargs["response_mime_type"] = "application/json"
    if gemini_supports_thinking(model):
        config_kwargs["thinking_config"] = types.ThinkingConfig(
            thinking_budget=thinking_budget)
    if _parada_por_saldo.is_set():
        raise LLMSaldoEsgotado("saldo_esgotado: gemini — disjuntor já aberto "
                               "neste processo; nada é tentado")
    try:
        return _com_retentativa("gemini", model, lambda: client.models.generate_content(
            model=model, contents=user,
            config=types.GenerateContentConfig(**config_kwargs)))
    except Exception as e:
        if _saldo_gemini_esgotado(e):
            raise _abrir_disjuntor_de_saldo_gemini(e) from e
        raise


def _gemini_call(system: str, user: str, model: str, *, max_output_tokens: int,
                 thinking_budget: int, json_mode: bool) -> str:
    """Transporte comum do Gemini — só o TEXTO. `thinking_budget` só é
    enviado quando o modelo suporta (`gemini_supports_thinking`) — passá-lo
    a um gemini-2.0 pode ser rejeitado pela API. `json_mode=False` desliga
    `response_mime_type` para etapas cuja saída é texto puro (§E2 editor).

    **v1.9.25 — DELEGA em vez de duplicar.** Até a v1.9.24 esta função tinha
    transporte PRÓPRIO: instanciava seu próprio `genai.Client` e chamava
    `generate_content` por conta, enquanto `_gemini_resposta` fazia o mesmo
    ao lado. Eram dois pontos de contato com o SDK para um provider só — e
    foi por isso que a retentativa da v1.9.24, colocada em `resposta()`,
    não alcançava o caminho `client_call` do Gemini de forma alguma.

    A duplicata era EXATA: os corpos só diferiam em (a) devolver `resp.text`
    em vez da resposta inteira e (b) grafar a checagem de chave inline em
    vez de chamar `_exigir_chave` — verificado em runtime que as duas
    levantam `LLMError` com mensagem byte-idêntica. `thinking_budget` é
    repassado EXPLICITAMENTE, sem depender do default de `_gemini_resposta`.

    O paralelo com `_deepseek_call` (que sempre delegou a `deepseek_resposta`)
    passa a valer para os dois providers — mesma dívida que a v1.9.4 pagou no
    transporte por script e a extração de `quantificador.py` pagou no mapa
    de faixas: uma regra, uma implementação.
    """
    return _gemini_resposta(system, user, model,
                            max_output_tokens=max_output_tokens,
                            json_mode=json_mode,
                            thinking_budget=thinking_budget).text


def deepseek_client_call(system: str, user: str, model: str) -> str:
    """Adaptador DeepSeek (v1.8.0) via SDK da OpenAI (compatível — só
    `base_url`/`api_key` mudam), usando MODO JSON explícito.

    Provider ADICIONAL, não default de produção (ver PROVIDER_CLIENTS
    abaixo) — decisão registrada após o encerramento dos experimentos de LLM
    local (`experimentos-ollama-arquivado/`): NA ÉPOCA (v1.8.0), o free tier
    do Gemini (20 req/dia) inviabilizava construir catálogo, e o modelo
    local não sustentou as ~18 invariantes do narrador numa única chamada.

    [2026-09-14] O motivo do free tier não vale mais — a chave do Gemini tem
    billing ativo, sem o teto de 20/dia. O modelo local continua fora por
    razão independente (as invariantes do narrador). A permanência do
    DeepSeek em produção passou a se sustentar só nos outros dois motivos
    registrados em `config.PROVIDER_POR_ESTAGIO` (tarefa estruturada,
    volume), não neste. Ver ABERTO.md.

    NON-THINKING explícito (`extra_body={"thinking": {"type": "disabled"}}`)
    — MESMO motivo documentado para o Gemini (`gemini_client_call`) e
    observado também no experimento local: tokens de raciocínio competem
    pelo MESMO orçamento de `max_tokens` que a resposta visível, e já
    causaram truncamento de JSON em dois providers diferentes. deepseek-v4-*
    tem thinking LIGADO por padrão (esforço "high") — desligar não é
    cosmético, é a causa raiz que este adaptador evita de saída.

    `response_format={"type": "json_object"}` — a API exige que a palavra
    "json" apareça em algum lugar do prompt quando esse modo é usado; os
    prompts fixos do §D/§D2 já pedem "Responda APENAS o JSON" (byte-idênticos
    entre providers), então nenhum ajuste de prompt foi necessário.
    """
    return _deepseek_call(system, user, model, max_tokens=LLM_MAX_TOKENS,
                          json_mode=True)


def deepseek_client_call_prosa(system: str, user: str, model: str) -> str:
    """Variante de PROSA (§E2 editor) — v1.8.0.

    DIFERENÇA DELIBERADA da variante JSON: `json_mode=False` (sem
    `response_format`). O editor espera e devolve TEXTO PURO
    (`editar_narrativa`/`_uma_chamada` fazem só um strip de fences
    defensivo) — forçar `response_format=json_object` aqui faria a API
    rejeitar a chamada (ela exige a palavra "json" no prompt quando o modo
    está ligado, e o prompt do editor não promete JSON) ou, na melhor das
    hipóteses, embrulhar a prosa num objeto que `_formato_invalido` (§E2,
    v1.7.2) já rejeitaria. Esse foi exatamente o defeito que invalidou o
    teste do editor no experimento local com Ollama — aqui a diferenciação
    é estrutural desde o primeiro commit, não um fix posterior.
    """
    return _deepseek_call(system, user, model, max_tokens=PROSA_MAX_TOKENS,
                          json_mode=False)


def deepseek_client(timeout_ms: int = LLM_TIMEOUT_MS):
    """Cliente DeepSeek reutilizável — a ÚNICA fábrica autorizada (v1.9.4).

    Existe para que um chamador de fora do pacote (script de medição, com
    centenas de chamadas concorrentes) possa reaproveitar a conexão sem
    instanciar o SDK por conta própria. Instanciar por conta própria é
    exatamente o caminho que o guard-rail de §3[D] fecha — e é o caminho pelo
    qual `thinking: disabled` se perde.
    """
    from openai import OpenAI

    key = os.environ.get(PROVIDER_ENV_KEYS["deepseek"])
    if not key:
        raise LLMError(f"{PROVIDER_ENV_KEYS['deepseek']} não definida no ambiente.")
    return OpenAI(api_key=key, base_url="https://api.deepseek.com",
                  timeout=timeout_ms / 1000)


def deepseek_resposta(system: str, user: str, model: str, *, max_tokens: int,
                      json_mode: bool, client=None):
    """A chamada crua, com a resposta INTEIRA — inclusive `usage`.

    Adicionada na v1.9.4 junto do guard-rail (§3[D]): scripts de medição
    precisam dos contadores de token para reportar custo real, e era essa
    necessidade — que `_deepseek_call` não atendia, por devolver só o texto —
    que empurrava cada script novo a reimplementar o transporte e, no caminho,
    esquecer `thinking: disabled`. Fechar o buraco é o que torna o guard-rail
    aplicável em vez de apenas restritivo.

    **v1.9.25: é AQUI que a retentativa de transporte vive** para o DeepSeek
    — um dos dois pontos que tocam o SDK. As duas portas de entrada do
    adaptador (`resposta()` e `client_call`→`_deepseek_call`) passam por
    esta função, então cobri-la cobre as duas de uma vez.
    """
    client = deepseek_client() if client is None else client
    kwargs = dict(
        model=model,
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        max_tokens=max_tokens,
        # NON-THINKING explícito — ver docstring de deepseek_client_call.
        extra_body={"thinking": {"type": "disabled"}},
    )
    if json_mode:
        kwargs["response_format"] = {"type": "json_object"}
    # A construção do cliente fica FORA da retentativa de propósito: ela não
    # é transporte (não fala com a rede), e recriá-la a cada tentativa
    # descartaria a conexão reaproveitada que `deepseek_client` existe para
    # dar (v1.9.4).
    # [2026-09-14] Cada TENTATIVA tem prazo de parede, e a resposta é
    # conferida antes de subir: HTTP 200 sem `choices` vira exceção com o
    # motivo real (`_resposta_deepseek_valida`), que `_com_retentativa`
    # reconhece. Os dois ficam DENTRO da tentativa — a retentativa continua
    # tendo uma implementação só.
    # [2026-09-15] O disjuntor fica FORA da retentativa, nas duas pontas:
    # barra antes (aberto = a chamada nem sai) e conta depois (só o
    # `LLMSobrecarga` FINAL, já retentado, conta como uma sobrecarga).
    _circuito_barrar(model)
    try:
        resp = _com_retentativa(
            "deepseek", model,
            lambda: _resposta_deepseek_valida(_com_prazo_de_parede(
                lambda: client.chat.completions.create(**kwargs),
                LLM_PRAZO_PAREDE_S, "deepseek", model)))
    except LLMSobrecarga as e:
        _circuito_registrar_sobrecarga(str(e))
        raise
    except Exception as e:  # noqa: BLE001 — classifica e re-levanta, sempre
        # [2026-09-16] Saldo zerado (402) abre o disjuntor na primeira
        # ocorrência; o 429 de concorrência reduzida só AVISA. Nenhum dos
        # dois é retentado — 4xx não entra em `_erros_transporte_llm` —,
        # então chegam aqui já finais.
        if _e_saldo_esgotado(e):
            _circuito_registrar_saldo(str(e))
            raise LLMSaldoEsgotado(
                f"saldo_esgotado: deepseek/{model} — {e}") from e
        if _e_concorrencia_por_saldo(e):
            _avisar_concorrencia_por_saldo(str(e))
        raise
    _circuito_registrar_sucesso()
    return resp


# A assinatura da fila cheia, como o DeepSeek a devolveu em 2026-09-14. Prefixo,
# não a frase inteira: o número de segundos no fim é parâmetro do provider.
_ASSINATURA_SOBRECARGA_DEEPSEEK = "We were unable to start processing your request"


def _resposta_deepseek_valida(resp):
    """A resposta, se ela tem `choices`; senão, a exceção com o motivo que o
    CORPO declara. O SDK monta a resposta sem validar, então um 200 de erro
    chega como `ChatCompletion` com `choices=None` e o erro em
    `model_extra` — e o primeiro sintoma era um `TypeError` longe daqui."""
    if getattr(resp, "choices", None):
        return resp
    extras = getattr(resp, "model_extra", None)
    erro = extras.get("error") if isinstance(extras, dict) else None
    if erro is None:
        erro = getattr(resp, "error", None)
    msg = (erro.get("message") if isinstance(erro, dict)
           else (str(erro) if erro else None))
    if msg and msg.startswith(_ASSINATURA_SOBRECARGA_DEEPSEEK):
        raise LLMSobrecarga(f"deepseek não processou a chamada: {msg}")
    raise LLMRespostaComErro(
        f"deepseek devolveu resposta sem `choices`: {msg or 'sem mensagem de erro'}")


def _com_prazo_de_parede(chamada, prazo_s: float, provider: str, model: str):
    """`chamada()` com relógio ABSOLUTO — o timeout de leitura do SDK não
    serve quando a conexão fica viva sem entregar a resposta.

    Thread DAEMON, de propósito: uma thread de `concurrent.futures` não é
    daemon, e o interpretador espera por ela na saída — o CLI ficaria
    pendurado até a chamada abandonada terminar (até ~900 s). Estourado o
    prazo, a chamada segue rodando em segundo plano e a resposta, se vier,
    é descartada: numa chamada paga, é trabalho pago e jogado fora
    (ver `LLM_PRAZO_PAREDE_S`)."""
    caixa: dict = {}
    pronto = threading.Event()

    def alvo():
        try:
            caixa["resposta"] = chamada()
        except BaseException as e:  # noqa: BLE001 — repassada ao chamador
            caixa["erro"] = e
        finally:
            pronto.set()

    threading.Thread(target=alvo, daemon=True, name=f"llm-{provider}").start()
    if not pronto.wait(prazo_s):
        raise LLMPrazoExcedido(
            f"{provider}/{model}: sem resposta em {prazo_s:g} s (prazo de "
            "parede) — a chamada segue em segundo plano e a resposta, se "
            "vier, é descartada")
    if "erro" in caixa:
        raise caixa["erro"]
    return caixa["resposta"]


# ===========================================================================
# DISJUNTOR do DeepSeek (2026-09-15, ABERTO.md C16 rodada 8)
# ===========================================================================
# Parâmetros e o porquê de cada um: `config.CIRCUITO_*`. O estado mora em
# ARQUIVO (`CIRCUITO_ARQUIVO`) porque o lote de publicação roda um subprocesso
# por filme; um disjuntor em memória recomeçaria fechado a cada um.
#
# Estado: `{provider, seguidas, aberto, aberto_desde, reabre_em,
# reabre_em_epoch, ultimo_motivo, atualizado_em}`. Arquivo ausente ou
# ilegível = FECHADO: a falha do disjuntor nunca pode barrar tráfego sozinha.
#
# TRADE-OFF DECLARADO (decisão do dono, 2026-09-15): escrita ATÔMICA
# (temporário + `os.replace`) e SEM lock de arquivo entre processos. Dentro
# de um processo, um `threading.Lock` serializa a leitura-modificação-escrita
# das 8 threads dos scripts de lote. ENTRE processos, duas escritas quase
# simultâneas podem se sobrepor: uma sobrecarga deixa de ser contada (o
# disjuntor abre uma chamada depois) ou a mensagem de abertura sai duas vezes
# no log. Isso produz LOG RUIDOSO, nunca DADO INCORRETO: o disjuntor só decide
# se uma chamada sai; toda unidade barrada vira `ok: False` / pendente pelo
# mecanismo de sempre, e a reexecução a retenta. `os.replace` garante que
# nenhum leitor vê um JSON pela metade. O lote de publicação, que é o caso dos
# 300, roda os filmes em SEQUÊNCIA — a corrida entre processos nem acontece
# nele.
#
# A sonda também não tem lock: depois de `reabre_em`, TODA chamada que chegar
# passa de verdade até alguém gravar o resultado. Com 8 threads, até 8 sondas
# simultâneas — custo limitado, e o mesmo resultado para todas.

_lock_circuito = threading.Lock()


def _iso(epoch: float) -> str:
    return datetime.fromtimestamp(epoch, timezone.utc).isoformat(timespec="seconds")


def _circuito_ler() -> dict:
    try:
        estado = json.loads(Path(CIRCUITO_ARQUIVO).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return estado if isinstance(estado, dict) else {}


def _circuito_gravar(estado: dict) -> None:
    arq = Path(CIRCUITO_ARQUIVO)
    arq.parent.mkdir(parents=True, exist_ok=True)
    tmp = arq.with_name(f".{arq.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    tmp.write_text(json.dumps(estado, ensure_ascii=False, indent=1),
                   encoding="utf-8")
    os.replace(tmp, arq)


def estado_circuito() -> dict:
    """O estado do disjuntor como está no disco — `{}` quando fechado e limpo."""
    return _circuito_ler()


def _circuito_barrar(model: str) -> None:
    """Levanta `LLMCircuitoAberto` se o disjuntor está aberto e a sonda ainda
    não venceu. Vencida, deixa a chamada passar: ela É a sonda."""
    estado = _circuito_ler()
    if not estado.get("aberto"):
        return
    # [2026-09-16] Saldo tem outra porta: a sonda não é uma chamada paga (que
    # numa conta sem crédito falharia por definição), é a leitura grátis do
    # saldo. E o sinal em memória é levantado aqui também, para o lote que
    # COMEÇA com o disjuntor já aberto parar na primeira review em vez de
    # descobrir isso uma falha por vez.
    if estado.get("classe") == "saldo":
        _parada_por_saldo.set()
        if time.time() >= float(estado.get("reabre_em_epoch") or 0):
            _circuito_sonda_de_saldo(estado, model)
            return
        raise LLMSaldoEsgotado(
            f"saldo_esgotado: deepseek/{model} — disjuntor de saldo aberto "
            f"desde {estado.get('aberto_desde')}; sonda de saldo em "
            f"{estado.get('reabre_em')} (último motivo: "
            f"{str(estado.get('ultimo_motivo', ''))[:160]})")
    if time.time() >= float(estado.get("reabre_em_epoch") or 0):
        return
    raise LLMCircuitoAberto(
        f"circuito_aberto: deepseek/{model} — disjuntor aberto desde "
        f"{estado.get('aberto_desde')} após {estado.get('seguidas')} "
        f"sobrecargas seguidas; sonda em {estado.get('reabre_em')} "
        f"(último motivo: {str(estado.get('ultimo_motivo', ''))[:160]})")


def _circuito_registrar_sobrecarga(motivo: str) -> None:
    """Uma chamada terminou em `LLMSobrecarga`: soma, e abre (ou reabre, se
    era a sonda) ao atingir o limiar."""
    with _lock_circuito:
        anterior = _circuito_ler()
        agora = time.time()
        seguidas = int(anterior.get("seguidas") or 0) + 1
        abrir = seguidas >= CIRCUITO_LIMIAR_SOBRECARGAS
        estado = {"provider": "deepseek", "seguidas": seguidas, "aberto": abrir,
                  "ultimo_motivo": motivo[:300], "atualizado_em": _iso(agora)}
        if abrir:
            estado["aberto_desde"] = (anterior.get("aberto_desde")
                                      if anterior.get("aberto") else _iso(agora))
            estado["reabre_em_epoch"] = agora + CIRCUITO_REABERTURA_S
            estado["reabre_em"] = _iso(estado["reabre_em_epoch"])
        _circuito_gravar(estado)
    if abrir:
        verbo = "REABERTO (a sonda voltou sobrecarga)" if anterior.get("aberto") else "ABERTO"
        print(f"⚠️  DISJUNTOR DO DEEPSEEK {verbo} após {seguidas} sobrecargas "
              f"seguidas — toda chamada DeepSeek falha na hora até a sonda em "
              f"{estado['reabre_em']}.", file=sys.stderr)


def _circuito_registrar_sucesso() -> None:
    """Uma resposta válida: zera a contagem e fecha. Sem estado a limpar, não
    escreve nada — o caminho de milhares de chamadas não toca o disco."""
    if not _circuito_precisa_limpar(_circuito_ler()):
        return
    with _lock_circuito:
        anterior = _circuito_ler()
        if not _circuito_precisa_limpar(anterior):
            return
        _circuito_gravar({"provider": "deepseek", "seguidas": 0, "aberto": False,
                          "fechado_por": "resposta_valida",
                          "atualizado_em": _iso(time.time())})
    if anterior.get("aberto"):
        print("✓ disjuntor do DeepSeek FECHADO: a sonda respondeu.",
              file=sys.stderr)


def _circuito_precisa_limpar(estado: dict) -> bool:
    return bool(estado.get("seguidas") or estado.get("aberto"))


# ===========================================================================
# DISJUNTOR DE SALDO (2026-09-16, ABERTO.md C18)
# ===========================================================================
# Por que é outro disjuntor, e não outro contador no mesmo: ver os três
# parâmetros em `config.CIRCUITO_SALDO_*`. Em uma linha: fila cheia é estado
# TRANSIENTE do provider e saldo zerado é estado DETERMINÍSTICO da conta.
#
# O estado mora no MESMO arquivo, com a chave `classe` dizendo qual dos dois
# abriu. Um arquivo só porque a pergunta que ele responde é uma só — "esta
# chamada pode sair?" — e porque dois arquivos abririam a porta para os dois
# se contradizerem.

# A assinatura do saldo zerado, como o DeepSeek a devolveu em 2026-09-16 nas
# 139 falhas do lote de 44 — todas idênticas, palavra por palavra.
_ASSINATURA_SALDO_DEEPSEEK = "insufficient balance"
# O 429 que PRECEDE o 402: o provider corta a concorrência conforme o saldo
# cai, e diz isso na mensagem. É o único aviso antecipado que existe.
_ASSINATURA_CONCORRENCIA_POR_SALDO = "based on your remaining balance"

_parada_por_saldo = threading.Event()
_avisou_concorrencia_por_saldo = threading.Event()


def _status_http(e: BaseException) -> int | None:
    return getattr(e, "status_code", None)


def _e_saldo_esgotado(e: BaseException) -> bool:
    """`402`, ou a assinatura literal de saldo do DeepSeek.

    Os dois critérios, e não só o status: o 402 é o que o SDK expõe hoje, e a
    assinatura é o que o CORPO declara — se o provider mudar o código HTTP, a
    mensagem ainda identifica o caso."""
    if _status_http(e) == 402:
        return True
    return _ASSINATURA_SALDO_DEEPSEEK in str(e).lower()


def _e_concorrencia_por_saldo(e: BaseException) -> bool:
    """`429` cuja mensagem atribui o limite ao SALDO — não é o 429 de cota
    por minuto, que não diz nada sobre crédito."""
    return (_status_http(e) == 429
            and _ASSINATURA_CONCORRENCIA_POR_SALDO in str(e).lower())


def parada_por_saldo() -> bool:
    """O disjuntor de saldo abriu NESTE processo: o lote deve parar.

    Lida antes de cada chamada pelos harnesses de lote (`votacao_3`,
    `verificador_impacto`). É um `Event` em memória, e não o arquivo, porque
    a pergunta aqui é de LAÇO — feita milhares de vezes — e ler o disco a
    cada review seria o custo que o disjuntor existe para evitar. O arquivo
    continua sendo a verdade ENTRE processos, via `_circuito_barrar`."""
    return _parada_por_saldo.is_set()


def limpar_parada_por_saldo() -> None:
    """Zera o sinal em memória. Para teste e para a reexecução depois do
    depósito — o arquivo é limpo pelo caminho normal (`sonda`/sucesso)."""
    _parada_por_saldo.clear()


def saldo_deepseek(timeout_s: float = DEEPSEEK_BALANCE_TIMEOUT_S) -> dict | None:
    """`GET /user/balance` — LEITURA, não inferência: não consome crédito.

    É o que torna a sonda possível numa conta sem saldo, onde uma chamada de
    verdade (a sonda do disjuntor de sobrecarga) falharia por definição.
    Devolve o corpo da API, ou `None` quando não dá para saber — chave
    ausente, rede fora, resposta ilegível. `None` NUNCA fecha o disjuntor:
    sonda que falha deixa tudo como está."""
    import requests

    key = os.environ.get(PROVIDER_ENV_KEYS["deepseek"])
    if not key:
        return None
    try:
        r = requests.get(DEEPSEEK_BALANCE_URL,
                         headers={"Authorization": f"Bearer {key}"},
                         timeout=timeout_s)
        r.raise_for_status()
        corpo = r.json()
    except Exception:  # noqa: BLE001 — sonda que falha não decide nada
        return None
    return corpo if isinstance(corpo, dict) else None


def _saldo_disponivel() -> bool:
    corpo = saldo_deepseek()
    return bool(corpo and corpo.get("is_available"))


def _circuito_registrar_saldo(motivo: str) -> None:
    """Um `402`: ABRE NA HORA, sem contar ocorrências (`CIRCUITO_SALDO_LIMIAR`
    é 1 e o motivo está em `config.py`). Também levanta o sinal em memória,
    que é o que faz o lote em curso parar em vez de arrastar centenas de
    reviews contra uma conta morta."""
    agora = time.time()
    with _lock_circuito:
        anterior = _circuito_ler()
        continua_aberto = (anterior.get("aberto")
                           and anterior.get("classe") == "saldo")
        estado = {
            "provider": "deepseek", "classe": "saldo", "seguidas": 1,
            "aberto": True, "ultimo_motivo": motivo[:300],
            "aberto_desde": (anterior.get("aberto_desde") if continua_aberto
                             else _iso(agora)),
            "reabre_em_epoch": agora + CIRCUITO_SALDO_REABERTURA_S,
            "atualizado_em": _iso(agora),
        }
        estado["reabre_em"] = _iso(estado["reabre_em_epoch"])
        _circuito_gravar(estado)
    _parada_por_saldo.set()
    if not continua_aberto:
        print(f"⛔ DISJUNTOR DE SALDO ABERTO — a conta do DeepSeek não tem "
              f"crédito ({motivo[:160]}). Toda chamada DeepSeek falha na hora; "
              f"o lote PARA. Sonda de saldo (grátis) em {estado['reabre_em']}. "
              f"Isto NÃO passa sozinho: precisa de depósito.", file=sys.stderr)


def _avisar_concorrencia_por_saldo(motivo: str) -> None:
    """O aviso que faltou em 2026-09-16: o `429` de concorrência reduzida é o
    provider dizendo que o saldo está acabando, ANTES de acabar. Uma vez por
    processo — o sinal é o primeiro, repetir vira ruído."""
    if _avisou_concorrencia_por_saldo.is_set():
        return
    _avisou_concorrencia_por_saldo.set()
    print(f"⚠️  SALDO BAIXO NO DEEPSEEK: o provider reduziu a concorrência por "
          f"causa do saldo restante ({motivo[:160]}). O lote continua, mas o "
          f"crédito vai acabar — reponha antes que vire 402.", file=sys.stderr)


def _circuito_sonda_de_saldo(estado: dict, model: str) -> None:
    """Chamada pelo `_circuito_barrar` quando o prazo da sonda venceu.

    Fecha o disjuntor só com prova positiva (`is_available`); qualquer outra
    resposta — inclusive sonda que falhou — mantém aberto e empurra o prazo,
    para não transformar rede instável em enxurrada de sondas."""
    if _saldo_disponivel():
        with _lock_circuito:
            _circuito_gravar({"provider": "deepseek", "seguidas": 0,
                              "aberto": False, "fechado_por": "sonda_de_saldo",
                              "atualizado_em": _iso(time.time())})
        _parada_por_saldo.clear()
        print("✓ disjuntor de saldo FECHADO: a conta do DeepSeek voltou a ter "
              "crédito.", file=sys.stderr)
        return
    agora = time.time()
    with _lock_circuito:
        atual = _circuito_ler()
        if atual.get("aberto") and atual.get("classe") == "saldo":
            atual["reabre_em_epoch"] = agora + CIRCUITO_SALDO_REABERTURA_S
            atual["reabre_em"] = _iso(atual["reabre_em_epoch"])
            atual["atualizado_em"] = _iso(agora)
            _circuito_gravar(atual)
            estado = atual
    _parada_por_saldo.set()
    raise LLMSaldoEsgotado(
        f"saldo_esgotado: deepseek/{model} — a conta segue sem crédito na "
        f"sonda de {_iso(agora)}; próxima sonda em {estado.get('reabre_em')}")


def deepseek_uso(resp) -> dict:
    """Contadores de token de uma resposta, no formato que os relatórios de
    custo usam. Os dois campos de cache são específicos do DeepSeek e vêm
    ausentes em provider que não os expõe — daí o `getattr` com default."""
    u = resp.usage
    return {
        "prompt_tokens": u.prompt_tokens,
        "completion_tokens": u.completion_tokens,
        "cache_hit_tokens": getattr(u, "prompt_cache_hit_tokens", 0) or 0,
        "cache_miss_tokens": getattr(u, "prompt_cache_miss_tokens", 0) or 0,
    }


def _deepseek_call(system: str, user: str, model: str, *, max_tokens: int,
                   json_mode: bool) -> str:
    """Transporte comum do DeepSeek. Timeout convertido de ms (`LLM_TIMEOUT_MS`,
    ver `config.py`) para segundos, unidade que o SDK da OpenAI espera."""
    resp = deepseek_resposta(system, user, model, max_tokens=max_tokens,
                             json_mode=json_mode)
    return resp.choices[0].message.content or ""


# ===========================================================================
# Camada GENÉRICA de provider (v1.9.8, §3[D] "Provider por estágio")
# ===========================================================================
# `deepseek_resposta`/`deepseek_uso` foram criados na v1.9.4 para fechar o
# buraco que empurrava cada script novo a reimplementar o transporte (e, no
# caminho, perder `thinking: disabled`). Eram específicos de um provider —
# então o mesmo buraco reabriria no Gemini na primeira vez que alguém
# precisasse de `usage` dele. Estas funções fecham o buraco para os DOIS
# antes que ele apareça: mesma assinatura, mesmas chaves de retorno.


def cliente(provider: str, timeout_ms: int = LLM_TIMEOUT_MS):
    """Fábrica de cliente reutilizável por provider — a ÚNICA autorizada.

    Instanciar o SDK por conta própria é exatamente o caminho que o
    guard-rail de §3[D] fecha. Gemini não expõe um cliente reaproveitável
    da mesma forma (o SDK cria um por chamada dentro de `_gemini_call`), e
    devolver `None` aqui é deliberado: o chamador passa isso adiante e
    `resposta` trata, em vez de cada script inventar seu próprio caminho.
    """
    if provider == "deepseek":
        return deepseek_client(timeout_ms)
    if provider == "gemini":
        _exigir_chave("gemini")
        return None
    if provider == "anthropic":
        _exigir_chave("anthropic")
        return None
    raise ProviderError(f"provider {provider!r} desconhecido — use um de "
                        f"{sorted(PROVIDER_CLIENTS)}.")


def _exigir_chave(provider: str) -> None:
    env = PROVIDER_ENV_KEYS[provider]
    if not os.environ.get(env):
        raise LLMError(f"{env} não definida no ambiente.")


# ===========================================================================
# Retentativa de TRANSPORTE (v1.9.24, §3[D])
# ===========================================================================
# Precedente: `Fetcher._backoff`/`_registrar_retentativa` (fetcher.py, §2.4,
# v1.9.6). MESMO desenho — só erro de TRANSPORTE retenta, backoff exponencial
# `2s · 4s` com jitter de ±25%, teto de tentativas — trazido para o adaptador
# de LLM, que não tinha nenhuma retentativa. Motivo: um `ServerError`
# transitório do Gemini abortou um lote de 35 filmes no primeiro item
# (v1.9.23, achado operacional registrado e não corrigido naquela sessão).
#
# Divergência DELIBERADA do precedente: o Fetcher também tem `PressaoDoSite`
# — um teto de 503 ABSORVIDOS POR LOTE, acima do teto por-requisição, porque
# insistir além dele é pressão sobre o site, não retentativa (§2.4). Esse
# mecanismo depende de um objeto compartilhado passado a CADA chamada; hoje
# nenhum chamador de `resposta()` (narrador, veredito, scripts) recebe ou
# repassa um objeto assim, e criar um exigiria plumbing por todos eles — fora
# do escopo desta sessão (não mexer em narrativa/veredito). O teto
# por-chamada (`LLM_MAX_TENTATIVAS`) é o único freio aqui; se a taxa de 5xx
# justificar um teto por-lote como o do Fetcher, é decisão de uma sessão
# futura, com o plumbing que ela exige.


def _erros_transporte_llm(provider: str) -> tuple[type[BaseException], ...]:
    """Erros de TRANSPORTE do `provider` — só estes retentam.

    Critério (mesmo do Fetcher, §2.4): a chamada não produziu resposta da
    API (timeout, falha de conexão), ou a API respondeu 5xx (o SERVIDOR
    sinalizando sobrecarga/erro interno). Deliberadamente FORA, para os dois
    providers: erro de conteúdo, autenticação, cota ou parâmetro inválido —
    todos 4xx, decisão do serviço sobre o pedido, não falha de rede.
    Retentá-los seria pressão, não recuperação de transporte.
    """
    if provider in ("deepseek", "featherless"):
        import openai

        # `APIConnectionError` cobre timeout (`APITimeoutError` é subclasse,
        # ver MRO do SDK) e falha de conexão sem resposta HTTP nenhuma.
        # `InternalServerError` é o 5xx explícito do lado da API. FORA, de
        # propósito: `RateLimitError` (429, COTA — nunca retentar por
        # instrução explícita desta sessão), `AuthenticationError`,
        # `PermissionDeniedError`, `BadRequestError`, `NotFoundError`,
        # `UnprocessableEntityError`, `ConflictError` (todos 4xx) e
        # `APIResponseValidationError` (resposta malformada — conteúdo, não
        # transporte).
        return (openai.APIConnectionError, openai.InternalServerError)
    if provider == "gemini":
        import httpx
        from google.genai import errors as genai_errors

        # `ServerError` é o 5xx explícito do SDK (`APIError.raise_error`
        # despacha por faixa de status: 4xx -> `ClientError`, 5xx ->
        # `ServerError`). `httpx.TimeoutException`/`ConnectError` também
        # retentam: PONTO AMBÍGUO investigado nesta sessão — o SDK só
        # embrulha erro de transporte em exceção própria quando chamado com
        # `HttpRetryOptions`; sem essa opção (o caso deste projeto,
        # `_gemini_resposta`/`_gemini_call` não a passam), `retry_args`
        # (`_api_client.py`) usa `stop_after_attempt(1)` e a exceção crua do
        # httpx sobe intacta. Classificado como TRANSPORTE porque é
        # exatamente isso — ausência de resposta HTTP —, não uma decisão do
        # servidor. FORA, de propósito: `ClientError` (4xx, inclui 429 de
        # cota e 400/401/403) — decisão do serviço, não falha de rede.
        return (genai_errors.ServerError, httpx.TimeoutException, httpx.ConnectError)
    raise ProviderError(f"provider {provider!r} sem retentativa de transporte "
                        f"definida — use um de {sorted(PROVIDER_CLIENTS)}.")


def _backoff_indisponivel() -> float:
    """[2026-09-14] A espera antes da ÚNICA retentativa de chamada não
    processada — mesmo jitter do transporte, base `LLM_BACKOFF_INDISPONIVEL_S`."""
    return LLM_BACKOFF_INDISPONIVEL_S * random.uniform(
        1 - LLM_BACKOFF_JITTER, 1 + LLM_BACKOFF_JITTER)


# [2026-09-14] Latência por ESTÁGIO, acumulada por processo — a medição que o
# prazo de parede não teve. Registrada só onde o estágio é conhecido e a
# chamada é de produção (DeepSeek respondeu): `resposta_json_com_fallback`
# (classificação, verificador), `_ChamadaComFallback` (síntese) e
# `rotulagem.rotular_bucket`. É o tempo da chamada inteira, retentativas
# incluídas.
_latencias_llm: dict[str, list[float]] = {}
_lock_latencias = threading.Lock()


def _registrar_latencia_llm(estagio: str, segundos: float) -> None:
    with _lock_latencias:
        _latencias_llm.setdefault(estagio, []).append(segundos)


def _quantil(valores: list[float], p: float) -> float:
    v = sorted(valores)
    return v[min(len(v) - 1, int(p * len(v)))]


def telemetria_latencia_llm() -> dict[str, dict]:
    """`{estagio: {n, p50, p95, p99, max}}` em segundos."""
    with _lock_latencias:
        dados = {k: list(v) for k, v in _latencias_llm.items()}
    return {e: {"n": len(v), "p50": round(_quantil(v, .50), 2),
                "p95": round(_quantil(v, .95), 2),
                "p99": round(_quantil(v, .99), 2), "max": round(max(v), 2)}
            for e, v in sorted(dados.items()) if v}


def resetar_telemetria_latencia_llm() -> None:
    with _lock_latencias:
        _latencias_llm.clear()


PREFIXO_TELEMETRIA_LATENCIA = "Latências do LLM:"


def linha_telemetria_latencia() -> str:
    return (f"{PREFIXO_TELEMETRIA_LATENCIA} "
            f"{json.dumps(telemetria_latencia_llm(), sort_keys=True)}")


def parse_linha_telemetria_latencia(texto: str) -> dict | None:
    """`None` quando a linha não está no stderr — "não sei", não "zero"."""
    for linha in reversed(texto.splitlines()):
        if linha.startswith(PREFIXO_TELEMETRIA_LATENCIA):
            try:
                return json.loads(linha[len(PREFIXO_TELEMETRIA_LATENCIA):])
            except json.JSONDecodeError:
                return None
    return None


def _backoff_llm(tentativa: int) -> float:
    """`2s · 4s` com jitter de ±25% — mesma fórmula do Fetcher (§2.4). O
    jitter evita que várias chamadas do mesmo lote, tropeçando no mesmo
    instante, voltem todas em uníssono."""
    base = LLM_BACKOFF_BASE_SEGUNDOS * (2 ** (tentativa - 1))
    return base * random.uniform(1 - LLM_BACKOFF_JITTER, 1 + LLM_BACKOFF_JITTER)


# Telemetria de retentativa de transporte, acumulada por PROCESSO (v1.9.24).
# Mesmo espírito de `Fetcher.telemetria_retentativa` (§2.4): taxa alta de
# retentativa é sinal de degradação do provider e precisa ficar VISÍVEL, não
# ser absorvida em silêncio. Diferença deliberada do Fetcher: lá a telemetria
# vive num objeto (`Fetcher`) que o harness cria por filme; aqui não há
# objeto equivalente passado a `resposta()` por nenhum chamador hoje — um
# contador de MÓDULO, que uma execução do CLI (um processo) acumula do
# início ao fim, cobre o caso de uso real sem exigir plumbing novo em
# narrador/veredito/scripts só para carregar um objeto que ninguém pediu.
# Onde gravar isto num relatório por filme é decisão de sessão futura (fora
# de escopo aqui) — `telemetria_retentativa_llm()` é o ponto de leitura.
_telemetria_llm = {"n_retentativas": 0, "por_tipo": {}}


def telemetria_retentativa_llm() -> dict:
    """[§3[D], v1.9.24] Retentativas de TRANSPORTE acumuladas nesta execução,
    por todo provider/estágio que passou por `resposta()`."""
    return {"n_retentativas": _telemetria_llm["n_retentativas"],
            "por_tipo": dict(_telemetria_llm["por_tipo"])}


def resetar_telemetria_retentativa_llm() -> None:
    """Zera o contador — para isolar execuções em teste. Um processo novo do
    CLI já começa zerado; produção nunca precisa chamar isto."""
    _telemetria_llm["n_retentativas"] = 0
    _telemetria_llm["por_tipo"] = {}


def _registrar_retentativa_llm(tipo: str) -> None:
    _telemetria_llm["n_retentativas"] += 1
    _telemetria_llm["por_tipo"][tipo] = _telemetria_llm["por_tipo"].get(tipo, 0) + 1


# --- A travessia do limite de PROCESSO (v1.9.25, Entrega 3) ----------------
# O harness de lote (§3[H], `scripts/publicar_catalogo.py`) roda o CLI como
# SUBPROCESSO (`subprocess.run([... "-m", "espectro24.cli" ...])`). O
# contador acima vive no processo FILHO e morre com ele — o pai não consegue
# lê-lo por import, só pelo que o filho escreveu. `stderr` já é capturado
# (`stdout_tail`/`stderr_tail` no log de publicação), então é o canal que
# existe, e uma linha nele é o menor acréscimo possível.
#
# O formato e o parser ficam JUNTOS, de propósito: são as duas metades do
# mesmo contrato, e separá-los é como o mapa de quantificador acabou em duas
# cópias divergentes até a v1.9.21 extrair `quantificador.py`. Quem mudar a
# linha muda o parser no mesmo lugar, ou o teste de ida-e-volta reprova.
PREFIXO_TELEMETRIA_LLM = "Retentativas de transporte do LLM:"


def linha_telemetria_llm() -> str:
    """A linha que o CLI imprime em stderr no fim da execução."""
    tel = telemetria_retentativa_llm()
    return (f"{PREFIXO_TELEMETRIA_LLM} {tel['n_retentativas']} "
            f"{json.dumps(tel['por_tipo'], sort_keys=True)}")


def parse_linha_telemetria_llm(texto: str) -> dict | None:
    """Extrai a telemetria do stderr de um subprocesso do CLI.

    Devolve `None` quando a linha não está lá — que é o caso legítimo de um
    filme publicado por uma versão anterior à v1.9.25, ou de uma execução que
    morreu antes do fim. `None` é "não sei", e o relatório o distingue de
    zero retentativas, que é "sei, e foram zero".
    """
    for linha in reversed(texto.splitlines()):
        if not linha.startswith(PREFIXO_TELEMETRIA_LLM):
            continue
        resto = linha[len(PREFIXO_TELEMETRIA_LLM):].strip()
        n, _, bruto = resto.partition(" ")
        try:
            return {"n_retentativas": int(n), "por_tipo": json.loads(bruto)}
        except (ValueError, json.JSONDecodeError):
            return None
    return None


def _com_retentativa(provider: str, model: str, chamada):
    """[v1.9.25, §3[D]] Executa `chamada()` retentando só erro de TRANSPORTE.

    **A ÚNICA implementação da retentativa no projeto.** Fica aqui, e é
    invocada pelas DUAS funções que efetivamente tocam o SDK
    (`deepseek_resposta` e `_gemini_resposta`) — não pelas camadas de cima.
    Essa é a correção da v1.9.25 sobre a v1.9.24: lá a retentativa estava em
    `resposta()`, que é só UMA das duas portas de entrada do adaptador, e a
    síntese de bucket (§D) entra pela outra (`client_call`), ficando
    descoberta.

    Colocá-la no ponto mais baixo é o que torna "uma implementação, todas as
    camadas" verdadeiro em vez de aspiracional: qualquer camada acima herda,
    e ninguém pode contorná-la sem falar com o SDK direto — que é
    exatamente o que o guard-rail de §3[D] proíbe.

    Classificação de erro, teto, backoff e jitter são os da v1.9.24, sem
    redecisão: só MUDARAM DE LUGAR.
    """
    erros_transporte = _erros_transporte_llm(provider)
    ultimo_erro: BaseException | None = None
    tentativa = 0        # contra o teto de TRANSPORTE (`LLM_MAX_TENTATIVAS`)
    nao_processadas = 0  # [2026-09-14] contra `LLM_RETENTATIVAS_INDISPONIVEL`
    while True:
        try:
            return chamada()
        except LLMIndisponivel as e:
            # Fila cheia ou prazo de parede: UMA retentativa, com espera
            # longa. Esgotando, sobe com o motivo real — nada de
            # `LLMTransportError` genérico por cima do que o provider disse.
            _registrar_retentativa_llm(type(e).__name__)
            nao_processadas += 1
            if nao_processadas > LLM_RETENTATIVAS_INDISPONIVEL:
                raise type(e)(f"{e} [desistiu após {nao_processadas} "
                              "tentativa(s) não processada(s)]") from e
            time.sleep(_backoff_indisponivel())
            continue
        except erros_transporte as e:
            tentativa += 1
            _registrar_retentativa_llm(type(e).__name__)
            ultimo_erro = e
            if tentativa == LLM_MAX_TENTATIVAS:
                break
            time.sleep(_backoff_llm(tentativa))
            continue

    raise LLMTransportError(
        f"{provider}/{model} -> falhou após {LLM_MAX_TENTATIVAS} tentativas "
        f"(erro de transporte): {type(ultimo_erro).__name__}: {ultimo_erro}"
    ) from ultimo_erro


def resposta(system: str, user: str, model: str, *, provider: str,
             max_tokens: int, json_mode: bool, client=None):
    """A chamada crua, com a resposta INTEIRA — inclusive contadores de token.

    Despacha por provider mantendo a assinatura de `deepseek_resposta`, para
    que um chamador troque de provider mudando um argumento, não o caminho.

    **A retentativa de transporte NÃO vive aqui** (v1.9.25) — vive um nível
    abaixo, em `deepseek_resposta`/`_gemini_resposta` (`_com_retentativa`).
    Esta função a herda como qualquer outro chamador. Duplicá-la aqui
    produziria tentativas ANINHADAS (`LLM_MAX_TENTATIVAS²`), e há teste
    dedicado provando que isso não acontece.
    """
    if provider == "featherless":
        from .featherless import resposta as featherless_resposta
        return featherless_resposta(system, user, model, max_tokens=max_tokens,
                                     json_mode=json_mode, client=client)
    if provider == "deepseek":
        return deepseek_resposta(system, user, model, max_tokens=max_tokens,
                                 json_mode=json_mode, client=client)
    if provider == "gemini":
        return _gemini_resposta(system, user, model, max_output_tokens=max_tokens,
                                json_mode=json_mode)
    raise ProviderError(f"provider {provider!r} desconhecido — use um de "
                        f"{sorted(PROVIDER_CLIENTS)}.")


def uso(resp, provider: str) -> dict:
    """Contadores de token no MESMO formato para todo provider.

    As quatro chaves são as que os relatórios de custo do projeto já
    consomem. `cache_miss` do Gemini é DERIVADO (prompt − cacheado) porque a
    API expõe só o cacheado — derivar aqui evita que cada chamador invente a
    própria conta e que dois relatórios discordem sobre o mesmo número.
    Resposta sem contadores devolve zeros em vez de estourar: um provider
    que não expõe `usage` não pode derrubar o pipeline.
    """
    vazio = {"prompt_tokens": 0, "completion_tokens": 0,
             "cache_hit_tokens": 0, "cache_miss_tokens": 0}
    if provider == "featherless":
        u = getattr(resp, "usage", None)
        entrada = int(getattr(u, "prompt_tokens", 0) or 0)
        cacheado = int(getattr(u, "cached_tokens", None) or
                       getattr(getattr(u, "prompt_tokens_details", None), "cached_tokens", 0) or 0)
        return {"prompt_tokens": entrada,
                "completion_tokens": int(getattr(u, "completion_tokens", 0) or 0),
                "cache_hit_tokens": cacheado, "cache_miss_tokens": entrada-cacheado}
    if provider == "deepseek":
        u = getattr(resp, "usage", None)
        if u is None:
            return vazio
        return {
            "prompt_tokens": int(getattr(u, "prompt_tokens", 0) or 0),
            "completion_tokens": int(getattr(u, "completion_tokens", 0) or 0),
            "cache_hit_tokens": int(getattr(u, "prompt_cache_hit_tokens", 0) or 0),
            "cache_miss_tokens": int(getattr(u, "prompt_cache_miss_tokens", 0) or 0),
        }
    if provider == "gemini":
        u = getattr(resp, "usage_metadata", None)
        if u is None:
            return vazio
        entrada = int(getattr(u, "prompt_token_count", 0) or 0)
        cacheado = int(getattr(u, "cached_content_token_count", 0) or 0)
        return {
            "prompt_tokens": entrada,
            "completion_tokens": int(getattr(u, "candidates_token_count", 0) or 0),
            "cache_hit_tokens": cacheado,
            "cache_miss_tokens": max(0, entrada - cacheado),
        }
    return vazio


# ===========================================================================
# Fallback de CONTEÚDO (2026-09-14, ABERTO.md C16)
# ===========================================================================
# O filtro de conteúdo do DeepSeek é DETERMINÍSTICO: a mesma entrada recusada
# uma vez é recusada sempre (`a-brighter-summer-day`, `viewing:1343536508`:
# 3 de 3 passes; o bucket que a contém, na síntese). Sem saída, a recusa
# derruba o filme inteiro. A saída é trocar de provider SÓ para a unidade
# recusada — uma review na classificação, um bucket na síntese.
#
# ESCOPO ESTRITO, e é a razão de existir uma função de detecção em vez de um
# `except` largo: timeout, 5xx, 429, JSON malformado e todo outro 400 seguem
# o tratamento que já tinham. Um fallback que pegasse o erro errado
# mascararia uma falha em vez de resolver uma.
#
# VISIBILIDADE: a unidade processada pelo Gemini carrega a marca
# (`marca_fallback_conteudo`) no próprio dado — registro de passe, linha de
# consenso, bloco de eixos, bucket do resultado — e a troca entra na
# telemetria do processo, com o motivo. Fallback silencioso é o padrão que
# este projeto já pagou duas vezes (consenso descartando filme; `n` de 40
# para 39).

MOTIVO_RECUSA_CONTEUDO = "Content Exists Risk"


class FallbackDeConteudoFalhou(LLMError):
    """O DeepSeek recusou por conteúdo E o fallback não produziu resposta.

    Carrega a `marca` da troca: o registro dessa falha precisa dizer que o
    Gemini foi tentado — uma falha do fallback não pode se passar por uma
    recusa do DeepSeek, nem o contrário.
    """

    def __init__(self, mensagem: str, marca: dict):
        super().__init__(mensagem)
        self.marca = marca


def recusa_de_conteudo(exc: BaseException) -> bool:
    """True SÓ para a recusa do filtro de conteúdo do DeepSeek.

    O que a API devolve (persistido em `resultado/votacao-3/passe_*.jsonl` e
    no log de publicação): HTTP 400, corpo
    `{"error": {"message": "Content Exists Risk", "type":
    "invalid_request_error", "param": null, "code": "invalid_request_error"}}`.
    O SDK da OpenAI levanta `BadRequestError` e já desembrulha `error` em
    `exc.body` (`OpenAI._make_status_error`).

    **O discriminador é a MENSAGEM, e só ela.** `type` e `code`
    (`invalid_request_error`) são os mesmos de qualquer 400 — parâmetro
    inválido, contexto longo demais —, e o status 400 idem. Comparação
    EXATA, não substring nem `str(exc)`: um 400 de outra natureza não tem
    como casar. Se o DeepSeek mudar o texto, o fallback deixa de disparar e o
    filme volta a falhar ALTO, como antes desta função — o modo de falha
    desse desenho é o erro visível, nunca o mascarado.
    """
    import openai

    if not isinstance(exc, openai.BadRequestError):
        return False
    corpo = exc.body
    return isinstance(corpo, dict) and corpo.get("message") == MOTIVO_RECUSA_CONTEUDO


def marca_fallback_conteudo() -> dict:
    """A marca gravada na unidade que trocou de provider."""
    return {"de": "deepseek", "para": FALLBACK_CONTEUDO_PROVIDER,
            "modelo": FALLBACK_CONTEUDO_MODELO,
            "motivo": MOTIVO_RECUSA_CONTEUDO}


# Telemetria por PROCESSO, mesmo desenho e mesma razão de
# `_telemetria_llm` (v1.9.24): um CLI é um processo, e o harness de lote lê
# o que o filho escreveu em stderr. Diferença: aqui importa QUAIS unidades,
# não só quantas — então é lista, não contador. Lock porque a classificação
# roda com 8 threads (`votacao_3.CONCORRENCIA`).
_fallbacks_conteudo: list[dict] = []
_lock_fallbacks = threading.Lock()


def telemetria_fallback_conteudo() -> list[dict]:
    """As trocas de provider por recusa de conteúdo desta execução, em ordem."""
    with _lock_fallbacks:
        return [dict(f) for f in _fallbacks_conteudo]


def resetar_telemetria_fallback_conteudo() -> None:
    """Zera — para isolar execuções em teste."""
    with _lock_fallbacks:
        _fallbacks_conteudo.clear()


def _registrar_fallback_conteudo(estagio: str, unidade: str, marca: dict) -> None:
    with _lock_fallbacks:
        _fallbacks_conteudo.append({"estagio": estagio, "unidade": unidade,
                                    **marca})


PREFIXO_TELEMETRIA_FALLBACK = "Fallbacks de conteúdo do LLM:"


def linha_telemetria_fallback() -> str:
    """A linha que o CLI imprime em stderr no fim da execução — o par de
    `linha_telemetria_llm`, com a lista de unidades em vez de um contador."""
    fb = telemetria_fallback_conteudo()
    return (f"{PREFIXO_TELEMETRIA_FALLBACK} {len(fb)} "
            f"{json.dumps(fb, ensure_ascii=False, sort_keys=True)}")


def parse_linha_telemetria_fallback(texto: str) -> dict | None:
    """`{"n", "unidades"}` a partir do stderr de um subprocesso do CLI.

    `None` quando a linha não está lá (execução anterior a este mecanismo, ou
    que morreu antes do fim) — "não sei", distinto de `n == 0`.
    """
    for linha in reversed(texto.splitlines()):
        if not linha.startswith(PREFIXO_TELEMETRIA_FALLBACK):
            continue
        resto = linha[len(PREFIXO_TELEMETRIA_FALLBACK):].strip()
        n, _, bruto = resto.partition(" ")
        try:
            return {"n": int(n), "unidades": json.loads(bruto)}
        except (ValueError, json.JSONDecodeError):
            return None
    return None


def _motivo_resposta_vazia_gemini(resp) -> str:
    """Por que o Gemini devolveu sem texto — bloqueio do prompt ou término do
    candidato. Só para a mensagem de erro; nenhum campo é obrigatório."""
    feedback = getattr(resp, "prompt_feedback", None)
    bloqueio = getattr(feedback, "block_reason", None) if feedback else None
    candidatos = getattr(resp, "candidates", None) or []
    termino = getattr(candidatos[0], "finish_reason", None) if candidatos else None
    return f"block_reason={bloqueio}, finish_reason={termino}"


def resposta_json_com_fallback(system: str, user: str, model: str, *,
                               max_tokens: int, estagio: str, unidade: str,
                               client=None, provider: str = "deepseek") -> dict:
    """Uma chamada de JSON CURTO sobre UMA review — DeepSeek, e Gemini SÓ se
    o DeepSeek recusar por conteúdo. Serve aos dois estágios que mandam o
    texto da review: a classificação (`votacao_3`) e o verificador de
    `impacto_emocional` (`verificador_impacto`).

    Devolve `{"texto", "provider", "modelo", "uso", "fallback_conteudo"}` —
    o `provider`/`modelo` que DE FATO respondeu, e a marca da troca (`None`
    sem troca). O parsing do JSON continua com o chamador, como antes: um
    JSON inválido do Gemini é o mesmo `ok: False` de um JSON inválido do
    DeepSeek, sem segunda troca.

    Qualquer outra exceção do DeepSeek sobe INTACTA (transporte já retentado
    em `deepseek_resposta`; 4xx sem retentar). `estagio`/`unidade`
    identificam a troca na telemetria.
    """
    if provider == "featherless":
        from .featherless import json_resposta
        return json_resposta(system, user, model, max_tokens=max_tokens,
                              estagio=estagio, unidade=unidade, client=client)
    if provider != "deepseek":
        raise ProviderError(f"provider estruturado desconhecido: {provider}")
    t0 = time.monotonic()
    try:
        resp = deepseek_resposta(system, user, model, max_tokens=max_tokens,
                                 json_mode=True, client=client)
    except Exception as e:
        if not recusa_de_conteudo(e):
            raise
        r = _json_no_fallback(system, user, estagio, unidade)
        r["latencia_s"] = round(time.monotonic() - t0, 2)
        return r
    dt = time.monotonic() - t0
    _registrar_latencia_llm(estagio, dt)
    return {"texto": resp.choices[0].message.content, "provider": "deepseek",
            "modelo": model, "uso": deepseek_uso(resp),
            "fallback_conteudo": None, "latencia_s": round(dt, 2)}


def resposta_classificacao(system: str, user: str, model: str, *,
                           max_tokens: int, unidade: str, client=None,
                           provider: str = "deepseek") -> dict:
    """A chamada de CLASSIFICAÇÃO de uma review (`unidade` =
    `slug/bucket/id/passeN`) — `resposta_json_com_fallback` no estágio
    `classificacao`."""
    return resposta_json_com_fallback(system, user, model,
                                      max_tokens=max_tokens,
                                      estagio="classificacao",
                                      unidade=unidade, client=client,
                                      **({"provider": provider} if provider != "deepseek" else {}))


def _json_no_fallback(system: str, user: str, estagio: str,
                      unidade: str) -> dict:
    """`thinking_budget=0` e o teto de `FALLBACK_CONTEUDO_MAX_TOKENS_JSON` —
    ver a medição em `config.py`. Mesmo prompt, byte a byte: só o transporte
    muda, como em todo o adaptador."""
    marca = marca_fallback_conteudo()
    _registrar_fallback_conteudo(estagio, unidade, marca)
    try:
        resp = _gemini_resposta(
            system, user, FALLBACK_CONTEUDO_MODELO,
            max_output_tokens=FALLBACK_CONTEUDO_MAX_TOKENS_JSON,
            json_mode=True, thinking_budget=0)
    except Exception as e:
        raise FallbackDeConteudoFalhou(
            f"deepseek recusou ({MOTIVO_RECUSA_CONTEUDO}); fallback "
            f"{FALLBACK_CONTEUDO_PROVIDER}/{FALLBACK_CONTEUDO_MODELO} falhou: "
            f"{type(e).__name__}: {e}", marca) from e
    texto = resp.text
    if not texto:
        raise FallbackDeConteudoFalhou(
            f"deepseek recusou ({MOTIVO_RECUSA_CONTEUDO}); fallback "
            f"{FALLBACK_CONTEUDO_PROVIDER}/{FALLBACK_CONTEUDO_MODELO} devolveu "
            f"resposta vazia ({_motivo_resposta_vazia_gemini(resp)})", marca)
    return {"texto": texto, "provider": FALLBACK_CONTEUDO_PROVIDER,
            "modelo": FALLBACK_CONTEUDO_MODELO, "uso": uso(resp, "gemini"),
            "fallback_conteudo": marca}


def _bloqueio_gemini(resp) -> str | None:
    """`prompt_feedback.block_reason` — o filtro de conteúdo do Gemini
    (`PROHIBITED_CONTENT` e afins). Medido no bloco 1 da exceção C22
    (2026-09-23): 9 reviews barradas nos dois passes, sem candidato e sem
    texto — o espelho do `Content Exists Risk` do DeepSeek (C16)."""
    fb = getattr(resp, "prompt_feedback", None)
    br = getattr(fb, "block_reason", None) if fb is not None else None
    return None if br is None else getattr(br, "name", str(br))


def _finish_reason_gemini(resp) -> str | None:
    candidatos = getattr(resp, "candidates", None) or []
    fr = getattr(candidatos[0], "finish_reason", None) if candidatos else None
    return None if fr is None else getattr(fr, "name", str(fr))


# Camada FLEX do Gemini (2026-09-22, ABERTO.md C22): mesmo modelo, 50% do
# preço, síncrona, latência-alvo de 1-15 min e disponibilidade "best-effort"
# (ai.google.dev/gemini-api/docs/flex-inference, lido em 2026-09-22). O
# timeout de rede sobe para cobrir o alvo; sem capacidade (503 esgotado nas
# retentativas, ou 429), a chamada cai na camada PADRÃO — mesmo modelo, preço
# cheio — e o registro diz qual camada respondeu.
TIMEOUT_FLEX_MS = 20 * 60 * 1000


def _sem_capacidade_flex(e: BaseException) -> bool:
    from google.genai import errors as genai_errors

    if isinstance(e, LLMTransportError):
        return True
    return isinstance(e, genai_errors.APIError) and getattr(e, "code", None) in (429, 503)


def resposta_json_gemini(system: str, user: str, *, estagio: str,
                         camada: str | None = None) -> dict:
    """Uma chamada de JSON CURTO sobre UMA review DIRETO no Gemini — sem
    passar pelo DeepSeek. É o caminho da exceção escopada de 2026-09-22
    (os 55 do lote noturno classificados em Gemini por falta de saldo
    DeepSeek, ABERTO.md C22) e do gate que a precedeu.

    Mesmos parâmetros do fallback de conteúdo (`_json_no_fallback`):
    `FALLBACK_CONTEUDO_MODELO`, `thinking_budget=0`, teto de
    `FALLBACK_CONTEUDO_MAX_TOKENS_JSON` — ver a medição em `config.py`.
    `camada="flex"` pede a camada Flex (ver `TIMEOUT_FLEX_MS`); `None` é a
    padrão, a do gate.

    Devolve o mesmo formato de `resposta_json_com_fallback`, com campos a
    mais, porque o `uso()` do Gemini NÃO os enxerga (C15.a):
    - `modelo_efetivo`: o `model_version` DEVOLVIDO pela API, não o nome
      pedido — a lição da C21, onde o campo `modelo` guardava o pedido e o
      dado deixou de saber quem respondeu;
    - `thinking_tokens`: `thoughts_token_count`, cobrado como saída e
      ausente de `uso["completion_tokens"]`;
    - `finish_reason`: `MAX_TOKENS` é o truncamento que a C15.a mediu;
    - `camada`: a camada que DE FATO respondeu (`flex` ou `padrao`), e
      `traffic_type` como a API o devolve.
    Resposta sem texto (bloqueio, truncamento antes do JSON) devolve
    `texto == ""`: vira JSON inválido no chamador, o `ok: False` de sempre.
    """
    t0 = time.monotonic()
    kw = dict(max_output_tokens=FALLBACK_CONTEUDO_MAX_TOKENS_JSON,
              json_mode=True, thinking_budget=0)
    efetiva, motivo = "padrao", None
    if camada == "flex":
        try:
            resp = _gemini_resposta(system, user, FALLBACK_CONTEUDO_MODELO,
                                    service_tier="flex",
                                    timeout_ms=TIMEOUT_FLEX_MS, **kw)
            efetiva = "flex"
        except Exception as e:
            if not _sem_capacidade_flex(e):
                raise
            motivo = f"{type(e).__name__}: {e}"[:200]
            _registrar_retentativa_llm("flex_sem_capacidade")
            resp = _gemini_resposta(system, user, FALLBACK_CONTEUDO_MODELO, **kw)
    elif camada is None:
        resp = _gemini_resposta(system, user, FALLBACK_CONTEUDO_MODELO, **kw)
    else:
        raise ValueError(f"camada {camada!r} desconhecida — use 'flex' ou None")
    dt = time.monotonic() - t0
    _registrar_latencia_llm(estagio, dt)
    um = getattr(resp, "usage_metadata", None)
    tt = getattr(um, "traffic_type", None) if um is not None else None
    return {"texto": resp.text or "", "provider": FALLBACK_CONTEUDO_PROVIDER,
            "modelo": FALLBACK_CONTEUDO_MODELO,
            "modelo_efetivo": getattr(resp, "model_version", None),
            "uso": uso(resp, "gemini"),
            "thinking_tokens": int(getattr(um, "thoughts_token_count", 0) or 0),
            "finish_reason": _finish_reason_gemini(resp),
            "camada": efetiva, "motivo_camada": motivo,
            "traffic_type": None if tt is None else getattr(tt, "name", str(tt)),
            "bloqueio": _bloqueio_gemini(resp),
            "fallback_conteudo": None, "latencia_s": round(dt, 2)}


class ChamadaGeminiExcecao:
    """`(system, user, model) -> str` da exceção C22 na PUBLICAÇÃO (síntese e
    rotulagem dos 55; ABERTO.md C22, Etapa 2). Injetado como `client_call`
    em `synthesize_bucket`/`rotular_output` — o caminho que esses estágios
    sempre aceitaram —, então `PROVIDER_POR_ESTAGIO` não é tocado.

    A chamada é a MESMA do adaptador §D do Gemini (`gemini_client_call`:
    `LLM_MAX_TOKENS`, `thinking_budget=0`, modo JSON) — o caminho que o
    fallback de conteúdo usou em `a-brighter-summer-day`, único precedente de
    síntese em Gemini —, fixada em `FALLBACK_CONTEUDO_MODELO` qualquer que
    seja o `model` recebido. A diferença é que esta guarda a resposta
    inteira de cada chamada: `registros` tem, por chamada, o modelo EFETIVO
    (`model_version`), `finish_reason`, `thinking_tokens` e `uso` — o que
    `gemini_client_call` joga fora ao devolver só o texto."""

    def __init__(self, estagio: str):
        self.estagio = estagio
        self.registros: list[dict] = []

    def __call__(self, system: str, user: str, model: str | None = None) -> str:
        t0 = time.monotonic()
        resp = _gemini_resposta(system, user, FALLBACK_CONTEUDO_MODELO,
                                max_output_tokens=LLM_MAX_TOKENS,
                                json_mode=True, thinking_budget=0)
        dt = time.monotonic() - t0
        _registrar_latencia_llm(self.estagio, dt)
        um = getattr(resp, "usage_metadata", None)
        self.registros.append({
            # a primeira linha da mensagem nomeia a unidade ("Bucket: X" na
            # síntese, "Grupo: X" na rotulagem — `build_user_message` de cada)
            "unidade": user.split("\n", 1)[0],
            "modelo_efetivo": getattr(resp, "model_version", None),
            "finish_reason": _finish_reason_gemini(resp),
            "bloqueio": _bloqueio_gemini(resp),
            "thinking_tokens": int(getattr(um, "thoughts_token_count", 0) or 0),
            "uso": uso(resp, "gemini"), "latencia_s": round(dt, 2)})
        return resp.text or ""

    def resumo(self) -> dict:
        from collections import Counter

        return {"provider": FALLBACK_CONTEUDO_PROVIDER,
                "modelo": FALLBACK_CONTEUDO_MODELO,
                "modelos_efetivos": sorted({str(r["modelo_efetivo"])
                                            for r in self.registros}),
                "n_chamadas": len(self.registros),
                "finish_reason": dict(Counter(str(r["finish_reason"])
                                              for r in self.registros)),
                "bloqueios": [r["unidade"] for r in self.registros
                              if r.get("bloqueio")],
                "chamadas": self.registros}


# --- BATCH do Gemini (2026-09-22, C22) --------------------------------------
# ai.google.dev/gemini-api/docs/batch-mode (lido em 2026-09-22): 50% do preço
# padrão, "designed to complete within a 24-hour turnaround time", expira se
# pendente/rodando por mais de 48 h; `gemini-3.7-flash` lista "Batch API" nas
# capacidades. Entrada por ARQUIVO JSONL (o inline tem teto de 20 MB, e os 55
# passam disso). Mesma configuração, campo a campo, de `resposta_json_gemini`
# — e a resposta de cada pedido sai no MESMO formato dela, com
# `camada="batch"`, para passar pelas mesmas guardas (JSON, provider, modelo
# efetivo, `finish_reason`) no chamador.

def _pedido_batch(chave: str, system: str, user: str) -> dict:
    return {"key": chave, "request": {
        "contents": [{"role": "user", "parts": [{"text": user}]}],
        "systemInstruction": {"parts": [{"text": system}]},
        "generationConfig": {
            "maxOutputTokens": FALLBACK_CONTEUDO_MAX_TOKENS_JSON,
            "responseMimeType": "application/json",
            "thinkingConfig": {"thinkingBudget": 0}}}}


TIMEOUT_DOWNLOAD_BATCH_MS = 10 * 60 * 1000


def _cliente_gemini(timeout_ms: int = LLM_TIMEOUT_MS):
    from google import genai

    _exigir_chave("gemini")
    return genai.Client(api_key=os.environ[PROVIDER_ENV_KEYS["gemini"]],
                        http_options=_http_options_gemini(timeout_ms))


def gemini_batch_submeter(pedidos: list[tuple[str, str, str]], nome: str,
                          dir_trabalho: Path) -> str:
    """`pedidos` = `[(chave, system, user)]`. Grava o JSONL em
    `dir_trabalho`, sobe, cria o job e devolve o NOME do job — que o
    chamador precisa persistir ANTES de qualquer outra coisa (é o único
    jeito de buscar o resultado depois de uma queda)."""
    if len({c for c, _, _ in pedidos}) != len(pedidos):
        raise ValueError("chaves repetidas no batch")
    dir_trabalho.mkdir(parents=True, exist_ok=True)
    arq = dir_trabalho / f"{nome}.entrada.jsonl"
    arq.write_text("".join(json.dumps(_pedido_batch(*p), ensure_ascii=False) + "\n"
                           for p in pedidos), encoding="utf-8")
    client = _cliente_gemini()
    try:
        return _submeter(client, arq, nome)
    except Exception as e:
        if _saldo_gemini_esgotado(e):
            raise _abrir_disjuntor_de_saldo_gemini(e) from e
        raise


def _submeter(client, arq: Path, nome: str) -> str:
    enviado = client.files.upload(file=str(arq),
                                  config={"display_name": nome,
                                          "mime_type": "jsonl"})
    job = client.batches.create(model=FALLBACK_CONTEUDO_MODELO,
                                src=enviado.name,
                                config={"display_name": nome})
    return job.name


def gemini_batch_estado(nome_job: str) -> dict:
    # a referência ao cliente precisa viver até a resposta: um `Client`
    # temporário é coletado e fecha o httpx antes do envio
    client = _cliente_gemini()
    job = client.batches.get(name=nome_job)
    estado = getattr(job.state, "name", str(job.state))
    return {"nome": job.name, "estado": estado,
            "criado": str(job.create_time), "inicio": str(job.start_time),
            "fim": str(job.end_time),
            "arquivo_saida": getattr(job.dest, "file_name", None) if job.dest else None,
            "erro": str(job.error) if job.error else None}


def gemini_batch_resultados(nome_job: str) -> dict[str, dict]:
    """`{chave: resposta}` de um job TERMINADO com sucesso. Cada resposta no
    formato de `resposta_json_gemini` (`camada="batch"`); pedido que falhou
    no batch vem com `erro` e `texto == ""` — o chamador o registra como
    `ok: False`, como qualquer falha."""
    from google.genai import types

    client = _cliente_gemini()
    job = client.batches.get(name=nome_job)
    estado = getattr(job.state, "name", str(job.state))
    if estado != "JOB_STATE_SUCCEEDED":
        raise LLMError(f"batch {nome_job} em {estado}, não em SUCCEEDED")
    # [2026-09-24] O arquivo de resultado é MB, não uma resposta curta: com a
    # rede lenta, o timeout de 180 s das chamadas de LLM estourou no download
    # (`httpx.ReadTimeout`, bloco 3). Download idempotente: cliente com teto
    # próprio e a retentativa de transporte de sempre (`_com_retentativa`).
    cliente_download = _cliente_gemini(timeout_ms=TIMEOUT_DOWNLOAD_BATCH_MS)
    bruto = _com_retentativa("gemini", "files.download",
                             lambda: cliente_download.files.download(
                                 file=job.dest.file_name))
    saida: dict[str, dict] = {}
    for linha in bruto.decode("utf-8").splitlines():
        if not linha.strip():
            continue
        d = json.loads(linha)
        chave = d.get("key")
        if "response" not in d or d.get("error"):
            saida[chave] = {"texto": "", "erro": json.dumps(d.get("error"))[:300],
                            "provider": FALLBACK_CONTEUDO_PROVIDER,
                            "modelo": FALLBACK_CONTEUDO_MODELO, "camada": "batch"}
            continue
        resp, extras = _validar_resposta_batch(d["response"])
        um = getattr(resp, "usage_metadata", None)
        texto = ""
        try:
            texto = resp.text or ""
        except Exception:  # noqa: BLE001 — sem candidato/partes: texto vazio
            texto = ""
        saida[chave] = {
            "texto": texto, "provider": FALLBACK_CONTEUDO_PROVIDER,
            "modelo": FALLBACK_CONTEUDO_MODELO,
            "modelo_efetivo": getattr(resp, "model_version", None),
            "uso": uso(resp, "gemini"),
            "thinking_tokens": int(getattr(um, "thoughts_token_count", 0) or 0),
            "finish_reason": _finish_reason_gemini(resp),
            "camada": "batch", "motivo_camada": None,
            "traffic_type": extras.get("usageMetadata.serviceTier"),
            "bloqueio": _bloqueio_gemini(resp),
            "campos_desconhecidos_do_sdk": extras or None,
            "fallback_conteudo": None, "latencia_s": None}
    return saida


def _validar_resposta_batch(bruto: dict):
    """`GenerateContentResponse` a partir do JSON cru do arquivo de saída.
    A API devolve campos que o SDK instalado (2.12.1) não declara — medido
    em 2026-09-22: `usageMetadata.serviceTier` —, e o modelo pydantic os
    RECUSA (`extra_forbidden`). Remove SÓ os campos acusados como extras e
    os devolve à parte (`{caminho: valor}`), para que nada suma sem
    registro; qualquer outro erro de validação sobe."""
    from pydantic import ValidationError
    from google.genai import types
    import copy

    d = copy.deepcopy(bruto)
    extras: dict = {}
    for _ in range(20):
        try:
            return types.GenerateContentResponse.model_validate(d), extras
        except ValidationError as e:
            erros = e.errors()
            if not erros or any(x["type"] != "extra_forbidden" for x in erros):
                raise
            for x in erros:
                *pais, folha = x["loc"]
                alvo = d
                for k in pais:
                    alvo = alvo[k]
                extras[".".join(map(str, x["loc"]))] = alvo.pop(folha)
    raise LLMError("resposta de batch com campos extras demais")


class _ChamadaComFallback:
    """`(system, user) -> str` para UMA unidade de síntese (um bucket).

    Envolve o `client_call` resolvido. Na primeira recusa de conteúdo troca
    para `gemini_client_call` — o adaptador §D do Gemini, que foi o de
    produção desta etapa até a v1.8.0 — e FICA nele: as retentativas do
    bucket (JSON inválido, idioma/escopo) mandam o mesmo texto, que o
    DeepSeek recusaria de novo, e o bucket termina com um provider só.
    `habilitado=False` (client injetado, ou provider que não é DeepSeek) é o
    comportamento de antes, sem desvio nenhum.
    """

    def __init__(self, call, model: str, *, habilitado: bool, unidade: str):
        self._call, self.modelo = call, model
        self._habilitado, self._unidade = habilitado, unidade
        self.fallback: dict | None = None

    def __call__(self, system: str, user: str) -> str:
        if self.fallback is None:
            try:
                t0 = time.monotonic()
                texto = self._call(system, user, self.modelo)
                if self._habilitado:
                    _registrar_latencia_llm("sintese", time.monotonic() - t0)
                return texto
            except Exception as e:
                if not (self._habilitado and recusa_de_conteudo(e)):
                    raise
                self.fallback = marca_fallback_conteudo()
                _registrar_fallback_conteudo("sintese", self._unidade,
                                             self.fallback)
                self._call = gemini_client_call
                self.modelo = FALLBACK_CONTEUDO_MODELO
        try:
            # `or ""`: bloqueio do lado do Gemini devolve `text=None`; vazio
            # vira JSON inválido, o caminho de falha que o bucket já tem.
            return self._call(system, user, self.modelo) or ""
        except Exception as e:
            raise FallbackDeConteudoFalhou(
                f"deepseek recusou ({MOTIVO_RECUSA_CONTEUDO}) o bucket "
                f"{self._unidade}; fallback {FALLBACK_CONTEUDO_PROVIDER}/"
                f"{FALLBACK_CONTEUDO_MODELO} falhou: {type(e).__name__}: {e}",
                self.fallback) from e


def provider_do_estagio(estagio: str, explicit: str | None = None) -> str:
    """Resolve o provider de um ESTÁGIO do pipeline (v1.9.8).

    `explicit` (`--provider`) força todos os estágios — é o override manual.
    Sem ele, vale `PROVIDER_POR_ESTAGIO`. A chave correspondente precisa
    estar no ambiente, e o erro nomeia o ESTÁGIO junto da chave: saber que
    falta `GEMINI_API_KEY` sem saber que é a narrativa que não vai rodar
    manda o leitor caçar a resposta no código.
    """
    if estagio not in PROVIDER_POR_ESTAGIO:
        raise ProviderError(
            f"estágio {estagio!r} desconhecido — use um de "
            f"{sorted(PROVIDER_POR_ESTAGIO)}.")
    if explicit is not None:
        return detect_provider(explicit)
    provider = PROVIDER_POR_ESTAGIO[estagio]
    env = PROVIDER_ENV_KEYS[provider]
    if not os.environ.get(env):
        raise ProviderError(
            f"estágio {estagio!r} usa o provider {provider!r}, mas {env} não "
            f"está definida no ambiente (ver PROVIDER_POR_ESTAGIO em "
            f"config.py; --provider força outro).")
    return provider


def modelo_do_estagio(estagio: str, provider: str | None = None) -> str:
    """Modelo default do estágio; com `provider` explícito, o default dele."""
    if provider and provider != PROVIDER_POR_ESTAGIO.get(estagio):
        return PROVIDER_DEFAULT_MODELS[provider]
    return MODELO_POR_ESTAGIO[estagio]


def featherless_client():
    from openai import OpenAI
    return OpenAI(api_key=os.environ["FEATHERLESS_API_KEY"],
                  base_url=os.environ.get("FEATHERLESS_BASE_URL", "https://api.featherless.ai/v1"),
                  timeout=LLM_TIMEOUT_MS / 1000, max_retries=0)


def _featherless_sdk_create(client, kwargs):
    return client.chat.completions.create(**kwargs)


def featherless_client_call(system, user, model):
    from .featherless import resposta
    resp = resposta(system, user, model, max_tokens=LLM_MAX_TOKENS, json_mode=True)
    return resp.choices[0].message.content or ""


def featherless_client_call_prosa(system, user, model):
    from .featherless import resposta
    resp = resposta(system, user, model, max_tokens=PROSA_MAX_TOKENS, json_mode=False)
    return resp.choices[0].message.content or ""


def local_client_call(system, user, model):
    from .sintese_local import client_call_local
    return client_call_local(system, user, model)


PROVIDER_CLIENTS = {
    "local": local_client_call,
    "featherless": featherless_client_call,
    "anthropic": anthropic_client_call,
    "gemini": gemini_client_call,
    "deepseek": deepseek_client_call,
}

# v1.6.0: adaptadores das etapas de PROSA (§D2 narrador, §E2 editor) — thinking
# fixo + teto folgado. A síntese por bucket (§D) continua em PROVIDER_CLIENTS.
PROVIDER_CLIENTS_PROSA = {
    "featherless": featherless_client_call_prosa,
    "anthropic": anthropic_client_call_prosa,
    "gemini": gemini_client_call_prosa,
    "deepseek": deepseek_client_call_prosa,
}


def detect_provider(explicit: str | None = None) -> str:
    """Resolve qual provider usar (CLI §B2/Tarefa 2).

    Prioridade: `explicit` (--provider) > chave única presente no ambiente.
    Ambas as chaves presentes sem --provider, ou nenhuma chave presente,
    são erro — a spec exige decisão explícita nesses casos, não um default
    silencioso. Mesmo com `explicit`, a chave correspondente precisa estar
    presente — falha aqui em vez de só na hora da chamada real, para que o
    CLI possa recusar antes de gastar qualquer requisição de coleta.
    """
    if explicit == "local":
        # Ollama local (`sintese_local.py`): sem chave de API, só por pedido explícito. Fica FORA de
        # `PROVIDER_ENV_KEYS`, então a detecção automática por chave nunca o escolhe.
        return "local"
    if explicit is not None:
        if explicit not in PROVIDER_CLIENTS:
            raise ProviderError(
                f"provider {explicit!r} desconhecido — use um de "
                f"{sorted(PROVIDER_CLIENTS)}."
            )
        if not os.environ.get(PROVIDER_ENV_KEYS[explicit]):
            raise ProviderError(
                f"--provider {explicit} escolhido, mas "
                f"{PROVIDER_ENV_KEYS[explicit]} não está definida no ambiente."
            )
        return explicit

    presentes = [p for p, env in PROVIDER_ENV_KEYS.items() if os.environ.get(env)]
    if len(presentes) == 1:
        return presentes[0]
    if not presentes:
        chaves = " ou ".join(PROVIDER_ENV_KEYS.values())
        raise ProviderError(
            f"nenhuma chave de API encontrada ({chaves}) — defina uma delas "
            f"ou passe --provider explicitamente."
        )
    raise ProviderError(
        f"múltiplas chaves de API presentes ({', '.join(presentes)}) — "
        f"especifique --provider {{{','.join(sorted(PROVIDER_CLIENTS))}}}."
    )


def _resolve_call_and_model(client_call, model, provider, prosa: bool = False):
    """Resolve (call, model) para uma etapa LLM — compartilhado por
    `synthesize_bucket` [D], `narrate_output` [D2] e `editar_narrativa` [E2].
    Client custom sem provider conhecido cai no default histórico
    (`MODEL_DEFAULT`); caso contrário o default de modelo segue o provider
    resolvido.

    v1.6.0: `prosa=True` seleciona os adaptadores de PROSA (thinking fixo +
    teto folgado, ver `config.py`). Um `client_call` injetado (testes) é
    respeitado como sempre — a escolha de adaptador só vale quando o cliente
    não foi fornecido."""
    if client_call is not None:
        return client_call, (model or MODEL_DEFAULT)
    resolved_provider = detect_provider(provider)
    clients = PROVIDER_CLIENTS_PROSA if prosa else PROVIDER_CLIENTS
    if resolved_provider not in clients:
        raise ProviderError(f"provider {resolved_provider!r} não serve a etapa de "
                            f"{'prosa' if prosa else 'síntese'}")
    return clients[resolved_provider], (model or PROVIDER_DEFAULT_MODELS[resolved_provider])


def build_user_message(bucket: BucketResult) -> str:
    reviews = bucket.reviews_analisadas
    linhas = [
        f"Bucket: {bucket.nome}",
        f"Total de reviews analisadas neste bucket: {len(reviews)}",
        "",
        "Reviews (nota em estrelas + texto completo):",
    ]
    for i, r in enumerate(reviews, 1):
        linhas.append(f"[{i}] nota={r.rating} estrelas:")
        linhas.append(r.effective_text)
        linhas.append("")
    return "\n".join(linhas)


def _strip_fences(text: str) -> str:
    t = text.strip()
    if t.startswith("```"):
        t = t.split("\n", 1)[1] if "\n" in t else t
        if t.endswith("```"):
            t = t[: -3]
        # remove possível "json" na primeira linha
        if t.lstrip().lower().startswith("json"):
            t = t.lstrip()[4:]
    return t.strip()


def _parse_llm_json(raw: str) -> dict:
    return json.loads(_strip_fences(raw))


def _estrutura_de_temas_valida(data) -> bool:
    """O que `_construir_temas` precisa para não estourar: um objeto cujo `temas` é
    ausente/nulo ou lista de objetos. Resposta de modelo pequeno com `temas: [3, 5]`
    levantaria AttributeError (DESVIO_P04): vale como JSON inválido."""
    if not isinstance(data, dict):
        return False
    temas = data.get("temas")
    return temas is None or (isinstance(temas, list) and all(isinstance(t, dict) for t in temas))


def _parse_sintese(raw: str) -> dict:
    """`_parse_llm_json` + a estrutura que a síntese supõe (estrutura impossível = `ValueError`,
    o mesmo caminho do JSON inválido: retentativa e, depois, "Falha ao obter JSON válido")."""
    data = _parse_llm_json(raw)
    if not _estrutura_de_temas_valida(data):
        raise ValueError("JSON com estrutura de temas impossível")
    return data


# --- Validações pós-parsing (código, não prompt) — SPEC §D, v1.1.2 ---
# Rede de segurança/telemetria: o preâmbulo de papel (build_system_prompt) é
# a defesa principal contra vazamento de escopo; estas checagens são baratas
# e propositalmente imperfeitas (heurísticas), não substituem revisão humana.

_ASPAS_CHARS = "\"'“”‘’«»‹›"


_ASPAS_RE = re.compile(r"\\?[" + re.escape(_ASPAS_CHARS) + r"]")


def _remover_aspas(texto: str) -> tuple[str, bool]:
    """Remoção MECÂNICA (não reescrita) de aspas de citação. Retorna
    (texto_limpo, houve_remocao).

    v1.7.1 — bugfix: a remoção trocava só o CARACTERE de aspas por "", então
    uma citação escapada (`\\"A Cura\\"`, do jeito que o texto às vezes sai
    de dentro de um valor JSON) virava `\\A Cura\\` — a aspas sumia, a
    contrabarra de escape ficava, publicada ao vivo em `cure` e
    `the-invite-2026` (v1.7.0). Agora a contrabarra que precede a aspas é
    removida junto, como uma unidade — nunca uma contrabarra sozinha em
    outro lugar do texto, só a que está imediatamente antes de uma aspas.
    """
    if not any(c in texto for c in _ASPAS_CHARS):
        return texto, False
    limpo = _ASPAS_RE.sub("", texto)
    limpo = re.sub(r"[ \t]{2,}", " ", limpo).strip()
    return limpo, True


# Heurística de stopwords — mesma família da usada em scripts/compare_models.py
# (checagem factual de idioma), agora promovida a validação de produção.
_STOPWORDS_PT = {
    "de", "da", "do", "das", "dos", "que", "para", "com", "uma", "um", "e",
    "os", "as", "não", "mais", "como", "por", "sobre", "são", "foi", "ao",
    "à", "às", "seu", "sua", "entre", "também", "muito", "há", "este",
    "esta", "esse", "essa", "mas", "ou", "já", "só", "sem", "pelo", "pela",
}
_STOPWORDS_EN = {
    "the", "and", "of", "to", "in", "is", "for", "with", "on", "are", "as",
    "this", "that", "by", "from", "or", "an", "its", "be", "was", "were",
    "but", "not", "at", "it", "his", "her", "their", "than", "into",
}


def _idioma_e_pt_br(texto: str) -> bool:
    """True se pt-BR OU indeterminado (sem stopwords de nenhum idioma) — a
    ausência de evidência não vira falso positivo de violação."""
    palavras = [w.strip(".,;:!?()\"'").lower() for w in texto.split()]
    n_pt = sum(1 for w in palavras if w in _STOPWORDS_PT)
    n_en = sum(1 for w in palavras if w in _STOPWORDS_EN)
    if n_pt == 0 and n_en == 0:
        return True
    return n_pt >= n_en


def _texto_para_checagem_idioma(temas: list[Tema], observacao_geral: str) -> str:
    partes = [t.tema for t in temas] + [t.exemplo_parafraseado for t in temas]
    partes.append(observacao_geral)
    return " ".join(partes)










# Marcadores de vazamento de escopo (generalização do bucket p/ o filme
# inteiro) — lista propositalmente pequena e literal, não é NLP.
_MARCADORES_ESCOPO = [
    "a maioria dos críticos", "o consenso", "os críticos consideram",
    "amplamente aclamado", "amplamente rejeitado",
]

def _tem_marcador_de_escopo(observacao_geral: str) -> bool:
    texto = observacao_geral.lower()
    return any(m in texto for m in _MARCADORES_ESCOPO)

# Marcadores de PREVALÊNCIA entre grupos (v1.2.1) — a prosa narrativa
# apresentando a cota de amostragem como distribuição da recepção (comparar
# tamanhos de grupo / inferir prevalência global). Heurística acento-sensível
# como as demais: rede de segurança/telemetria; a defesa principal é a
# invariante (c) do prompt §D2. Lista mínima, literal, não é NLP.
_MARCADORES_PREVALENCIA = [
    "maioria dos espectadores", "maioria do público", "minoria",
    "grupo maior", "grupo menor", "igualmente expressivo",
    "polarizada", "dividida", "consenso",
]

def _tem_marcador_de_prevalencia(texto: str) -> bool:
    t = texto.lower()
    return any(m in t for m in _MARCADORES_PREVALENCIA)


def _n_quantidade_pendente(temas: list[Tema]) -> int:
    """Quantos temas ainda têm expressão da lista congelada do M1 depois da guarda: no exemplo
    (`quantidade_pendente`) ou no nome do tema, que a guarda não reescreve."""
    return sum(1 for t in temas if t.quantidade_pendente or tem_quantidade(t.tema))


def _construir_temas(data: dict, n_analisadas: int) -> list[Tema]:
    """Constrói a lista de Tema a partir do JSON parseado: clamp do
    numerador (v1.1.1) + remoção mecânica de aspas (v1.1.2)."""
    temas = []
    for t in (data.get("temas") or [])[:MAX_TEMAS]:
        try:
            bruto = int(t.get("mencoes_aproximadas", 0))
        except (TypeError, ValueError):
            bruto = 0
        clampado = max(0, min(bruto, n_analisadas))
        foi_clampado = clampado != bruto

        exemplo_bruto = str(t.get("exemplo_parafraseado", ""))
        exemplo_limpo, aspas_removidas = _remover_aspas(exemplo_bruto)
        # Guarda de quantidade: reescrita determinística, vale para qualquer
        # provider. Nunca remove nem reordena tema; só o texto do exemplo.
        guarda = reescrever_quantidade(exemplo_limpo)

        temas.append(Tema(
            tema=str(t.get("tema", "")),
            mencoes_aproximadas=clampado,
            n_reviews_analisadas=n_analisadas,
            exemplo_parafraseado=guarda.texto,
            mencoes_clampadas=foi_clampado,
            mencoes_valor_original=bruto if foi_clampado else None,
            aspas_removidas=aspas_removidas,
            quantidade_reescrita=guarda.alterado,
            exemplo_antes_da_guarda=exemplo_limpo if guarda.alterado else None,
            quantidade_pendente=guarda.residual,
        ))
    temas.sort(key=lambda x: x.mencoes_aproximadas, reverse=True)  # §D.3
    return temas


def aplicar_fallback_quantidade(chamar, system: str, user: str, n_analisadas: int,
                                temas: list[Tema], observacao_geral: str,
                                idioma_ok: bool, escopo_ok: bool,
                                ) -> tuple[list[Tema], str, bool, bool, str | None]:
    """Fallback da guarda de quantidade (2026-11-23).

    A guarda reescreve o que tem regra segura; o que sobrou (`quantidade_pendente`, ou palavra da
    lista no nome do tema) ganha UMA nova chamada deste bucket com reforço. Aceita só se mantiver o
    MESMO número de temas (nenhum bullet é removido, juntado ou criado), não piorar idioma/escopo e
    reduzir os pendentes; senão fica o texto original, pendente e marcado. Erro da chamada extra não
    derruba um bucket já válido. Sem pendente, não chama e devolve `None` no desfecho.

    Devolve `(temas, observacao_geral, idioma_ok, escopo_ok, desfecho)`; o desfecho é um de
    "aceito" | "recusado_n_bullets" | "recusado_sem_ganho" | "recusado_json" | "recusado_validacao" |
    "recusado_erro_chamada" | None.
    """
    if not _n_quantidade_pendente(temas):
        return temas, observacao_geral, idioma_ok, escopo_ok, None
    fallback_q = "recusado_sem_ganho"
    try:
        raw_q = chamar(system + _REFORCO_QUANTIDADE, user)
        data_q = _parse_sintese(raw_q)
        temas_q = _construir_temas(data_q, n_analisadas)
        obs_q = str(data_q.get("observacao_geral", ""))
    except (ValueError, json.JSONDecodeError):
        return temas, observacao_geral, idioma_ok, escopo_ok, "recusado_json"
    except LLMError:
        return temas, observacao_geral, idioma_ok, escopo_ok, "recusado_erro_chamada"
    idioma_q = _idioma_e_pt_br(_texto_para_checagem_idioma(temas_q, obs_q))
    escopo_q = not _tem_marcador_de_escopo(obs_q)
    if len(temas_q) != len(temas):
        fallback_q = "recusado_n_bullets"
    elif (idioma_ok and not idioma_q) or (escopo_ok and not escopo_q):
        fallback_q = "recusado_validacao"
    elif _n_quantidade_pendente(temas_q) < _n_quantidade_pendente(temas):
        return temas_q, obs_q, idioma_q, escopo_q, "aceito"
    return temas, observacao_geral, idioma_ok, escopo_ok, fallback_q


def synthesize_bucket(bucket: BucketResult, client_call=None,
                      model: str | None = None,
                      provider: str | None = None, *,
                      slug: str | None = None,
                      fallback_quantidade: bool = True) -> BucketResult:
    """Preenche `bucket.temas` e `bucket.observacao_geral`.

    Buckets sem análise (§C piso) NÃO chamam o LLM. Reviews enviadas usam
    SEMPRE texto completo (garantido por C'). Uma retentativa em JSON inválido.

    Provider (v1.1.1): se `client_call` for omitido, resolve o adaptador via
    `provider` (--provider) ou auto-detecção pela chave de API presente no
    ambiente (`detect_provider`) — ver GATE de ambiguidade lá. O modelo
    default também passa a depender do provider resolvido
    (`PROVIDER_DEFAULT_MODELS`), a menos que `model` seja passado explicitamente.

    Validações pós-parsing (v1.1.2, código não-prompt):
    - Aspas em `exemplo_parafraseado`: removidas mecanicamente, SEM
      retentativa (correção barata, não precisa de nova chamada). Flag
      `aspas_removidas` por tema.
    - Idioma e escopo: verificados juntos; se qualquer um falhar, UMA
      retentativa COMBINADA (mesma chamada cobre os dois — mantém o
      orçamento de chamadas previsível). Se persistir, aceita o resultado da
      retentativa e sinaliza `idioma_invalido`/`escopo_suspeito` no bucket
      (visível no render) em vez de insistir indefinidamente.
    """
    if bucket.modo == "sem_analise":
        bucket.observacao_geral = (
            f"Bucket sem análise temática: apenas {bucket.n_validas} review(s) "
            f"válida(s) (piso é 3)."
        )
        return bucket

    # Fallback de conteúdo (2026-09-14): só no caminho de produção — client
    # resolvido aqui, e resolvido para DeepSeek. Client injetado (testes,
    # scripts de comparação) segue exatamente como antes.
    habilitado = False
    if client_call is None:
        provider = detect_provider(provider)
        habilitado = provider == "deepseek"
    call, model = _resolve_call_and_model(client_call, model, provider)
    if provider == "featherless" and client_call is None:
        from .featherless import contexto
        original_call = call
        def call(system, user, model):
            with contexto("sintese", slug, bucket.nome):
                return original_call(system, user, model)
    chamar = _ChamadaComFallback(call, model, habilitado=habilitado,
                                 unidade=bucket.nome)

    system = build_system_prompt(bucket.nome)
    user = build_user_message(bucket)
    n_analisadas = len(bucket.reviews_analisadas)

    data = None
    for tentativa in range(2):  # chamada + 1 retentativa de JSON inválido (§D)
        raw = chamar(system, user)
        try:
            data = _parse_sintese(raw)
            break
        except (ValueError, json.JSONDecodeError):
            if tentativa == 1:
                bucket.observacao_geral = "Falha ao obter JSON válido do LLM."
                bucket.fallback_conteudo = chamar.fallback
                return bucket

    temas = _construir_temas(data, n_analisadas)
    observacao_geral = str(data.get("observacao_geral", ""))

    idioma_ok = _idioma_e_pt_br(_texto_para_checagem_idioma(temas, observacao_geral))
    escopo_ok = not _tem_marcador_de_escopo(observacao_geral)

    if not idioma_ok or not escopo_ok:
        raw_retry = chamar(system + _REFORCO_VALIDACAO, user)
        try:
            data_retry = _parse_sintese(raw_retry)
            temas = _construir_temas(data_retry, n_analisadas)
            observacao_geral = str(data_retry.get("observacao_geral", ""))
            idioma_ok = _idioma_e_pt_br(
                _texto_para_checagem_idioma(temas, observacao_geral))
            escopo_ok = not _tem_marcador_de_escopo(observacao_geral)
        except (ValueError, json.JSONDecodeError):
            pass  # retentativa não parseou -> mantém o resultado original

    # Fallback da guarda de quantidade (ver `aplicar_fallback_quantidade`): UMA nova chamada deste
    # bucket com reforço, só se sobrou `quantidade_pendente`.
    fallback_q = None
    if fallback_quantidade:
        temas, observacao_geral, idioma_ok, escopo_ok, fallback_q = aplicar_fallback_quantidade(
            chamar, system, user, n_analisadas, temas, observacao_geral, idioma_ok, escopo_ok)

    bucket.temas = temas
    bucket.observacao_geral = observacao_geral
    bucket.idioma_invalido = not idioma_ok
    bucket.escopo_suspeito = not escopo_ok
    bucket.quantidade_fallback = fallback_q
    bucket.fallback_conteudo = chamar.fallback
    return bucket


# =====================================================================
# [D2] Narrador — etapa PÓS-síntese (SPEC §D2, v1.2.0)
# =====================================================================
# Recebe EXCLUSIVAMENTE o JSON validado (dict de saída de build_output —
# temas/números/observacoes, NUNCA reviews brutas) e reescreve como prosa.
# A saída volta como JSON {"narrativa": "<texto>"} para reusar os mesmos
# adaptadores (modo JSON nativo) e o parsing defensivo do §D.



# --- Regra (c): as DUAS variantes (v1.4.0) ---
# Sem distribuição real de notas, vale a proibição total da v1.2.1 (o dado
# que justificaria falar de prevalência não existe). Com distribuição, a
# regra INVERTE: o peso passa a ser obrigatório e ancorado no share real.
# Só esta regra muda entre as variantes — todo o resto do prompt é
# byte-idêntico, para que a comparação A/B isole a mudança.













# --- Quantificador pré-computado (v1.2.3; extraído na v1.9.21) ---
# A tabela de faixas, a resolução de empate e o racional inteiro mudaram de
# ENDEREÇO, não de conteúdo: vivem em `quantificador.py`, um módulo sem
# nenhuma dependência, porque `briefing.py` já mantinha uma cópia por valor
# só para não importar este arquivo (que importa SDKs) e o estágio [V]
# (§3[V]) seria a terceira cópia. Os nomes abaixo continuam existindo como
# os pontos de entrada históricos deste módulo — `conferencia_quantificador`
# e `render.py` os consomem — mas apontam para a implementação única.
# Portão de equivalência da extração: `tests/test_quantificador.py`.
_BANDAS_QUANTIFICADOR_FRACA_PARA_FORTE = _q.BANDAS_FRACA_PARA_FORTE
_fracao_percentual = _q.fracao_percentual
_rotulo_quantificador = _q.rotulo


def _fracao_e_rotulo(tema: dict) -> tuple[int, str]:
    """(fração%, rótulo) pré-computados para um tema (dict com as chaves
    mencoes_aproximadas/n_reviews_analisadas, como em output['buckets'][i]['temas'])."""
    pct = _fracao_percentual(
        tema.get("mencoes_aproximadas", 0) or 0,
        tema.get("n_reviews_analisadas", 0) or 0,
    )
    return pct, _rotulo_quantificador(pct)






# --- v1.4.1: telemetria POR PAR {quantificador, tema} ---
# Motivação (3ª ocorrência do mesmo modo de falha): na v1.4.0 a narrativa de
# `the-invite-2026` escreveu "Quase todos" para o tema "Atuações e química do
# elenco" (20/30 = 67%, rótulo pré-computado "a maioria"). A rede de
# segurança da v1.2.3 é de nível de BUCKET — ela só pergunta se ALGUM tema do
# filme tem fração >=80% — e outro tema do mesmo grupo tinha 83%, dando
# lastro. Nenhuma checagem via prosa consegue saber a QUAL tema um "quase
# todos" solto se refere; por isso o próprio narrador passa a DECLARAR o par,
# no mesmo padrão de `consensos_usados` (v1.3.1), e o código confere par a par
# contra o rótulo pré-computado. O LLM continua sem decidir número ou rótulo:
# ele só declara o que usou, e o código julga.












def conferencia_quantificador(output: dict, tema_nome: str) -> tuple[int, str] | None:
    """(fração%, rótulo pré-computado) do tema com esse nome exato, ou None se
    ele não existir no relatório. Usada pelo render para exibir, ao lado de
    cada par declarado, o número real contra o qual ele foi conferido —
    telemetria legível, não só um booleano de flag."""
    for b in output.get("buckets", []):
        for t in b.get("temas") or []:
            if str(t.get("tema", "")) == tema_nome:
                return _fracao_e_rotulo(t)
    return None


# --- Peso pré-computado por grupo (v1.4.0) ---
# MESMO princípio da v1.2.3 (quantificador) e da v1.1.1 (denominador): o LLM
# não escolhe o rótulo, o CÓDIGO escolhe. Aqui o insumo é o `share_real` do
# bucket (percentual inteiro vindo do histograma real), não a cota de coleta.
#
# Faixas na ordem do mais FRACO ao mais FORTE; cada uma é
# (rótulo, limite_inferior_inclusive, limite_superior, superior_inclusive).
# "uma pequena minoria" é a única com superior EXCLUSIVO (pct < 10).
#
# Resolução de fronteira (itera do mais fraco pro mais forte, primeiro match
# vence) — MESMA convenção da v1.2.3, "na dúvida, o rótulo mais fraco":
#   pct == 10 -> "uma minoria"            (pequena minoria exige pct < 10)
#   pct == 25 -> "uma minoria"            (empata com parcela expressiva)
#   pct == 45 -> "uma parcela expressiva" (empata com a maioria)
#   pct == 70 -> "a maioria"              (empata com a grande maioria)
# Nota: por isso "a grande maioria" começa de fato em 71%, não em 70% —
# subestimar o peso é aceitável, inflar não é.
# v1.6.0 — faixa NOVA no extremo fraco: "uma fração mínima" (<5%). Motivo
# (observado em `cidade-de-deus`, shares 91/8/1): 8% e 1% recebiam ambos
# "uma pequena minoria", achatando uma diferença de OITO VEZES entre os dois
# grupos minoritários. A faixa nova separa o "muito pouco" do "quase nada"
# sem tocar nas demais fronteiras. Convenção de desempate inalterada (itera
# do mais fraco ao mais forte, primeiro match vence => `pct == 5` resolve
# para "uma pequena minoria", o mais fraco dos dois que batem).
_BANDAS_PESO_FRACA_PARA_FORTE = [
    ("uma fração mínima", 0, 5, False),
    ("uma pequena minoria", 5, 10, False),
    ("uma minoria", 10, 25, True),
    ("uma parcela expressiva", 25, 45, True),
    ("a maioria", 45, 70, True),
    ("a grande maioria", 70, 100, True),
]


def _rotulo_peso(pct: int) -> str:
    """Rótulo determinístico para um share real (0-100)."""
    for rotulo, lo, hi, hi_inclusive in _BANDAS_PESO_FRACA_PARA_FORTE:
        if pct < lo:
            continue
        if (hi_inclusive and pct <= hi) or (not hi_inclusive and pct < hi):
            return rotulo
    return "a grande maioria"  # pct > 100 não deveria ocorrer; fallback seguro


def _rotulo_peso_completo(pct: int) -> str:
    """Forma como o narrador deve escrever: rótulo + percentual, sempre
    juntos — o percentual é o que impede o rótulo de virar retórica solta."""
    return f"{_rotulo_peso(pct)} das notas (~{pct}%)"


def _rotulos_ate(rotulo: str) -> list[str]:
    """O rótulo dado + todos os MAIS FRACOS que ele.

    O prompt permite descer de força ("a grande maioria" -> "a maioria") mas
    nunca subir; a checagem de ancoragem aceita exatamente esse conjunto.
    """
    ordem = [r for r, _, _, _ in _BANDAS_PESO_FRACA_PARA_FORTE]
    return ordem[: ordem.index(rotulo) + 1] if rotulo in ordem else [rotulo]


# --- Marcação de perspectiva pré-computada (v1.5.0) ---
# Motivação: a regra de REGISTRO (v1.5.0) reduz os verbos de reporte a no
# máximo 1 por movimento — mas isso tem um efeito colateral: a fala de um
# grupo minoritário, sem "eles apontam que", pode soar como fato do narrador,
# porque chega depois de o texto já ter estabelecido a leitura dominante. A
# marcação é pré-computada a partir do share_real (MESMO princípio das demais
# pré-computações do §D2: o LLM não decide o valor, só o usa) — depende do
# dado real, por isso só existe quando há distribuição (o mesmo motivo pelo
# qual não dá para usar a COTA de coleta aqui: usar 50/20/30 apresentaria a
# cota como se fosse prevalência, o exato defeito que a v1.2.1 proíbe).
#
# Limiares (ponto de partida, calibráveis — não há evidência empírica ainda
# que os justifique com precisão, ao contrário das faixas de quantificador/
# peso, que vieram de casos reais observados):
#   share > dominante/3   -> "nenhuma"     (grupo grande o bastante por si)
#   share <= dominante/3  -> "simples"     (1 marcador em algum lugar do trecho)
#   share <= dominante/10 -> "antecipada"  (marcador ANTES da 1ª afirmação)
# A condição mais restritiva (antecipada) é checada primeiro: um share que
# satisfaz dominante/10 também satisfaz dominante/3, e "antecipada" implica
# "simples" (o marcador continua lá, só que mais cedo).
def _dominante_share(pesos: dict[str, tuple[int, str]]) -> int | None:
    """Maior share_real entre os grupos com peso, ou None se `pesos` vazio
    (sem distribuição — não há o que ser dominante)."""
    if not pesos:
        return None
    return max(pct for pct, _rot in pesos.values())


def _marcacao_perspectiva(pct: int, dominante: int | None) -> str:
    """Classifica um grupo (nenhuma/simples/antecipada) a partir do seu
    share_real e do share_real do grupo dominante do filme."""
    if not dominante:  # None ou 0 -> nada é dominante o bastante para exigir
        return "nenhuma"
    if pct <= dominante / 10:
        return "antecipada"
    if pct <= dominante / 3:
        return "simples"
    return "nenhuma"


def _marcacoes_por_bucket(pesos: dict[str, tuple[int, str]]) -> dict[str, str]:
    """{bucket: marcacao_perspectiva} para os buckets que TÊM share real.
    Vazio quando `pesos` é vazio (sem distribuição) — mesmo padrão de
    `_pesos_por_bucket`: o vazio é o próprio fallback, sem flag extra."""
    dominante = _dominante_share(pesos)
    return {nome: _marcacao_perspectiva(pct, dominante)
            for nome, (pct, _rot) in pesos.items()}


def _pesos_por_bucket(output: dict) -> dict[str, tuple[int, str]]:
    """{bucket: (share_real, rótulo)} para os buckets que TÊM share real.

    Vazio quando a distribuição não foi coletada — e é esse vazio que faz o
    pipeline inteiro (prompt + validação + render) voltar ao comportamento
    da v1.2.1, sem nenhuma flag extra para checar.
    """
    pesos: dict[str, tuple[int, str]] = {}
    for b in output.get("buckets", []):
        share = b.get("share_real")
        if isinstance(share, int):
            pesos[b.get("bucket", "?")] = (share, _rotulo_peso(share))
    return pesos


def _ancoragem_de_peso_ok(texto: str, pesos: dict[str, tuple[int, str]]) -> bool:
    """True se TODO grupo com peso foi ancorado na prosa.

    Aceita, por grupo: o rótulo fornecido, qualquer rótulo mais fraco (o
    prompt permite), ou o percentual literal. Heurística deliberadamente
    permissiva — a defesa principal é a instrução; isto é rede de segurança
    para o caso de o narrador simplesmente ignorar os pesos e escrever a
    narrativa antiga, que é o modo de falha que importa detectar.

    v1.6.1 — bugfix: `f"{pct}%" in t` era substring solta, então "1%" batia
    DENTRO de "91%" — um grupo de 1% podia ser dado como ancorado só por
    coincidência com o percentual de outro grupo (91%), mascarando um
    `peso_nao_ancorado` real. Mesma causa raiz de `_ancora_de_grupo` (ver
    ali); agora exige que o dígito não seja precedido por outro dígito.
    """
    t = texto.lower()
    for pct, rotulo in pesos.values():
        if any(r in t for r in _rotulos_ate(rotulo)):
            continue
        if re.search(rf"(?<!\d){pct}%", t):
            continue
        return False
    return True


# --- v1.4.1: invariante de vocabulário do peso (notas × reviews) ---
# O rotulo_peso deriva do histograma de NOTAS (todos que avaliaram); os temas
# derivam das REVIEWS COM TEXTO (subconjunto). Dizer "a grande maioria das
# reviews" atribui ao peso um denominador que ele não tem — e é uma
# infidelidade barata de detectar.
_PESO_SUBSTANTIVOS_PROIBIDOS = ("reviews", "público", "publico", "espectadores")

# Rótulos que só podem ser peso. "a maioria" fica DE FORA porque também é um
# rótulo de quantificador de tema, e "a maioria das reviews negativas
# analisadas" é a forma CORRETA exigida pela regra (d) — flaggá-la marcaria
# prosa certa. O caso de "a maioria" usado como peso é coberto pela segunda
# passada, ancorada no percentual (que só acompanha peso).
_ROTULOS_PESO_INEQUIVOCOS = ("uma fração mínima", "uma pequena minoria",
                             "uma minoria", "uma parcela expressiva",
                             "a grande maioria")


def _janela_troca_notas_por_outro(janela: str) -> bool:
    """True se a janela usa um substantivo proibido ANTES de "notas" (ou sem
    "notas" nenhuma) — isto é, o peso foi atribuído a reviews/público/
    espectadores em vez de à população de notas."""
    pos_notas = janela.find("notas")
    for termo in _PESO_SUBSTANTIVOS_PROIBIDOS:
        pos = janela.find(termo)
        if pos != -1 and (pos_notas == -1 or pos < pos_notas):
            return True
    return False


def _vocabulario_peso_ok(texto: str, pesos: dict[str, tuple[int, str]]) -> bool:
    """True se todo rótulo de peso na prosa está acompanhado de "notas".

    Duas passadas complementares, ambas baratas e literais (não é NLP):
    1. rótulos INEQUÍVOCOS de peso -> olha os 40 chars seguintes;
    2. qualquer percentual (`~79%`) -> olha os 60 chars anteriores, o que pega
       "a maioria", ambígua com o quantificador de tema, sem falso positivo:
       frequência de tema nunca vem com percentual na prosa.
    Sem distribuição não há peso a expressar — vacuamente OK.
    """
    if not pesos:
        return True
    t = texto.lower()
    for rotulo in _ROTULOS_PESO_INEQUIVOCOS:
        for m in re.finditer(re.escape(rotulo), t):
            if _janela_troca_notas_por_outro(t[m.end():m.end() + 40]):
                return False
    for m in re.finditer(r"~?\d{1,3}\s?%", t):
        if _janela_troca_notas_por_outro(t[max(0, m.start() - 60):m.start()]):
            return False
    return True




# --- v1.3.1: telemetria/validação de consensos_usados (MOVIMENTO 2) ---









# --- v1.5.0: telemetria/validação de marcadores_perspectiva ---
# "Antecipada" na SPEC significa "antes da PRIMEIRA AFIRMAÇÃO SUBSTANTIVA
# sobre aquele grupo" — não antes do movimento inteiro. No exemplo de estilo
# do prompt, o marcador da minoria ("Para eles...") vem DEPOIS da frase que
# ANCORA o grupo ("Já uma pequena minoria (~3%) não entra na brincadeira"),
# só que na frase SEGUINTE — antes de qualquer afirmação de conteúdo sobre
# esse grupo. A checagem aproxima isso por FRASE (não por parágrafo): acha a
# frase onde o grupo é ancorado (rótulo de peso ou percentual) e exige que o
# marcador apareça naquela mesma frase ou na imediatamente seguinte.

def _ancora_de_grupo(texto: str, pct: int, rotulo: str) -> int | None:
    """Índice (char, minúsculas) da primeira menção ao rótulo de peso do
    grupo (ou um mais fraco — mesmo critério de `_ancoragem_de_peso_ok`) ou
    ao seu percentual. None se nada for encontrado.

    v1.6.1 — bugfix: a busca pelo percentual usava substring solta
    (`t.find(f"{pct}%")`), que casa "1%" DENTRO de "91%" — descoberto ao
    vivo no `cidade-de-deus` real (shares 1/8/91): a âncora de `negativas`
    (1%) "encontrava" o "1" final de "(~91%)" de `positivas`, muito antes
    da menção real, corrompendo o MOVIMENTO inteiro e produzindo falso
    positivo em `perspectiva_nao_marcada`. A busca agora exige que o
    percentual não seja precedido por outro dígito (`(?<!\\d)`), então "1%"
    só casa como número de fato, nunca como sufixo de "91%"/"21%"/etc.
    """
    t = texto.lower()
    candidatos = [t.find(r) for r in _rotulos_ate(rotulo) if t.find(r) != -1]
    m_pct = re.search(rf"(?<!\d){pct}%", t)
    if m_pct:
        candidatos.append(m_pct.start())
    return min(candidatos) if candidatos else None


def _indice_frase_de(frases: list[str], texto: str, idx_char: int) -> int | None:
    """Índice (0-based) da frase de `frases` (saída de `_dividir_frases`)
    que contém o caractere de posição `idx_char` no `texto` original —
    reconstrói offsets por busca sequencial, já que as frases preservam a
    ordem de aparição."""
    if idx_char is None:
        return None
    cursor = 0
    for i, f in enumerate(frases):
        pos = texto.find(f, cursor)
        if pos == -1:
            continue
        fim = pos + len(f)
        if pos <= idx_char <= fim:
            return i
        cursor = fim
    return None


def _span_de_movimento(texto: str, grupo: str,
                       pesos: dict[str, tuple[int, str]]) -> tuple[int, int] | None:
    """(início, fim) do trecho de `texto` associado a `grupo` (v1.6.1) — do
    ponto em que o grupo é ANCORADO (rótulo de peso ou percentual) até a
    âncora do PRÓXIMO grupo que aparece depois dele, ou o fim do texto.

    Aproximação do "movimento daquele grupo", no mesmo espírito de
    `_indice_frase_de`: os movimentos não têm marcação estrutural no texto
    final (o prompt proíbe subtítulos), então a fronteira é inferida pela
    ORDEM em que os grupos são ancorados — coerente com a regra do §D2 de
    que o MOVIMENTO 3 segue a ordem de peso. None se o grupo não tiver peso
    ou não estiver ancorado no texto (nesse caso `_ancoragem_de_peso_ok`,
    checagem separada, já cobre o defeito)."""
    if grupo not in pesos:
        return None
    pct, rotulo = pesos[grupo]
    inicio = _ancora_de_grupo(texto, pct, rotulo)
    if inicio is None:
        return None
    seguintes = [
        idx for g, (p, r) in pesos.items() if g != grupo
        for idx in [_ancora_de_grupo(texto, p, r)]
        if idx is not None and idx > inicio
    ]
    fim = min(seguintes) if seguintes else len(texto)
    return inicio, fim


# Expressões de atribuição de perspectiva (§D2). São elas que carregam o
# sentido "isto é a leitura DAQUELE grupo" — o resto do período declarado é
# conteúdo comum, que o editor precisa poder reescrever.
_EXPRESSOES_DE_PERSPECTIVA = (
    "quem está nessa faixa", "quem está nesta faixa",
    "para esse grupo", "para este grupo", "neste grupo", "nesse grupo",
    "para esse público", "para este público", "esse público", "este público",
    "nessa leitura", "nesta leitura", "para esses", "para estes",
    "para eles", "para elas",
    # v1.7.1 (Tarefa 3) — família "quem gostou/não gostou/amou/...": caso
    # real do `cure`, grupo de 3% ("quem não gostou considerou o ritmo
    # lento e tedioso") — a construção CUMPRE a função de atribuição, só
    # não estava na lista, e produzia falso positivo em
    # `perspectiva_nao_marcada` mesmo com o texto honesto e bem marcado.
    "quem gostou", "quem não gostou", "quem amou", "quem ficou no meio",
    "para quem gostou", "para quem não gostou",
    # "para quem" ISOLADO ficou DE FORA de propósito: é pronome relativo
    # comum ("para quem o filme é superestimado…") e casava dentro da
    # própria frase agramatical do `cure`, blindando o defeito que o editor
    # tem de consertar. Todo item acima exige uma palavra a mais depois de
    # "quem" — nunca casa com esse uso solto.
)


def _ocorrencias_de_atribuicao(texto: str, inicio: int, fim: int) -> list[int]:
    """Índices ABSOLUTOS (no `texto` completo) de toda ocorrência de uma
    expressão de atribuição reconhecida (`_EXPRESSOES_DE_PERSPECTIVA`)
    dentro de `texto[inicio:fim]`, busca case-insensitive."""
    janela = texto[inicio:fim].lower()
    ocorrencias = []
    for e in _EXPRESSOES_DE_PERSPECTIVA:
        pos = 0
        while True:
            i = janela.find(e, pos)
            if i == -1:
                break
            ocorrencias.append(inicio + i)
            pos = i + len(e)
    return sorted(ocorrencias)


def _marcadores_validos(marcadores: list, texto: str,
                        marcacoes: dict[str, str],
                        pesos: dict[str, tuple[int, str]]) -> bool:
    """True se, para TODO grupo com `marcacao_perspectiva != "nenhuma"`: (a)
    o MOVIMENTO daquele grupo (§`_span_de_movimento`) contém alguma
    expressão de atribuição reconhecida (`_EXPRESSOES_DE_PERSPECTIVA`); (b)
    para `marcacao_perspectiva == "antecipada"`, PELO MENOS UMA dessas
    ocorrências aparece na mesma frase em que o grupo é ancorado (rótulo de
    peso/percentual) ou na imediatamente seguinte. Vacuamente válido quando
    `marcacoes` é vazio (sem distribuição) ou nenhum grupo exige marcação.

    `marcadores` (o que o LLM DECLAROU em `marcadores_perspectiva`) não
    participa mais desta checagem — ver `_normalizar_marcadores`, que
    continua persistindo a declaração como TELEMETRIA de auditoria humana,
    e o changelog v1.6.1 para o porquê.

    **v1.6.1 — por que a checagem passou a escanear o TEXTO, não o
    `trecho` declarado:** a v1.6.0 já tinha corrigido dois defeitos aqui
    (bastar UM marcador bem posicionado por grupo; normalizar caixa/acento/
    demonstrativo antes de comparar), mas um caso real do `cidade-de-deus`
    continuou dando falso positivo mesmo depois: o narrador declarou
    *"Para esse grupo, muitos reconhecem…"* e escreveu na prosa *"Muitos
    NESTE grupo reconhecem…"* — divergência de ORDEM DAS PALAVRAS, não de
    grafia, que nenhuma normalização de caixa/acento fecha. Fechar por
    comparação difusa (similaridade com limiar) foi descartado: um limiar é
    uma linha arbitrária, e a checagem existe para confirmar que o marcador
    de perspectiva EXISTE no texto — não que a frase declarada é uma
    transcrição fiel dele. A correção pela raiz é verificar exatamente essa
    existência: procurar, no trecho de texto associado ao grupo, qualquer
    expressão da MESMA lista que `montar_protegidos` já usa para reconhecer
    atribuição (`_EXPRESSOES_DE_PERSPECTIVA`) — fonte única, sem duplicação.
    """
    frases = _dividir_frases(texto)
    for grupo, marcacao in marcacoes.items():
        if marcacao == "nenhuma":
            continue
        span = _span_de_movimento(texto, grupo, pesos)
        if span is None:
            return False
        ocorrencias = _ocorrencias_de_atribuicao(texto, *span)
        if not ocorrencias:
            return False
        if marcacao == "antecipada":
            pct, rotulo = pesos[grupo]
            si_ancora = _indice_frase_de(
                frases, texto, _ancora_de_grupo(texto, pct, rotulo))
            cedo = any(
                si_ancora is not None
                and _indice_frase_de(frases, texto, idx) in (si_ancora, si_ancora + 1)
                for idx in ocorrencias
            )
            if not cedo:
                return False
    return True




# --- v1.5.0: telemetria de fluência (pós-parsing, código) ---
# Diagnóstico (registrado no changelog): o acúmulo de invariantes de
# honestidade (peso ancorado, quantificador pré-computado, escopo por
# grupo...) levou o modelo à ÚNICA forma sintática que satisfaz todas
# simultaneamente — rótulo de peso + verbo de reporte + complemento,
# repetida três vezes, frases de 25-35 palavras quase sem variação. As
# métricas abaixo tornam esse padrão MENSURÁVEL: o código não reescreve a
# prosa, só mede e sinaliza — mesma filosofia das demais telemetrias do §D2.

_VERBOS_REPORTE_STEMS = (
    "elogi", "destac", "apont", "relat", "consider", "classific",
    "mencion", "ressalt", "reconhec", "express", "descrev",
)
_RE_VERBO_REPORTE = re.compile(
    r"\b(?:" + "|".join(_VERBOS_REPORTE_STEMS) + r")\w*", re.IGNORECASE)

# Lista fechada e literal (não é NLP) — os quatro exemplos da regra (h) mais
# sinônimos comuns da mesma família de intensificador. Deliberadamente NÃO
# cobre todo advérbio em -mente (ex. "praticamente"/"geralmente" não são
# intensificadores) — heurística restrita, como as demais do módulo.
_ADVERBIOS_INTENSIFICADORES = {
    "intensamente", "profundamente", "extremamente", "excessivamente",
    "totalmente", "completamente", "absolutamente", "imensamente",
    "tremendamente", "surpreendentemente", "extraordinariamente",
    "impressionantemente", "brutalmente", "fortemente",
}

_RE_FRASE = re.compile(r"[^.!?]+[.!?]+|[^.!?]+$")
_RE_PALAVRA = re.compile(r"[^\W\d_]+", re.UNICODE)


def _dividir_frases(texto: str) -> list[str]:
    """Divisão simples por pontuação de fim de frase (.!?) — heurística, não
    trata abreviações; suficiente para telemetria de estilo, propositalmente
    imperfeita como o resto do módulo."""
    return [f.strip() for f in _RE_FRASE.findall(texto) if f.strip()]


def _n_palavras(frase: str) -> int:
    return len(_RE_PALAVRA.findall(frase))


def _primeira_palavra(frase: str) -> str:
    m = _RE_PALAVRA.search(frase)
    return m.group(0).lower() if m else ""


def _metricas_fluencia(texto: str) -> dict:
    """Calcula as métricas de ritmo sobre o texto final da narrativa.

    `cv_comprimento` = desvio padrão ÷ média de palavras por frase — mede
    VARIAÇÃO de comprimento (a regra de ritmo pede variação, não frases
    curtas o tempo todo). `aberturas_repetidas` conta pares de frases
    CONSECUTIVAS que começam pela mesma primeira palavra (normalizada,
    minúscula) — proxy barato para "mesma estrutura de abertura" (regra b),
    não uma análise sintática real.
    """
    frases = _dividir_frases(texto)
    n_frases = len(frases)
    if n_frases == 0:
        return {
            "n_frases": 0, "media_palavras": 0.0, "cv_comprimento": 0.0,
            "frase_mais_curta": 0, "aberturas_repetidas": 0,
            "verbos_reporte": 0, "adverbios_mente": 0,
        }
    comprimentos = [_n_palavras(f) for f in frases]
    media = sum(comprimentos) / n_frases
    variancia = sum((c - media) ** 2 for c in comprimentos) / n_frases
    desvio = variancia ** 0.5
    cv = (desvio / media) if media > 0 else 0.0

    aberturas = [_primeira_palavra(f) for f in frases]
    aberturas_repetidas = sum(
        1 for i in range(1, n_frases)
        if aberturas[i] and aberturas[i] == aberturas[i - 1]
    )

    palavras_lower = [w.lower() for w in _RE_PALAVRA.findall(texto)]
    adverbios_mente = sum(1 for w in palavras_lower
                          if w in _ADVERBIOS_INTENSIFICADORES)
    verbos_reporte = len(_RE_VERBO_REPORTE.findall(texto))

    return {
        "n_frases": n_frases,
        "media_palavras": round(media, 1),
        "cv_comprimento": round(cv, 2),
        "frase_mais_curta": min(comprimentos),
        "aberturas_repetidas": aberturas_repetidas,
        "verbos_reporte": verbos_reporte,
        "adverbios_mente": adverbios_mente,
    }


# v1.6.0 — `_fluencia_ok` REMOVIDA, e com ela os gatilhos automáticos de
# retentativa por métrica e a flag `fluencia_baixa`.
#
# Motivo (DIAGNOSTICO_FLUENCIA_V2.md): as métricas NÃO acompanham qualidade.
# No `cure`, o texto qualitativamente melhor (thinking on) pontuou PIOR em
# `cv_comprimento` (0.35 -> 0.28) e em `verbos_reporte` (3 -> 6) que o texto
# pior. `cv_comprimento` mede DISPERSÃO de comprimento de frase, não
# legibilidade: um texto com frases uniformemente boas pontua mal, e um texto
# truncado no meio pontua bem. Otimizar contra elas — que é o que uma
# retentativa automática faz — empurra o modelo a degradar a prosa para
# satisfazer um número.
#
# `_metricas_fluencia` continua sendo calculada e persistida em
# `metricas_fluencia`: vira telemetria de DIAGNÓSTICO para leitura humana,
# no mesmo estatuto de `consensos_usados` — material de revisão, não critério
# automático. O eixo de fluência passa a ser responsabilidade do editor (§E2).


def _validar_prosa(texto: str, com_distribuicao: bool = False
                   ) -> tuple[str, bool, bool, bool, bool]:
    """Aplica as validações do §D que fazem sentido para prosa livre:
    remoção mecânica de aspas + checagem de idioma, escopo e prevalência (v1.2.1).
    Retorna (texto_limpo, idioma_ok, escopo_ok, prevalencia_ok, aspas_removidas).

    v1.4.0 — a checagem de PREVALÊNCIA muda de sinal conforme o dado:
    - SEM distribuição: como na v1.2.1, palavras como "minoria"/"a maioria do
      público" são violação (o dado que as justificaria não existe).
    - COM distribuição: essas mesmas palavras passam a ser EXIGIDAS pela
      regra (c) invertida — manter o detector ligado geraria flag em toda
      narrativa correta. Ele é desligado, e quem cobre este eixo passa a ser
      a checagem de ANCORAGEM (`_ancoragem_de_peso_ok`), aplicada em
      `narrate_output`.
    """
    limpo, aspas_removidas = _remover_aspas(texto)
    idioma_ok = _idioma_e_pt_br(limpo)
    escopo_ok = not _tem_marcador_de_escopo(limpo)
    prevalencia_ok = (True if com_distribuicao
                      else not _tem_marcador_de_prevalencia(limpo))
    return limpo, idioma_ok, escopo_ok, prevalencia_ok, aspas_removidas




# =====================================================================
# [E2] Editor — APOSENTADO na v1.9.10, ver SPEC.md
# =====================================================================
# Rodou de v1.6.0 até v1.9.9 como o passe de EDIÇÃO pós-narrador. Aposentado
# depois de o dono do projeto ler as narrativas do best-of-3 (v1.9.9) sem
# editor e concluir que o ritmo se sustenta sem o estágio: deletar o estágio
# deleta de uma vez as suas três classes de falha (4 tentativas descartadas
# em `cure`, v1.7.1; parágrafo de opinião inventado em `the-invite-2026`,
# v1.8.0; inversão de movimentos, v1.8.0).
#
# Código movido para `experimentos-editor-e2-arquivado/editor.py` — arquivado,
# não deletado, no padrão de `experimentos-ollama-arquivado/`. `EdicaoResult`
# saiu de `models.py`; as constantes `EDITOR_*` saíram de `config.py`. O
# módulo arquivado ainda importa um punhado de funções PRIVADAS deste arquivo
# (`_resolve_call_and_model`, `_pesos_por_bucket`, `_marcadores_validos`,
# `_validar_prosa`, `_dividir_frases`, `_metricas_fluencia`, entre outras) —
# deliberado: são a maquinaria de honestidade do narrador ANTIGO, ainda em
# uso aqui, e duplicá-la no arquivo criaria duas fontes de verdade para a
# MESMA checagem.
