# Leitura do dono — regeração dos 8 N (síntese pela API com a régua no prompt)

Responda por filme em `leitura_regeracao_c22_respostas.csv`: coluna `publico` (S/N) e, se quiser, `ressalva` (texto livre; não barra).

> **publico? S/N (S = bom E sem spoiler de trama)**

`S` = você publica o filme como está (bullets e condições). `N` = há algo que impede. Se hesitar, é `N`. Texto não é editado: `N` tira o filme desta rodada. A `ressalva` é insumo da próxima rodada (vai para `RESSALVAS_LEITURA.md`).

**Régua de spoiler** (do dono, 2026-12-01; `docs/LEITURA_TRAMA.md`):

- **NÃO PODE:** fato concreto de trama depois da premissa: evento, conteúdo de revelação ou reviravolta, quem morre, quem vence, o que o personagem faz no clímax ou no final.
- **PODE:** premissa (sinopse ou trailer), tom, gênero, temas, atuações; qualificações abstratas do final ou do arco ("final emocionante", "o desfecho surpreende", "a amizade supera as diferenças", "há uma jornada de transformação"); opinião sobre a abordagem do filme.
- **Teste em uma linha:** a frase conta O QUE ACONTECE ou só COMO O FILME É?

**Regra do gate** (do dono, 2026-12-01; `docs/LEITURA_TRAMA.md`):

- **REPROVA (`N`):** spoiler concreto pela régua; frase quebrada ou trecho em outra língua ou alfabeto; condição invertida que o código não conseguiu corrigir; afirmação falsa sobre o filme.
- **RESSALVA (`S`, anote na coluna `ressalva`; vai para `RESSALVAS_LEITURA.md` para melhorar o modelo):** acento ou palavra errada isolada; condição fraca, mas compreensível; imprecisão menor; voz um pouco própria.

**⟦assim⟧** = palavra de quantidade (lista congelada da guarda). ⚠ marca o bullet em que a guarda e o fallback não a resolveram.

**⟪assim⟫** = palavra que o dicionário pt-BR não conhece (nomes do filme não entram). É só aviso: pode ser anglicismo correto (a taxa de falso positivo medida foi ~29% das palavras sinalizadas).

**⟨assim⟩** = trecho que o revisor LLM congelado apontou; o tipo vem no fim da linha, em ⟨revisor: …⟩. **Ele só destaca:** foi NEGATIVO na validação (spoiler: achou metade; condição invertida: 1 acerto para cada 3 marcas), então trecho sem ⟨⟩ pode ter defeito e trecho com ⟨⟩ pode estar certo. Quem decide é a sua leitura.

**O que mudou nesta rodada:** a régua de spoiler entrou no prompt de síntese, e condição de "Talvez evite" com verbo de tolerância (aceita, tolera, releva…) é regerada e, se persistir, não vai ao ar (aparece riscada abaixo do filme). A amostra de reviews é a mesma de antes.

---

## Harry Potter and the Deathly Hallows: Part 1 (2010)  ·  `harry-potter-and-the-deathly-hallows-part-1`

_Síntese: API (DeepSeek V4.1 Flash, Featherless)._

> Antes: N na reclassificação: spoiler concreto (régua: trechos 1 e 2, o destino do elfo).

**Negativas**

- **Ritmo lento e sensação de que nada acontece** — O filme é arrastado e entediante, com longos trechos em que a trama não avança, parecendo uma perda de tempo.
- **Divisão do livro em dois filmes como estratégia comercial** — A separação em duas partes é vista como uma jogada para lucrar mais, e a primeira parte sofre por não ter conteúdo suficiente para justificar sua duração.
- **Personagens e relacionamentos mal desenvolvidos** — O comportamento de certos personagens soa inconsistente, e as relações entre eles são mal exploradas, com decisões que não convencem.
- **Atmosfera sombria e deprimente em excesso** — O tom cinzento e melancólico torna o filme pesado e pouco envolvente, fazendo falta a leveza e o humor das primeiras produções.
- **Desconexão com os livros e exposição excessiva** — A adaptação se afasta da obra original e falha em explicar elementos importantes, resultando em cenas que parecem apenas despejar informações.
- **Indignação com a autora e posicionamentos políticos** — A postura pública da autora é criticada, e espectadores manifestam não querer apoiar a obra por causa disso.

**Medianas**

- **Ritmo lento e arrastado** — O filme é criticado por ser parado, com longos trechos em que nada acontece e a trama demora a avançar, dando a sensação de que a narrativa poderia ser mais ágil.
- **Cenas específicas e momentos marcantes** — Certos momentos são citados, como a animação do conto dos três irmãos e a sequência de dança, que geram reações contraditórias entre os espectadores.
- **Sensação de filme preparatório** — Espectadores percebem esta parte como uma introdução para o capítulo final, sentindo que a história funciona mais como preparação do que como um filme completo.
- **Tom sombrio e atmosfera pesada** — O clima escuro e melancólico é destacado, com espectadores lamentando que a fotografia seja escura demais, enquanto outros elogiam a atmosfera opressiva e pós-apocalíptica.
- **Atuações e química do trio** — As atuações dividem opiniões: espectadores elogiam a intensidade emocional do trio principal, enquanto outros criticam a performance de Daniel Radcliffe e a falta de química em cena.
- **Fidelidade ao livro e cortes** — A adaptação é comparada ao livro, com reclamações sobre omissões de passagens consideradas essenciais e a falta de clareza para quem não leu a obra.

