# Dados candidatos (lotes 8-9, 2026-12-06): NÃO incorporados ao treino

Este registro guarda os pares de síntese dos 6 filmes dos lotes 8-9 publicados em 2026-12-06. Não altera treino, split, pré-registro nem publicação. Qualquer uso no treino depende de decisão explícita do Pedro.

- `pares_candidatos.jsonl`: uma linha por bucket (18 = 6 filmes × 3 buckets). O formato é o de `lotes-5-6-7-2026-12-01`.
  - `messages`: prompt de sistema e de usuário reconstruídos do bruto por `synthesize.build_system_prompt` e `build_user_message`. É a mesma amostra do `resultado/`.
  - `saida_producao`: o bucket publicado em `resultado/<slug>.json`.
  - `validador`: `validar_publicado` sobre o bucket. Passou em 18 de 18.
  - `tentativas`: `null`. A pasta de execução não guarda a contagem por bucket.
  - `itens_regerados`: itens trocados antes da publicação (exemplo ou bucket inteiro, com o texto de antes).
    - Nos 4 buckets com exemplo regenerado, `saida_producao` NÃO é uma resposta única do modelo ao `messages`: é a resposta original com um item trocado por `scripts/regenerar_item.py`.
    - No bucket inteiro regenerado (the-social-network, negativas), a saída é a da regeneração.
    - Avalie isso antes de qualquer uso.
  - `incorporado_ao_treino`: `false`.
- `manifesto.json`: slugs, exclusões e sha256 das fontes (`resultado/` e consenso da execução).

Exclusões:
- Nenhum slug da C22 nem dos conjuntos de avaliação. scarface-1983, the-empire-strikes-back e there-will-be-blood vieram nos lotes, mas são da C22 e não foram gerados.
- Os filmes retidos ficam de fora: la-la-land, forrest-gump, hotel-rwanda e primetime-2026.
