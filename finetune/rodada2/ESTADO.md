# ESTADO da rodada 2

Atualizado a cada etapa. Outra sessão deve conseguir continuar só por aqui. Autorização: o dono deu autonomia em 2027-01-01
(decidir, executar, commit e push na `finetune`, Kaggle na cota gratuita, Featherless até US$ 3,00).

## Agora

**Etapa 3 de 10: limpeza com o juiz.** A entrada está pronta e no git (`alvos/limpeza/entrada.jsonl`): 421 itens,
2.526 bullets, 12.630 pares, 58 deles estimados como longos demais para o juiz. Falta o julgamento, no Windows, que depende do dono.

## Sequência

1. [feito] pré-registro dos alvos (`PREREGISTRO_ALVOS.md`, adendo, `alvos/plano.json`; revisado e aprovado antes do gasto)
2. [feito] alvos de síntese e condições (Featherless)
3. [em andamento] limpeza com o juiz (Windows, ~17 h ESTIMADO): `COMANDOS_R2.md` §0
4. congelar dataset e configuração (`montar_dataset_r2.py`; revisor antes)
5. treinar o SFT-r2 (Kaggle)
6. exportar Q4 + Q6 (Kaggle, ~0,6 h)
7. dev: gerar e julgar (`COMANDOS_R2.md` §1 e §2), medir, escolher e commitar o candidato
8. congelar entradas, modelos e plano dos reservados; revisão escrita em `final/REVISAO_ABERTURA.md`
9. abrir os 40 reservados uma vez (`COMANDOS_R2.md` §3); gerar os lados
10. montar o documento cego

DPO: adiado. Não iniciar.

## Decisões tomadas com autonomia

| data | decisão | motivo |
|---|---|---|
| 01/01 | reaproveitar as 24 saídas da API do piloto, todas | mesmo modelo, prompt e amostra; não depende da leitura do dono |
| 01/01 | condição não depende da limpeza da síntese | é o que dá o teto de 109 da Fase 1; a tarefa é reescrever o tema recebido |
| 01/01 | rotular eixos dos temas novos (~US$ 0,12, fora da tabela da Fase 1) | sem eixo não há como aplicar R13 e eixo livre, que o plano exige |
| 01/01 | referência da recuperação = a da rodada 1 (`742cfe3c`) | mesma régua da rodada 1, sem reservado nem dev |
| 01/01 | limpeza no Windows por bloco de comandos | sem SSH: portas 22, 445, 3389 e 11434 fechadas nas máquinas que responderam na rede |

| 01/01 | as regras das condições ficam como estão, mesmo com só 19 filmes aprovados | pré-registradas; não se afrouxa depois de ver o resultado, e o critério final só usa síntese |
| 01/01 | teste de fumaça do kernel de treino com dados da rodada 1 | o kernel r2 nunca rodou; a cota da semana venceria sem uso |
| 01/01 | o teste do prazo da `noite` usa prazo já vencido, no lugar de 3,6 µs | falhou no Windows, cujo relógio anda de ~15 ms; reproduzido no Mac com relógio grosso. A asserção e o código da limpeza não mudaram. A 1ª tentativa do bloco §0 parou nesse teste, sem julgar nada |

## Resultados da etapa 2 (MEDIDO)

- **Síntese:** 421 de 425 itens com alvo: 24 de validação e 397 de treino (323 originais, 27 reamostras novas, 47 sobrepostas).
- 4 itens de treino ficaram sem alvo, por resposta quebrada duas vezes: `fight-club` positivas, `frozen-2013` positivas,
  `parasite-2019` negativas, `the-hangover` positivas.
- 48 de 603 respostas vieram quebradas (8%). No piloto tinham sido 0 de 30. Motivos: menos de 6 temas (37) e campo que não é
  texto (11). Nenhuma foi cortada por tamanho.
- **Condições: resultado ruim.** Só 19 de 117 filmes passaram (18 de treino e 1 de validação). Previsto: até 117.
  Motivos, com sobreposição: condição descartada 66, tema sem resposta 64, eixo livre 58, validação do bloco 10, R13 5,
  bucket sem alvo 4. Basta uma falha para o filme sair inteiro.
- **Consequência:** a tarefa de condições fica com ~5% do treino, e a perda de validação dela vem de 1 exemplo só: não serve
  para concluir nada sobre condições. A época é escolhida só pela síntese, como já estava definido.

## Teste de fumaça do kernel de treino (MEDIDO em 2027-01-01)

Dados da rodada 1 (10 + 4 exemplos), `preparar_fumaca_r2.py`, kernels `espectro24-fumaca-r2-*`. O modelo é descartável.

- Treino inteiro: terminou `completo`, com as 3 épocas, a reavaliação conferida e o adaptador salvo.
- Parada por prazo no passo 1 e continuação em outro kernel: terminou `completo`, com a mesma ordem dos 30 exemplos. A perda de
  validação difere em no máximo 0,0002 (síntese) e 0,0007 (condições) da execução sem parada.
- Única biblioteca diferente da rodada 1 entre as registradas: `bitsandbytes` 0.51.0 (era 0.50.2), da imagem do Kaggle.
- Exportação Q4 + Q6 com esse adaptador: terminou em 32 min com `par_completo` verdadeiro e o llama.cpp
  fixado (`espectro24-fumaca-r2-quant`). Os GGUF são descartáveis e não foram baixados.

## Como continuar

- Worktree: `~/Downloads/espectro-24-finetune`, branch `finetune`. Não usar o checkout principal para escrever.
- Dados de `71c023a`: `execucoes/main-71c023a/` (fora do git; refazer com `git archive 71c023a src scripts resultado dados docs/LEITURA_TRAMA.md`).
- Python: `~/Downloads/espectro-24/venv/bin/python` com `PYTHONPATH=$HOME/.espectro24-pylib`.
- Livro-caixa: `execucoes/rodada2-fase1/` (fora do git). Não apagar.
- Kaggle: cota de GPU 30 h por semana, zera 2027-01-02 00:00 UTC; 0 h usadas em 01/01.

- Testes: todo `tests/test_rodada2_*.py` e `test_reserva_avaliacao.py` tem de passar, e a suíte não pode ter falha nova. Linha
  de base em 01/01, antes de qualquer mudança desta sessão: **4 falhas antigas**, 2.681 passando. Três são de catálogo do site
  (`test_aplicar_lei_margem`, `test_condicoes`, `test_hero_faixa_frontend`), porque esta branch tem dados mais velhos que a `main`. A
  quarta (`test_registro_filme_amostra`) passa sozinha e só falha depois que outro teste carrega a trava de rede `_guarda`.
  Não foram mexidas. Suíte refeita em 01/01 depois da etapa 2: 2.804 passando e as mesmas 4 falhas, nenhuma nova.

## Pendências do dono

1. Colar no Windows o bloco §0 (LIMPEZA) de `COMANDOS_R2.md`, por duas noites. Nada depois da etapa 3 anda sem isso.

## Gasto

MEDIDO em 2027-01-01, depois da etapa 2: **US$ 1,30** de 3,00, mais US$ 0,185 preso em 3 chamadas incertas do piloto.
Falta o lado da API dos 20 filmes finais (~US$ 0,13, ESTIMADO). Detalhe em `alvos/custo_api.json`.