**Positivas**

- **Cenas e sequências marcantes** — Reviews elogiam sequências específicas, como a animação do conto dos três irmãos, a cena da dança e a fuga inicial, considerando-as visualmente impressionantes e emocionantes.
- **Atuações e personagens** — O grupo destaca o amadurecimento do trio principal e a atuação de atores coadjuvantes, como a intérprete de Bellatrix, além de momentos individuais que dão profundidade aos personagens.
- **Tom sombrio e atmosfera** — As reviews positivas mencionam a atmosfera sombria e opressiva do filme, com uma sensação constante de perigo e perda, que é vista como um ponto forte.
- **Ritmo lento e contemplativo** — Embora espectadores considerem o ritmo mais lento, este grupo o valoriza por permitir o desenvolvimento dos personagens e momentos de respiro, contrastando com a ação intensa.
- **Conexão com os livros e adaptação** — Reviews comparam o filme aos livros, elogiando a adaptação por capturar a essência da história e por dedicar tempo a detalhes importantes, mesmo que certas subtramas tenham sido omitidas.
- **Carga emocional e momentos de perda** — O impacto emocional é ressaltado, especialmente em relação a cenas de despedida e perda, que são descritas como dolorosas e memoráveis, levando às lágrimas.

### Condições

**Vale a pena se você…**

- se deixa levar por sequências visualmente impressionantes e emocionantes  `[POS-A · muitos]`
- valoriza o amadurecimento do trio principal e atuações coadjuvantes marcantes  `[POS-B · alguns]`
- tolera um ritmo mais lento em troca de desenvolvimento dos personagens e respiros  `[POS-D · alguns]`

**Talvez evite se você…**

- vê a divisão em duas partes como jogada comercial sem conteúdo suficiente  `[NEG-B · alguns]`
- incomoda-se com comportamentos inconsistentes e relações mal exploradas entre personagens  `[NEG-C · alguns]`
- lamenta a ausência do humor descontraído das produções anteriores  `[NEG-D · alguns]`

**Condições que não vão ao ar (só para você saber o que saiu)**

- ~~aprecia uma atmosfera sombria e opressiva com sensação constante de perigo~~  `[POS-C · Vale a pena se você…]` — descartada: exemplo_verbatim
- ~~se impacienta com trechos arrastados em que a trama não avança~~  `[NEG-A · Talvez evite se você…]` — descartada: sem_discriminacao

---

## How to Train Your Dragon (2010)  ·  `how-to-train-your-dragon`

_Síntese: API (DeepSeek V4.1 Flash, Featherless)._

> Antes: N na reclassificação: spoiler concreto (régua: trechos 5 e 6, "depois é descoberto", "na segunda metade").

**Negativas**

- **roteiro previsível e genérico** — A história segue uma fórmula batida, com o protagonista que desafia as tradições, esconde um segredo e depois enfrenta a reação da família, sem surpresas.
- **protagonista irritante** — O personagem principal é visto como alguém que toma decisões tolas e arriscadas, além de ter uma personalidade que incomoda.
- **ritmo e humor infantil** — O filme é criticado por um humor excessivamente infantil e por um ritmo que não prende a atenção de espectadores mais velhos.
- **fidelidade aos livros** — Fãs dos livros originais consideram a adaptação pouco fiel, sentindo que perdeu o charme e a essência da obra literária.
- ⚠ **aparência e estilo de animação** — O visual dos personagens e o estilo de animação são descritos como feios ou desagradáveis por **⟦parte do público⟧**.  
  ⚠ **QUANTIDADE RESIDUAL** (a guarda e o fallback não resolveram; reprovar este bullet = o filme não publica)
- **falta de emoção e conexão** — O filme não consegue envolver emocionalmente, deixando a sensação de que a história passa sem deixar marca.

**Medianas**

- **Apego emocional e nostalgia** — Reviews medianas destacam que a relação com o filme é moldada por memórias afetivas, seja da infância ou de uma **⟪reassistida⟫**, e que esse vínculo emocional influencia a avaliação.
- **Relação entre Soluço e Banguela** — A amizade entre o protagonista e o dragão é apontada como o ponto mais forte, gerando carinho e envolvimento, mesmo quando o restante do filme é visto com reservas.
- **Animação e design visual** — O visual do filme divide opiniões: espectadores elogiam a ⟨estética charmoso⟩ e as cenas luminosas, enquanto outros criticam a modelagem dos personagens e a falta de refinamento.  ⟨revisor: escrita⟩
- **Roteiro previsível e genérico** — Este grupo considera a narrativa básica e sem surpresas, seguindo uma estrutura de jornada do herói que pode ser antecipada, o que reduz o impacto para espectadores.
- **Personagens secundários pouco desenvolvidos** — Reviews medianas apontam que personagens como o pai do protagonista e o interesse amoroso carecem de profundidade e motivação convincente, soando unidimensionais.
- **Trilha sonora marcante** — A música é lembrada como um dos aspectos mais eficazes, capaz de intensificar a emoção em certas passagens e compensar outras limitações.

