# Teste de prompt — definições e critério, antes de gerar

Data: 2026-12-31. **Nada foi gerado. O texto da mudança aguarda o aval do dono.** Código: `scripts/finetune/rodada2_prompt.py`.

- **Entradas:** os 24 buckets do piloto, mesmas reviews (`piloto/plano.json`). Nunca reservados, dev ou C22.
- **Modelo:** `deepseek-ai/DeepSeek-V4.1-Flash-1017`, mesma produção do piloto (validadores, guarda e chamada extra).
- **Comparação:** com as 24 saídas da API já geradas no piloto (`linha_de_base.json`). Uma geração por bucket.
- **Teto:** US$ 0,10 no código, conferido antes de cada chamada pelo pior caso.
- **Alcance:** só a rodada 2, igual nos alvos, no treino e na inferência do modelo local. `src/` não muda (teste).

## Texto da versão 1

Entra depois da instrução 7 e antes de "Formato de saída". O resto do prompt fica byte a byte igual.

```
8. Escrita dos temas (vale para `tema` e `exemplo_parafraseado`; a `observacao_geral` não muda):
   - Comece cada exemplo pelo aspecto do filme de que o tema trata, não por quem opina. É PROIBIDO abrir com reviews, grupo, espectadores, pessoas, público ou críticas. Varie a construção das frases de um tema para outro.
   - A opinião continua sendo DESTE grupo: deixe isso claro dentro da frase, depois do aspecto, e nunca apresente a opinião como fato sobre o filme.
   - Cada tema trata de um assunto diferente. Não repita um tema nem divida o mesmo assunto em dois.
   - Não use palavra em inglês, nem forma adaptada do inglês, quando existir equivalente comum em português.
```

## Critério (do dono): passa só se TODAS as linhas passarem

| medida | hoje (MEDIDO) | passa se |
|---|---|---|
| aberturas com fórmula | 106 de 144 (73,6%) | ≤ 30% dos temas |
| temas duplicados | 1 | ≤ 1 |
| anglicismos | 21 | ≤ 21 |
| JSON válido no fim / na 1ª tentativa | 24 / 24 | ≥ 24 / ≥ 24 |
| número de temas | 144 | ≥ 144 |
| exemplos com quantidade depois da guarda | 5 | ≤ 5 |

## Definições

- **Abertura com fórmula:** o exemplo começa por (As/Os) Reviews, Este grupo, O grupo, Espectadores, Pessoas, Crítica(s) ou
  Crítico(s).
- **Duplicado:** tema a mais com o mesmo nome no bucket, sem contar acento, caixa, ordem ou palavra vazia. Não pega
  assunto igual com nome diferente; isso fica para a leitura.
- **Anglicismo:** o que o dono marcou (novel, rewatch-, jazzy, male gaze, voz off), mais "gags" e "hype", mais toda palavra
  minúscula fora do dicionário pt-BR e presente no dicionário inglês. "Review(s)" não conta: é termo do projeto, e
  contá-lo faria o critério passar só por tirar as aberturas.
- **Descritivos, sem peso no critério:** abertura ampla (inclui "Há quem", "Parte do grupo", "Diz-se"; hoje 110), que
  mostra se uma fórmula foi trocada por outra; e exemplos com marca de atribuição (hoje 139 de 144).

## Limites conhecidos antes de gerar

- **O critério de quantidade reprova por acaso.** Com a mesma taxa de hoje, a chance de ficar em ≤ 5 é ~62%.
- Há uma geração por bucket dos dois lados: a variação entre gerações não é medida.
- O mesmo conjunto serve para escrever e testar a versão 2, se houver. Isso favorece a versão 2.

## Versões e leitura

- No máximo uma segunda versão, com aval do texto. Se nenhuma passar: resultado negativo, e fica o prompt atual.
- **Orçamento:** cada versão custa ~US$ 0,055 (ESTIMADO). Duas não cabem em US$ 0,10.
- Se passar: leitura cega de 8 buckets, um por filme, prompt antigo × novo, com bucket e lado já sorteados
  (`buckets_da_leitura`). O dono diz qual é melhor, se cada um é publicável e se cada um mantém a atribuição ao grupo.

## Emenda antes de gerar a versão 2 (2026-12-31)

- O dono aprovou o texto da versão 2 (`RESULTADO_PROMPT.md`) e o teto do teste em **US$ 0,15** no total das duas versões.
- **O critério e as definições acima não mudam.** É a última versão permitida.
- Muda só a execução: 3 chamadas em paralelo, com reserva do pior caso por chamada.
- Descritivo a mais, sem peso: quantos exemplos contêm "por este grupo" (versão 1: 41 de 144).
