# TREINO_CONFIG_R2 — SFT-r2, Qwen3-8B

Escrito em 2027-01-01, antes do treino. Vale junto com `CRITERIO_FINAL.md` e `PREREGISTRO_ALVOS.md`. Os campos
`A PREENCHER` são fechados quando o dataset for congelado, antes do push. Etiquetas: **MEDIDO**, **ESTIMADO**.

## Dados

| item | valor |
|---|---|
| montador | `scripts/finetune/kaggle/montar_dataset_r2.py` → `finetune/kaggle/treino_dataset_r2/` |
| dataset no Kaggle (privado) | `espectro24-finetune-treino-r2-dados` |
| sha256 do `treino.jsonl` | A PREENCHER |
| treino | A PREENCHER (síntese original, reamostra nova, reamostra sobreposta, condições) |
| validação | A PREENCHER (síntese, condições) |
| tokens por exemplo, mediana e máximo | A PREENCHER |
| fora por comprimento (mais de 12.288 tokens) | A PREENCHER |
| sha256 de `plano.json`, `candidatos.json` e `limpeza/resumo.json` | A PREENCHER (em `meta.json`, `fontes_sha256`) |

- Exemplo = system e mensagem do plano, mais o alvo. O alvo é refeito pelo montador: as respostas pagas gravadas passam
  de novo pela produção de `71c023a`, sem chamada, e o resultado tem de ser idêntico ao gravado.
- O montador aborta com reservado, dev, C22, teste da rodada 1, outro modelo, texto já publicado, saída local, item não
  limpo ou pendente, e filme em treino e validação. Cada recusa tem teste (`tests/test_rodada2_dataset.py`).
- **Frases iguais às publicadas.** Síntese: aborta com metade ou mais das frases iguais às de uma fonte proibida (publicado,
  alvo da rodada 1, lado local do piloto). Condições, que são frases curtas e coincidem por acaso: aborta com 3 ou mais
  iguais ao publicado, ou com todas iguais se forem ao menos 2. Abaixo disso o exemplo entra e a contagem fica em
  `meta.json`, `condicoes_com_frase_igual_a_publicada`. Regra das condições fixada em 2027-01-01, antes de gerar os alvos.
- **Comprimento:** exemplo acima de 12.288 tokens sai inteiro, sem truncar. Pelos prompts do plano (MEDIDO), 3 itens já
  passam só com a entrada: `pinocchio-2022__negativas__o`, `satantango__positivas__o` e `satantango__negativas__n`. Com o
  alvo (~670 tokens), mais alguns podem passar.

## Configuração

Igual à da rodada 1 (`finetune/TREINO_CONFIG.md`); um teste compara constantes e argumentos.

| item | valor |
|---|---|
| base | `unsloth/Qwen3-8B-unsloth-bnb-4bit`, revisão `62efd7f9…`, 4-bit, fp16 |
| LoRA | r 16, alpha 16, dropout 0, as 7 projeções |
| otimizador | adamw_8bit, lr 2e-4, cosine, warmup 5%, weight decay 0 |
| épocas e lote | 3 épocas, batch 1 × acumulação 4 |
| comprimento | 12.288, sem packing |
| seed | 3407 |
| perda | só na resposta |
| pacotes | `unsloth==2026.10.7`, `unsloth_zoo==2026.10.7`; o resto vem da imagem do dia e fica no `log.json` |
| busca de hiperparâmetros | nenhuma |

## O que mudou em relação à rodada 1

1. Dataset: mais exemplos, prompt atual, guarda de quantidade nos alvos e a tarefa de condições.
2. O treino não compila o llama.cpp nem exporta GGUF. Isso é do `kernel_quant_r2` (Q4_K_M e Q6_K na mesma execução).
3. Checkpoint também a cada 35 passos, e parada limpa por tempo.
4. A máscara da resposta é conferida em todos os exemplos, não só no primeiro.
5. Se o número de exemplos não for múltiplo de 4, o último passo de cada época tem menos de 4 exemplos. Na rodada 1 (140)
   isso não acontecia.

6. Na partida do zero, a perda nos dois conjuntos de validação é medida antes do primeiro passo, para uma falha de
   avaliação aparecer logo. Fica em `perda_inicial`, fora da curva. Não muda o treino: o estado aleatório é salvo e
   reposto, a ordem dos dados depende só da seed e da época, e o `train()` começa com registro novo (lido no código do
   transformers 5.17.0 e do accelerate 1.15.0; não rodado).

## Regra da época

