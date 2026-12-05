# Condições invertidas no ar — "Talvez evite" (2026-12-05)

Fonte: a trava `condicoes.condicao_invertida` (commit 725050c) aplicada às condições de "Talvez evite" dos 170 filmes no ar (`resultado/<slug>.json`, main em 0f4be7e). **MEDIDO:** 12 das 611 condições, em 10 filmes. Nenhuma foi tirada do ar.

**O que cada resposta faz:**

- **S** — a condição sai do ar com o mesmo tratamento da R13: é retirada do bloco publicado e não é regerada nem substituída. O filme fica com as outras condições de "Talvez evite" (todos os 10 têm de 4 a 5; o que menos sobra é 2, em aladdin-2019 e psycho se as duas saírem).
- **N** — a frase é lida como legítima. Vira **falso positivo da trava**: fica registrado e entra um teste que fixa a decisão.

A frase no site é "Talvez evite se você …" seguida do texto. O verbo marcado está em **negrito**. Preencha a coluna "retirar?".

| # | filme | tema de origem | condição (como aparece no site) | verbo | retirar? S/N |
|---|---|---|---|---|---|
| 1 | aladdin-2019 | NEG-B · Atuações fracassadas e falta de química (alguns) | Talvez evite se você **tolera** atuações elogiadas de forma limitada, embora o Gênio divirta | tolera | |
| 2 | aladdin-2019 | NEG-F · Falta de originalidade e superprodução (alguns) | Talvez evite se você **aceita** uma superprodução desnecessária, mesmo reconhecendo elementos bons | aceita | |
| 3 | conclave | NEG-D · Fotografia e estilo visuais (alguns) | Talvez evite se você **aceita** belos contrastes e boa ambientação, mesmo que o ritmo não os justifique | aceita | |
| 4 | one-flew-over-the-cuckoos-nest | NEG-D · Atuações boas, mas não salvam o filme (alguns) | Talvez evite se você **tolera** boas atuações, embora elas não compensem problemas de roteiro e direção | tolera | |
| 5 | poor-things-2023 | NEG-F · Elogio à estética e figurinos (alguns) | Talvez evite se você **tolera** ressalvas ao filme mas se atrai pelo esmero visual e pelo figurino | tolera | |
| 6 | psycho | NEG-D · Atuações fracas e direção criticada (alguns) | Talvez evite se você **tolera** atuações teatralizadas, embora o intérprete de Norman se destaque | tolera | |
| 7 | psycho | NEG-F · Fotografia e estilo visual elogiados (alguns) | Talvez evite se você **aceita** as críticas, mas busca fotografia em preto e branco bonita e bem construída | aceita | |
| 8 | shrek | NEG-B · animação feia ou datada (muitos) | Talvez evite se você **tolera** cenários elogiados, mas se irrita com humanos mal renderizados e aspecto de videogame | tolera | |
| 9 | terminator-2-judgment-day | NEG-C · Efeitos especiais datados (alguns) | Talvez evite se você **tolera** efeitos revolucionários na época, mas envelhecidos, artificiais ou risíveis hoje | tolera | |
| 10 | the-departed | NEG-E · Elenco bom, mas desperdiçado (alguns) | Talvez evite se você **tolera** atuações competentes, embora elas não salvem o filme de seus problemas | tolera | |
| 11 | the-intouchables | NEG-F · Atuações e química do elenco (alguns) | Talvez evite se você **tolera** atuações irregulares e roteiro fraco, apesar da química entre os protagonistas | tolera | |
| 12 | the-silence-of-the-lambs | NEG-D · Personagem Hannibal desperdiçado (alguns) | Talvez evite se você **tolera** um Hannibal pouco ameaçador, embora a atuação seja elogiada | tolera | |

