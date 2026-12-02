# Pré-registro — revisor de defeitos (2026-12-01)

Registrado ANTES de rodar o revisor LLM. Código: `scripts/revisor_defeitos.py` (commit `c713912`, sha256 `5630dc1c…`).
Objetivo: medir se um revisor automático acha os defeitos que o dono acha na leitura. Se não passar, a leitura do dono
continua sendo o único gate. Nada é regerado nem publicado.

## Gabarito (`gabarito.jsonl`, sha256 `1c6fbcee…`)

- Texto de referência: o dos documentos de leitura que o dono leu (`leitura_publicacao_c22_lote_1.md` e
  `leitura_api_c22_{repescagem,lote_2,lote_3,lote_4}.md`), sem os marcadores. Condições riscadas não entram.
- Um registro por trecho (bullet = tema + exemplo; condição). 33 unidades (23 da API + 10 do lote 1), 30 filmes,
  832 trechos.
- Rótulos: as justificativas dos CSVs, `RESSALVAS_LEITURA.md` e as 12 respostas da régua (`docs/LEITURA_TRAMA.md`).
  Trecho não apontado = `nenhum`. Quando o dono citou o fato sem dizer onde, eu localizei o trecho por busca
  (`localizado: "busca"`). Spoiler marcado como `regua: "antiga"` quando é do voto original e não foi rejulgado.
- Os rótulos estão em `ROTULOS` no script (auditáveis linha a linha).

| | trechos | sem defeito | com defeito | spoiler (bullet/condição) | condição invertida | escrita | outro |
|---|---|---|---|---|---|---|---|
| calibração (21 filmes) | 579 | 524 | 55 | 14 / 9 | 0 / 5 | 14 / 5 | 5 / 5 |
| validação (9 filmes) | 253 | 237 | 16 | 6 / 0 | 0 / 2 | 3 / 0 | 3 / 2 |
| total | 832 | 761 | 71 | 20 / 9 | 0 / 7 | 17 / 5 | 8 / 7 |

## Divisão (`divisao.json`, sha256 `02e5c9d5…`)

Por FILME (1917, conclave e dallas-buyers-club têm duas versões; ficam do mesmo lado). Lista ordenada,
`random.Random(20261201).shuffle`, os primeiros `round(0,30 × 30) = 9` vão para validação:
1917, blackkklansman, how-to-train-your-dragon, kill-bill-vol-2, men-in-black, poor-things-2023, project-x-2012,
scarface-1983, the-dark-knight.

**Aviso (MEDIDO):** a validação tem poucos positivos por tipo (spoiler 6, condição invertida 2, escrita 3, outro 5).
Com n assim, o IC de 95% será largo mesmo se passar (2/2 dá IC de recall [0,34; 1,0]). Passar não prova muito, e
falhar por 1 trecho é possível.

## Validador mecânico de condição invertida (`mecanico_v0.json`, sha256 `373e746d…`)

Regra fixa, só em condições de `talvez_evite`, texto em minúsculas: casa `aceita`, `tolera`, `suporta`, `admite`,
`releva/releve`, `perdoa`, `não se importa`, `não liga`, `não se incomoda`; antes apaga `não aceita/tolera/suporta/admite`
(negação = motivo para evitar, não tolerância). Ajuste só olhando a calibração; versão ajustada = `mecanico_v1.json`.

**Desvio de protocolo (registrado):** rodei `mecanico_v0` UMA vez na calibração antes deste commit (US$ 0). Resultado:
recall 5/5, precisão 5/7. Nenhuma execução na validação. O pedido era não rodar nenhum revisor antes do pré-registro.

## Revisor LLM (`prompt_v1.md`, sha256 `e5770e9f…`)

- Featherless, `deepseek-ai/DeepSeek-V4.1-Flash-1017`, `temperature=0`, sem raciocínio, JSON. Livro-caixa próprio em
  `execucoes/revisor-2026-12-01/`, teto US$ 1,00. Só `FEATHERLESS_*` no ambiente.
- Uma chamada por unidade (filme × versão): o prompt de sistema e a lista numerada dos trechos do filme, com título.
- Prompt: a régua de spoiler e a lista dos 4 tipos, com exemplos SÓ de filmes da calibração. Conferido por código:
  nenhuma sequência de 4 palavras do prompt aparece num trecho da validação sem aparecer também na calibração.
- Saída por trecho: `defeitos: [{tipo, citacao}]` (vazio = sem defeito). A citação tem de estar literalmente no trecho
  (sem diferença de caixa/espaço; "…" separa partes). Citação que não confere = o defeito é DESCARTADO e contado.
- Resposta sem avaliação de algum trecho ou com JSON inválido: 1 retentativa; se falhar de novo, a unidade conta
  como "sem nenhum defeito marcado" (pior caso para o recall) e é reportada.

## Procedimento

1. `rodar calibracao --versao v1` e `metricas calibracao --versao v1`.
2. UM ajuste olhando só os erros da calibração: `prompt_v2.md` e `mecanico_v1.json`. Rodar v2 na calibração (informativo).
3. `congelar --versao v2 --mecanico v1`: hash do prompt, da regra, do gabarito e da divisão em `congelado.json`, em
   commit próprio. O código recusa rodar a validação com outra versão ou com arquivo alterado.
4. `rodar validacao --versao v2`, `metricas validacao --versao v2` e `mecanico validacao --versao v1`. Uma vez só.

## Critério de aceite (na validação, por tipo)

- **Passa** o tipo se recall ≥ 0,80 (trechos com defeito apontados pelo dono que o revisor marcou com o mesmo tipo e
  citação válida) **e** precisão ≥ 0,50. Estimativa pontual decide; IC de Wilson 95% reportado ao lado.
- Tipos medidos: spoiler, condição invertida (mecânico e LLM, separados), escrita, outro.
- Reportado também, sem decidir: "qualquer defeito" (ignora o tipo) e spoiler sem os rótulos da régua antiga.
- **Se não passar:** resultado negativo para aquele tipo; a leitura do dono continua sendo o único gate. Nenhum
  limiar é afrouxado depois de ver a validação.

## Custo (ESTIMADO, `estimar --versao v1`)

Plano (v1 e v2 na calibração, v2 na validação): US$ 0,055. Pior caso (toda unidade retentada, saída 3× maior):
US$ 0,33. Teto: US$ 1,00.
