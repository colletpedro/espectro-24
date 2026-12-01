# Repescagem do C22 — plano (NADA rodou)

Nenhuma edição manual de texto. Rodar só no fim dos 3 lotes. Etiquetas: MEDIDO / ESTIMADO / PROPOSTO.

Teto restante do livro-caixa: US$ 0.4154 de 0.5 (MEDIDO). Custo do Featherless na repescagem: **ESTIMADO ≤ US$ 0.0297**.

## 1917  ·  script não latino

- **Defeito:** medianas, exemplo de "Atuações e desenvolvimento de personagens": o nome de um ator saiu em caracteres chineses ("裘德·洛" no lugar de "Jude Law")
- **Conserto PROPOSTO:**
  - bucket `medianas` regerado **no Windows** (retentativa de produção, defeito no reforço):
    `python scripts/finetune/c22_fallback.py regerar --defeito "um nome de pessoa saiu em caracteres chineses; escreva TODO o texto só com o alfabeto latino e cite pessoas pelo nome como aparece nas reviews, sem traduzir nem transliterar para outro alfabeto" 1917/medianas`
  - depois (Mac): `montar_resultado_c22.py repescagem 1917` (rotulagem + condições novas) e `validar`.

## conclave  ·  condição quebrada

- **Defeito:** `talvez_evite` NEG-D: "se belos contrastes e boa ambientação não bastam para justificar o ritmo" (frase que não completa "Talvez evite se você…")
- **Conserto PROPOSTO:**
  - condição `NEG-D` regerada **no Featherless** (retry direcionado):
    `venv/bin/python scripts/montar_resultado_c22.py condicao conclave NEG-D --problema "A condição anterior não completa a frase "Talvez evite se você…": reescreva como verbo no presente, 3ª pessoa, começando pelo verbo (ex.: "se incomoda com…", "evita…"), sem sujeito e sem ponto final."`

## dallas-buyers-club  ·  spoiler de arco

- **Defeito:** positivas, "Arco de personagem e desenvolvimento emocional" ("se transforma e aprofunda sua empatia") e `vale_a_pena` POS-C; negativas, "Tomada de poder e narrativa do resgatador branco" ("salva a comunidade LGBTQ+") e `talvez_evite` NEG-A
- **Conserto PROPOSTO:**
  - bucket `positivas` regerado **no Windows** (retentativa de produção, defeito no reforço):
    `python scripts/finetune/c22_fallback.py regerar --defeito "o texto anterior revelou o arco do protagonista (o que acontece com ele ao longo do filme); descreva só o que as reviews AVALIAM (atuação, tom, ritmo), nunca o que o personagem faz, vira ou conquista" dallas-buyers-club/positivas`
  - bucket `negativas` regerado **no Windows** (retentativa de produção, defeito no reforço):
    `python scripts/finetune/c22_fallback.py regerar --defeito "o texto anterior revelou o desfecho/papel do protagonista ("salva a comunidade"); critique a abordagem sem dizer o que acontece na história" dallas-buyers-club/negativas`
  - depois (Mac): `montar_resultado_c22.py repescagem dallas-buyers-club` (rotulagem + condições novas) e `validar`.

Documento de leitura só com o que mudou: `repescagem_c22.py documento`.
