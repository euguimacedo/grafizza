/* Assistente Grafizza 24h — versão grátis (sem IA, sem internet).
   Reconhece palavras-chave dentro de qualquer frase (sem acento, maiúscula ou ordem certa), responde com os dados do
   Grafizza (relatórios, pendências, conferência do PLT) e com um guia dos problemas mais comuns.
   Ele só LÊ e orienta: pedidos para mudar ou criar algo no sistema são encaminhados para o Claude. */
(() => {
  const norm = (t) => String(t || "").toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "")
    .replace(/[^a-z0-9%×x ]+/g, " ").replace(/\s+/g, " ").trim();
  const h = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const n = (x) => Number(x || 0).toLocaleString("pt-BR");
  const dataBR = (iso) => (iso ? new Date(iso).toLocaleString("pt-BR", { day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit" }) : "");
  const lista = (itens) => `<ul>${itens.map((i) => `<li>${i}</li>`).join("")}</ul>`;
  const botao = (rotulo, acao) => `<button class="mini as-acao" data-acao="${h(acao)}">${rotulo}</button>`;
  const IR = {
    validados: botao("📘 Abrir Ajustes validados", "aba:validados"), moldes: botao("📐 Abrir Moldes", "aba:gabaritos"),
    registro: botao("📊 Abrir Registro de produção", "aba:registro"), catalogo: botao("🗂 Abrir Catálogo", "aba:skus"),
    inicio: botao("🏠 Ir para o início", "aba:importar"), imprimir: botao("🖨 Ir para Imprimir", "aba:gerar"),
    artes: botao("🖼 Ir para Artes", "aba:artes"), conferir: botao("✅ Ir para Conferir", "aba:conferir"),
    pasta: botao("📂 Abrir a pasta dos PDFs", "abrir-pasta"), atualizar: botao("🔄 Verificar atualização", "atualizar"),
  };
  const api = async (url) => { const r = await fetch(url); if (!r.ok) throw new Error(`Erro ${r.status}`); return r.json(); };

  // período citado na frase (relatórios)
  const periodoDe = (t) => (/\bontem\b/.test(t) ? "ontem" : /\b(mes|mensal)\b/.test(t) ? "mes"
    : /\b30 dias|ultimos 30\b/.test(t) ? "30" : /\b(semana|semanal|7 dias|ultimos dias)\b/.test(t) ? "semana" : "hoje");

  async function relatorio(t, foco) {
    const per = periodoDe(t);
    const r = await api(`/api/assistente/relatorio?periodo=${per}`);
    const x = r.total;
    const arq = (ext) => `/api/assistente/relatorio.${ext}?periodo=${per}`;
    const baixar = `${botao("📄 Abrir relatório (PDF)", "url:" + arq("pdf"))} ${botao("📊 Baixar planilha (Excel)", "baixar:" + arq("xlsx"))}`;
    if (foco === "perdas") {
      const reps = r.eventos.filter((e) => e.tipo === "reposicao"), apag = r.eventos.filter((e) => e.tipo === "geracao_apagada");
      return `<b>Reimpressões e perdas — ${h(r.rotulo)}</b>${lista([
        `🔁 <b>${n(x.folhas_reimpressas)}</b> folha(s) reimpressa(s) em <b>${n(x.reimpressoes)}</b> vez(es)`,
        `🗑 <b>${n(x.apagadas)}</b> geração(ões) apagada(s) (${n(x.folhas_apagadas)} folhas)`])}
        ${reps.length ? `<p>Reimpressões:</p>${lista(reps.map((e) => `${h(dataBR(e.data))} · pedido <b>${h(e.pedido)}</b> · folha(s) ${h((e.numeros_folhas || []).join(", "))}`))}` : ""}
        ${apag.length ? `<p>Gerações apagadas:</p>${lista(apag.map((e) => `${h(dataBR(e.data))} · ${h(e.lote)} · ${n(e.folhas)} folhas`))}` : ""}
        ${!reps.length && !apag.length ? "<p>Nenhuma reimpressão ou geração apagada nesse período. 👍</p>" : ""}
        <p class="dica">Diga "da semana" ou "do mês" para ver outro período.</p>${baixar}`;
    }
    return `<b>Produção — ${h(r.rotulo)}</b>${lista([
      `📄 <b>${n(x.folhas)}</b> folhas SRA3 no total (${n(x.folhas_geradas)} geradas + ${n(x.folhas_reimpressas)} reimpressas)`,
      `🏷 <b>${n(x.adesivos)}</b> adesivos gerados`, `🖨 gerou PDFs <b>${n(x.geracoes)}</b> vez(es)`,
      `🔁 <b>${n(x.reimpressoes)}</b> reimpressão(ões)${x.apagadas ? ` · 🗑 ${n(x.apagadas)} geração(ões) apagada(s)` : ""}`])}
      ${r.dias.length > 1 ? `<p>Por dia:</p>${lista(r.dias.map((d) => `${h(d.dia.split("-").reverse().join("/"))}: <b>${n(d.folhas)}</b> folhas · ${n(d.adesivos)} adesivos`))}` : ""}
      <p class="dica">Também entendo "ontem", "da semana", "do mês" e "últimos 30 dias". O registro conta o que foi <b>gerado</b>; o que saiu da Konica, só no contador dela.</p>${baixar} ${IR.registro}`;
  }

  async function pendencias(t, foco) {
    const p = await api("/api/assistente/pendencias");
    const partes = [];
    if (!foco || foco === "lotes") partes.push(p.lotes.length
      ? `<p><b>📦 Lotes em andamento (${p.lotes.length})</b></p>${lista(p.lotes.map((l) => `<b>${h(l.nome)}</b>: ${l.prontos} de ${l.itens} pedido(s) pronto(s)${l.sem_arte ? ` · <span class="txt-alerta">${l.sem_arte} sem arte</span>` : ""}${l.geracoes ? ` · já gerou PDFs ${l.geracoes}× (se terminou, clique em ✓ Concluído)` : ""}`))}`
      : "<p>📦 Nenhum lote em andamento.</p>");
    if (!foco || foco === "artes") {
      if (p.pedidos_sem_arte.length) partes.push(`<p><b>🖼 Pedidos sem arte (${p.pedidos_sem_arte.length})</b></p>${lista(p.pedidos_sem_arte.slice(0, 15).map((x) => `Pedido <b>${h(x.pedido)}</b> · ${h(x.lote)}`))}${p.pedidos_sem_arte.length > 15 ? "<p>…e mais.</p>" : ""}`);
      else if (foco === "artes") partes.push("<p>🖼 Nenhum pedido sem arte. 👍</p>");
      if (p.pedidos_pendentes.length) partes.push(`<p><b>⚠ Pedidos com outra pendência (${p.pedidos_pendentes.length})</b></p>${lista(p.pedidos_pendentes.slice(0, 10).map((x) => `Pedido <b>${h(x.pedido)}</b>: ${h(x.pendencias.join("; "))}`))}`);
    }
    if (!foco || foco === "moldes") {
      const ruins = p.moldes.filter((m) => m.erros.length || m.plt_ok === false || !m.plt_conferido);
      const validar = p.moldes.filter((m) => m.status === "em_validacao" && !(m.erros.length || m.plt_ok === false));
      if (ruins.length) partes.push(`<p><b>📐 Moldes com problema (${ruins.length})</b></p>${lista(ruins.map((m) => `<b>${h(m.nome)}</b>: ${h([...m.erros, m.plt_ok === false ? "PLT não confere" : "", !m.plt_conferido ? "PLT ainda não conferido" : ""].filter(Boolean).join("; "))}`))}`);
      if (validar.length) partes.push(`<p><b>📐 Moldes em validação (${validar.length})</b>: ${h(validar.map((m) => m.nome).join(", "))}. Depois do teste de impressão e corte, marque como "validado".</p>`);
      if (!p.moldes.length) partes.push("<p>📐 Nenhum molde de produção cadastrado ainda.</p>");
    }
    if (!foco || foco === "passos") partes.push(p.proximos_passos.length ? `<p><b>📌 Próximos passos (${p.proximos_passos.length})</b></p>${lista(p.proximos_passos.slice(0, 12).map(h))}` : "<p>📌 Nenhum próximo passo pendente.</p>");
    if (!foco && p.a_preencher.length) partes.push(`<p><b>📘 Ajustes validados a preencher (${p.a_preencher.length})</b>: ${h([...new Set(p.a_preencher.map((x) => x.parte))].join(" · "))}</p>`);
    return `<b>O que está em aberto</b>${partes.join("")}${IR.inicio} ${foco === "moldes" ? IR.moldes : ""} ${foco === "artes" ? IR.artes : ""}`;
  }

  async function diagnosticoPlt() {
    const ms = await api("/api/assistente/plt");
    if (!ms.length) return `Ainda não há molde de produção cadastrado para eu conferir. Cadastre em <b>Moldes → Novo molde</b> (PDF do Corel) e depois clique em <b>Conferir PLT</b>. ${IR.moldes}`;
    return `<b>Conferência dos PLTs</b>${ms.map((m) => {
      if (!m.conferido) return `<p>📐 <b>${h(m.nome)}</b> (${h(m.plt || "sem nome de PLT")}): <span class="txt-alerta">ainda não conferido</span>. Abra o molde e clique em <b>Conferir PLT</b> com o arquivo do pendrive.</p>`;
      if (m.ok) return `<p>✅ <b>${h(m.nome)}</b>: confere (${h(m.arquivo || m.plt)} · ${h(dataBR(m.data))}).</p>`;
      if (m.ok === null) return `<p>⚠ <b>${h(m.nome)}</b>: não consegui ler o PLT (${h(m.arquivo || "")}). Gere de novo pelo CameraCut (Port Type <b>U-File</b>) e confira outra vez.</p>`;
      return `<p>❌ <b>${h(m.nome)}</b>: <span class="txt-alerta">não confere</span> (${h(m.arquivo || "")} · ${h(dataBR(m.data))})</p>${lista(m.problemas.map((x) => `${h(x.frase)}${x.como_resolver ? `<br><span class="dica">👉 ${h(x.como_resolver)}</span>` : ""}`))}`;
    }).join("")}<p class="dica">Lembrete: PDF e PLT têm que sair do <b>mesmo arquivo do Corel</b>. Mudou o layout? Suba o PDF de novo no molde e gere o PLT de novo.</p>${IR.moldes}`;
  }

  async function ajustesDe(parte, titulo) {
    const ss = await api(`/api/assistente/ajustes?parte=${encodeURIComponent(parte)}`);
    if (!ss.length) return `Não encontrei essa parte nos Ajustes validados. ${IR.validados}`;
    return `<b>${titulo}</b> (dos seus Ajustes validados)${ss.map((s) => `<p><b>${h(s.titulo)}</b></p>${lista(s.itens.map((i) => `${h(i.ajuste)}: <b>${/^\s*\?|^\s*$/.test(i.valor) ? '<span class="txt-alerta">a preencher</span>' : h(i.valor)}</b>`))}`).join("")}${IR.validados}`;
  }

  async function pastas() {
    const p = await api("/api/assistente/pastas");
    return `<b>Onde ficam os arquivos</b>${lista([
      `📂 PDFs e listas de produção: <code>${h(p.pdfs)}</code><br><span class="dica">Uma pasta por lote; dentro, uma por geração (data e hora) e uma por tamanho/PLT.</span>`,
      `💾 Dados do Grafizza (lotes, moldes, registro): <code>${h(p.dados)}</code>`])}
      <p class="dica">Para trocar o lugar dos PDFs: ⚙ Ajustes → <b>Pasta dos PDFs</b>.</p>${IR.pasta}`;
  }

  /* ---------------- base de conhecimento: palavras-chave → resposta ----------------
     chaves: trechos procurados na frase (sem acento). Cada trecho encontrado soma pontos (trechos maiores valem mais). */
  const T = (titulo, texto, extra = "") => `<b>${titulo}</b>${texto}${extra}`;
  const INT = [
    // ---- dados do sistema
    { id: "relatorio", grupo: "Relatórios", chip: "Relatório de produção de hoje",
      chaves: ["relatorio", "resumo", "do mes", "producao", "produzi", "produziu", "quantas folhas", "quantos adesivos", "resumo do dia", "resumo da semana", "fechamento", "balanco", "consumo de folha", "gastei de papel", "gasto de folha", "quanto imprimi", "quanto gerei", "total do dia", "rendeu"],
      resp: (t) => relatorio(t) },
    { id: "perdas", grupo: "Relatórios", chip: "Reimpressões e perdas da semana",
      chaves: ["reimpressoes", "perda", "perdas", "desperdic", "refiz", "refizeram", "material perdido", "folha perdida", "apagaram", "geracao apagada", "quem apagou", "funcionario"],
      resp: (t) => relatorio(t, "perdas") },
    { id: "pendencias", grupo: "Relatórios", chip: "O que está pendente?",
      chaves: ["pendente", "pendencia", "pendencias", "em aberto", "o que falta", "falta fazer", "a fazer", "tenho que fazer", "preciso fazer", "tarefas", "proximos passos", "o que tenho", "atrasado", "esqueci de"],
      resp: () => pendencias() },
    { id: "lotes", grupo: "Relatórios", chip: "Lotes em andamento",
      chaves: ["lotes abertos", "lote aberto", "lotes em andamento", "lote em andamento", "quais lotes", "meus lotes"],
      resp: () => pendencias("", "lotes") },
    { id: "semarte", grupo: "Relatórios", chip: "Pedidos sem arte",
      chaves: ["sem arte", "falta arte", "faltando arte", "nao tem arte", "arte pendente", "arte faltando", "cliente nao mandou"],
      resp: () => pendencias("", "artes") },
    { id: "moldesstatus", grupo: "Relatórios", chip: "Moldes com problema",
      chaves: ["moldes com problema", "molde com problema", "status dos moldes", "moldes validados", "molde validado", "quais moldes"],
      resp: () => pendencias("", "moldes") },
    { id: "plt", grupo: "Corte", chip: "O PLT não confere com o PDF",
      chaves: ["plt", "arquivo de corte", "nao confere", "nao bate", "divergen", "conferir plt", "conferencia do plt", "nao corresponde", "diferente do pdf"],
      resp: () => diagnosticoPlt() },
    // ---- impressão
    { id: "lenta", grupo: "Impressão", chip: "Impressão demorando / travada",
      chaves: ["impressao demor", "imprimir demor", "demor", "lent", "travad", "trava", "nao comeca", "nao imprime", "fila de impress", "fica carregando", "progresso parado", "85 mb", "muito pesado", "arquivo pesado"],
      resp: () => T("Impressão demorando", lista([
        "Abra o PDF pelo botão <b>Abrir PDF</b> do Grafizza (abre no <b>Adobe Acrobat</b>). Pelo Chrome a impressão fica lenta e pesada.",
        "No Acrobat: <b>Tamanho real</b> e, em Avançado, <b>Imprimir como imagem desmarcado</b>.",
        "PDF gerado antes da atualização que deixa a arte leve (600 dpi, sem transparência)? Clique em <b>Gerar PDFs</b> de novo.",
        "Ainda travado: cancele na fila do Windows e, só para destravar, marque <b>Imprimir como imagem</b> no Acrobat."]), IR.imprimir) },
    { id: "cor", grupo: "Impressão", chip: "Cor saiu diferente / mais escura",
      chaves: ["cor diferente", "cores diferentes", "cor errada", "mais escur", "escureceu", "escuro", "desbotad", "tom diferente", "rosa", "cor da tela", "cores", "saturad", "apagad"],
      resp: () => T("Cor diferente da tela", `<p>A tela mostra cor com luz (RGB) e a Konica com toner (CMYK): tons claros e pastéis costumam sair <b>mais escuros</b>, e o couché realça.</p>${lista([
        "O Grafizza <b>não muda a cor</b> da arte (nem a IA de melhorar).",
        "Mantendo o <b>DTP</b>: no driver, Quality → <b>Quality Adjustment</b> → suba <b>+1 de brilho</b>.",
        "Teste rápido: no Acrobat, Avançado → <b>Permitir que a impressora determine as cores</b>.",
        "Sempre uma mudança por vez, em folha A4 comum para comparar."])}`, IR.validados) },
    { id: "borda", grupo: "Impressão", chip: "Borda falhando / pontinhos pretos",
      chaves: ["pontinho", "pontos pretos", "manchas", "mancha", "sujeira", "borda falhando", "falha na borda", "falhando", "toner saindo", "borrando o toner", "marca de canto falhando"],
      resp: () => T("Borda falhando ou pontinhos", lista([
        "Use <b>Thick 2</b> (Thick 3 piorou a qualidade e os pontinhos nos testes).",
        "Painel da Konica e driver com o <b>mesmo tipo de papel</b> na <b>Bypass</b>.",
        "Pontinhos que aumentam com mais calor = sujeira de toner em rolos: limpeza com o técnico da Konica e pedir o <b>ajuste de transferência</b> para papel grosso.",
        "Folheie o papel antes e guarde as folhas deitadas e fechadas (umidade falha a borda)."]), IR.validados) },
    { id: "tamanho", grupo: "Impressão", chip: "Saiu menor / escala errada",
      chaves: ["escala", "96", "menor", "reduzid", "ajustar a pagina", "tamanho errado", "tamanho real", "nao bate o tamanho", "a4", "a3"],
      resp: () => T("Tamanho ou escala errados", lista([
        "No Acrobat: <b>Tamanho real</b> (nunca \"Ajustar\" nem \"Reduzir páginas muito grandes\") e confira <b>Escala: 100%</b>.",
        "Driver: Original Size <b>SRA3</b> e Paper Size <b>Same as Original Size</b> (não pode ser A3), Zoom <b>100%</b>.",
        "Meça um adesivo com a régua: 3×3 tem que dar 30 mm."]), IR.validados) },
    { id: "nitidez", grupo: "Arte", chip: "Arte borrada / baixa qualidade",
      chaves: ["borrad", "pixel", "baixa qualidade", "qualidade baixa", "nitid", "dpi", "resolucao", "embacad", "sem foco", "melhorar arte", "melhorar a arte", "foto ruim"],
      resp: () => T("Arte com pouca qualidade", lista([
        "No <b>Ver no adesivo</b> aparece o dpi: <b>300 ou mais</b> já é bom; abaixo disso pode borrar.",
        "Arte abaixo de 550 dpi: clique em <b>✨ Melhorar arte</b> (IA grátis no computador) e compare antes/depois.",
        "Use a <b>🔍 Lupa: Ver a melhoria</b> para ver de perto como vai imprimir.",
        "A nitidez automática (Catálogo) amplia até 600 dpi no PDF sozinha.",
        "Melhor de tudo: pedir ao cliente o <b>arquivo original</b> (o chat comprime a imagem)."]), IR.artes) },
    { id: "colararte", grupo: "Arte", chip: "Como colocar a arte do cliente",
      chaves: ["colocar a arte", "adicionar a arte", "adiciono a arte", "colar a arte", "colar arte", "subir a arte", "anexar", "arte do cliente", "imagem do chat", "copiar imagem", "ctrl v", "baixar a arte", "mandar a arte", "trocar a arte", "como poe a arte"],
      resp: () => T("Colocar a arte do cliente", lista([
        "No chat (Shopee, Mercado Livre, TikTok ou WhatsApp): <b>botão direito na arte → Copiar imagem</b>.",
        "No Grafizza, etapa <b>Artes</b>: clique no pedido e aperte <b>Ctrl + V</b> (ou o botão 📋 Colar).",
        "Também dá para <b>arrastar</b> o arquivo para o pedido ou usar <b>Escolher arquivo</b>.",
        "Para trocar, use <b>Trocar</b> no pedido. Depois confira em <b>Ver no adesivo</b>."]), IR.artes) },
    { id: "encaixe", grupo: "Arte", chip: "Arte cortada / mal encaixada",
      chaves: ["arte cortada", "cortada", "ficou cortad", "cortou a arte", "comeu", "cortando a arte", "encaix", "enquadr", "centraliz", "fora do adesivo", "nao cabe", "arte torta", "arte deslocada", "texto cortado"],
      resp: () => T("Arte cortada ou mal encaixada", lista([
        "Abra <b>Ver no adesivo</b>: a linha tracejada vermelha é onde a plotter corta.",
        "<b>Automático</b>: põe tudo dentro do corte e pinta a sangria com a cor do fundo.",
        "<b>Arte cobre até a sangria</b>: para arte pronta que já tem a borda até o fim.",
        "Arraste a arte e use a rodinha para ajustar; <b>Centralizar</b> volta ao meio. Só vale depois de <b>Salvar e atualizar a folha</b>.",
        "Arte redonda pronta é reconhecida sozinha (aviso ◯ Arte redonda)."]), IR.artes) },
    { id: "filete", grupo: "Arte", chip: "Filete branco na borda",
      chaves: ["filete", "borda branca", "branco na borda", "fio branco", "linha branca", "sangria"],
      resp: () => T("Filete branco na borda do adesivo", lista([
        "A sangria (1 mm além do corte) evita o filete: deixe o Fundo em <b>Automático</b> ou <b>Arte cobre até a sangria</b>.",
        "Cor da sangria errada? Use o <b>Conta-gotas</b> ou <b>Cor da borda</b> ao lado da imagem do cliente.",
        "Filete de um lado só = corte deslocado: confira a leitura das marcas pela câmera e o <b>Tamanho real</b> na impressão."]), IR.artes) },
    { id: "konica", grupo: "Impressão", chip: "Configurações da Konica / Acrobat",
      chaves: ["konica", "configurar impress", "configuracao de impress", "config da impress", "thick", "bypass", "driver", "acrobat", "dtp", "propriedades da impress", "como imprimir"],
      resp: () => ajustesDe("impress", "Configurações de impressão") },
    // ---- corte
    { id: "naofecha", grupo: "Corte", chip: "Círculo não fecha / orelhinha",
      chaves: ["nao fecha", "nao fechou", "pontas nao", "nao se encontram", "orelha", "orelhinha", "inicio do corte", "comeco do corte", "rasga embaixo", "ponta presa", "um sentido", "esquerda para direita", "da esquerda pra direita"],
      resp: () => T("Círculo não fecha / orelhinha", lista([
        "CameraCut → Setting → Cutting Settings: <b>Simplified blade direction desmarcado</b> (resolveu a fileira de um sentido).",
        "Valores validados: <b>Blade Offset 0,35</b>, <b>OverCut 0,00</b>, <b>Turn knife desmarcado</b>.",
        "Lâmina certa: <b>vermelha = 45°</b> (azul é 60°, para material grosso).",
        "Mudou algo no Send to Cutter? Gere o PLT de novo, troque no pendrive e confira no Grafizza."]), IR.validados) },
    { id: "risca", grupo: "Corte", chip: "Plotter riscando / arrastando",
      chaves: ["risca", "riscando", "risco", "riscos", "arrast", "lamina presa", "lamina fica", "cabeca nao sobe", "cabeca nao levanta", "levanta pouco", "marca no papel", "linha reta"],
      resp: () => T("Riscos ou lâmina arrastando", lista([
        "O PLT só manda cortar os contornos: risco entre os adesivos é a lâmina encostando ao se deslocar.",
        "Força alta prende a cabeça embaixo: use a <b>menor força que destaca limpo</b> (validado: <b>28</b>).",
        "Lâmina <b>minimamente exposta</b>: com a cabeça levantada a ponta não pode tocar o papel.",
        "Continua? É mecânico (mola, solenoide ou guia da cabeça): técnico da Bannerjet."]), IR.validados) },
    { id: "matriz", grupo: "Corte", chip: "Matriz rasgando",
      chaves: ["matriz", "rasg", "puxar", "destacar", "descolar", "descolando", "sobra do papel", "desperdicio do papel"],
      resp: () => T("Matriz rasgando", lista([
        "Sem <b>borda de descarte</b> no Corel (com ela a matriz do couché rasgava).",
        "Puxe começando por um <b>canto</b>, devagar, <b>dobrando para trás</b> rente à folha (para cima rasga).",
        "Pontas presas = corte não fechou: veja \"círculo não fecha\".",
        "Em quadrado, mais espaço entre os adesivos (3 mm) deixa a matriz mais forte."]), IR.validados) },
    { id: "profundidade", grupo: "Corte", chip: "Não corta / corta o liner",
      chaves: ["nao corta", "nao cortou", "corte fraco", "nao destaca", "corta o liner", "cortou o liner", "atravessou", "atravessa", "muito fundo", "furou", "forca da lamina", "pressao da lamina"],
      resp: () => T("Corte fraco ou fundo demais", lista([
        "Faça o <b>Test</b> do painel (Force/Speed) numa sobra: o adesivo sai limpo e o liner fica só marcado.",
        "Não destaca: suba a <b>força</b> de pouco em pouco. Furou o liner: desça a força ou recolha a lâmina.",
        "Lâmina gasta também corta mal: troque se nada resolver."]), IR.validados) },
    { id: "marcas", grupo: "Corte", chip: "Câmera não lê as marcas / corte deslocado",
      chaves: ["marcas", "camera", "nao le", "nao leu", "nao achou", "registro", "corte deslocado", "deslocad", "fora do lugar", "corte torto", "desalinh"],
      resp: () => T("Corte deslocado ou marcas não lidas", lista([
        "Impressão em <b>Tamanho real</b> (escala 100%) e papel SRA3 certo no driver.",
        "Marcas de canto falhando na impressão atrapalham a câmera: veja \"borda falhando\".",
        "Folha bem presa pelos roletes e reta na entrada.",
        "Nas <b>Advanced Options</b> da plotter, confira se nada mudou (veja os Ajustes validados)."]), IR.validados) },
    { id: "plotter", grupo: "Corte", chip: "Configurações da plotter / CameraCut",
      chaves: ["plotter", "campro", "cameracut", "send to cutter", "maca vermelha", "velocidade", "forca", "lamina", "offset", "overcut", "turn knife", "u disk", "pendrive", "configurar corte", "config do corte"],
      resp: () => ajustesDe("corte", "Configurações de corte") },
    { id: "corel", grupo: "Moldes", chip: "Configurações do Corel / molde",
      chaves: ["corel", "auto fill", "autofill", "mini legenda", "legenda", "contorno", "magenta", "espacamento", "spacing", "marcas de registro", "exportar pdf", "como fazer molde", "criar molde", "novo molde", "gabarito"],
      resp: () => ajustesDe("corel", "Configurações do CorelDRAW") },
    { id: "molde", grupo: "Moldes", chip: "Como cadastrar um molde",
      chaves: ["cadastrar molde", "subir molde", "subir o pdf", "pdf do corel", "sem molde", "nao tem molde", "molde novo", "cadastrar gabarito"],
      resp: () => T("Cadastrar um molde", lista([
        "No Corel: contornos <b>magenta 0,200 mm</b> sem preenchimento, Auto Fill com marcas, retângulo da mini legenda.",
        "Exporte o <b>PDF</b> (tamanho real, com marcas e contornos).",
        "Grafizza → <b>Moldes → Novo molde → Escolher o PDF do Corel</b>; coloque o nome exato do PLT e <b>Salvar e validar</b>.",
        "Gere o PLT no CameraCut com os ajustes validados e clique em <b>Conferir PLT</b>.",
        "Imprima e corte uma folha de teste; deu certo? Status <b>validado</b>."]), IR.moldes) },
    { id: "espacamento", grupo: "Moldes", chip: "Melhor espaçamento por tamanho",
      chaves: ["espacamento", "espaco entre", "2mm", "3mm", "2 mm", "3 mm", "quantos cabem", "quantos por folha", "quantidade por folha", "economizar folha", "gastar menos folha", "sobra de adesivo", "sobrar adesivo"],
      resp: () => T("Melhor espaçamento por molde", lista([
        "<b>Regra:</b> 3 mm só onde a quantidade é a mesma; nos outros, 2 mm (nunca gasta folha a mais).",
        "<b>3×3</b>: Horizontal 3 mm / Vertical 2 mm · 117 por folha (3 mm na vertical cobre a mini legenda)",
        "<b>4×4</b>: Horizontal 3 mm / Vertical 2 mm · 70 (3 mm na vertical cairia para 63)",
        "<b>5×5</b>: Horizontal 3 mm / Vertical 3 mm · 40 (5 × 8; 6 colunas passariam das marcas da câmera)",
        "<b>6×6</b>: 2 mm · 30 (com 3 mm só 24)",
        "<b>7×7</b>: 3 mm · 20 (igual com 2 mm)",
        "<b>8×8</b>: 3 mm · 15 (igual com 2 mm)"]), "<p class=\"dica\">Vale para redondo e quadrado. A tabela completa, com folhas por kit, está em Ajustes validados.</p>", IR.validados) },
    // ---- sistema
    { id: "importar", grupo: "Pedidos", chip: "Planilha não importa / colunas",
      chaves: ["planilha", "importar", "importacao", "upseller", "shopee", "tiktok", "mercado livre", "colunas", "nao importa", "nao reconhece a planilha", "exportar pedidos", "baixar pedidos", "csv", "xlsx"],
      resp: () => T("Importar planilha de pedidos", lista([
        "Arraste a planilha (UpSeller, Shopee, TikTok Shop ou Mercado Livre) na tela inicial. Dá para juntar várias no mesmo lote.",
        "Na prévia, confira as colunas de <b>pedido</b>, <b>SKU/variação</b> e <b>quantidade</b>. O Grafizza lembra a escolha.",
        "Pedido repetido em duas planilhas entra uma vez só.",
        "Linha de cabeçalho errada? Ajuste a linha do cabeçalho na prévia."]), IR.inicio) },
    { id: "sku", grupo: "Pedidos", chip: "Produto / variação não reconhecida",
      chaves: ["sku", "variacao", "produto nao identificado", "nao reconheceu o tamanho", "nao identificou", "tamanho nao", "quantidade errada", "formato errado", "catalogo", "kit"],
      resp: () => T("Produto não reconhecido", lista([
        "O Grafizza lê tamanho, formato e quantidade da <b>variação</b> e do <b>SKU</b>.",
        "Tamanho ou quantidade fora do catálogo: inclua em <b>⚙ Ajustes → Catálogo</b>.",
        "Na etapa <b>Conferir</b>, clique em <b>editar</b> no pedido para corrigir na mão."]), `${IR.catalogo} ${IR.conferir}`) },
    { id: "pasta", grupo: "Sistema", chip: "Onde ficam os PDFs?",
      chaves: ["onde ficam", "onde fica", "onde estao", "onde esta", "pasta", "salvou onde", "onde salvou", "achar os pdf", "encontrar os pdf", "local dos arquivos"],
      resp: () => pastas() },
    { id: "reimprimir", grupo: "Sistema", chip: "Reimprimir uma folha",
      chaves: ["reimprimir", "reimpressao", "reposicao", "folha estragou", "estragou", "folha com defeito", "imprimir de novo", "imprimir novamente", "refazer folha"],
      resp: () => T("Reimprimir uma folha", lista([
        "Em <b>Imprimir</b>, clique em <b>Reimprimir folha</b> no pedido e digite o número da folha (ex.: 8 ou 3, 8).",
        "Sai um PDF só com essas folhas e <b>-R</b> na mini legenda (ex.: F08/10-R), no mesmo PLT.",
        "Fica anotado no <b>Registro de produção</b> como reimpressão."]), IR.imprimir) },
    { id: "apagar", grupo: "Sistema", chip: "Apagar geração / excluir lote / senha",
      chaves: ["apagar", "excluir", "deletar", "senha", "esqueci a senha", "trocar a senha", "nao lembro a senha"],
      resp: (t) => /senha/.test(t) && /(esquec|trocar|nao lembro|mudar)/.test(t)
        ? T("Senha de apagar", "<p>A senha fica guardada só neste computador e não pode ser vista. Para <b>trocar ou recuperar</b>, peça pelo <b>Claude</b> (é uma mudança no sistema).</p>")
        : T("Apagar e excluir", lista([
          "<b>Apagar geração</b> (Imprimir → Gerações anteriores) e <b>Excluir lote</b> pedem a <b>senha</b>.",
          "Os PDFs de lote excluído continuam na pasta e o <b>Registro de produção</b> não muda.",
          "Terminou o lote? Prefira <b>✓ Concluído</b>: sai da lista e continua guardado para reimprimir."])) },
    { id: "atualizar", grupo: "Sistema", chip: "Atualizar o Grafizza",
      chaves: ["atualiz", "versao", "nova versao", "update", "nao apareceu a mudanca", "nao mudou nada"],
      resp: () => T("Atualizar o Grafizza", "<p>⚙ Ajustes → <b>Verificar atualização</b>. Ele baixa a versão nova e reabre sozinho; a data e a hora da última atualização aparecem no menu.</p>", IR.atualizar) },
    { id: "ia", grupo: "Arte", chip: "Melhorar arte com IA",
      chaves: ["ia", "inteligencia artificial", "instalar ia", "onnx", "melhorar com ia", "upscale", "ampliar a arte"],
      resp: () => T("Melhorar arte com IA", lista([
        "No <b>Ver no adesivo</b>: <b>✨ Melhorar arte</b> (só aparece ativo abaixo de 550 dpi).",
        "Na primeira vez instala a IA (grátis, precisa de internet); depois funciona sem internet.",
        "Compare <b>Antes | Depois</b> e escolha <b>Usar arte melhorada</b>; dá para <b>Voltar à original</b>."]), IR.artes) },
    { id: "compartilhada", grupo: "Sistema", chip: "Quantidades menores / folha compartilhada",
      chaves: ["compartilhad", "dividir a folha", "meia folha", "quantidades menores", "quantidade menor", "45 unidades", "50 unidades", "dois pedidos na mesma folha", "dois clientes"],
      resp: () => T("Folha compartilhada", "<p>⭐ Ainda está <b>em desenvolvimento</b>: juntar pedidos do mesmo tamanho na mesma folha SRA3 para vender quantidades menores. Está no topo do <b>📌 Próximos passos</b>; o desenvolvimento é pelo <b>Claude</b>.</p>", IR.inicio) },
    { id: "registro", grupo: "Sistema", chip: "Registro de produção",
      chaves: ["registro de producao", "historico", "quem fez", "o que foi feito", "o que aconteceu"],
      resp: () => T("Registro de produção", "<p>⚙ Ajustes → <b>Registro de produção</b>: tudo o que foi gerado, reimpresso, apagado, excluído e concluído, dia a dia, com folhas e adesivos. Ninguém consegue apagar o registro pelo programa.</p>", IR.registro) },
    { id: "validados", grupo: "Sistema", chip: "Ajustes validados",
      chaves: ["ajustes validados", "configuracoes que funcionam", "o que funciona", "tutorial", "passo a passo", "como estava configurado", "voltar como estava"],
      resp: () => T("Ajustes validados", "<p>⚙ Ajustes → <b>Ajustes validados</b>: o caderno com tudo o que funciona (Corel, CameraCut, plotter, Acrobat, Konica). Dá para editar e imprimir.</p>", IR.validados) },
    { id: "ajuda", grupo: "Sistema", chip: "O que você sabe fazer?",
      chaves: ["ajuda", "help", "o que voce faz", "o que voce sabe", "como funciona voce", "comandos", "duvida", "menu"],
      resp: () => T("Posso ajudar com", lista([
        "📊 <b>Relatórios</b>: \"produção de hoje\", \"da semana\", \"reimpressões do mês\" (com PDF e planilha)",
        "📋 <b>Pendências</b>: lotes em aberto, pedidos sem arte, moldes com problema, próximos passos",
        "✂ <b>PLT</b>: por que não confere e como resolver",
        "🖨 <b>Impressão</b>: demora, cor, borda falhando, escala, configurações",
        "🔪 <b>Corte</b>: círculo não fecha, riscos, matriz rasgando, força, configurações",
        "🖼 <b>Arte</b>: qualidade, encaixe, filete branco, IA",
        "🗂 <b>Sistema</b>: planilhas, SKU, pastas, reimpressão, senha, atualização"]), "<p class=\"dica\">Escreva do seu jeito, eu procuro as palavras-chave na frase. Mudanças no sistema são feitas só pelo Claude.</p>") },
    { id: "oi", grupo: null, chaves: ["oi", "ola", "bom dia", "boa tarde", "boa noite", "e ai", "opa"],
      resp: () => "Olá! 👋 Sou o Assistente Grafizza. Pergunte do seu jeito ou toque numa sugestão abaixo." },
    { id: "obrigado", grupo: null, chaves: ["obrigad", "valeu", "vlw", "show", "perfeito", "deu certo"],
      resp: () => "Disponha! 😊 Se precisar, é só chamar." },
  ];

  // pedido para mudar/criar algo no sistema -> Claude
  const VERBO_MUDAR = /\b(mud[ae]|altera|alterar|modific|cri[ae]|criar|adicion|acrescent|coloc[ae]|coloque|inclu[ai]|desenvolv|program|implement|ajust[ae] o sistema|troqu|remov|tir[ae])\w*/;
  const OBJ_SISTEMA = /\b(sistema|programa|grafizza|botao|funcao|funcionalidade|tela|recurso|campo|menu|opcao|aba|layout|codigo|assistente|relatorio novo)\b/;

  function entender(frase) {
    const t = ` ${norm(frase)} `;
    if (VERBO_MUDAR.test(t) && OBJ_SISTEMA.test(t)) return { mudanca: true };
    const pontos = INT.map((it) => {
      let p = 0;
      for (const c of it.chaves) {
        const cn = norm(c);
        const re = cn.length <= 3 ? new RegExp(`\\b${cn}\\b`) : null;   // palavras curtas: palavra inteira (ex.: "ia", "oi")
        if (re ? re.test(t) : t.includes(cn)) p += 1 + cn.split(" ").length + cn.length / 12;
      }
      return { it, p };
    }).filter((x) => x.p > 0).sort((a, b) => b.p - a.p);
    return { melhor: pontos[0], outros: pontos.slice(1, 4) };
  }

  /* ---------------- tela ---------------- */
  const painel = document.createElement("div");
  painel.id = "assistente"; painel.hidden = true;
  const grupos = [...new Set(INT.filter((i) => i.grupo).map((i) => i.grupo))];
  painel.innerHTML = `<div class="as-topo"><div><b>🤖 Assistente Grafizza 24h</b><small>Tira dúvidas e organiza. Não altera o sistema.</small></div><button class="icone-btn" id="as-fechar" title="Fechar">✕</button></div>
    <div class="as-msgs" id="as-msgs"></div>
    <details class="as-sug" id="as-sug" open><summary>💡 Sugestões de palavras-chave</summary>
      ${grupos.map((g) => `<div class="as-grupo"><span>${h(g)}</span>${INT.filter((i) => i.grupo === g).map((i) => `<button class="as-chip" data-chip="${h(i.chip)}">${h(i.chip)}</button>`).join("")}</div>`).join("")}
    </details>
    <form class="as-entrada" id="as-form"><input id="as-txt" autocomplete="off" placeholder="Pergunte do seu jeito… ex.: relatório de hoje"><button class="primario" title="Enviar">➤</button></form>`;
  document.body.appendChild(painel);
  const abrir = document.createElement("button");
  abrir.id = "btn-assistente"; abrir.title = "Assistente Grafizza 24h";
  abrir.innerHTML = `💬 <span>Assistente 24h</span>`;
  document.body.appendChild(abrir);

  const msgs = painel.querySelector("#as-msgs");
  function falar(html, quem = "as") {
    const d = document.createElement("div");
    d.className = `as-msg as-${quem}`; d.innerHTML = html;
    msgs.appendChild(d); msgs.scrollTop = msgs.scrollHeight;
    return d;
  }
  async function responder(frase) {
    if (!frase.trim()) return;
    falar(h(frase), "eu");
    painel.querySelector("#as-sug").open = false;   // recolhe as sugestões para a resposta ter espaço
    const r = entender(frase);
    if (r.mudanca) {
      falar(`🛠 <b>Mudanças no sistema eu não faço.</b><p>Para criar, alterar ou desenvolver algo no Grafizza (botões, telas, funções, regras), peça pelo <b>Claude</b>: ele desenvolve, testa e publica a atualização. Depois é só clicar em ⚙ Ajustes → <b>Verificar atualização</b>.</p><p class="dica">Aqui eu tiro dúvidas, mostro relatórios, pendências e o diagnóstico dos PLTs.</p>`);
      return;
    }
    if (!r.melhor) {
      falar(`Não encontrei esse assunto. 🤔 Tente com outras palavras ou toque numa sugestão abaixo.<p class="dica">Exemplos: "relatório da semana", "o que está pendente", "plt não confere", "impressão demorando", "círculo não fecha".</p>`);
      painel.querySelector("#as-sug").open = true;
      return;
    }
    const carregando = falar("…");
    try {
      carregando.innerHTML = await r.melhor.it.resp(norm(frase));
      const alternativas = r.outros.filter((o) => o.it.chip && o.p >= r.melhor.p * 0.5);
      if (alternativas.length) carregando.innerHTML += `<p class="dica">Também pode ser:</p>${alternativas.map((o) => `<button class="as-chip" data-chip="${h(o.it.chip)}">${h(o.it.chip)}</button>`).join("")}`;
    } catch (e) {
      carregando.innerHTML = `Não consegui ler os dados agora (${h(e.message)}). Tente de novo.`;
    }
    // mostra a resposta a partir do começo (a pergunta logo acima)
    const pergunta = carregando.previousElementSibling;
    msgs.scrollTop = Math.max(0, (pergunta || carregando).offsetTop - msgs.offsetTop - 6);
  }

  abrir.addEventListener("click", () => {
    painel.hidden = !painel.hidden;
    abrir.classList.toggle("aberto", !painel.hidden);
    if (!painel.hidden && !msgs.children.length) falar("Olá! 👋 Sou o <b>Assistente Grafizza 24h</b>. Pergunte do seu jeito (eu procuro as palavras-chave na frase) ou toque numa sugestão.");
    if (!painel.hidden) painel.querySelector("#as-txt").focus();
  });
  painel.querySelector("#as-fechar").addEventListener("click", () => { painel.hidden = true; abrir.classList.remove("aberto"); });
  painel.querySelector("#as-form").addEventListener("submit", (e) => {
    e.preventDefault(); const i = painel.querySelector("#as-txt"); const v = i.value; i.value = ""; responder(v);
  });
  painel.addEventListener("click", (e) => {
    const chip = e.target.closest("[data-chip]");
    if (chip) { painel.querySelector("#as-sug").open = false; responder(chip.dataset.chip); return; }
    const b = e.target.closest("[data-acao]"); if (!b) return;
    const a = b.dataset.acao;
    if (a.startsWith("aba:")) { if (typeof abrirAba === "function") abrirAba(a.slice(4)); }
    else if (a.startsWith("url:")) window.open(a.slice(4), "_blank");
    else if (a.startsWith("baixar:")) { const l = document.createElement("a"); l.href = a.slice(7); l.download = ""; document.body.appendChild(l); l.click(); l.remove(); }
    else if (a === "abrir-pasta") fetch("/api/assistente/pastas").then((r) => r.json()).then((p) => fetch("/api/abrir-pasta", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ caminho: p.pdfs }) }));
    else if (a === "atualizar") document.querySelector("#btn-atualizar")?.click();
  });
  // para testes
  window.__assistenteEntender = (f) => { const r = entender(f); return r.mudanca ? "MUDANCA" : r.melhor ? r.melhor.it.id : null; };
})();
