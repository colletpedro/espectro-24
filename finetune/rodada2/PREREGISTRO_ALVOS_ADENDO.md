# Adendo ao pré-registro dos alvos

Data: 2027-01-01, **antes** de gerar qualquer alvo. O pré-registro não foi editado: `alvos/plano.json` guarda o sha256 dele.

1. **Comprimento.** Exemplo com mais de 12.288 tokens (prompt + alvo, tokenizer do Qwen3-8B) sai do treino e da validação, sem
   truncar. É o `max_seq_length` da rodada 1. Três prompts já passam sozinhos: `satantango__positivas__o` (14.990),
   `pinocchio-2022__negativas__o` (14.567) e `satantango__negativas__n` (12.834). Todos são gerados mesmo assim
   (as condições precisam dos 3 buckets originais) e saem na montagem do dataset, pela mesma regra dos outros.
2. **Condições: três exclusões a mais, do lado conservador.** O filme também sai se o código desfez um par de condições
   (`par_desfeito`), se `validar_bloco` reprovou algo (inclusive coluna vazia) ou se há letra não latina.
3. **Erro de transporte** não é falha de conteúdo: o item é retomado, inclusive quando a queda é na chamada extra da guarda.
   Cada tentativa perdida prende ~US$ 0,06 do teto, e um item pode perder 3. A execução para quando as reservas
   presas novas passam de 4 no livro-caixa, ou com 3 itens em erro.
4. **Limite de saída das condições:** 3.000 tokens (o de `rodada2_api.py`), contra 16.000 na produção, com raciocínio desligado.
   Resposta cortada conta como inválida, e a quantidade delas é registrada.
5. **Contagem confirmada no plano:** 27 reamostras novas (14 filmes) e 47 sobrepostas, iguais às da Fase 1.
6. **Par que o juiz nunca consegue julgar** (3 falhas, com o servidor no ar, e de novo numa segunda noite): o bullet conta como
   indeterminado, e o bucket sai. Escrito antes de gerar e de julgar.