**Positivas**

- **Trilha sonora marcante** — Reviews exaltam a música como um dos pontos mais altos do filme, chegando a emocionar e a ser apontada como uma das melhores de animações.
- **Vínculo entre Soluço e Banguela** — Este grupo destaca a amizade entre o protagonista e o dragão como o coração emocional da história, descrevendo-a como pura e única.
- **Nostalgia e reconexão com a infância** — Reviews relatam que revisitar o filme desperta lembranças da infância e uma sensação de conforto acolhedor.
- **Qualidade da animação** — As reviews positivas elogiam a animação como fluida e visualmente impressionante, sobretudo considerando a época em que foi produzida.
- **Mensagem sobre preconceito e identidade** — Este grupo valoriza a mensagem de romper preconceitos e de permanecer fiel a si mesmo, vista como universal e tocante.
- **Relação entre pai e filho** — Reviews citam com carinho a dinâmica entre o protagonista e seu pai, descrevendo-a como emocionante e identificável.

### Condições

**Vale a pena se você…**

- procura uma trilha que emocione e se destaque entre as melhores de animações  `[POS-A · alguns]`
- se emociona com uma amizade pura e única entre protagonista e dragão  `[POS-B · alguns]`
- busca o conforto acolhedor de revisitar lembranças da própria infância  `[POS-C · alguns]`

**Talvez evite se você…**

- se incomoda com histórias que seguem uma fórmula batida, sem surpresas  `[NEG-A · muitos]`
- se irrita com protagonista de decisões tolas e personalidade que incomoda  `[NEG-B · alguns]`
- prefere humor menos infantil e um ritmo que sustente o interesse adulto  `[NEG-C · alguns]`
- evita filmes que passam sem envolver emocionalmente nem deixar marca  `[NEG-F · alguns]`

---

## Project X (2012)  ·  `project-x-2012`

_Síntese: API (DeepSeek V4.1 Flash, Featherless)._

> Antes: N na reclassificação: spoiler de desfecho (ficam sem punição) e condição invertida NEG-E ("aceita câmera na mão").

**Negativas**

- **Comparação desfavorável com Superbad** — Reviews criticam o filme por ser uma cópia sem graça de Superbad, sem o mesmo desenvolvimento de personagens ou humor eficaz.
- **Personagens e comportamentos tóxicos** — O comportamento dos personagens, especialmente a objetificação feminina e a falta de consequências, é apontado como problemático e irritante.
- **Humor que não funciona** — Reviews afirmam que o filme não tem piadas boas e que o humor é forçado ou ausente.
- **Ritmo arrastado e repetitivo** — O ritmo é criticado como ruim, com sequências de festa que se arrastam e tornam o filme entediante.
- **Sensação de envelhecimento mal** — Reviews comentam que o filme envelheceu mal e que seu apelo era muito específico de uma época.
- **Estilo de filmagem (found footage) criticado** — A câmera trêmula e o formato de documentário falso são vistos como recurso que não ajuda e pode causar desconforto.

**Medianas**

- **Humor e diversão** — Reviews medianas destacam que o filme é engraçado e divertido, com situações absurdas que garantem risadas, mesmo que de forma irregular.
- **Falsa trilogia da festa e comparações** — Reviews comparam o filme a outras comédias adolescentes como Superbad e Se Beber, Não Case, apontando semelhanças e diferenças, às vezes considerando-o inferior.
- **Falso documentário e estilo visual** — O formato de falso documentário é mencionado, com opiniões que variam entre achar a escolha eficaz para a imersão e criticar a execução, como o uso de diferentes câmeras.
- **Exagero e caos** — O crescimento descontrolado da festa e o caos resultante são pontos citados, com reações que vão do entusiasmo à incredulidade e estresse.
- **Retrato da adolescência e cultura de 2012** — Reviews veem o filme como um retrato da cultura adolescente e **⟪millennial⟫** da época, funcionando como uma cápsula do tempo, embora outras critiquem a romantização de excessos.
- **Trilha sonora marcante** — A trilha sonora é elogiada por reviews medianas, sendo considerada icônica e um dos pontos altos do filme.

**Positivas**

- **Diversão e entretenimento** — O filme é muito divertido e cumpre o propósito de entreter, sendo uma ótima opção para assistir sem compromisso.
- **Trilha sonora marcante** — A música do filme é muito boa e marcante, com faixas que até hoje são lembradas e tocadas.
- **Formato found footage** — O estilo de filmagem em found footage funciona muito bem, deixando a experiência imersiva e realista.
- **Nostalgia e cultura dos anos 2010** — O filme desperta nostalgia e captura o espírito das festas e da cultura jovem do início dos anos 2010.
- **Caos e excessos** — A produção retrata o caos e os excessos de uma festa que foge do controle, tornando a experiência intensa e divertida.
- **Química entre os atores** — A química entre os atores é ótima e contribui para o humor e a energia do filme.

