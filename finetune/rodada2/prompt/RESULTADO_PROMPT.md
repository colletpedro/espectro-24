# Teste de prompt — resultado

**Conclusão (2026-12-31): nenhuma das duas versões passou. Pela regra do teste, a rodada 2 fica com o prompt atual.** Não há
leitura cega nem terceira versão. Custo total: US$ 0,1115 de 0,15 (MEDIDO).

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

## Versão 2 — o texto proposto (aprovado pelo dono em 2026-12-31)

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

## Versão 2 (2026-12-31): NÃO PASSOU

Texto e teto commitados antes (`ad58f44`). Medidas em `medicoes_v2.json`. 27 chamadas, 3 em paralelo, **US$ 0,0431** (MEDIDO).

| medida | antigo | versão 1 | versão 2 | passa se | versão 2 |
|---|---|---|---|---|---|
| aberturas com fórmula | 106 de 144 | 0 de 144 | 0 de 128 | ≤ 30% | passa |
| temas duplicados | 1 | 0 | 0 | ≤ 1 | passa |
| anglicismos | 21 | 2 | 4 | ≤ 21 | passa |
| JSON válido no fim / 1ª tentativa | 24 / 24 | 24 / 24 | 24 / 24 | ≥ 24 / ≥ 24 | passa |
| **número de temas** | 144 | 144 | **128** | ≥ 144 | **não passa** |
| quantidade depois da guarda | 5 | 9 | 1 | ≤ 5 | passa |

**Por que faltam temas (MEDIDO):** 4 dos 24 buckets saíram com o JSON certo e o conteúdo quebrado:

| bucket | o que veio |
|---|---|
| elite-squad-the-enemy-within / negativas | 1 tema, com `false` no lugar dos textos |
| tenet / positivas | 6 temas, com números no lugar dos textos |
| gone-girl / medianas | nenhum tema |
| gone-girl / positivas | 1 tema, com `20` no lugar dos textos |

- **O critério subestima o problema.** "JSON válido" deu 24 de 24 porque a definição só confere a estrutura. Os 6 temas numéricos
  também contam nos 128. A definição não foi mudada depois do resultado.
- Os outros 20 buckets têm 6 temas cada.
- "por este grupo" aparece em 45 exemplos (versão 1: 41). Pedir variação não resolveu.

## Achado à parte: respostas quebradas que os validadores aceitam

Resposta com campo de texto ausente ou que não é texto, ou com menos de 6 temas, contando todas as tentativas:

| | respostas quebradas | chegaram ao texto final |
|---|---|---|
| prompt antigo | 0 de 30 | 0 |
| versão 1 | 3 de 39 | 0 |
| versão 2 | 5 de 27 | 4 |

- **Causa NÃO estabelecida.** Pode ser a instrução 8, o modo JSON do Featherless ou a variação entre execuções. A versão 2
  também foi a única com chamadas em paralelo. Separar isso exigiria novas chamadas pagas.
- **O validador não barra:** `_estrutura_de_temas_valida` aceita lista vazia e não confere o tipo dos campos, e
  `_construir_temas` transforma `331` e `false` em texto.
- **Consequência para os alvos de treino:** sem uma conferência de tipo e de número de temas, um alvo assim entraria no SFT.

**Regra aprovada pelo dono depois deste teste (2026-12-31):** resposta com menos de 6 temas, ou com campo que não é texto, é
recusada e refeita uma vez; se repetir, o bucket fica sem alvo (`rodada2_api.cliente_conferido`). Aplicada às 96 respostas
guardadas, pega as 8 quebradas e nenhuma outra (MEDIDO). Limite: 2 dos 678 buckets publicados têm 5 temas legítimos, e um caso
assim também seria recusado. A produção não muda.
