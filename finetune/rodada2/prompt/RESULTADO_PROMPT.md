# Teste de prompt — resultado

## Versão 1 (2026-12-31): NÃO PASSOU

Critério e definições em `CRITERIO_PROMPT.md`, commitados antes (`9bf874d`). Medidas em `medicoes_v1.json`. Texto aprovado pelo
dono antes de gerar. 24 buckets do piloto, `deepseek-ai/DeepSeek-V4.1-Flash-1017`, 39 chamadas, **US$ 0,0684** (MEDIDO).

| medida | antigo | versão 1 | passa se | |
|---|---|---|---|---|
| aberturas com fórmula | 106 de 144 | **0 de 144** | ≤ 30% | passa |
| temas duplicados | 1 | 0 | ≤ 1 | passa |
| anglicismos | 21 | 2 | ≤ 21 | passa |
| JSON válido no fim / 1ª tentativa | 24 / 24 | 24 / 24 | ≥ 24 / ≥ 24 | passa |
| número de temas | 144 | 144 | ≥ 144 | passa |
| **quantidade depois da guarda** | **5** | **9** | ≤ 5 | **não passa** |

Pelo critério, a versão 1 está reprovada. Não há leitura cega dela.

**O que aconteceu com a quantidade (MEDIDO):** na primeira resposta crua ela caiu de 85 para 39 exemplos. Mas a guarda por
código corrige melhor o quantificador na abertura ("Muitos espectadores…") do que no meio da frase, para onde a instrução 8
empurrou a atribuição. Dos 9 que sobraram, 5 dizem "parte do grupo", "parte deste grupo" ou "parte das reviews", 2 dizem "há
quem", 1 "recorrente" e 1 "boa parte".

**Pode ser acaso?** Pode: 9 contra 5 em 144 não é diferença clara (Fisher, p = 0,41). O critério não previa margem e não é
afrouxado depois do resultado.

**Efeitos colaterais:**

- "por este grupo" aparece em 41 de 144 exemplos: a fórmula saiu da abertura e foi, em parte, para o meio da frase.
- A chamada extra da guarda foi usada em 15 de 24 buckets, contra 6. O custo por bucket subiu de US$ 0,0022 para 0,0028.
- A atribuição não caiu pela marca automática: 142 de 144, contra 139.

## Versão 2 (PROPOSTA; aguarda o aval do dono)

É a última permitida. Mudam só a segunda e a terceira linhas: pede variação na atribuição e proíbe dizer quantos pensam.

```
8. Escrita dos temas (vale para `tema` e `exemplo_parafraseado`; a `observacao_geral` não muda):
   - Comece cada exemplo pelo aspecto do filme de que o tema trata, não por quem opina. É PROIBIDO abrir com reviews, grupo, espectadores, pessoas, público ou críticas. Varie a construção das frases de um tema para outro.
   - A opinião continua sendo DESTE grupo: deixe isso claro dentro da frase, depois do aspecto, variando a forma de dizer, e nunca apresente a opinião como fato sobre o filme.
   - Diga o que o grupo pensa, não quantos pensam nem com que frequência. É PROIBIDO escrever parte do grupo, parte das reviews, há quem, boa parte, alguns, muitos ou recorrente. Se as opiniões se dividem, descreva os dois lados sem dizer quantos estão em cada um.
   - Cada tema trata de um assunto diferente. Não repita um tema nem divida o mesmo assunto em dois.
   - Não use palavra em inglês, nem forma adaptada do inglês, quando existir equivalente comum em português.
```

- **Mesmo critério, sem margem nova.** Os 24 buckets são os mesmos em que o problema foi visto, o que favorece a versão 2.
- **Orçamento:** sobram US$ 0,0316 dos 0,10. A versão 2 custa ~US$ 0,055 a 0,07 (ESTIMADO): o teto do teste teria de ir a
  **US$ 0,15**. O da Fase 1 (US$ 3,00) não muda: gasto até agora, US$ 0,1207.
- Se ela não passar: resultado negativo, e fica o prompt atual.
