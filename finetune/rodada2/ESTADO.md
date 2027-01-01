# ESTADO da rodada 2

Atualizado a cada etapa. Outra sessão deve conseguir continuar só por aqui. Autorização: o dono deu autonomia em 2027-01-01
(decidir, executar, commit e push na `finetune`, Kaggle na cota gratuita, Featherless até US$ 3,00).

## Agora

**Etapa 1 de 10: pré-registro dos alvos.** Em andamento.

## Sequência

1. [em andamento] pré-registro dos alvos (`PREREGISTRO_ALVOS.md`, `alvos/plano.json`)
2. gerar alvos de síntese e condições (Featherless)
3. limpeza com o juiz (Windows, ~17 h)
4. congelar dataset e configuração
5. treinar o SFT-r2 (Kaggle, ~10 h)
6. exportar Q4 + Q6 (Kaggle, ~0,6 h)
7. dev: gerar, medir, escolher e commitar o candidato
8. congelar entradas, modelos e plano dos reservados
9. abrir os 40 reservados uma vez; gerar os lados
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
  Não foram mexidas.

## Pendências do dono

Nenhuma ainda. A próxima será o bloco do Windows.

## Gasto

US$ 0,1638 de 3,00 (MEDIDO até 2026-12-31).
