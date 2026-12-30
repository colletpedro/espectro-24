# Regra: da resposta do dono ao par de DPO

Escrita em 2026-12-30, **antes** de qualquer geração ou leitura do piloto. Código: `par_da_resposta` em
`scripts/finetune/rodada2_piloto.py`.

Unidade: um bucket com as versões A e B.

| resposta | vira par? |
|---|---|
| `melhor` = empate | não |
| o melhor não é publicável | não |
| o melhor tem defeito `spoiler` ou `escrita`, mesmo como ressalva | não |
| o melhor é publicável e sem esses dois defeitos | **sim**: o melhor é o "escolhido", o outro é o "rejeitado" |

- Se o "rejeitado" é N, o par é do tipo `par_defeito`; se é S, `par_preferencia`. Os dois contam como úteis e são
  relatados separados.
- **DECISÃO do dono:** o lado local pode ser "escolhido", só sem ressalva de spoiler ou de escrita.
  **PROPOSTO:** a mesma exigência vale para o lado da API, para a regra não depender da origem.
- `invencao`, `generico` e `outro` no melhor lado não impedem o par, se o dono o marcou publicável.
- Linha em branco = não lida. Linha pela metade é erro e volta para o dono; nada é completado por palpite.
- Bucket em que um dos lados não gerou saída válida sai do documento e é contado à parte.
- Pares por hora: só filmes lidos por inteiro, com início e fim e sem `pausa`.
- O piloto não treina nada. Se estes pares entram num DPO, o dono decide depois.
