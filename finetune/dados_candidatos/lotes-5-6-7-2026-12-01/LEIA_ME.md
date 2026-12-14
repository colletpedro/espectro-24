# Dados candidatos (lotes 5-7, 2026-12-02): NÃO incorporados ao treino

Este registro guarda os pares de síntese dos 12 filmes dos lotes 5-7 publicados em 2026-12-02. Não altera treino, split, pré-registro nem publicação. Qualquer uso no treino depende de decisão explícita do Pedro.

- `pares_candidatos.jsonl`: uma linha por bucket (36 = 12 filmes × 3 buckets). O formato é o de `featherless-2026-11-08/pares_candidatos_recuperados.jsonl`.
  - `messages`: prompt de sistema e de usuário reconstruídos do bruto por `synthesize.build_system_prompt` e `build_user_message`. É a mesma amostra do `resultado/`.
  - `saida_producao`: o bucket publicado em `resultado/<slug>.json`.
  - `validador`: `validar_publicado` sobre o bucket. Passou em 36 de 36.
  - `tentativas`: `null`. A pasta de execução não guarda a contagem por bucket.
  - `itens_regerados`: itens trocados antes da publicação (exemplo ou bucket inteiro, com o texto de antes). **Nesses 10 buckets, `saida_producao` NÃO é uma resposta única do modelo ao `messages`.** É a resposta original com o item regenerado por `scripts/regenerar_item.py`. Avalie isso antes de qualquer uso.
  - `incorporado_ao_treino`: `false`.
- `manifesto.json`: slugs, exclusões e sha256 das fontes (`resultado/` e consenso da execução).

Exclusões:
- Nenhum slug da C22 nem dos conjuntos de avaliação. A lista é `finetune/c22/escopo.json`, no repositório `espectro-24-finetune`.
- Os filmes retidos ficam de fora: forrest-gump, hotel-rwanda e primetime-2026.
