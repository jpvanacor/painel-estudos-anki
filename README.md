# Painel de Estudos

Extensão do Anki que troca a janela principal por uma interface de estudo para concurso. O Anki continua guardando os cartões, calculando os intervalos, sincronizando e abrindo as próprias janelas (Adicionar, Procurar, Estatísticas, Opções do baralho). O painel só desenha as telas e pede os dados ao Anki.

## O que tem

- **Hoje**: meta diária (cartões ou minutos) em bolinhas de gabarito, sequência de dias batendo a meta, as matérias de hoje da mais fraca para a mais forte e o último tópico sorteado na Roleta.
  - A meta acompanha a sua média: é a média dos dias em que você estudou nas duas semanas antes de hoje, arredondada de 5 em 5 (no mínimo 10 cartões ou 5 minutos). Dias sem estudo, como o domingo livre, ficam fora da conta, e o que você faz hoje só entra na meta dos próximos dias. Com menos de 3 dias de estudo nessas duas semanas, vale a meta fixa. A sequência compara cada dia com a meta que ele tinha. Em Ajustes, Meta diária, dá para trocar por uma meta fixa.
- **Cronograma**: uma matéria por dia, de segunda a sábado, em duas semanas que se repetem (domingo livre). A tela Hoje mostra a matéria do dia com o botão Estudar, a do dia seguinte e a grade das duas semanas, com o dia de hoje marcado; na tabela Matérias de hoje, a matéria do dia ganha a etiqueta "matéria do dia".
  - Se a matéria do dia é estudada em ordem (ver Roleta, Em ordem), a tela Hoje mostra também o tópico atual dela, com Ler e estudar o tópico e Abrir a ordem.
  - Em Ajustes, Cronograma: a primeira segunda-feira da semana 1 e os 12 dias. Cada nome vai para o baralho de mesmo nome, sem contar "Direito", acentos e o que está entre parênteses ("Língua Portuguesa" acha o baralho "Português"; "Direito Civil" não confunde com "Direito Processual Civil"). Fica salvo na coleção e sincroniza.
  - O cronograma que vem pronto começa em 16/11/2026: Constitucional, Penal, Português, Civil, Institucional do MP e Processual Penal na semana 1; Informática, Administrativo, Legislação Especial, Processual Civil, Redação e Ambiental na semana 2. As três matérias que não são de direito ficam de quatro em quatro dias.
- **Estudo**:
  - Cartões Certo/Errado (formato da skill `anki-lei-seca`) ganham os botões C e E.
  - Questões (formato da skill `questoes-concurso`) ganham alternativas clicáveis de A a E.
  - Errou: o cartão vai direto para De novo, e dá para marcar o motivo (Não sabia, Confundi, Falta de atenção ou Pegadinha). Acertou: você escolhe Difícil, Bom ou Fácil.
  - Nos itens ERRADO, depois de responder, o enunciado mostra riscadas as palavras trocadas e, ao lado, o que a lei diz (pela linha 🔁 do verso).
  - Qualquer outro cartão funciona como no Anki: Mostrar resposta e os quatro botões.
  - Teclas: C/E, A a E, Espaço, Ctrl+Z para desfazer, Esc para encerrar. Depois de acertar: 1, 2 ou 3 para Difícil, Bom ou Fácil (o número aparece no botão). Depois de errar: 1 ou Espaço para Continuar, e N, C, A ou P para o motivo. Nos outros cartões: 1 a 4.
- **Matérias**: cada baralho é uma matéria, com acerto em 30 dias, estágio dos cartões, os temas mais fracos pelas etiquetas e o andamento da Roleta.
  - Na página da matéria: Renomear muda o nome do baralho (ele continua no mesmo lugar) e, no fim da página, Excluir o baralho apaga o baralho, os baralhos de dentro dele e os cartões, como no Anki. A exclusão pede confirmação e dá para desfazer logo em seguida.
  - Os baralhos de dentro da matéria (os dos tópicos da Roleta, por exemplo) aparecem numa lista própria, cada um com Estudar, Procurar, Renomear, Mover e Excluir. Um baralho com outros dentro dobra, como no Anki.
  - Arrastar um baralho para cima de outro põe um dentro do outro, como no Anki; arrastar para o título "Baralhos dentro de ..." traz o baralho para logo abaixo da matéria. Na lista de Matérias, arrastar uma matéria para cima de outra põe o baralho dela dentro da outra. Mover faz o mesmo por uma lista, inclusive para outra matéria ou de volta para o nível das matérias.