### Condições

**Vale a pena se você…**

- procura diversão descompromissada que cumpra o propósito de entreter  `[POS-A · a maioria]`
- valoriza uma trilha sonora com faixas que permanecem lembradas e tocadas  `[POS-B · muitos]`
- aprecia o estilo found footage quando ele torna a experiência imersiva e realista  `[POS-C · muitos]`

**Talvez evite se você…**

- se incomoda com comportamentos tóxicos de personagens e a objetificação feminina sem consequências  `[NEG-B · alguns]`

**Condições que não vão ao ar (só para você saber o que saiu)**

- ~~espera o desenvolvimento de personagens e o humor eficaz de Superbad~~  `[NEG-A · Talvez evite se você…]` — descartada: exemplo_verbatim
- ~~busca piadas boas e um humor que não soe forçado ou ausente~~  `[NEG-C · Talvez evite se você…]` — descartada: exemplo_verbatim
- ~~se incomoda com câmera trêmula e o formato de documentário falso~~  `[NEG-F · Talvez evite se você…]` — descartada: exemplo_verbatim

---

## Punch-Drunk Love (2002)  ·  `punch-drunk-love`

_Síntese: API (DeepSeek V4.1 Flash, Featherless)._

> Antes: N na reclassificação: condição invertida NEG-C ("tolera música dissonante").

**Negativas**

- **Química e verossimilhança do romance** — A relação entre os protagonistas soa forçada e sem química, com uma personagem feminina que parece se apaixonar sem motivo convincente, tornando o romance difícil de acreditar.
- **Ritmo e estrutura narrativa confusa** — O filme é descrito como tedioso, com cenas desconexas que não formam uma narrativa coesa, e um enredo que parece não levar a lugar algum.
- **Trilha sonora e som excessivos ou incômodos** — A música é vista como alta demais e intrusiva, chegando a prejudicar a experiência e a compreensão das cenas.
- **Desenvolvimento e comportamento do protagonista** — O personagem principal é criticado por ter problemas psicológicos mal definidos, tendências violentas tratadas como peculiaridade e falta de arco de amadurecimento ou superação.
- **Representação feminina e temas de gênero** — As mulheres do filme são descritas como unidimensionais, com a protagonista tendo como única função amar o protagonista, e as irmãs retratadas de forma caricata, o que gera desconforto.
- **Ausência de propósito ou mensagem clara** — O filme é visto como sem sentido, com um final que não resolve as questões apresentadas e uma história que não parece ter um objetivo definido.

**Medianas**

- **Trilha sonora e desenho de som** — A trilha sonora e o desenho de som são intensos e desconfortáveis, aumentando a ansiedade do espectador e refletindo o estado mental do protagonista.
- **Atuação de Adam Sandler** — Adam Sandler surpreende em um papel dramático, entregando uma atuação contida e eficaz que foge de suas comédias habituais.
- **Desconexão e dificuldade de conexão com a história** — Espectadores relatam não ter conseguido se envolver emocionalmente com a narrativa ou com o protagonista, achando o filme arrastado ou confuso.
- **Representação de ansiedade e ⟪neurodivergência⟫** — O filme retrata de forma intensa a ansiedade e os maneirismos do protagonista, o que gerou tanto identificação quanto desconforto.
- ⚠ **Ritmo e estrutura narrativa** — O ritmo é considerado irregular por **⟦parte do público⟧**, com momentos arrastados e uma trama que parece fragmentada ou mal resolvida.  
  ⚠ **QUANTIDADE RESIDUAL** (a guarda e o fallback não resolveram; reprovar este bullet = o filme não publica)
- **Fotografia e uso de cores** — A fotografia e o uso expressivo de cores são elogiados como visualmente marcantes, embora espectadores achem que não se integram totalmente à história.

**Positivas**

- **Atuação de Adam Sandler** — As reviews positivas destacam a atuação dramática de Adam Sandler como uma surpresa muito bem-sucedida, elogiando sua capacidade de transmitir ansiedade social, tiques nervosos e emoções complexas, e considerando-a uma das melhores de sua carreira.
- **Trilha sonora e som** — Este grupo enaltece a trilha sonora percussiva e tensa, que intensifica a sensação de ansiedade e desconforto do protagonista, sendo descrita como fenomenal e essencial para a experiência imersiva do filme.
- **Fotografia e paleta de cores** — As reviews positivas elogiam a fotografia vibrante e os planos belos, com uso expressivo de cores como azul e vermelho para contrastar estados emocionais, além de uma estética visualmente marcante e cheia de vida.
- **Personagem Barry e temas de ⟪neurodivergência⟫** — Reviews se identificam com Barry, descrevendo-o como um personagem complexo e humano que retrata de forma sensível a ansiedade social, a introversão e a dificuldade de se relacionar, sendo comparado a uma simulação de autismo.
- **Romance entre Barry e Lena** — O grupo destaca a química entre Barry e Lena, considerando o romance belo e comovente, com cenas ternas e uma trilha sonora que intensifica a emoção, tornando a história de amor central para o filme.
- **Estilo e direção de Paul Thomas Anderson** — As reviews positivas exaltam a direção de PTA, elogiando sua originalidade, o ritmo frenético e a capacidade de mesclar comédia e romance de forma única, além de sua maestria técnica e consistência em sua filmografia.

