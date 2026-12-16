# Grafizza — Produção de Adesivos (v1)

Programa local para Windows. Ele importa pedidos do UpSeller, associa as artes dos clientes aos itens e gera PDFs de impressão em lote. Cada PDF fica ligado ao **PLT já validado** no CameraCut, que você seleciona no U Disk da CamPro.

Esta versão **não** gera PLT nem QR de corte e não automatiza a retirada da matriz. Os corredores e as posições do gabarito ficam exatamente como foram cadastrados.

## 1. Instalar e abrir no Windows

1. Tenha o **Python 3.9 ou mais novo** (recomendado: 3.12, do site python.org, marcando **"Add python.exe to PATH"**). O instalador usa o Python mais novo que encontrar e, se não houver nenhum, tenta instalar o 3.12 pelo winget.
2. Copie a pasta `Grafizza` para o computador, por exemplo em `C:\Grafizza`.
3. Dê dois cliques em **`INSTALAR.bat`**. Só esta etapa precisa de internet.
4. O instalador cria o atalho **Grafizza** (ícone rosa) na **Área de Trabalho**, no **Menu Iniciar** e na pasta que contém o programa. Para recriar os atalhos, rode `CRIAR_ATALHO.bat`.
   Dê dois cliques no atalho: a tela abre no navegador (`http://127.0.0.1:8765`), sem janela preta. Clicar de novo com o programa aberto apenas reabre a tela.
   Para encerrar, use o botão **Fechar programa** no canto da tela. Os dados já ficam salvos a cada alteração.
   `Grafizza.bat` continua funcionando e mostra a janela preta com as mensagens, útil para diagnosticar problemas. Sem a janela, as mensagens ficam em `dados\grafizza.log`.