- **Roleta**: a Roleta de Estudos dentro do painel, com as mesmas regras.
  - O sorteio não repete tópico até o ciclo acabar. Sortear outro devolve o tópico ao sorteio.
  - Subcategorias, anotações por tópico, histórico do ciclo, busca e desfazer.
  - Cada matéria da Roleta se liga a um baralho (pelo nome, ou escolhido em Organizar).
  - O tópico sorteado abre só os cartões dele: os artigos do nome do tópico ("Arts. 155 a 183") são comparados com o "[Art. 155, …]" do começo de cada cartão. Se o baralho tiver duas leis com o mesmo artigo, o tópico pergunta qual é a lei uma vez. Tópicos sem artigos podem ser ligados a uma etiqueta. A sessão usa um baralho filtrado temporário, desfeito ao encerrar, e as respostas contam como revisões normais.
  - Leitura antes das questões: Estudar os cartões do tópico abre antes um cronômetro para ler os artigos, com 2 minutos por artigo citado no nome do tópico ("Arts. 155 a 183" são 29 artigos, 58 minutos), até 120 minutos. Tópico sem artigos no nome ganha 10 minutos. Espaço pausa, os botões −5 min e +5 min ajustam o tempo, Enter começa as questões a qualquer hora e Esc volta sem começar. No fim do tempo toca um som e o botão de começar fica em destaque. Em Ajustes, Leitura dos artigos, dá para mudar os minutos por artigo (de 0,5 a 10) ou desligar o cronômetro.
  - A aba Tópicos mostra quantos cartões cada tópico tem no Anki. Com Todos escolhido, os tópicos ficam em grupos por subcategoria, e cada grupo dobra.
  - Estudar, no tópico sorteado, cria o baralho do tópico dentro do baralho da matéria: Matéria::Subcategoria::Tópico (sem o nível do meio quando a matéria não tem subcategorias; uma subcategoria com "›" no nome, vinda de títulos aninhados, ganha um nível para cada parte). Os baralhos novos usam as mesmas opções do baralho da matéria, e o baralho do tópico fica como baralho atual do Anki, que é onde Adicionar cartões começa (a não ser que o Anki esteja configurado para escolher o baralho pelo tipo de nota). Os cartões que você já tinha ficam onde estão; os do baralho do tópico passam a contar como cartões do tópico. Se a matéria ainda não tiver baralho, o painel cria o dela também. Um tópico aberto pela lista (sem girar) tem o link Criar o baralho do tópico. Se um arquivo de cartões importado com a coluna do baralho já criou esse baralho (as skills `anki-lei-seca` e `questoes-concurso` usam o mesmo caminho), o painel o encontra pelo nome e conta os cartões dele como cartões do tópico, mesmo em tópico sem artigos no nome.
  - **Em ordem**: para a matéria que não dá para estudar sorteada, como Língua Portuguesa, em que um assunto depende do anterior. Ao lado do nome da matéria, o botão Sorteio | Em ordem troca a roleta pela ordem de estudo: os tópicos são seguidos de cima para baixo, por todas as subcategorias, sem sorteio.
    - No lugar da roleta fica o tópico atual (o primeiro ainda não concluído), com a posição dele (3 de 28), a anotação e os cartões que ele tem. A lista ao lado é a ordem, numerada, com os concluídos, a data em que cada um foi concluído e a marca "você está aqui".
    - Ler e estudar cria o baralho do tópico (como o Estudar de um tópico sorteado) e abre o cronômetro de leitura; depois vêm os cartões do tópico. Tópico ainda sem cartões: a leitura termina em Encerrar a leitura.
    - Concluir tópico passa para o próximo, e só você conclui: nada avança sozinho. Dá para desfazer, e a bolinha de um tópico na lista marca ou desmarca a conclusão dele. Para guardar onde parou dentro do tópico, use a anotação.
    - Com todos concluídos, Recomeçar a ordem volta ao primeiro. O mesmo botão Sorteio | Em ordem devolve a matéria ao sorteio; os tópicos concluídos contam como vistos.
    - A importação é a mesma: o bloco da skill `exportar-roleta` entra com sorteio, e a ordem é a do bloco. O modo fica salvo com a matéria, na coleção e no backup.
    - Atalho: Espaço abre o tópico atual.
  - Importar: cole o bloco JSON da skill `exportar-roleta`, um tópico por linha, ou um backup da Roleta de Estudos. O backup traz os vistos, as datas e as anotações.
  - Backup: salve em arquivo ou copie. O arquivo também abre na Roleta de Estudos.
  - Atalho: Espaço gira.