### Condições

**Vale a pena se você…**

- se surpreende com uma performance dramática capaz de expressar inquietação e nervosismo  `[POS-A · cerca de metade]`
- busca uma trilha percussiva e tensa que intensifique a ansiedade do protagonista  `[POS-B · muitos]`
- valoriza fotografia vibrante com cores contrastando estados emocionais  `[POS-C · muitos]`
- se identifica com um personagem que retrata ansiedade social e introversão  `[POS-D · muitos]`
- procura um romance com química comovente e cenas ternas  `[POS-E · muitos]`
- aprecia uma direção original que mescla comédia e romance com ritmo frenético  `[POS-F · muitos]`

**Talvez evite se você…**

- desconfia de romances sem química convincente entre os protagonistas  `[NEG-A · muitos]`
- se incomoda com cenas desconexas e um enredo que não leva a lugar algum  `[NEG-B · alguns]`
- evita música alta e intrusiva que atrapalhe a compreensão das cenas  `[NEG-C · alguns]`
- se incomoda com figuras femininas unidimensionais e caricatas  `[NEG-E · alguns]`

---

## Saving Private Ryan (1998)  ·  `saving-private-ryan`

_Síntese: API (DeepSeek V4.1 Flash, Featherless)._

> Antes: N na reclassificação: condição NEG-B quebrada ("Talvez evite se você evite se…").

**Negativas**

- **Propaganda pró-EUA e ufanismo** — As reviews criticam o filme por exaltar o exército americano e tratar os inimigos como monstros, promovendo uma visão maniqueísta e patriótica da guerra.
- **Sentimentalismo excessivo e manipulação emocional** — O filme é acusado de forçar emoções com uma trilha sonora apelativa e momentos piegas que soam artificiais.
- **Duração excessiva e ritmo lento** — Reviews reclamam que o filme é longo demais, com partes arrastadas e que poderiam ser encurtadas.
- **Roteiro inconsistente e premissa questionável** — A trama é vista como inverossímil e mal desenvolvida, com decisões dos personagens que não fazem sentido.
- **Atuações fracas ou elenco inadequado** — Reviews criticam a atuação de Tom Hanks e de outros atores, considerando-as abaixo do esperado.
- **Mensagem moral ambígua ou problemática** — O filme é acusado de justificar a violência e defender uma moralidade duvidosa, como no arco do tradutor que se torna assassino.  ⟨revisor: spoiler⟩

**Medianas**

- **Propaganda e nacionalismo** — Reviews deste grupo consideram que o filme exalta valores patrióticos dos EUA e simplifica o conflito, funcionando como propaganda em vez de retrato crítico da guerra.
- **Duração e ritmo** — Este grupo reclama que o filme é longo e arrastado, com momentos de tédio e uma sensação de que a história se estende além do necessário.
- **Direção e aspectos técnicos** — As reviews medianas elogiam a direção de Spielberg, a fotografia e o design de som, mas apontam que esses elementos não compensam os problemas de roteiro.
- **Roteiro e desenvolvimento de personagens** — Este grupo critica a falta de profundidade dos personagens e um roteiro previsível, com diálogos piegas e situações pouco críveis.
- **Cenas de abertura e de batalha** — Reviews medianas destacam a sequência inicial do desembarque como intensa e realista, mas consideram que o restante do filme não mantém o mesmo nível.
- **Tom sentimental e emocional** — As reviews deste grupo mencionam que o filme apela para o sentimentalismo de forma exagerada, com momentos melodramáticos que soam falsos ou forçados.

**Positivas**

- **Direção de Spielberg** — Spielberg demonstra maestria na condução das cenas de combate, criando uma experiência imersiva e tecnicamente impecável.
- **Cenas de batalha intensas e realistas** — As sequências de combate são brutais e viscerais, particularmente o desembarque na Normandia, que é descrito como uma das representações mais impactantes da guerra no cinema.
- **Atuação de Tom Hanks** — Tom Hanks entrega uma performance excepcional como o Capitão Miller, transmitindo a humanidade e o peso emocional do personagem.
- **Representação realista da guerra** — O filme retrata a guerra de forma crua e realista, mostrando o medo, o caos e o custo humano do conflito.
- **Fotografia e aspectos técnicos** — A cinematografia é elogiada por sua beleza e pela forma como captura a intensidade das emoções e a brutalidade das batalhas.
- **Duração e ritmo** — Reviews mencionam que o filme é longo e que certas partes poderiam ser mais curtas, mas isso não compromete a experiência geral.

