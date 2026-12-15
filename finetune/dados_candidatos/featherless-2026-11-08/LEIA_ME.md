# Dados candidatos — NÃO incorporados ao treino

Este lote contém somente sínteses candidatas e telemetria. Não altera treino, split, pré-registro ou publicação. Qualquer uso no treino depende de decisão explícita do Pedro.

Fontes de exclusão e hashes: manifesto.json. Lista de slugs aptos: slugs.txt. Entradas congeladas: entradas/. Saídas, prompts e respostas por tentativa: filmes/.

## Cópia filtrada (2026-12-14)

Decisão da master (14/12, item 4). Esta pasta é uma cópia FILTRADA: 33 pares de 76. Saíram os
filmes da lista C22 de 55 (`espectro24.excecao_c22.SLUGS`, 20), de `exclusoes()` (0) e da reserva de
avaliação da rodada 2 (`finetune/rodada2/AVALIACAO_RESERVADA.json`, reservados e dev, 23). Vão só os
artefatos por filme (`entradas/`, `filmes/`) e os pares; os arquivos da execução inteira (logs, relatórios,
autorização, estado, manifesto original) ficam no original, que foi arquivado fora do projeto. `utc` do manifesto
é a data desta cópia (a da execução está em `utc_execucao_original`). Hashes e contagens do filtro:
`manifesto.json`. Nada disto entra no treino sem decisão do Pedro.