- Menor perda na validação **só dos exemplos de síntese**, arredondada na 4ª casa. Empate: menos épocas.
- A perda das condições de validação é medida em cada época e registrada. Não decide.
- O checkpoint escolhido é carregado de novo e a perda é refeita. Diferença acima de 1e-3: aborta.

## Retomada

- **Checkpoints:** um por época, sempre guardado, e um a cada 35 passos, dos quais ficam os 2 últimos. São no máximo 5 ao
  mesmo tempo, mais um durante a gravação: ~0,3 a 0,6 GB cada, ~3 GB dos 20 GB (ESTIMADO).
- **O checkpoint extra não muda o treino (lido no código do transformers 5.17.0):** ele grava pesos, otimizador,
  scheduler, scaler e estado aleatório, sem consumir número aleatório nem dado. Um callback só liga `should_save`. No fim
  da época quem salva é o Trainer, depois de avaliar, para a perda ir junto no checkpoint.
- **Parada por tempo:** aos 38.000 s (10 h 33 min) do início do kernel, o treino termina o passo, salva e sai sem erro, com
  `estado: "incompleto, retomar"`. O corte duro é de 11 h; o limite do Kaggle é de 12 h.
- **Falha no meio:** se o treino sair com erro e tiver deixado checkpoint inteiro novo, o kernel refaz a partir dele, no
  máximo 2 vezes e só com 30 min ou mais até a parada. Sem checkpoint novo, encerra. Cada falha fica em `resumo.json`
  (`tentativas`) e no `log.json` (`tentativas_anteriores`).
- **Continuar:** `preparar_push_r2.py treino --parte 2 --continuar-de <log.json>` gera outro kernel (`-p2`), com a saída da
  parte 1 em `kernel_sources`. Ele usa o maior passo inteiro, copia os checkpoints de época e a curva continua.
- **Ordem dos dados:** o kernel registra o exemplo de cada micropasso (`ordem.jsonl`). Se a retomada no meio da época
  repetir um exemplo, ele para e recomeça sozinho do último checkpoint de época. O recomeço não foi testado no Kaggle; a
  retomada no meio da época foi, e manteve a ordem (teste de fumaça, `ESTADO.md`).

## Tempo (ESTIMADO)

- Ritmo da rodada 1 (MEDIDO): 13.176,5 s em 420 exemplos-época, validação incluída: 31,4 s por exemplo, ou 4,37 s por
  mil tokens.
- Conta: soma dos tokens de treino × 3 épocas × 4,37 s por mil. Tamanhos médios usados: ~7.160 por síntese e ~4.300 por
  condições (medido em um filme só).

| cenário | síntese + condições | treino | parte 2 |
|---|---|---|---|
| limpeza como na rodada 1, poucas condições | 290 + 70 | ~8,7 h | não |
| esperado | 314 + 109 | ~9,9 h | possível |
| pior caso: a limpeza quase não tira nada | ~398 + 109 | **~12 h** | **certa** |

- Some ~0,4 h de instalação, carga, avaliação inicial e reavaliação. A parada é aos 10 h 33 min.
- **Antes do push, recalcular com os tokens reais:** em `meta.json`, `tokens_total_treino` × 3 × 4,37 / 3.600.000 = horas.
  Com mais de ~10,1 h, planejar a parte 2 e a cota semanal de 30 h para as duas.
- Exportação Q4 + Q6: ~0,6 h, em outro kernel.

## Abortos

Antes de instalar: marcador por preencher, sha256 do `treino.jsonl` diferente do `meta.json` ou do kernel, contagem
errada, filme proibido ou nos dois conjuntos, id repetido.

Antes de treinar: revisão da base diferente, projeção sem LoRA, template diferente do esperado, exemplo acima de 12.288
tokens, máscara errada, número de passos inesperado, checkpoint anexado de outro treino ou sem identidade.

Na exportação, o preparo recusa `log.json` que não esteja "completo", sem reavaliação conferida, sem prova de que cada
época viu cada exemplo uma vez, de outro dataset ou configuração, ou com o adaptador da rodada 1.

## Comandos

```
python scripts/finetune/kaggle/montar_dataset_r2.py
python scripts/finetune/kaggle/preparar_push_r2.py dataset
python scripts/finetune/kaggle/preparar_push_r2.py treino
python scripts/finetune/kaggle/preparar_push_r2.py exportar --log <log.json do treino completo>
```

O preparo não envia nada: ele imprime a pasta pronta e o sha256 de cada arquivo.