### Condições

**Vale a pena se você…**

- busca uma direção experiente que torna o combate imersivo e tecnicamente impecável  `[POS-A · muitos]`
- procura batalhas brutais e viscerais, com destaque para o desembarque na Normandia  `[POS-B · muitos]`
- se comove com uma interpretação que carrega humanidade e peso emocional  `[POS-C · muitos]`
- tolera uma duração longa com trechos encurtáveis, desde que a experiência geral se mantenha  `[POS-F · alguns]`

**Talvez evite se você…**

- dispensa retratos que enaltecem o exército americano e demonizam os inimigos  `[NEG-A · muitos]`
- rejeita pieguice sustentada por trilha sonora que tenta conduzir a emoção  `[NEG-B · muitos]`
- desconfia de atuações abaixo do esperado, incluindo a de Tom Hanks  `[NEG-E · alguns]`

**Condições que não vão ao ar (só para você saber o que saiu)**

- ~~se impacienta com um filme longo demais, de partes arrastadas que poderiam ser encurtadas~~  `[NEG-C · Talvez evite se você…]` — descartada: exemplo_verbatim

---

## Toy Story 3 (2010)  ·  `toy-story-3`

_Síntese: API (DeepSeek V4.1 Flash, Featherless)._

> Antes: N na reclassificação: condição invertida NEG-F ("tolera um desfecho emocionante") e spoiler (a revelação do vilão).

**Negativas**

- **Tom mais sombrio e menos infantil** — O grupo critica o tom excessivamente sombrio e adulto, com temas como cativeiro e violência, considerando inadequado para crianças e distante do humor leve dos primeiros filmes.
- **Sequência desnecessária e repetitiva** — Reviews negativas consideram o filme uma sequência dispensável que repete temas e fórmulas dos anteriores, sem acrescentar originalidade.
- **Ritmo irregular e roteiro previsível** — Este grupo aponta problemas de ritmo, conveniências no roteiro e uma narrativa previsível, com momentos arrastados e reviravoltas pouco surpreendentes.
- **Vilão fraco e pouco carismático** — O antagonista é descrito como entediante, genérico e sem o carisma de vilões anteriores, com motivações rasas e desfecho **⟪anticlimático⟫**.
- **Apelo emocional forçado e moralista** — As críticas negativas mencionam que o filme tenta manipular emoções de forma excessiva, com uma moral repetitiva e piegas sobre o propósito dos brinquedos.
- **Personagens secundários subutilizados** — Reviews reclamam que personagens coadjuvantes perderam personalidade e humor em relação aos filmes anteriores, tornando-se meros figurantes.

**Medianas**

- **Tom melancólico e nostalgia** — Reviews descrevem o filme como nostálgico e com um tom agridoce, mas reviews sentem que esse sentimentalismo não as conectou tão profundamente quanto esperavam.
- **Ritmo e estrutura repetitiva** — Pessoas consideram o ritmo arrastado ou a trama repetitiva em relação aos filmes anteriores, com uma fórmula de fuga de prisão que não inova.
- **Final e desfecho emocional** — O desfecho é citado como tocante, mas espectadores acham que ele força a emoção ou que a resolução poderia ter sido diferente.
- **Personagens novos e dinâmicas** — A variedade de novos personagens e as interações entre eles são elogiadas, embora espectadores sintam falta de mais espaço para certos brinquedos.
- **Comparações com outros filmes da franquia** — Reviews comparam este filme aos anteriores, considerando-o inferior aos dois primeiros ou parte de um declínio da série.
- **Antagonista e tom sombrio** — O vilão e o clima mais sombrio dividem opiniões: espectadores acham o antagonista eficaz, outros o consideram unidimensional ou o tom muito pesado para crianças.

**Positivas**

- **Impacto emocional e amadurecimento** — Reviews destacam que o filme emociona profundamente ao tratar do fim da infância e da necessidade de seguir em frente, com cenas que levam às lágrimas.
- **Vilão marcante (Lotso)** — O antagonista é elogiado como um dos melhores da Pixar, sendo descrito como cruel, complexo e assustador.
- **Tom de prisão e fuga** — A estrutura de fuga da creche é comparada a filmes de prisão e elogiada pela tensão e engenhosidade das soluções dos personagens.
- **Conclusão da trilogia** — O longa é visto como um encerramento perfeito e emocionante para a jornada de Andy e seus brinquedos, com um final que espectadores consideram ideal.
- **Animação e visual** — A qualidade da animação é bastante elogiada, com destaque para a evolução técnica e a expressividade dos personagens.
- **Humor e referências** — Momentos cômicos, como o Ken da Barbie e o Buzz falando espanhol, são lembrados com carinho e considerados divertidos.

### Condições

**Vale a pena se você…**

