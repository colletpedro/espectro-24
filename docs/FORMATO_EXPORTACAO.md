# Formato da exportação manual do Letterboxd (base para o exportador)

Em vigor desde 2026-12-06 (aval do dono). Este documento descreve **um** formato fixo para os arquivos que o dono
exporta à mão e entrega ao `scripts/importar_manual.py`. O objetivo é que uma mudança no exportador
apareça como recusa clara no primeiro arquivo, e não como diagnóstico no meio de uma rodada (como
aconteceu nos lotes 8-9).

Cada regra vem marcada:

- **[hoje]** — o adaptador já exige ou já aceita isso; o exportador só precisa seguir.
- **[novo]** — vale só para arquivo que declara `"formato": "espectro-export-v1"`; implementado
  em 2026-12-06 com aval do dono. Arquivo sem `formato` segue o caminho antigo, inalterado.

Nada aqui muda seleção, filtro ou limiar. É só o formato do arquivo.

---

## 1. O que mudou entre lotes (medido nos arquivos entregues)

| Lote | Nomes dos arquivos | `review_id` | Campo do texto | `usuario` | `data` sem valor | `coletado_em` | Chaves do histograma |
|---|---|---|---|---|---|---|---|
| 2026 (nov) | `<slug>-meta.json` + `<slug>.jsonl` | `/usuario/film/slug/` | `review` | nome da url | `null` | — | — |
| 7 | `<slug>-meta.json` + `<slug>.jsonl` | `/usuario/film/slug/` | `review` | **nome de exibição** (com espaço em 83 a 112 linhas por arquivo) | `""` | só data | `"1.0"` |
| 8 | `<slug>.json` + `<slug>.jsonl` | **número** | **`texto`** | nome da url | — | data e hora | `"1"` |
| 9 | `<slug>.json` + `<slug>.jsonl` | **sem a barra inicial** | **`texto`** | nome da url | — | data e hora | `"1"` |

Cada coluna em negrito exigiu ajuste no adaptador ou descartou linhas. O formato abaixo fixa uma
escolha para cada coluna.

---

## 2. Estrutura do lote

```
loteN/
  lote.json                      [novo] manifesto do lote
  <slug>/meta.json               [hoje: é o que `--pasta` lê]
  <slug>/reviews.jsonl
```

- Uma pasta por filme, com o nome igual ao slug do Letterboxd. Hoje eu copio `<slug>.json` para
  `dados/importacao/<slug>/meta.json`; com a pasta já no formato, `importar_manual.py --pasta
  loteN/<slug>` roda direto, sem cópia.
- Arquivos em UTF-8 sem BOM.

### `lote.json` [novo]

```json
{
  "formato": "espectro-export-v1",
  "lote": 10,
  "exportado_em": "2026-12-10T14:30:00-03:00",
  "filmes": ["finding-nemo", "ratatouille"]
}
```

- `filmes` lista exatamente as pastas do lote. Pasta sobrando ou faltando recusa o lote inteiro.
- `formato` é a versão deste documento. Se o exportador mudar qualquer campo, a versão sobe
  (`v2`) e o adaptador recusa a versão que não conhece, com mensagem dizendo qual veio.

---

## 3. `meta.json`

```json
{
  "formato": "espectro-export-v1",
  "slug": "finding-nemo",
  "titulo": "Finding Nemo",
  "ano": 2003,
  "tmdb_id": 12,
  "total_notas": 2707822,
  "histograma": {
    "0.5": 2844, "1.0": 9464, "1.5": 6586, "2.0": 50451, "2.5": 54621,
    "3.0": 357726, "3.5": 361511, "4.0": 940529, "4.5": 289345, "5.0": 634745
  },
  "coletado_em": "2026-12-10T14:31:12-03:00"
}
```

| Campo | Regra | Situação |
|---|---|---|
| `formato` | `"espectro-export-v1"`, igual ao do `lote.json` | [novo] |
| `slug` | o slug da url do filme (`letterboxd.com/film/<slug>/`), igual ao nome da pasta | [hoje] |
| `titulo` | o título como o Letterboxd mostra; não vazio | [hoje] |
| `ano` | inteiro | [hoje] |
| `tmdb_id` | inteiro positivo (o link do TMDB na página do filme) | [hoje] |
| `total_notas` | inteiro, igual à soma do histograma | [hoje: recusa se não bater] |
| `histograma` | **as 10 chaves, sempre com uma casa decimal** (`"0.5"` … `"5.0"`), valores inteiros ≥ 0; nível sem nota vai como `0`, não fica de fora | [o caminho antigo aceita `"1"` e chave faltando; fixar `"1.0"` e as 10 chaves é [novo]] |
| `coletado_em` | ISO-8601 **com hora e fuso** | [o caminho antigo aceita só a data; exigir hora é [novo]] |

Não inclua outros campos. Campo desconhecido no meta passa a recusar o arquivo [novo]: é assim que
uma mudança no exportador aparece.

---

## 4. `reviews.jsonl`

Uma review por linha, cada linha um objeto JSON, linhas separadas **só** por `\n`.

```json
{"review_id": "/6niks3/film/finding-nemo/3/", "url": "https://letterboxd.com/6niks3/film/finding-nemo/3/", "usuario": "6niks3", "nota": 4.5, "data": "2026-12-02", "spoiler": false, "review": "texto completo da review"}
```