- **Caderno de erros**: os cartões errados hoje, nos últimos 7 ou 30 dias, por matéria e por lei, com o gabarito, a correção e o verso. Refazer monta uma sessão só com eles (de todas as matérias ou de uma). Se você marcou os motivos dos erros, o caderno mostra qual aparece mais.
- **Celular (AnkiDroid)**: em Ajustes, Ativar no celular põe os botões C e E, as letras das questões e o Modo voz dentro dos próprios cartões.
  - No AnkiDroid, tocar numa opção vira o cartão. O verso mostra se você acertou, risca a troca dos itens ERRADO e traz as notas do mesmo jeito do painel: errou, Continuar, que dá De novo; acertou, Difícil, Bom ou Fácil.
  - **Modo voz**: o botão 🎤 Modo voz, no alto do cartão, faz o AnkiDroid ler o cartão em voz alta e ouvir a resposta, cartão após cartão, sem tocar na tela. Fica ligado durante a sessão de estudo, até você dizer "parar" ou tocar em Parar.
    - Na frente: "certo" ou "errado"; "letra A" (ou "alternativa B", "a segunda"); nos outros cartões, "mostrar". Nos cartões de omissão de palavras, a lacuna é lida como "lacuna".
    - No verso, ele diz se você acertou, o gabarito e, nos itens ERRADO, o que a lei diz. Depois pergunta "Quer que eu explique ou seguimos?": "explica" (ou "sim") lê a explicação do verso, e "seguimos" (ou "não") vai para o próximo cartão. Errou: seguir dá De novo. Acertou: seguir dá Bom, e "difícil" ou "fácil" dão as outras notas.
    - Depois da explicação, ele pergunta "Seguimos?" (se você errou) ou "Difícil, bom ou fácil?" (se acertou). No verso sem explicação, ele faz direto essa pergunta. Nos cartões sem opções: "errei", "difícil", "bom" ou "fácil".
    - A qualquer hora: "repete", "mais rápido", "mais devagar" e "parar". No verso, "explica" lê a explicação.
    - Nos três primeiros cartões ele também diz as palavras que valem; depois, só lê. Três respostas que ele não entende, ou cerca de um minuto de silêncio, pausam o Modo voz, e Continuar, no alto do cartão, volta a ouvir.
    - Usa a voz e o reconhecimento de fala do próprio Android, pela API JavaScript do AnkiDroid. A voz é a do motor de texto para fala padrão do Android, e o AnkiDroid não deixa o cartão escolher outra: para mudar a voz, troque o motor nas configurações do Android. Se o motor demora para começar a falar, como as vozes neurais que rodam no celular, o Modo voz tenta ler o cartão até três vezes antes de passar a ouvir. O AnkiDroid precisa da permissão do microfone, o Android precisa de uma voz em português para ler, e o reconhecimento de fala pode precisar de internet se o português não estiver baixado para uso offline. Para a tela não apagar no meio, ligue a opção do AnkiDroid que mantém a tela ligada.
  - Feito para a tela de estudo padrão do AnkiDroid. Na tela de estudo nova, que ainda é experimental, o verso mostra o resultado, a nota fica nos botões do próprio AnkiDroid e o Modo voz não aparece.
  - O código vai num bloco no fim da frente e do verso dos modelos de cartão que têm notas (todos, menos o de oclusão de imagem). O resto do modelo não muda, Desativar tira o bloco, e a mudança vai para o celular numa sincronização normal, sem sincronização completa. No Anki do computador os cartões ficam iguais.
  - Quem ativou numa versão anterior vê Atualizar em Ajustes: ele troca o bloco pela versão nova e põe o bloco nos outros modelos com notas.
- **Lixeira**: o que você exclui pelo painel fica 30 dias na Lixeira, e Restaurar põe de volta onde estava.
  - Baralhos: antes de excluir, o painel guarda uma cópia com os cartões, os intervalos e o histórico (na pasta `user_files` da extensão, neste computador). Restaurar importa a cópia, refaz os baralhos vazios que estavam dentro e liga de novo a Roleta aos baralhos.
  - Roleta: tópicos removidos, subcategorias apagadas em Organizar, matérias excluídas e a Roleta inteira, quando um backup importado ou Apagar tudo a substituem. Esses ficam na coleção e vão junto na sincronização.
- **Desfazer**: fora do estudo, Ctrl+Z desfaz a última ação do painel, ou seja, baralho excluído, renomeado ou movido, ou mudança na Roleta (a Roleta guarda até 20 passos). Os avisos com Desfazer ficam 10 segundos, não somem enquanto o mouse está em cima e têm um × para fechar.
- **Dobrar**: clicar no título de uma seção dobra a seção (Hoje, página da matéria, cada matéria do Caderno de erros). Na página da matéria, os tópicos da Roleta ficam em grupos por subcategoria que dobram. O que fica dobrado é lembrado neste computador, fora da coleção.
- **Atalhos**: a tecla ? mostra todos.
- **Sons e animações**: os sons são gerados pelo próprio painel, sem arquivos de áudio. Em Ajustes dá para desligar os sons, mudar o volume e desligar as animações. Se o Windows estiver com as animações desligadas (Acessibilidade, Efeitos visuais), as do painel também ficam.
- **Ajustes**: meta diária (pela média ou fixa), leitura dos artigos, onde estão as matérias, sons e animações. Tudo fica salvo dentro da coleção e sincroniza com ela.
- **Interface do Anki**: um botão devolve a janela ao Anki normal. Para voltar ao painel, use o botão Painel de Estudos, o primeiro da barra no alto da tela do Anki, ou Ferramentas, Abrir o Painel de Estudos. O botão Painel do próprio Anki é a janela Procurar.