- busca uma história que emociona ao tratar da passagem da infância para o amadurecimento  `[POS-A · a maioria]`
- aprecia um antagonista cruel, complexo e assustador  `[POS-B · muitos]`
- gosta de tensão e engenhosidade em planos de fuga  `[POS-C · muitos]`
- se diverte com referências como o Ken e o Buzz falando espanhol  `[POS-F · alguns]`

**Talvez evite se você…**

- procura um tom mais leve e infantil, sem temas de cativeiro e violência  `[NEG-A · muitos]`
- se incomoda com sequências que repetem fórmulas dos filmes anteriores  `[NEG-B · alguns]`
- se irrita com ritmo irregular, conveniências e narrativa previsível  `[NEG-C · alguns]`
- espera um vilão carismático, e não entediante e genérico  `[NEG-D · alguns]`

---

## Scarface (1983)  ·  `scarface-1983`

_Síntese: API (DeepSeek V4.1 Flash, Featherless)._

> Antes: N na reclassificação: spoiler de arco ("de imigrante a poderoso criminoso e sua queda inevitável").

**Negativas**

- **Duração excessiva e ritmo arrastado** — Reviews reclamam que o filme é longo demais para o que oferece, com trechos entediantes e repetitivos que parecem não ter fim.
- **Atuação e sotaque de Al Pacino** — O sotaque cubano de Al Pacino é alvo frequente de piada e crítica, sendo descrito como exagerado ou mal executado, com a atuação considerada uma das mais fracas do ator.
- **Personagem principal desagradável e misógino** — O protagonista é visto como insuportável, impulsivo e cruel, com comportamento misógino que torna difícil torcer por ele ou se envolver com a história.
- **Glória exagerada e culto ao protagonista** — Reviews estranham a fama de clássico e a idolatria em torno do protagonista, considerando a obra superestimada e sem profundidade.
- **Roteiro fraco e personagens superficiais** — O texto é criticado por ser previsível, com desenvolvimento fraco e personagens que carecem de profundidade ou motivação convincente.
- **Representação feminina e tratamento das mulheres** — Este grupo aponta que as mulheres são tratadas como decoração ou troféu, com a misoginia do filme sendo um dos principais motivos de rejeição.

**Medianas**

- **Duração excessiva e ritmo arrastado** — O filme é longo demais e se arrasta em certos momentos, com uma sensação de que três horas não são necessárias.
- **Personagem principal idiossincrático e difícil de torcer** — Tony Montana é visto como instável, rude e pouco carismático, o que dificulta a conexão com o protagonista.
- **Atuação de Al Pacino e elenco** — Al Pacino é elogiado por sua entrega intensa, embora espectadores considerem sua atuação exagerada; Michelle Pfeiffer também recebe destaque.
- **Crítica social e retrato do crime** — O filme é visto como uma crítica à ganância, ao capitalismo e à glorificação do mundo criminal, mas espectadores acham que essa crítica é mal interpretada.
- **Estereótipos e representação cultural** — Há incômodo com os sotaques falsos, a falta de espanhol autêntico e a visão estereotipada dos latino-americanos.
- **Excesso de violência e linguagem vulgar** — A violência e a vulgaridade são apontadas como excessivas e desconfortáveis, tornando o filme difícil de assistir para espectadores.

**Positivas**

- **Atuação de Al Pacino** — As reviews positivas destacam a performance intensa e carismática de Al Pacino, considerada o principal ponto do filme, com fãs a descrevendo como uma das melhores de sua carreira.
- **Ascensão e queda do protagonista** — O arco de ascensão e queda do protagonista é elogiado por sua construção envolvente, mostrando como a ambição desmedida leva à destruição.
- **Estilo visual e trilha sonora** — A fotografia vibrante, o figurino marcante e a trilha sonora icônica são citados como elementos que criam uma atmosfera única e imersiva dos anos 80.
- **Direção de Brian De Palma** — A direção de Brian De Palma é elogiada por sua habilidade em criar cenas de tensão e por seu estilo visual marcante, com espectadores considerando-o um dos grandes cineastas.
- **Personagem icônico e frases marcantes** — Tony Montana é visto como um personagem icônico, com diálogos e frases de efeito que se tornaram parte da cultura pop, sendo citados pelos fãs.
- **Crítica social e à masculinidade** — Reviews interpretam o filme como uma crítica à cultura de excessos, à masculinidade tóxica e ao sonho americano, destacando a violência e a ganância como temas centrais.

### Condições

**Vale a pena se você…**

- busca uma performance intensa e carismática que sustente o filme  `[POS-A · a maioria]`
- se interessa por um arco de ambição desmedida que caminha para a destruição  `[POS-B · muitos]`
- gosta de personagens icônicos com frases que ecoam na cultura pop  `[POS-E · alguns]`

**Talvez evite se você…**

- se impacienta com longa duração e trechos entediantes que se repetem  `[NEG-A · muitos]`
- se incomoda com sotaque exagerado e uma atuação considerada fraca  `[NEG-B · muitos]`
- não tolera protagonista cruel e misógino que dificulta torcer por ele  `[NEG-C · muitos]`

**Condições que não vão ao ar (só para você saber o que saiu)**

