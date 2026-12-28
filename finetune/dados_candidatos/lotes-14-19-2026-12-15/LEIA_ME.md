# Dados candidatos (lotes 14-19, gerados e publicados em 2026-12-15, registrados em 2026-12-28): NÃO incorporados ao treino

Este registro guarda os pares de síntese dos 26 filmes publicados dos lotes 14-19 (não há lote 15). Não altera treino, split, pré-registro nem publicação. Qualquer uso no treino depende de decisão explícita do Pedro.

- `pares_candidatos.jsonl`: uma linha por bucket (78 = 26 filmes × 3 buckets). O formato é o de `lotes-10-13-2026-12-07`.
  - `messages`: prompt de sistema e de usuário reconstruídos do bruto por `synthesize.build_system_prompt` e `build_user_message`. Os 78 foram conferidos pelo hash contra as chamadas gravadas na execução.
  - `saida_producao`: o bucket publicado em `resultado/<slug>.json`.
  - `validador`: `validar_publicado` sobre o bucket. Passou em 78 de 78.
  - `tentativas`: `null`, como nos lotes 10-13.
  - `itens_regerados`: itens trocados antes da publicação.
    - Exemplo regenerado: spider-man-2 positivas. Nele, `saida_producao` NÃO é uma resposta única do modelo ao `messages`.
    - Bucket inteiro regenerado: jaws negativas, kung-fu-panda negativas e pride-prejudice positivas. A saída é a da regeneração.
    - Avalie isso antes de qualquer uso.
  - `incorporado_ao_treino`: `false`.
- `manifesto.json`: slugs, exclusões, sha256 das fontes e a condição regenerada (`itens_regerados_condicoes`: spider-man-2 POS-B). As condições não fazem parte dos pares.

Exclusões:
- Nenhum slug da C22, dos conjuntos de avaliação, da reserva ou do dev da rodada 2.
- Os filmes retidos ficam de fora: the-notebook e home-alone.