O programa grava tudo em `Grafizza\dados\`:
- `skus.json`: tabela de SKUs;
- `gabaritos\`: gabaritos, cada um com seu PDF-base;
- `lotes\`: lotes importados;
- `artes\`: cópias exatas das imagens arrastadas para a tela;
- `saida\`: PDFs gerados.

Para fazer backup, copie a pasta `dados`.

Para rodar os testes, use `TESTAR.bat`. Para criar a planilha e as artes de exemplo, rode `.venv\Scripts\python exemplos\criar_exemplos.py`.

## 2. Primeiro lote

0. Na aba **Catálogo e SKUs**, confira o catálogo (3×3 a 8×8 cm, 100/200/300/500/1000 un., redondo e quadrado): variações dentro dele são reconhecidas sozinhas. Só cadastre SKU para exceções, com:
   - tamanho (mm);
   - adesivos por kit;
   - formato: quadrado, redondo, *da variação* (lê o formato no texto da variação) ou *escolher na linha* (formato combinado no chat).
1. Na etapa **Importar pedidos**, arraste o .xlsx do UpSeller ou um .csv.
   - Na prévia, confira a linha do cabeçalho e associe as colunas: pedido, SKU, variação, quantidade e identificação do item.
   - O mapeamento fica salvo para o próximo lote.
2. Na etapa **Vincular artes**, escolha a pasta onde ficam as artes baixadas do chat e clique em **Buscar artes na pasta**.
   - A busca usa o ID exato do pedido no nome do arquivo ou da subpasta. Depois ela tenta o SKU ou o ID do item.
   - Um pedido com um único item e uma única imagem fica confirmado.
   - Um pedido com vários itens, uma busca com várias imagens ou uma associação incerta fica **pendente**. Nesse caso, clique em *Confirmar* ou escolha a miniatura certa.
   - Também é possível arrastar uma imagem direto para a linha do item.
   - Para usar intencionalmente a mesma arte em vários itens, selecione os itens e use **Aplicar a arte do primeiro selecionado aos demais**.
3. Na etapa **Conferir prévia e quantidades**, faça a revisão:
   - Confira **kits comprados** e **unidades a produzir**. As unidades são calculadas como kits × adesivos por kit e podem ser editadas.
   - Confirme as variações desconhecidas. A opção "salvar na tabela de SKUs" grava a regra para os próximos lotes.
   - Escolha o formato quando ele foi combinado no chat.
   - **Extras por padrão:** lotes novos já vêm autorizados a completar a última folha com a mesma arte. Você pode desligar por lote ou por pedido, ou desligar o padrão na aba Catálogo e SKUs.
   - Em **Prévia / ajustar arte**, use o editor do adesivo:
     - conta-gotas na borda da imagem ou cor digitada;
     - *Fundo uniforme até a sangria* ou *Arte já preparada com sangria*;
     - zoom e posição sem esticar a arte.
     - Ao lado aparece a **folha inteira**, com marcas, legenda, posições e PLT.
4. Na etapa **Gerar lote**, clique em **Gerar PDFs dos itens prontos**.
   - Os itens pendentes ficam listados e não impedem a geração dos outros.
   - Cada geração vai para uma pasta nova em `dados\saida\<lote>\<data-hora>\`, com:
     - um PDF por item;
     - `lista_producao.pdf/.xlsx/.csv`, agrupada **por gabarito e PLT**, com pedido, páginas, quantidade pedida, quantidade impressa, extras, folhas e o PLT a selecionar no U Disk.

Na impressão, use **tamanho real / 100%**, sem "ajustar à página", com a orientação e as configurações da Konica usadas no gabarito validado.

## 3. Cadastrar o gabarito real de 70 unidades (SRA3, 4×4 quadrado)

1. No Corel, exporte o **PDF-base** com uma página de 320 × 450 mm. Ele deve conter **só as marcas e os elementos que devem ser impressos**, sem os contornos de corte.
2. Anote os **centros dos 70 adesivos** em mm e informe a origem usada: canto superior esquerdo com Y para baixo ou canto inferior esquerdo com Y para cima.
3. Na aba **Gabaritos**, clique em **Novo gabarito** e preencha:
   - nome;
   - tipo *folha cheia*;
   - **nome exato do PLT** do U Disk;
   - página 320 × 450;
   - origem;
   - formato quadrado;
   - corte 40 × 40;
   - sangria 1;
   - centro, largura e altura da **área da legenda** na faixa de descarte. Marque *destacável* só se o PLT tiver esse contorno.
   - Envie o PDF-base. O programa mostra o tamanho lido.
   - Cole as posições no formato `n;x;y`, uma por linha (pode copiar do Excel), ou use o ajudante de grade com os valores do Corel.
4. Clique em **Salvar e validar**. A validação confere:
   - tamanho e orientação do PDF-base;
   - posições fora da página;
   - sobreposição de corte e sangria;
   - legenda invadindo adesivos;
   - PLT informado.
5. Abra o **PDF de conferência**. Ele mostra o PDF-base com o corte em vermelho, a sangria em azul, os centros e a legenda. Sobreponha esse arquivo à sua referência no Corel.
6. Faça um teste: imprima a 100% na Konica e recorte com o PLT original na CamPro. Se estiver certo, mude o status para **validado**.
7. Para uma folha parcial, por exemplo de 20 posições, use **Duplicar** e:
   - deixe só as posições que o PLT parcial corta;
   - envie o PDF-base correspondente;
   - informe o outro PLT;
   - marque o tipo *folha parcial*.

Se as coordenadas, o formato ou os contornos da folha mudarem, cadastre **outro gabarito** com o PLT correspondente.
Para 3×3 a 8×8 redondo ou quadrado, repita o processo conforme cada tamanho for validado. O mesmo tamanho pode ter vários gabaritos.

O gabarito **DEMO SRA3 4×4 quadrado 70** serve só para testar o programa. Os PDFs gerados com ele saem com "DEMO" na legenda.

## 4. Regras aplicadas

- As artes entram nos centros cadastrados. A quantidade nunca redistribui as posições, recentraliza a grade ou muda margens.
- Toda folha usa todas as posições do gabarito. Quando sobra uma quantidade menor que a folha:
  - o programa usa um gabarito parcial **validado** com exatamente essa quantidade e PLT próprio;
  - se não houver, completa a folha só com a sua autorização;
  - sem autorização, deixa a folha **pendente de decisão**.
  - Exemplo: 1.000 un. com folhas de 70 → 15 folhas, 1.050 impressas e 50 extras, desde que autorizado. Com um parcial de 20 validado, são 14 + 1 folhas e exatamente 1.000.
- Sangria padrão de 1 mm por lado. Para 4×4, o corte e a arte têm 40 mm e o fundo de sangria tem 42 mm, sem contorno. Para redondo, as medidas são diâmetros. As formas compartilham o mesmo centro.
- Encaixe automático da arte (padrão): o Grafizza pega a cor de fundo pela borda da imagem (como o conta-gotas), encontra o conteúdo (texto, logo, desenho, mesmo colado na borda) e o centraliza e amplia/reduz para caber inteiro dentro do corte, com 1 mm de folga. O fundo do adesivo e a sangria ficam com a cor de fundo. Em "Ver no adesivo" dá para escolher outro modo ou mudar a cor.
- Legenda: `PEDIDO 2612150BXN198N | 4×4 cm | QUADRADO | 1.000 un. pedidas | FOLHA 01/15`. A fonte diminui para caber na área cadastrada.
- Qualidade:
  - JPEG é embutido **byte a byte**, sem recompressão;
  - PNG é embutido sem perda, com transparência preservada;
  - nenhuma imagem é reduzida e a folha não é rasterizada;
  - marcas e legenda continuam vetoriais;
  - cada arte é embutida uma vez por PDF.
  - A prévia mostra a resolução efetiva e avisa quando ela fica abaixo de 300 dpi.