| Campo | Regra | Situação |
|---|---|---|
| `review_id` | **o caminho da url**: começa e termina com `/`, no padrão `/<usuario>/film/<slug>/` ou `/<usuario>/film/<slug>/<n>/`. Não é número nem id interno, e não vem sem a barra | [hoje: é o id gravado no bruto; número e "sem barra" só passam pelo desvio dos lotes 8-9] |
| `url` | `https://letterboxd.com` + `review_id`, nada antes ou depois (sem `?`, sem `#`, sem `www`) | [o caminho antigo aceita `www`; fixar sem `www` é [novo]] |
| `usuario` | **o nome que aparece na url** (o mesmo trecho do `review_id`), nunca o nome de exibição | [hoje: id e usuário diferentes recusam o arquivo; nome de exibição com `/` descarta a linha] |
| `nota` | número da grade `0.5, 1.0, …, 5.0`, sempre com casa decimal (`3.0`, não `3`) | [o caminho antigo aceita `3`; fixar `3.0` é [novo]] |
| `data` | `"AAAA-MM-DD"` da data do diário, ou **`null`** quando não há data. Nunca `""` | [o caminho antigo aceita `""` como `null`; proibir `""` é [novo]] |
| `spoiler` | `true` ou `false` (booleano JSON, não texto) | [hoje] |
| `review` | **o texto completo da review**, sempre neste nome de campo (não `texto`). Review marcada como spoiler vem com o texto real, não com o aviso do Letterboxd | [hoje; `texto` passa a recusar de novo, [novo]] |

Regras do texto:

- Quebra de linha dentro da review vai escapada como `\n` dentro da string JSON. Nunca uma
  quebra de linha crua.
- Escape também U+2028, U+2029 e U+0085 (` `, ` `, `\u0085`). O JSON permite esses
  caracteres crus, mas eles partem a linha em leitores que usam `splitlines()`. Os lotes 6 e 7
  trouxeram isso. O jeito mais simples é gerar cada linha com `JSON.stringify` e substituir esses
  três caracteres depois.
- Texto vazio não entra no arquivo: pule a review. Hoje a linha é descartada e contada.
- Não corte nem resuma o texto, e não remova o `###` de abertura. A seleção trata os resumos de
  trama pela regra R2.

Não inclua outros campos. Campo desconhecido recusa o arquivo [novo].

### Quantas e em que ordem

- O que os lotes 7, 8 e 9 trouxeram (504 por filme): 36 por nível em 0.5–2.0 e 3.5–5.0, e 108 em
  2.5 e 3.0. Este documento **não** muda essa cota; quem decide é o dono. Se um nível tiver menos
  reviews do que a cota, exporte as que existem. O adaptador não exige número.
- Ordem: a da página do Letterboxd, nível por nível. Ela importa, porque quando o mesmo usuário
  tem duas reviews, a seleção fica com a que vem primeiro no arquivo.
- Sem linhas repetidas (mesmo `review_id`). Hoje o adaptador deduplica, mas repetição no arquivo
  indica um defeito no exportador.

---

## 5. O que o adaptador faz com cada defeito

| Defeito | Hoje | Com este formato |
|---|---|---|
| Campo obrigatório faltando, nota fora da grade, histograma que não soma, review de outro filme ou de outro usuário | recusa o arquivo | igual |
| `review_id` fora do padrão (ex.: nome de exibição com `/`) | descarta a linha e conta | igual |
| Texto vazio | descarta a linha e conta | igual |
| `texto` no lugar de `review`, id numérico, id sem barra | aceita pelo desvio dos lotes 8-9 | recusa, pedindo `espectro-export-v1` |
| `formato` ausente ou desconhecido | — | recusa o arquivo [novo] |
| Campo a mais no meta ou na review | ignora | recusa [novo] |
| Pasta no lote fora de `lote.json` (ou o contrário) | — | recusa o lote [novo] |
| Identidade no TMDB não confere | quarentena | igual |

Os lotes antigos (sem `formato`) continuam importáveis pelo caminho de hoje. O formato novo só
torna o arquivo **novo** mais estrito.

---

## 6. Antes de entregar um lote

1. Cada filme tem a sua pasta com `meta.json` e `reviews.jsonl`, e o `lote.json` lista as pastas.
2. Nenhum slug da C22, dos conjuntos de avaliação ou dos retidos (la-la-land, forrest-gump,
   hotel-rwanda, primetime-2026) está no lote.
3. Em uma linha qualquer de `reviews.jsonl`: `url` = `https://letterboxd.com` + `review_id`, e o
   `usuario` é o trecho da url.
4. O histograma tem as 10 chaves e soma `total_notas`.
5. Rodar a validação do lote inteiro sem gravar nada (confere o `lote.json` e todos os filmes):

   ```bash
   venv/bin/python scripts/importar_manual.py --lote "Lotes Letterboxd/loteN" --dry-run
   ```

   Sem `--dry-run`, o lote só é gravado se todos os filmes passarem. Basta um recusado para
   nada ser gravado.

---

## 7. Implementação (2026-12-06, aval do dono)

As quatro mudanças estão em `scripts/importar_manual.py`, com testes em
`tests/test_importar_manual.py`:

1. `formato` é lido; versão desconhecida recusa e diz qual veio. Arquivo sem `formato` segue o
   caminho de antes.
2. No v1, campo desconhecido no meta, na review ou no `lote.json` recusa.
3. `--lote` confere o `lote.json` contra as pastas, o formato de cada meta e a presença dos dois
   arquivos, e valida todos os filmes antes de gravar qualquer um. No v1 a pasta tem de ter o nome
   do slug.
4. No v1 recusam: `""` em `data`, `texto` no lugar de `review`, `review_id` que não é o caminho da
   url, `url` diferente de `https://letterboxd.com` + `review_id`, nota sem casa decimal,
   histograma sem as 10 chaves `"0.5"` … `"5.0"`, e `coletado_em` ou `exportado_em` sem hora e
   fuso.

O que já era recusa ou descarte continua igual (seção 5).