- ~~aprecia fotografia vibrante, figurino marcante e trilha que criam atmosfera imersiva~~  `[POS-C · Vale a pena se você…]` — descartada: exemplo_verbatim

---

## The Dark Knight (2008)  ·  `the-dark-knight`

_Síntese: API (DeepSeek V4.1 Flash, Featherless)._

> Antes: N na reclassificação: spoiler de destino ("a queda de Harvey Dent").

**Negativas**

- **Atuação de Heath Ledger como Coringa** — Reviews elogiam a atuação de Heath Ledger como Coringa, considerando-a o único ponto forte do filme, embora reviews critiquem a caracterização do personagem como genérica ou tediosa.
- **Ritmo lento e duração excessiva** — O filme é descrito como arrastado, longo e com cenas desnecessárias, levando ao tédio e à vontade de que acabe logo.
- **Direção de Christopher Nolan** — Christopher Nolan é criticado por ser superestimado, por sua abordagem supostamente misógina e por priorizar ação e grandiosidade em detrimento de personagens e emoção.
- **Personagens rasos e sem desenvolvimento** — Os personagens são vistos como caricatos, sem profundidade psicológica ou arcos significativos, com destaque para a falta de carisma de Batman e a superficialidade dos coadjuvantes.
- **Roteiro burocrático e previsível** — O roteiro é criticado por ser óbvio, repleto de diálogos expositivos e por não explorar as questões que levanta, resultando em uma trama arrastada e sem sutileza.
- **Tom sério e realista excessivo** — O filme é acusado de se levar a sério demais, perdendo o charme e a diversão dos quadrinhos, com um realismo forçado que torna a experiência cansativa e sem humor.

**Medianas**

- **Atuação de Heath Ledger como Coringa** — Reviews medianas destacam a atuação de Heath Ledger como o Coringa como o ponto mais forte do filme, ofuscando o restante do elenco.
- **Duração e ritmo** — Este grupo de reviews medianas critica a longa duração e o ritmo arrastado ou irregular do filme.
- **Roteiro e coerência** — Reviews medianas apontam furos de roteiro, conveniências e momentos pouco críveis na narrativa.
- **Personagem Batman e atuação de Christian Bale** — Há críticas à caracterização do Batman, considerada pouco desenvolvida ou ofuscada pelos vilões, e à atuação de Christian Bale, especialmente sua voz.
- **Superestimado / expectativa vs. realidade** — Reviews medianas questionam o status de obra-prima e o hype exagerado em torno do filme, sentindo-se decepcionadas com a experiência.
- **Tom e abordagem séria demais** — Reviews medianas criticam o tom excessivamente sério e pretensioso, que consideram inadequado para um filme de super-herói.

**Positivas**

- **Atuação de Heath Ledger como Coringa** — Heath Ledger entrega uma performance icônica e magnética, sendo citado como o melhor intérprete do Coringa e um dos maiores vilões do cinema.
- **Qualidade geral do filme e roteiro** — O filme é elogiado como um dos melhores do gênero de super-heróis, com roteiro sólido, escrita envolvente e uma trama que explora temas complexos.
- **Direção de Christopher Nolan** — Christopher Nolan é exaltado por sua habilidade em dirigir, transformando o filme em uma obra-prima do cinema de super-heróis e influenciando o gênero.
- **Elenco e atuações em geral** — Além de Ledger, as atuações de Christian Bale, Aaron Eckhart e o restante do elenco são bastante elogiadas, contribuindo para a qualidade do filme.
- **Aspectos técnicos e cinematográficos** — A fotografia, as cenas de ação e o uso de efeitos práticos são elogiados, com menções à experiência de assistir em 35mm e à qualidade visual.
- **Dualidade e temas profundos** — As reviews destacam a exploração de dualidades como caos versus ordem e esperança versus cinismo, além de questionamentos morais e sacrifício.

### Condições

**Vale a pena se você…**

- busca uma performance magnética de vilão que domine a cena  `[POS-A · a maioria]`
- procura uma trama de super-herói com roteiro sólido e temas complexos  `[POS-B · a maioria]`
- aprecia uma direção que deixa marca no cinema de super-heróis  `[POS-C · muitos]`
- valoriza um elenco coeso com atuações elogiadas além do vilão  `[POS-D · muitos]`

**Talvez evite se você…**

- se incomoda com uma caracterização de vilão genérica, embora a atuação seja elogiada  `[NEG-A · muitos]`
- ⟨evita direção grandiosa que prioriza ação em detrimento de emoção e personagens⟩  `[NEG-C · muitos]`  ⟨revisor: condicao_invertida⟩
- ⟨evita roteiro óbvio, com diálogos expositivos e sem sutileza⟩  `[NEG-E · alguns]`  ⟨revisor: condicao_invertida⟩

**Condições que não vão ao ar (só para você saber o que saiu)**

- ~~evita filme arrastado, longo e com cenas desnecessárias que dão tédio~~  `[NEG-B · Talvez evite se você…]` — descartada: exemplo_verbatim

---

