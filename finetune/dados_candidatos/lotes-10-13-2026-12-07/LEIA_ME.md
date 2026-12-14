# Dados candidatos (lotes 10-13, gerados em 2026-12-07, publicados em 2026-12-13): NÃO incorporados ao treino

Este registro guarda os pares de síntese dos 19 filmes publicados dos lotes 10-13. Não altera treino, split, pré-registro nem publicação. Qualquer uso no treino depende de decisão explícita do Pedro.

- `pares_candidatos.jsonl`: uma linha por bucket (57 = 19 filmes × 3 buckets). O formato é o de `lotes-8-9-2026-12-06`.
  - `messages`: prompt de sistema e de usuário reconstruídos do bruto por `synthesize.build_system_prompt` e `build_user_message`. É a mesma amostra do `resultado/`.
  - `saida_producao`: o bucket publicado em `resultado/<slug>.json`.
  - `validador`: `validar_publicado` sobre o bucket. Passou em 57 de 57.
  - `tentativas`: `null`. A pasta de execução não guarda a contagem por bucket.
  - `itens_regerados`: itens trocados antes da publicação (exemplo ou bucket inteiro). São 6 buckets.
    - Com exemplo regenerado: spider-man-no-way-home positivas e the-batman medianas. Nesses, `saida_producao` NÃO é uma resposta única do modelo ao `messages`: é a resposta original com um item trocado por `scripts/regenerar_item.py`.
    - Com bucket inteiro regenerado: avengers-infinity-war positivas, gone-girl positivas, the-sixth-sense negativas e the-devil-wears-prada negativas. A saída é a da última regeneração; antes dela, avengers e gone-girl tiveram o exemplo regenerado, o que está registrado na mesma lista.
    - Avalie isso antes de qualquer uso.
  - `incorporado_ao_treino`: `false`.
- `manifesto.json`: slugs, exclusões, sha256 das fontes (`resultado/` e consenso da execução) e as 3 condições regeneradas (`itens_regerados_condicoes`: avengers-infinity-war POS-C e NEG-F, up NEG-E). As condições não fazem parte dos pares.

Exclusões:
- Nenhum slug da C22 nem dos conjuntos de avaliação. Os 3 filmes da C22 que vieram nos lotes não foram gerados.
- Os filmes retidos ficam de fora: raiders-of-the-lost-ark, blade-runner, la-la-land, forrest-gump, hotel-rwanda e primetime-2026.
