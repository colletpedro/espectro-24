# Pré-registro dos alvos do SFT-r2

Data: 2027-01-01. Escrito **antes** de gerar qualquer alvo. Fecha o que `FASE1_PROPOSTA.md` deixou como PROPOSTO, com a
autoridade dada pelo dono em 2027-01-01. O que já estava decidido lá não muda. Os hashes e a lista exata ficam em
`alvos/plano.json`, commitado antes da primeira chamada paga.

## Fontes congeladas

| item | valor |
|---|---|
| dados, `src` e publicados | `origin/main` `71c023a` |
| filmes de treino | 109 = 60 de treino da rodada 1 + os 49 `elegiveis` de `piloto/plano.json` |
| filmes de validação | os 8 da rodada 1 |
| recusados por código | 40 reservados, 10 dev, C22 (incluídos e excluídos), 30 de teste da rodada 1, `obsession-2025`, `obsession-2026`, `primetime-2026` |
| modelo | `deepseek-ai/DeepSeek-V4.1-Flash-1017`, Featherless, US$ 0,225 / 0,90 por milhão |
| porta paga | só `rodada2_api.py`; teto de US$ 3,00 da Fase 1, no mesmo livro-caixa |
| prompt | o atual de produção (`build_system_prompt` de `71c023a`), sha256 por bucket no plano |

## Síntese

- **Buckets originais:** 327 de treino e 24 de validação, com a amostra que `_buckets_do_bruto` monta.
- **Reamostras, só no treino, no máximo uma por bucket.** "Nova" é review válida do bucket, com 150 caracteres ou mais, sem
  spoiler, que não está na amostra original e que a seleção de produção aceitaria.
  - 40 novas ou mais: a seleção de produção roda de novo sem as originais (`reamostra_nova`).
  - 20 a 39 novas: todas as novas, completadas até 40 com originais sorteadas (`reamostra_sobreposta`), semente
    `20270101:<slug>:<bucket>`. A sobreposição fica registrada.
  - Menos de 20: nenhuma reamostra.
  - A Fase 1 contou 27 e 47. Se a recontagem der outro número, vale a regra, e a diferença é registrada.
- **Piloto:** as 24 saídas da API do piloto são reaproveitadas **todas**, sem olhar a leitura do dono, se passarem nas mesmas
  conferências. Têm o mesmo modelo, prompt e amostra.
- **Produção inteira:** `synthesize_bucket` com retentativa de JSON, guarda de quantidade e a chamada extra dela. Resposta
  quebrada é refeita uma vez (`cliente_conferido`); se repetir, o bucket fica sem alvo.
- **Sai do conjunto, por código:** JSON inválido no fim, número de temas diferente de 6, `idioma_invalido`, `escopo_suspeito`, letra não
  latina. Quantidade que sobrar depois da guarda **não** exclui: é registrada.
- **Nada é gerado de novo** por causa do conteúdo. Uma saída por bucket, sem edição à mão.
- **Alvo:** `comum.serializar_alvo` sobre a saída final, como na rodada 1.

## Condições

- Um exemplo por filme: 109 de treino e 8 de validação. Prompt e briefing de produção (`condicoes.gerar`, best-of-3 e a retentativa dela).
- **Entrada:** a síntese nova do próprio filme, na amostra original. Filme sem os 3 buckets com alvo fica sem condições.
- **A limpeza da síntese não exclui a condição.** A condição aprende a reescrever o tema recebido, e o teto de 109 da
  Fase 1 só fecha assim. Quantas vêm de filme com os 3 buckets limpos fica registrado.
- **Entra só se tudo passar:** nenhuma condição descartada, nenhuma recusa inválida, nenhum tema pedido sem resposta,
  nenhuma condição invertida, de eixo `livre` ou retida pela R13. O eixo vem da rotulagem de produção, com o mesmo modelo
  (custo ESTIMADO: US$ 0,12). Filme que falha sai inteiro: não se tira só a condição ruim.
- **Alvo:** o JSON que o prompt pede, montado da saída final pelo código.

## Limpeza

Juiz v2.2 congelado (`44606cf1…`), no Windows, com as regras da rodada 1: 5 reviews por bullet, para no primeiro apoio, sai o bucket
com bullet sem apoio ou indeterminado. Vale para treino, reamostras e validação. A referência da recuperação é a da
rodada 1 (publicados no commit `742cfe3c`), que não contém reservado nem dev; o próprio filme sai dela.

## Gasto previsto (ESTIMADO)

| etapa | US$ |
|---|---|
| já gasto | 0,1638 |
| reserva presa por 3 tentativas que falharam | ~0,19 |
| síntese, 401 buckets (351 + 74, menos 24 do piloto) | 0,87 |
| condições e rotulagem, 117 filmes | 0,61 |
| lado API dos reservados, 20 filmes, mais tarde | 0,13 |
| **total** | **~1,97 de 3,00** |

As chamadas de síntese podem ser feitas 3 por vez. No teste de prompt, a única rodada em paralelo foi também a que teve mais
respostas quebradas, sem causa estabelecida; aqui a recusa de resposta quebrada cobre o risco, e a taxa é medida.