Quem usava o Edital da versão 0.1 não perde nada: ao abrir a 0.2 ou mais nova, cada matéria do Edital vira uma matéria da Roleta, com o que já tinha sido sorteado no ciclo.

## Instalar

1. Na pasta [`versoes`](versoes), abra o arquivo da versão mais nova (hoje, `painel_estudos-0.12.0.ankiaddon`) e baixe pelo botão de download do GitHub.
2. No Anki: Ferramentas, Extensões, Instalar de um arquivo. Escolha o arquivo e reinicie o Anki.

Para atualizar, instale o arquivo novo do mesmo jeito. Se o celular estiver ativado e a versão nova trouxer um bloco novo, Ajustes mostra Atualizar; depois, sincronize o computador e então o celular. Se algo der errado, segure Shift enquanto abre o Anki: ele abre sem extensões.

## Requisitos e limites

- Testado no Anki 26.09.3 (Python 3.13). O código roda em Python 3.9 ou mais novo, mas versões antigas do Anki não foram testadas.
- O painel é do computador: AnkiDroid e AnkiMobile não rodam extensões. No celular entram só os botões e o Modo voz dentro dos cartões, e só no AnkiDroid: o código não age em outros aplicativos. A Roleta e o caderno de erros ficam salvos na coleção e vão junto na sincronização, mas só aparecem no computador.
- O conteúdo dos cartões aparece num quadro isolado: scripts do modelo de cartão não rodam, e cartões de digitar a resposta ou de oclusão de imagem devem ser estudados na interface normal do Anki.
- A Lixeira dos baralhos fica no computador onde o baralho foi excluído; em outro computador, ela não aparece.
- Baralhos filtrados não aparecem como matérias. Com um baralho de cima guardando as matérias, só os baralhos logo abaixo dele contam como matérias; os de mais baixo (como os dos tópicos) ficam dentro da matéria.

## Desenvolvimento

- `python3 -m pytest tests`: formatos de cartão, regras da Roleta e a ligação entre tópicos e cartões, sem precisar do Anki; `tests/test_decks.py` (quais baralhos são matérias) usa o pacote `anki` e é pulado onde ele não estiver instalado.
- `dev/run_gui_test.sh <pasta>`: abre um Anki de verdade numa tela virtual com um perfil de teste, clica por todas as telas (estudo, Roleta, importação de backup, leitura antes das questões, cartões de um tópico, caderno de erros, baralho do tópico, renomear, mover, arrastar e excluir baralhos, Lixeira, dobrar seções, Ctrl+Z, a volta pelo botão do Anki, tema escuro), tira capturas, mede os sons e mostra o que ficou gravado no histórico de revisões. Precisa de `pip install aqt`, `xvfb` e, com o Qt 6.5 ou mais novo, `libxcb-cursor0`.
- `PAINEL_SCENARIO=back dev/run_gui_test.sh <pasta>`: só a ida para a interface do Anki e a volta, pelo menu e pelo botão.
- `PAINEL_SCENARIO=ordem dev/run_gui_test.sh <pasta>`: só a matéria em ordem, da importação do bloco ao último tópico: Ler e estudar sem cartões e com cartões (questões no formato da `questoes-concurso` para Português, com a regra depois do gabarito), o baralho que só a importação criou, Concluir, Ctrl+Z, a tela Hoje, Recomeçar e a volta ao sorteio.
- `python3 dev/celular_sim.py <pasta>`: renderiza cartões de teste com o bloco do celular, monta páginas no formato da tela de estudo do AnkiDroid e toca nas opções numa tela do tamanho de um celular, com capturas. Para o Modo voz, um substituto da API JavaScript do AnkiDroid anota o que seria falado e devolve respostas faladas de mentira (certo, letra, mostrar, notas, silêncio, sem internet, sem permissão).
- `python3 build.py`: gera `dist/painel_estudos-<versão>.ankiaddon`. Cada versão publicada é copiada para `versoes/`.

Fontes: Barlow e Barlow Semi Condensed, licença SIL Open Font License (`painel_estudos/web/fonts/OFL-Barlow.txt`).
