/* Grafizza — tela (JavaScript puro, sem dependências) */
"use strict";
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const fmt = (n) => (n == null ? "—" : Number(n).toLocaleString("pt-BR"));
const nomeArq = (p) => String(p || "").split(/[\\/]/).pop();
const imgUrl = (p, lado = 320) => `/api/imagem?lado=${lado}&caminho=${encodeURIComponent(p)}`;
const cm = (mm) => (mm ? `${String(mm / 10).replace(".", ",")}×${String(mm / 10).replace(".", ",")} cm` : "tamanho ?");
const cap = (s) => (s ? s[0].toUpperCase() + s.slice(1) : "");
const plural = (n, um, varios) => `${fmt(n)} ${n === 1 ? um : varios}`;

const S = { lote: null, skus: [], gabaritos: [], selecionados: new Set(), gabAtual: null, linhaAtiva: null, filtroArtes: "todos", filtroConf: "todos", editando: null };

async function api(url, opts = {}) {
  const o = { ...opts };
  if (o.json !== undefined) { o.body = JSON.stringify(o.json); o.headers = { "Content-Type": "application/json" }; delete o.json; }
  const r = await fetch(url, o);
  const tipo = r.headers.get("content-type") || "";
  const dados = tipo.includes("json") ? await r.json() : await r.text();
  if (!r.ok) throw new Error((dados && dados.erro) || `Erro ${r.status}`);
  return dados;
}
function aviso(msg, erro = false, ms = 0) {
  const d = document.createElement("div"); d.textContent = msg; if (erro) d.className = "erro";
  $("#aviso").appendChild(d); setTimeout(() => d.remove(), ms || (erro ? 9000 : 4500));
  return d;
}
/* Aviso com "Desfazer": fica na tela por mais tempo, com uma barrinha mostrando o tempo que falta */
function avisoDesfazer(msg, desfazer, ms = 15000) {
  const d = document.createElement("div"); d.className = "com-desfazer";
  d.innerHTML = `<span></span><button type="button">↩ Desfazer</button><i style="animation-duration:${ms}ms"></i>`;
  d.querySelector("span").textContent = msg;
  const t = setTimeout(() => d.remove(), ms);
  d.querySelector("button").addEventListener("click", () => { clearTimeout(t); d.remove(); desfazer(); });
  $("#aviso").appendChild(d);
}
/* Caixa de confirmação (no lugar da janelinha do navegador) */
function confirmar(titulo, texto, botao = "Apagar", perigo = true) {
  return new Promise((ok) => {
    const fundo = document.createElement("div"); fundo.className = "senha-fundo";
    fundo.innerHTML = `<div class="senha-caixa confirmar-caixa" role="alertdialog" aria-modal="true"><div class="conf-icone">${perigo ? "⚠️" : "❔"}</div>
      <h3></h3><p class="conf-texto"></p>
      <div class="linha"><button type="button" class="${perigo ? "perigo" : "primario"}" data-sim></button><button type="button" data-nao>Cancelar</button></div></div>`;
    fundo.querySelector("h3").textContent = titulo; fundo.querySelector(".conf-texto").innerHTML = texto;
    fundo.querySelector("[data-sim]").textContent = botao;
    const fim = (v) => { fundo.remove(); document.removeEventListener("keydown", tecla, true); ok(v); };
    const tecla = (e) => { if (e.key === "Escape") { e.stopPropagation(); fim(false); } };
    document.addEventListener("keydown", tecla, true);
    fundo.querySelector("[data-sim]").addEventListener("click", () => fim(true));
    fundo.querySelector("[data-nao]").addEventListener("click", () => fim(false));
    fundo.addEventListener("click", (e) => { if (e.target === fundo) fim(false); });
    document.body.appendChild(fundo);
    fundo.querySelector("[data-nao]").focus();
  });
}
async function tenta(fn) { try { return await fn(); } catch (e) { aviso(e.message, true); } }

/* Selo do canal nas cores de cada marketplace: "Shopee (UpSeller)" = laranja + azul */
function classeCanal(nome) {
  const n = nome.toLowerCase();
  if (n.includes("shopee")) return "shopee";
  if (n.includes("mercado")) return "ml";
  if (n.includes("tiktok")) return "tiktok";
  if (n.includes("upseller")) return "upseller";
  return "";
}
function seloCanal(canal) {
  const m = String(canal).match(/^(.*?)\s*\((UpSeller)\)\s*$/i);
  const nome = m ? m[1] : String(canal);
  const via = m ? `<span class="canal-via">UpSeller</span>` : "";
  return `<span class="canal canal-${classeCanal(nome)}"><span class="canal-nome">${esc(nome)}</span>${via}</span>`;
}
/* Frase simples do produto: "3×3 cm · Redondo · 100 un." */
function fraseProduto(i) {
  const partes = [i.tamanho_mm ? cm(i.tamanho_mm) : null, i.formato ? cap(i.formato) : null, i.unidades ? `${fmt(i.unidades)} un.` : null].filter(Boolean);
  return partes.join(" · ") || "Produto não identificado";
}
/* Dados para conferir com o UpSeller: cliente · data/hora · valor (só na tela, não vão para o PDF) */
const MESES = { janeiro: 1, fevereiro: 2, marco: 3, março: 3, abril: 4, maio: 5, junho: 6, julho: 7, agosto: 8, setembro: 9, outubro: 10, novembro: 11, dezembro: 12 };
function fmtData(t) {
  // aceita 2026-12-15 02:47 (UpSeller/Shopee), 16/12/2026 09:15 (TikTok) e "16 de dezembro de 2026 10:20 hs." (Mercado Livre)
  const txt = String(t || "").trim(), p2 = (n) => String(n).padStart(2, "0");
  let m = txt.match(/(\d{4})-(\d{2})-(\d{2})(?:[T ](\d{2}):(\d{2}))?/);
  if (m) return `${m[3]}/${m[2]}/${m[1]}${m[4] ? ` ${m[4]}:${m[5]}` : ""}`;
  m = txt.match(/(\d{1,2})\/(\d{1,2})\/(\d{4})(?:\D+(\d{1,2}):(\d{2}))?/);
  if (m) return `${p2(m[1])}/${p2(m[2])}/${m[3]}${m[4] ? ` ${p2(m[4])}:${m[5]}` : ""}`;
  m = txt.toLowerCase().match(/(\d{1,2}) de ([a-zç]+) de (\d{4})(?:\D+(\d{1,2}):(\d{2}))?/);
  if (m && MESES[m[2]]) return `${p2(m[1])}/${p2(MESES[m[2]])}/${m[3]}${m[4] ? ` ${p2(m[4])}:${m[5]}` : ""}`;
  return txt;
}
function fmtValor(v) {
  let t = String(v ?? "").replace(/[^\d.,-]/g, "");
  if (!t) return "";
  if (t.includes(",")) t = t.replace(/\./g, "").replace(",", ".");
  const n = parseFloat(t);
  return isNaN(n) ? String(v) : n.toLocaleString("pt-BR", { style: "currency", currency: "BRL" });
}
/* Cliente que voltou a comprar: nome em verde + selo "🔁 2ª compra · Shopee" (passando o mouse: compras anteriores) */
function nomeCliente(i) {
  const r = i.recompra;
  if (!r) return `👤 ${esc(i.cliente)}`;
  const ant = r.anteriores.map((a) => `• Pedido ${a.pedido}${a.data ? " · " + fmtData(a.data) : ""}${a.lote ? " · lote " + a.lote : ""}`).join("\n");
  const ct = r.contato, linhasCt = ct ? [ct.whatsapp && `WhatsApp: ${ct.whatsapp}`, ct.instagram && `Instagram: ${ct.instagram}`, ct.email && `E-mail: ${ct.email}`, ct.obs && `Obs.: ${ct.obs}`].filter(Boolean) : [];
  const dica = `Já comprou ${r.vez - 1} ${r.vez - 1 === 1 ? "vez" : "vezes"} antes na ${r.plataforma}:\n${ant}${linhasCt.length ? `\n\n📇 Contato que o cliente passou:\n${linhasCt.join("\n")}` : ""}`;
  return `<span class="cliente-volta" title="${esc(dica)}">👤 ${esc(i.cliente)} <b class="selo-volta">🔁 ${r.vez}ª compra · ${esc(r.plataforma)}${linhasCt.length ? " · 📇" : ""}</b></span>`;
}
function avisoRecompras(itens) {
  const vistos = new Set(), voltas = [];
  itens.forEach((i) => { if (i.recompra && !vistos.has(i.cliente + i.canal)) { vistos.add(i.cliente + i.canal); voltas.push(i); } });
  if (voltas.length) aviso(`🔁 ${voltas.length === 1 ? "1 cliente comprou" : voltas.length + " clientes compraram"} de novo: ${voltas.map((i) => `${i.cliente} (${i.recompra.vez}ª compra · ${i.recompra.plataforma})`).join(", ")}`, false, 12000);
}
function fraseConferencia(i) {
  const partes = [];
  if (i.canal) partes.push(seloCanal(i.canal));
  if (i.cliente) partes.push(nomeCliente(i));
  if (i.data_pedido) partes.push(`🕒 ${esc(fmtData(i.data_pedido))}`);
  if (i.valor) partes.push(`💲 ${esc(fmtValor(i.valor))}`);
  return partes.length ? `<div class="conferencia">${partes.join('<span class="sep">·</span>')}</div>` : "";
}
function fraseKits(i) { return i.kits > 1 ? `${i.kits} kits de ${fmt(i.unidades_kit)}` : ""; }

/* ------------------------------------------------------------------ navegação */
const ETAPAS = ["importar", "artes", "conferir", "gerar"];
/* Molde novo ou alterado: o lote aberto é analisado de novo (folha, PLT, pendências) ao voltar para ele */
async function recarregarLoteSePreciso() {
  if (!S.loteDesatualizado || !S.lote) return;
  S.loteDesatualizado = false;
  const l = await tenta(() => api(`/api/lotes/${S.lote.id}`));
  if (l) setLote(l);
}
function abrirAba(nome) {
  if (["artes", "conferir", "gerar"].includes(nome) && S.loteDesatualizado && S.lote) {
    recarregarLoteSePreciso().then(() => abrirAba(nome));
    return;
  }
  $$("nav button").forEach((b) => b.classList.toggle("ativo", b.dataset.aba === nome));
  $$(".aba").forEach((a) => a.classList.toggle("ativa", a.id === "aba-" + nome));
  $("#menu-lista").hidden = true;
  window.scrollTo({ top: 0 });
  if (nome === "artes") renderArtes();
  if (nome === "conferir") renderConferir();
  if (nome === "gerar") renderGerar();
  if (nome === "gabaritos") carregarGabaritos();
  if (nome === "skus") carregarSkus();
  if (nome === "registro") carregarRegistro();
  if (nome === "validados") carregarValidados();
  if (nome === "clientes") carregarClientes();
  if (nome === "importar") carregarLotes();
}
$$("nav button, #menu-lista button[data-aba]").forEach((b) => b.addEventListener("click", () => {
  if (b.dataset.aba !== "importar" && ETAPAS.includes(b.dataset.aba) && !S.lote) { aviso("Primeiro importe a planilha ou abra um lote."); return abrirAba("importar"); }
  abrirAba(b.dataset.aba);
}));
$$("[data-ir]").forEach((b) => b.addEventListener("click", () => abrirAba(b.dataset.ir)));
$("#ir-inicio").addEventListener("click", (e) => { e.preventDefault(); abrirAba("importar"); });
$("#btn-menu").addEventListener("click", (e) => { e.stopPropagation(); $("#menu-lista").hidden = !$("#menu-lista").hidden; });
document.addEventListener("click", (e) => { if (!e.target.closest(".menu")) $("#menu-lista").hidden = true; });

function atualizarPassos() {
  const l = S.lote, it = l ? l.itens : [];
  const feito = {
    importar: !!l,
    artes: !!l && it.length > 0 && it.every((i) => (i.arte || {}).status === "confirmada"),
    conferir: !!l && it.length > 0 && it.every((i) => i.pronto),
    gerar: !!l && (l.geracoes || []).length > 0,
  };
  $$("nav button").forEach((b) => b.classList.toggle("feito", !!feito[b.dataset.aba]));
}
function setLote(l) {
  if (l && l.concluido_em) l = null;      // lote concluído não fica como lote atual
  if ((l && l.id) !== (S.lote && S.lote.id)) fecharModos();
  S.lote = l;
  if (l) localStorage.setItem("grafizza_lote", l.id); else localStorage.removeItem("grafizza_lote");
  $("#lote-atual").title = l ? `${l.nome} · ${l.resumo.prontos} de ${l.resumo.itens} prontos` : "";
  $("#lote-atual").innerHTML = l ? `<b>${esc(l.nome)}</b><small>${l.resumo.prontos} de ${l.resumo.itens} prontos</small>` : "";
  atualizarPassos();
  const aba = $(".aba.ativa").id.replace("aba-", "");
  if (aba === "artes") renderArtes(); else if (aba === "conferir") renderConferir(); else if (aba === "gerar") renderGerar();
}

/* ------------------------------------------------------------------ 1. pedidos */
/* Uma ou várias planilhas (UpSeller, Shopee, TikTok Shop, Mercado Livre) viram UM lote. */
const zona = $("#soltar-import");
zona.addEventListener("dragover", (e) => { e.preventDefault(); zona.classList.add("sobre"); });
zona.addEventListener("dragleave", () => zona.classList.remove("sobre"));
zona.addEventListener("drop", (e) => { e.preventDefault(); zona.classList.remove("sobre"); adicionarPlanilhas([...e.dataTransfer.files]); });
$("#arq-import").addEventListener("change", (e) => { adicionarPlanilhas([...e.target.files]); e.target.value = ""; });

S.previas = [];
async function adicionarPlanilhas(arquivos) {
  for (const arq of arquivos) {
    if (!/\.(xlsx|xlsm|csv|txt)$/i.test(arq.name)) { aviso(`${arq.name}: use planilhas .xlsx ou .csv.`, true); continue; }
    const fd = new FormData(); fd.append("arquivo", arq);
    let erro = null;
    const p = await api("/api/importar/previa", { method: "POST", body: fd }).catch((e) => { erro = e.message; return null; });
    if (!p) { S.previas.push({ erro: erro || "não consegui abrir o arquivo", nome_arquivo: arq.name, leitura: { faltando: [], total: 0 } }); aviso(`⚠ Não consegui ler ${arq.name}.`, true); continue; }
    if (p) { S.previas.push(Object.assign(p, { leitura: null })); aviso(`✓ Planilha recebida: ${arq.name}${p.canal ? ` · ${p.canal}` : ""}`, false, 6000); }
  }
  renderPrevias();
}
async function recarregarPrevia(i, linhaCab) {
  const p = S.previas[i], fd = new FormData();
  fd.append("token", p.token); fd.append("nome_arquivo", p.nome_arquivo); fd.append("linha_cabecalho", linhaCab);
  const novo = await tenta(() => api("/api/importar/previa", { method: "POST", body: fd }));
  if (novo) { S.previas[i] = Object.assign(novo, { leitura: null }); renderPrevias(); }
}
function lerMapeamento(i) {
  const m = {}; $$(`.bloco-previa[data-i="${i}"] select[data-campo]`).forEach((s) => (m[s.dataset.campo] = s.value)); return m;
}
function renderPrevias() {
  const el = $("#previa-import");
  if (!S.previas.length) { el.innerHTML = ""; return; }
  el.innerHTML = `<div class="resultado-import">
    ${S.previas.map((p, i) => {
      if (p.erro) return `<div class="bloco-previa" data-i="${i}"><div class="bloco-topo"><h3>📄 ${esc(p.nome_arquivo)}</h3>
          <button class="link" data-remover-planilha>tirar</button></div>
        ${alertaPlanilha("Não consegui ler esta planilha.", "", `<p class="dica">Motivo: ${esc(p.erro)}. Ela pode estar com senha, corrompida ou não ser .xlsx/.csv: abra no Excel, salve como .xlsx e tente de novo.</p>`)}</div>`;
      const opc = (campo) => `<select data-campo="${campo}"><option value="">— não usar —</option>${p.cabecalhos.map((c) =>
        `<option ${p.mapeamento[campo] === c ? "selected" : ""}>${esc(c)}</option>`).join("")}</select>`;
      return `<div class="bloco-previa" data-i="${i}">
        <div class="bloco-topo"><h3>📄 ${esc(p.nome_arquivo)} ${p.canal ? seloCanal(p.canal) : ""}</h3>
          <button class="link" data-remover-planilha>tirar</button></div>
        <div class="leitura"></div>
        <details class="det-colunas" ${Object.keys(p.mapeamento).length < 2 ? "open" : ""}><summary class="dica">As informações saíram erradas? Ajustar colunas desta planilha</summary>
          <div class="campos" style="margin-top:10px">
            ${Object.entries(p.campos).map(([k, v]) => `<label>${esc(v)}${["pedido", "quantidade"].includes(k) ? " *" : ""} ${opc(k)}</label>`).join("")}
            <label>Linha do cabeçalho <input type="number" class="linha-cab" min="1" value="${p.linha_cabecalho}"></label>
          </div>
          <p class="dica">O Grafizza lembra dessas escolhas para as próximas planilhas deste tipo.</p>
          <details class="todas-colunas"><summary class="dica">Ver todas as colunas da planilha (${p.cabecalhos.length}) e o que veio no 1º pedido</summary>
            <div class="lista-colunas"></div></details>
        </details>
      </div>`;
    }).join("")}
    <p class="dica">Tem pedidos de outro canal? <b>Arraste mais uma planilha</b> na área acima: tudo vira um lote só, e pedidos repetidos entram uma vez.</p>
    <div class="campos" style="margin-top:6px"><label>Nome do lote <span class="linha nome-lote-linha"><input type="text" id="nome-lote" value="${esc(S.nomeLote || "")}" placeholder="ex.: 21/12 · Shopee · 4×4 Redondo"><button type="button" class="mini" id="btn-usar-sugestao" title="Coloca no campo o nome sugerido">Usar sugestão</button></span></label></div>
    <div class="linha" style="margin-top:14px"><button class="primario grande" id="btn-importar">Importar</button>
      <button class="link" id="btn-cancelar-import">cancelar</button></div>
  </div>`;
  S.previas.forEach((p, i) => {
    const bloco = $(`.bloco-previa[data-i="${i}"]`);
    if (p.erro) { $("[data-remover-planilha]", bloco).addEventListener("click", () => { S.previas.splice(i, 1); renderPrevias(); }); return; }
    $$("select[data-campo]", bloco).forEach((sel) => sel.addEventListener("change", () => atualizarLeitura(i)));
    $(".linha-cab", bloco).addEventListener("change", (e) => recarregarPrevia(i, e.target.value));
    $("[data-remover-planilha]", bloco).addEventListener("click", () => { S.previas.splice(i, 1); renderPrevias(); });
    atualizarLeitura(i);
  });
  $("#nome-lote").addEventListener("input", (e) => { S.nomeLote = e.target.value; });
  $("#btn-usar-sugestao").addEventListener("click", () => { const c = $("#nome-lote"); c.value = S.nomeLote = nomeSugerido(); c.focus(); });
  $("#btn-cancelar-import").addEventListener("click", () => { S.previas = []; S.nomeLote = ""; renderPrevias(); });
  $("#btn-importar").addEventListener("click", async () => {
    const arquivos = S.previas.map((p, i) => p.erro ? null : ({ token: p.token, nome_arquivo: p.nome_arquivo, canal: p.canal || "", ignorar: [...(p.fora || [])],
      mapeamento: lerMapeamento(i), linha_cabecalho: +$(`.bloco-previa[data-i="${i}"] .linha-cab`).value })).filter(Boolean);
    const l = await tenta(() => api("/api/importar/confirmar", { method: "POST", json: { arquivos, nome: $("#nome-lote").value } }));
    if (!l) return;
    const rep = (l.repetidos_ignorados || []).length;
    aviso(`✓ Pronto! ${plural(l.itens.length, "pedido importado", "pedidos importados")}${rep ? ` · ${rep} repetido(s) entre as planilhas, importado(s) uma vez só` : ""}.`);
    S.previas = []; S.nomeLote = ""; renderPrevias(); setLote(l); abrirAba("artes");
    avisoRecompras(l.itens || []);
  });
}
/* Nome do lote sugerido sozinho: "21/12 · Shopee · 4×4 Redondo" (pode trocar; o que for digitado vale) */
function nomeSugerido() {
  const curto = { "Mercado Livre": "ML", "TikTok Shop": "TikTok" };
  const canais = [...new Set(S.previas.filter((p) => !p.erro && p.leitura && p.leitura.total).map((p) => curto[p.canal] || p.canal).filter(Boolean))];
  const itens = S.previas.flatMap((p) => (p.leitura && p.leitura.itens) || []);
  const medida = (mm) => String(mm / 10).replace(".", ",");
  const tams = [...new Set(itens.filter((x) => x.tamanho_mm).map((x) => `${medida(x.tamanho_mm)}×${medida(x.tamanho_mm)}`))];
  const forms = [...new Set(itens.filter((x) => x.formato).map((x) => x.formato[0].toUpperCase() + x.formato.slice(1)))];
  const oque = !tams.length ? "" : tams.length === 1 ? `${tams[0]}${forms.length === 1 ? ` ${forms[0]}` : ""}`
    : tams.length <= 3 ? `${tams.slice(0, -1).join(", ")} e ${tams[tams.length - 1]}` : "vários tamanhos";
  const d = new Date(), dia = `${String(d.getDate()).padStart(2, "0")}/${String(d.getMonth() + 1).padStart(2, "0")}`;
  let nome = [dia, canais.join(" + "), oque].filter(Boolean).join(" · ");
  // já existe um lote com esse nome? (ex.: segundo lote do dia) -> (2), (3)...
  const usados = new Set((LOTES.lista || []).map((l) => l.nome));
  if (usados.has(nome)) { let k = 2; while (usados.has(`${nome} (${k})`)) k++; nome = `${nome} (${k})`; }
  return nome;
}
/* A sugestão aparece clarinha dentro do campo (vazio); "Usar sugestão" coloca ela no campo */
function sugerirNomeLote() {
  const campo = $("#nome-lote"); if (!campo) return;
  campo.placeholder = nomeSugerido();
}
function listarColunas(i) {
  const p = S.previas[i], el = $(`.bloco-previa[data-i="${i}"] .lista-colunas`); if (!p || !el) return;
  const m = lerMapeamento(i), usoDe = {};
  Object.entries(m).forEach(([campo, col]) => { if (col) usoDe[col] = p.campos[campo].replace(" (opcional)", ""); });
  const l0 = p.linhas[0] || [];
  el.innerHTML = `<table class="tabela-colunas"><tr><th>Coluna da planilha</th><th>1º pedido</th><th>Usada como</th></tr>
    ${p.cabecalhos.map((c, k) => `<tr class="${usoDe[c] ? "usada" : ""} ${String(l0[k] ?? "").trim() ? "" : "vazia"}"><td>${esc(c)}</td>
      <td>${String(l0[k] ?? "").trim() ? esc(l0[k]) : "<small>vazio</small>"}</td><td>${usoDe[c] ? `<span class="st info">${esc(usoDe[c])}</span>` : ""}</td></tr>`).join("")}</table>`;
}
/* Planilha vazia ou com erro: alerta com a dica de como exportar de novo, conforme o canal */
function dicaExportar(canal) {
  const c = String(canal || "").toLowerCase();
  const geral = [`Confira o <b>período</b>: ele precisa incluir a <b>data da compra</b> (às vezes o número do pedido tem outra data). Na dúvida, exporte os <b>últimos 7 dias</b>: pedidos repetidos entram uma vez só.`,
    `Confira se nenhum <b>filtro de status</b> ficou ligado na hora de exportar (ex.: só "em aberto"): pedidos com nota ou etiqueta já feitas podem ficar de fora.`];
  const por = c.includes("upseller") ? [`No <b>UpSeller</b>: em Pedidos, escolha o status certo (ex.: "Para imprimir" / "Processados") ou "Todos", ajuste o período e use <b>Exportar</b>.`]
    : c.includes("shopee") ? [`Na <b>Shopee</b>: os pedidos com etiqueta já impressa não saem no "Exportar" da aba <b>A Enviar</b>. Use a aba <b>Todos</b> → Exportar.`]
    : c.includes("tiktok") ? [`No <b>TikTok Shop</b>: em Pedidos, use <b>Exportar</b> com "Todos os pedidos" no período. A 2ª linha de descrição das colunas é normal.`]
    : c.includes("mercado") ? [`No <b>Mercado Livre</b>: em Vendas, ajuste o período e confira os filtros (ex.: "Para enviar" esconde as que já têm etiqueta) antes de <b>Baixar o relatório</b> (Excel).`]
    : [];
  return `<ul class="lista-ok dica-exportar">${[...por, ...geral].map((t) => `<li>💡 ${t}</li>`).join("")}</ul>`;
}
function alertaPlanilha(titulo, canal, extra = "") {
  return `<div class="alerta-planilha"><p class="st atencao">⚠ ${titulo}</p>${extra}<p class="dica"><b>Exporte de novo</b> e arraste a planilha nova:</p>${dicaExportar(canal)}</div>`;
}
async function atualizarLeitura(i) {
  const p = S.previas[i], bloco = $(`.bloco-previa[data-i="${i}"]`); if (!p || !bloco) return;
  listarColunas(i);
  const r = await tenta(() => api("/api/importar/interpretar", { method: "POST", json: { token: p.token, canal: p.canal || "", mapeamento: lerMapeamento(i), linha_cabecalho: +$(".linha-cab", bloco).value } }));
  const el = $(".leitura", bloco); if (!r || !el) return;
  if (!p.foraIniciado) {           // só na primeira leitura: depois vale o que o operador marcar
    p.foraIniciado = true;
    const ja = new Set((r.itens || []).filter((x) => x.ja_importado).map((x) => x.pedido));
    p.fora = new Set([...(p.fora || []), ...ja]);
    if (ja.size) aviso(`⏭ ${ja.size === 1 ? "1 pedido já importado antes veio desmarcado" : ja.size + " pedidos já importados antes vieram desmarcados"} (${p.nome_arquivo}). Se quiser importar de novo, é só marcar.`, false, 9000);
  }
  p.leitura = r;
  if (r.faltando.length) {
    el.innerHTML = alertaPlanilha(`Não encontrei a coluna de ${r.faltando.map(esc).join(" e ")}. Escolha abaixo em "Ajustar colunas" ou confira se é a planilha certa.`, p.canal);
    $(".det-colunas", bloco).open = true;
  } else {
    const st = (x) => !x.kits ? `<span class="st erro">⚠ quantidade não encontrada</span>`
      : x.regra_status === "desconhecida" || !x.unidades ? `<span class="st atencao">⚠ confirmar depois</span>`
      : !x.formato ? `<span class="st atencao">escolher formato depois</span>` : `<span class="st ok">✓ entendido</span>`;
    const algumSemKit = r.itens.some((x) => !x.kits);
    if (algumSemKit) $(".det-colunas", bloco).open = true;
    const pul = (r.pulados || []).length ? `<p class="dica">⏭ ${plural(r.pulados.length, "pedido cancelado ou não pago ficou", "pedidos cancelados ou não pagos ficaram")} de fora: ${r.pulados.map((x) => `${esc(x.pedido)} (${esc(x.status)})`).join(", ")}</p>` : "";
    if (!r.total && !(p.linhas || []).length) {
      el.innerHTML = alertaPlanilha("Esta planilha veio vazia: só tem a linha dos títulos, nenhum pedido.", p.canal);
    } else if (!r.total && (r.pulados || []).length) {
      el.innerHTML = alertaPlanilha(`Todos os pedidos desta planilha estão cancelados ou não pagos: nada para produzir.`, p.canal, pul);
    } else if (!r.total) {
      el.innerHTML = alertaPlanilha("Li a planilha, mas não achei nenhum pedido nas linhas.", p.canal,
        `<p class="dica">Se ela tem pedidos, confira em "Ajustar colunas" a coluna do <b>pedido</b> e a da <b>quantidade</b>, e a <b>linha do cabeçalho</b>.</p>`);
      $(".det-colunas", bloco).open = true;
    } else el.innerHTML = pul + `<div class="linha sel-pedidos"><p class="dica">${plural(r.total, "pedido", "pedidos")} nesta planilha. Desmarque os que não quer importar:</p>
        <button type="button" class="link" data-sel-todos>marcar todos</button><button type="button" class="link" data-sel-nenhum>desmarcar todos</button></div>
      ${r.itens.map((x) => `<div class="leitura-cartao ${(p.fora || new Set()).has(x.pedido) ? "fora" : ""}"><label class="sel-pedido" title="Importar este pedido?"><input type="checkbox" data-sel-pedido="${esc(x.pedido)}" ${(p.fora || new Set()).has(x.pedido) ? "" : "checked"}></label><div style="flex:1"><div class="pedido">Pedido ${esc(x.pedido)}</div>
        <div class="frase">${esc(fraseProduto(x))} <small>${esc(fraseKits(x))}</small></div>
        ${fraseConferencia(x)}
        ${x.ja_importado ? `<span class="st ja-importado">⏭ Já importado${x.ja_importado.criado ? " em " + esc(new Date(x.ja_importado.criado).toLocaleDateString("pt-BR")) : ""}${x.ja_importado.lote ? " · lote " + esc(x.ja_importado.lote) : ""}</span>` : ""}
        ${!x.kits ? `<small>Na coluna de quantidade veio: “${esc(x.quantidade_texto || "vazio")}”. Escolha abaixo a coluna certa.</small>` : ""}</div>${st(x)}</div>`).join("")}
      ${r.total > r.itens.length ? `<p class="dica">… e mais ${r.total - r.itens.length}.</p>` : ""}
      ${algumSemKit ? `<p class="st erro">Confira em “Ajustar colunas” qual coluna tem a quantidade comprada.</p>` : ""}`;
  }
  // caixinhas: o pedido desmarcado não entra no lote (todas as linhas dele)
  $$("[data-sel-pedido]", el).forEach((c) => c.addEventListener("change", () => {
    p.fora = p.fora || new Set();
    if (c.checked) p.fora.delete(c.dataset.selPedido); else p.fora.add(c.dataset.selPedido);
    $$(`[data-sel-pedido="${CSS.escape(c.dataset.selPedido)}"]`, el).forEach((o) => { o.checked = c.checked; o.closest(".leitura-cartao").classList.toggle("fora", !c.checked); });
    atualizarBotaoImportar();
  }));
  const todos = (marcar) => { p.fora = marcar ? new Set() : new Set((p.leitura.itens || []).map((x) => x.pedido)); atualizarLeitura(i); };
  const bt = $("[data-sel-todos]", el), bn = $("[data-sel-nenhum]", el);
  if (bt) bt.addEventListener("click", () => todos(true));
  if (bn) bn.addEventListener("click", () => todos(false));
  atualizarBotaoImportar();
}
function itensImportados(q) {
  if (!q.leitura) return 0;
  const fora = q.fora || new Set();
  return q.leitura.total - (q.leitura.itens || []).filter((x) => fora.has(x.pedido)).length;
}
function atualizarBotaoImportar() {
  const prontas = S.previas.every((q) => q.erro || (q.leitura && !q.leitura.faltando.length));
  const total = S.previas.reduce((t, q) => t + itensImportados(q), 0);
  const fora = S.previas.reduce((t, q) => t + (q.leitura ? q.leitura.total - itensImportados(q) : 0), 0);
  const btn = $("#btn-importar"); if (!btn) return;
  btn.disabled = !prontas || !total;
  btn.textContent = `Importar ${plural(total, "pedido", "pedidos")}${S.previas.length > 1 ? ` de ${S.previas.length} planilhas` : ""}${fora ? ` (${fora} de fora)` : ""}`;
  sugerirNomeLote();
}
/* Próximos passos (lembretes na tela inicial) */
const PASSOS = { itens: [] };
async function carregarPassos() {
  const r = await tenta(() => api("/api/proximos-passos"));
  if (r) { PASSOS.itens = r; renderPassos(); }
}
function renderPassos() {
  const ver = $("#passos-ver-feitos").checked;
  const faltam = PASSOS.itens.filter((i) => !i.feito).length;
  const lista = PASSOS.itens.filter((i) => ver || !i.feito);
  $("#lista-passos").innerHTML = lista.length ? lista.map((i) => `<li class="${i.feito ? "feito" : ""}"><label><input type="checkbox" data-passo="${esc(i.id)}" ${i.feito ? "checked" : ""}> <span>${esc(i.texto)}</span></label>
      <button class="mini" data-apagar-passo="${esc(i.id)}" title="Apagar lembrete">✕</button></li>`).join("")
    : `<li class="dica">Nada pendente. 🎉</li>`;
  $(".passos-cartao h2").textContent = `📌 Próximos passos${faltam ? ` (${faltam})` : ""}`;
  $$("#lista-passos [data-passo]").forEach((c) => c.addEventListener("change", () => {
    const it = PASSOS.itens.find((x) => x.id === c.dataset.passo); it.feito = c.checked; it.feito_em = null; salvarPassos();
  }));
  $$("#lista-passos [data-apagar-passo]").forEach((b) => b.addEventListener("click", async () => {
    const k = PASSOS.itens.findIndex((x) => x.id === b.dataset.apagarPasso); if (k < 0) return;
    const item = PASSOS.itens[k];
    if (!(await confirmar("Apagar este lembrete?", `<b>${esc(item.texto)}</b>`))) return;
    PASSOS.itens.splice(k, 1); salvarPassos();
    avisoDesfazer("Lembrete apagado.", () => { PASSOS.itens.splice(Math.min(k, PASSOS.itens.length), 0, item); salvarPassos(); });
  }));
}
async function salvarPassos() {
  const r = await tenta(() => api("/api/proximos-passos", { method: "PUT", json: PASSOS.itens }));
  if (r) { PASSOS.itens = r; renderPassos(); }
}
$("#passos-ver-feitos").addEventListener("change", renderPassos);
const novoPasso = () => { const t = $("#passo-novo").value.trim(); if (!t) return; PASSOS.itens.push({ texto: t, feito: false }); $("#passo-novo").value = ""; salvarPassos(); };
$("#btn-passo-novo").addEventListener("click", novoPasso);
$("#passo-novo").addEventListener("keydown", (e) => { if (e.key === "Enter") novoPasso(); });

/* Lista de lotes: filtro por período (pela data de criação) e lotes concluídos guardados à parte */
const LOTES = { lista: [], per: localStorage.getItem("grafizza_lotes_periodo") || "tudo" };
async function carregarLotes() {
  carregarPassos();
  const ls = await tenta(() => api("/api/lotes")); if (!ls) return;
  LOTES.lista = ls; renderLotes();
}
function noPeriodo(l) {
  const d = (l.criado || "").slice(0, 10), hoje = diaISO(new Date());
  const antes = (n) => { const x = new Date(); x.setDate(x.getDate() - n); return diaISO(x); };
  if (LOTES.per === "hoje") return d === hoje;
  if (LOTES.per === "ontem") return d === antes(1);
  if (LOTES.per === "7") return d >= antes(6);
  if (LOTES.per === "30") return d >= antes(29);
  if (LOTES.per === "custom") return (!$("#lotes-de").value || d >= $("#lotes-de").value) && (!$("#lotes-ate").value || d <= $("#lotes-ate").value);
  return true;
}
function cartaoLote(l) {
  const pct = l.itens ? Math.round((100 * (l.prontos || 0)) / l.itens) : 0;
  const quando = new Date(l.criado).toLocaleDateString("pt-BR");
  if (l.concluido_em) return `<div class="lote-item concluido" data-id="${l.id}">
      <div class="nome">${esc(l.nome)}</div>
      <small>${plural(l.itens, "pedido", "pedidos")}${l.geracoes ? ` · impresso ${l.geracoes}×` : ""} · concluído em ${esc(new Date(l.concluido_em).toLocaleDateString("pt-BR"))}</small>
      <div class="linha"><button class="mini" data-abrir-lote>Abrir</button><button class="mini" data-reabrir="${l.id}">↩ Reabrir</button><button class="mini" data-excluir="${l.id}">Excluir</button></div></div>`;
  return `<div class="lote-item" data-id="${l.id}">
      <div class="nome">${esc(l.nome)}</div>
      <small>${plural(l.itens, "pedido", "pedidos")} · ${l.prontos ?? "?"} prontos${l.geracoes ? ` · já impresso ${l.geracoes}×` : ""} · criado em ${esc(quando)}</small>
      <div class="progresso-mini"><div style="width:${pct}%"></div></div>
      <div class="linha"><button class="mini primario" data-abrir-lote>Abrir</button><button class="mini concluir" data-concluir="${l.id}" title="Já imprimiu e cortou: tira da lista (continua guardado em Concluídos)">✓ Concluído</button><button class="mini" data-excluir="${l.id}">Excluir</button></div></div>`;
}
function renderLotes() {
  $$(".filtro-lotes [data-per]").forEach((b) => b.classList.toggle("ativo", b.dataset.per === LOTES.per));
  $(".filtro-datas").hidden = LOTES.per !== "custom";
  const vis = LOTES.lista.filter(noPeriodo);
  const abertos = vis.filter((l) => !l.concluido_em), feitos = vis.filter((l) => l.concluido_em);
  const nomePer = { hoje: "hoje", ontem: "ontem", 7: "nos últimos 7 dias", 30: "nos últimos 30 dias", custom: "nesse período", tudo: "" }[LOTES.per];
  $("#lista-lotes").innerHTML = abertos.length ? abertos.map(cartaoLote).join("")
    : LOTES.lista.length ? `<div class="vazio">Nenhum lote em andamento ${nomePer}.</div>`
      : `<div class="vazio">Nenhum lote ainda.<br>Importe a planilha ao lado para começar.</div>`;
  $("#lotes-concluidos-caixa").hidden = !feitos.length;
  $("#n-concluidos").textContent = `(${feitos.length})`;
  $("#lista-concluidos").innerHTML = feitos.map(cartaoLote).join("");
  $$("#lista-lotes .lote-item, #lista-concluidos .lote-item").forEach((d) => d.addEventListener("click", async (e) => {
    const t = e.target.closest("button"); if (!t) return;
    if (t.dataset.excluir) {
      const est = await tenta(() => api("/api/senha-apagar")); if (!est) return;
      const nome = (LOTES.lista.find((x) => x.id === t.dataset.excluir) || {}).nome || "";
      const senha = await pedirSenha(`O lote <b>${esc(nome)}</b> será excluído. Os PDFs já gerados continuam na pasta e o registro de produção não muda.${est.definida ? " Digite a senha para confirmar." : ""}`, !est.definida, "Excluir lote");
      if (senha === null) return;
      const r = await tenta(() => api(`/api/lotes/${t.dataset.excluir}`, { method: "DELETE", json: { senha } }));
      if (!r) return;
      if (S.lote && S.lote.id === t.dataset.excluir) setLote(null);
      aviso("Lote excluído."); carregarLotes();
      return;
    }
    if (t.dataset.concluir || t.dataset.reabrir) {
      const ls = await tenta(() => api(`/api/lotes/${t.dataset.concluir || t.dataset.reabrir}/concluir`, { method: "POST", json: { concluido: !!t.dataset.concluir } }));
      if (ls && t.dataset.concluir && S.lote && S.lote.id === t.dataset.concluir) setLote(null);
      if (ls) { LOTES.lista = ls; renderLotes(); aviso(t.dataset.concluir ? "✓ Lote concluído. Ele fica guardado em Concluídos." : "Lote de volta para a lista."); }
      return;
    }
    if (!("abrirLote" in t.dataset)) return;
    const l = await tenta(() => api(`/api/lotes/${d.dataset.id}`)); if (!l) return;
    setLote(l);
    const faltaArte = l.itens.some((i) => (i.arte || {}).status !== "confirmada");
    abrirAba(faltaArte ? "artes" : l.concluido_em ? "gerar" : "conferir");
  }));
}
$$(".filtro-lotes [data-per]").forEach((b) => b.addEventListener("click", () => {
  LOTES.per = b.dataset.per; localStorage.setItem("grafizza_lotes_periodo", LOTES.per); renderLotes();
}));
["#lotes-de", "#lotes-ate"].forEach((x) => {
  $(x).addEventListener("change", renderLotes);
  $(x).addEventListener("click", (e) => { try { e.target.showPicker(); } catch { /* navegador sem showPicker */ } });
});

/* ------------------------------------------------------------------ 2. artes */
function statusArte(a) {
  const st = (a && a.status) || "ausente";
  return { confirmada: `<span class="st ok">✓ Arte pronta</span>`, sugerida: `<span class="st atencao">Confirme a arte</span>`,
    ambigua: `<span class="st atencao">Escolha a arte certa</span>`, ausente: `<span class="st erro">Falta a arte</span>` }[st];
}
function filtros(el, atual, opcoes, aoMudar) {
  // só mostra os filtros quando há pedidos dos dois tipos; senão eles não mudam nada
  const temMistura = opcoes.slice(1).every(([, , n]) => n > 0);
  el.hidden = !temMistura;
  if (!temMistura && atual !== "todos") { aoMudar("todos"); return; }
  el.innerHTML = opcoes.map(([v, t]) => `<button data-v="${v}" class="${v === atual ? "ativo" : ""}">${t}</button>`).join("");
  $$("button", el).forEach((b) => b.addEventListener("click", () => aoMudar(b.dataset.v)));
}
function renderArtes() {
  const el = $("#tabela-artes"); if (!S.lote) { el.innerHTML = ""; return; }
  if (S.lote.pasta_artes && !$("#pasta-artes").value) $("#pasta-artes").value = S.lote.pasta_artes;
  const todos = S.lote.itens, falta = todos.filter((i) => (i.arte || {}).status !== "confirmada");
  $("#artes-resumo").textContent = falta.length ? `Faltam ${plural(falta.length, "arte", "artes")} de ${todos.length} pedidos.` : (todos.length === 1 ? "A arte está pronta. 🎉" : `Todas as ${todos.length} artes estão prontas. 🎉`);
  filtros($("#filtro-artes"), S.filtroArtes, [["todos", `Todos (${todos.length})`, todos.length], ["falta", `Faltando arte (${falta.length})`, falta.length], ["prontos", `Com arte (${todos.length - falta.length})`, todos.length - falta.length]], (v) => { S.filtroArtes = v; renderArtes(); });
  const itens = todos.filter((i) => S.filtroArtes === "todos" || (S.filtroArtes === "falta") === ((i.arte || {}).status !== "confirmada"));
  el.innerHTML = itens.length ? itens.map((i) => {
    const a = i.arte || {};
    const cands = (a.candidatos || []).filter((c) => c !== a.caminho);
    return `<div class="pedido-cartao ${S.linhaAtiva === i.id ? "ativa" : ""}" data-id="${i.id}" title="Clique e aperte Ctrl+V para colar a arte">
      <input type="checkbox" class="sel" title="Selecionar para usar a mesma arte" ${S.selecionados.has(i.id) ? "checked" : ""}>
      ${a.caminho ? `<div class="miniatura"><img src="${imgUrl(a.caminho)}" alt="arte"></div>`
        : `<div class="miniatura vazia"><div><b>Cole a arte aqui</b>clique e aperte Ctrl+V<br>ou arraste a imagem</div></div>`}
      <div class="pedido-num">Pedido ${esc(i.pedido)}</div>
      <div class="frase">${esc(fraseProduto(i))}${i.itens_no_pedido > 1 ? ` <small>· 1 de ${i.itens_no_pedido} itens do pedido</small>` : ""}</div>
      ${fraseConferencia(i)}
      ${escolhaFormato(i)}
      <div>${statusArte(a)}</div>
      ${a.status === "sugerida" ? `<button class="primario" data-confirmar="${esc(a.caminho)}">✓ Sim, é esta a arte</button>
        ${cands.length ? `<button class="link" data-outras>não é esta — ver outras</button>` : ""}` : ""}
      ${cands.length && a.status !== "confirmada" ? `<div class="cands-caixa" ${a.status === "sugerida" ? "hidden" : ""}><div class="dica">Clique na arte certa:</div>
        <div class="cands">${cands.map((c) => `<figure data-escolher="${esc(c)}" title="${esc(nomeArq(c))}"><img src="${imgUrl(c, 160)}"></figure>`).join("")}</div></div>` : ""}
      <div class="acoes">
        <button class="mini" data-colar>📋 Colar</button>
        <label><input type="file" accept=".png,.jpg,.jpeg" hidden class="trocar"><button class="mini" type="button" onclick="this.previousElementSibling.click()">${a.caminho ? "Trocar" : "Escolher arquivo"}</button></label>
        ${a.caminho ? `<button class="mini" data-ajustar>Ver no adesivo</button>` : ""}
      </div>
    </div>`;
  }).join("") : `<div class="vazio">Nenhum pedido neste filtro.</div>`;
  $$(".pedido-cartao", el).forEach((card) => {
    const id = card.dataset.id;
    card.addEventListener("click", (e) => { if (!e.target.closest("button, input, figure, label")) marcarLinhaAtiva(id); });
    $(".sel", card).addEventListener("change", (e) => { e.target.checked ? S.selecionados.add(id) : S.selecionados.delete(id); atualizarSelecao(); });
    card.addEventListener("dragover", (e) => { e.preventDefault(); card.classList.add("arrastando"); });
    card.addEventListener("dragleave", () => card.classList.remove("arrastando"));
    card.addEventListener("drop", (e) => { e.preventDefault(); card.classList.remove("arrastando"); if (e.dataTransfer.files[0]) enviarArte(id, e.dataTransfer.files[0]); });
    $(".trocar", card).addEventListener("change", (e) => e.target.files[0] && enviarArte(id, e.target.files[0]));
    $("[data-colar]", card).addEventListener("click", () => colarDaAreaDeTransferencia(id));
    $$("[data-escolher]", card).forEach((f) => f.addEventListener("click", () => escolherArte(id, f.dataset.escolher)));
    const conf = $("[data-confirmar]", card); if (conf) conf.addEventListener("click", () => escolherArte(id, conf.dataset.confirmar));
    const outras = $("[data-outras]", card); if (outras) outras.addEventListener("click", () => { $(".cands-caixa", card).hidden = false; outras.remove(); });
    const aj = $("[data-ajustar]", card); if (aj) aj.addEventListener("click", () => abrirEditor(id));
    $$("[data-fmt-arte]", card).forEach((b) => b.addEventListener("click", async () => {
      const l = await tenta(() => api(`/api/lotes/${S.lote.id}/itens/${id}`, { method: "PATCH", json: { formato: b.dataset.fmtArte } }));
      if (l) { setLote(l); aviso(`✓ Formato: ${b.dataset.fmtArte === "redondo" ? "Redondo" : "Quadrado"}.`, false, 4000); }
    }));
  });
  atualizarSelecao();
}
/* Formato no cartão da arte: o anúncio não diz (ex.: "4x4cm - 50 unidades")? o operador escolhe o que o cliente
   pediu. Veio no anúncio? fica cinza, só mostrando, porque já está certo. */
function escolhaFormato(i) {
  const livre = !!i.formato_escolher || !i.formato;
  const bt = (f, rot) => `<button type="button" class="mini ${i.formato === f ? "fmt-sel" : ""}" data-fmt-arte="${f}" ${livre ? "" : "disabled"}>${rot}</button>`;
  return `<div class="fmt-arte ${livre ? (i.formato ? "" : "falta") : "fixo"}" title="${livre ? "O anúncio não diz o formato: escolha o que o cliente pediu" : "O formato veio no anúncio"}">
    <span>${livre ? (i.formato ? "Formato (combinado):" : "⚠ Formato: pergunte ao cliente") : "Formato (do anúncio):"}</span>${bt("redondo", "● Redondo")}${bt("quadrado", "■ Quadrado")}</div>`;
}
function atualizarSelecao() {
  const n = S.selecionados.size;
  $("#barra-selecao").hidden = n < 2;
  $("#contagem-sel").textContent = `${n} pedidos selecionados — a arte do primeiro vai para os outros.`;
}
$("#btn-limpar-sel").addEventListener("click", () => { S.selecionados.clear(); renderArtes(); });

/* Colar imagem (Ctrl+V): copiar no chat da Shopee e colar no pedido, sem baixar arquivo */
function marcarLinhaAtiva(id) {
  S.linhaAtiva = id;
  $$("#tabela-artes .pedido-cartao").forEach((t) => t.classList.toggle("ativa", t.dataset.id === id));
}
function nomeColado(id, tipo) {
  const it = S.lote.itens.find((x) => x.id === id);
  const ext = /jpe?g/.test(tipo) ? "jpg" : "png";
  return `${it ? it.pedido : "pedido"}${it && it.sku ? "_" + it.sku : ""}_colada_${Date.now()}.${ext}`.replace(/[^\w.\-]+/g, "_");
}
async function colarDaAreaDeTransferencia(id) {
  marcarLinhaAtiva(id);
  try {
    const itens = await navigator.clipboard.read();
    for (const ci of itens) {
      const tipo = ci.types.find((t) => t.startsWith("image/"));
      if (tipo) { const blob = await ci.getType(tipo); return enviarArte(id, new File([blob], nomeColado(id, tipo), { type: tipo })); }
    }
    aviso("Não há imagem copiada. No chat do canal: botão direito na arte → Copiar imagem.", true);
  } catch (e) {
    aviso("O navegador não liberou colar pelo botão. Clique no pedido e aperte Ctrl+V.", true);
  }
}
document.addEventListener("paste", (e) => {
  if (!$("#aba-artes").classList.contains("ativa") || !S.lote) return;
  if (e.target.matches && e.target.matches("input, textarea")) return;
  const arq = [...(e.clipboardData ? e.clipboardData.files : [])].find((f) => f.type.startsWith("image/"));
  if (!arq) return;
  e.preventDefault();
  if (!S.linhaAtiva) return aviso("Clique primeiro no pedido e depois aperte Ctrl+V.", true);
  enviarArte(S.linhaAtiva, new File([arq], nomeColado(S.linhaAtiva, arq.type), { type: arq.type }));
});
async function enviarArte(id, arquivo) {
  if (!/\.(png|jpe?g)$/i.test(arquivo.name)) return aviso("Use imagens PNG ou JPG.", true);
  const fd = new FormData(); fd.append("arquivo", arquivo);
  const l = await tenta(() => api(`/api/lotes/${S.lote.id}/itens/${id}/arte`, { method: "POST", body: fd }));
  if (l) { setLote(l); aviso("✓ Arte colocada no pedido.", false, 6000); }
}
async function escolherArte(id, caminho) {
  const l = await tenta(() => api(`/api/lotes/${S.lote.id}/itens/${id}/arte`, { method: "POST", json: { caminho } }));
  if (l) { setLote(l); aviso("✓ Arte colocada no pedido."); }
}
$("#btn-escolher-pasta").addEventListener("click", async () => {
  const r = await tenta(() => api("/api/escolher-pasta", { method: "POST", json: { inicial: $("#pasta-artes").value } }));
  if (r && r.pasta) $("#pasta-artes").value = r.pasta;
});
$("#btn-associar").addEventListener("click", async () => {
  if (!S.lote) return aviso("Abra um lote primeiro.", true);
  const l = await tenta(() => api(`/api/lotes/${S.lote.id}/associar-pasta`, { method: "POST", json: { pasta: $("#pasta-artes").value.trim() } }));
  if (l) { const a = l.associacao; aviso(`Encontrei ${a.imagens} imagens: ${a.confirmadas} colocadas, ${a.sugeridas + a.ambiguas} para você confirmar, ${a.ausentes} pedidos sem arte.`); setLote(l); }
});
$("#btn-aplicar-mesma").addEventListener("click", async () => {
  const ids = S.lote.itens.map((i) => i.id).filter((id) => S.selecionados.has(id));
  if (ids.length < 2) return;
  if (!confirm(`Usar a arte do primeiro pedido selecionado nos outros ${ids.length - 1}?`)) return;
  const l = await tenta(() => api(`/api/lotes/${S.lote.id}/aplicar-arte`, { method: "POST", json: { de_item: ids[0], itens: ids.slice(1) } }));
  if (l) { S.selecionados.clear(); setLote(l); }
});

/* ------------------------------------------------------------------ 3. conferir */
function frasePlano(i) {
  const p = i.plano; if (!p || p.status !== "ok") return "";
  const extras = p.extras ? ` <small>(+${fmt(p.extras)} de brinde)</small>` : "";
  const plts = [...new Set(p.folhas.map((f) => f.plt))];
  return `<p class="plano-frase">🖨 <b>${plural(p.n_folhas, "folha", "folhas")}</b> · ${fmt(p.impressas)} adesivos${extras}<br>
    <span class="corte-info">Arquivo de corte: ${plts.map(esc).join(" e ")}</span></p>`;
}
function traduzPendencia(t) {
  if (t.startsWith("Arte ausente")) return "Falta a arte (volte na etapa Artes).";
  if (t.startsWith("Arte sugerida")) return "Confirme a arte na etapa Artes.";
  if (t.startsWith("Arte ambígua")) return "Escolha a arte certa na etapa Artes.";
  if (t.startsWith("Sem gabarito")) return "Ainda não há molde de folha para esse tamanho e formato.";
  if (t.startsWith("Escolha o formato")) return "Escolha o formato: redondo ou quadrado.";
  if (t.startsWith("Variação desconhecida")) return "Não entendi o produto: confirme tamanho, quantidade e formato.";
  if (t.startsWith("Última folha")) return "A última folha não fecha: ligue “Completar a última folha” ou cadastre um molde parcial.";
  return t;
}
function renderConferir() {
  const el = $("#tabela-conferir"); if (!S.lote) { el.innerHTML = ""; return; }
  $("#lote-completar").checked = !!S.lote.completar_folha;
  const todos = S.lote.itens, pend = todos.filter((i) => !i.pronto);
  const nOk = todos.length - pend.length;
  $("#conferir-resumo").textContent = !pend.length ? `Tudo certo: ${plural(todos.length, "pedido pronto", "pedidos prontos")} para imprimir. 🎉`
    : !nOk ? `${pend.length === 1 ? "O pedido precisa" : `Os ${pend.length} pedidos precisam`} de atenção antes de imprimir.`
    : `${plural(nOk, "pedido pronto", "pedidos prontos")} · ${pend.length} ${pend.length === 1 ? "precisa" : "precisam"} de atenção. Os prontos já podem ser impressos.`;
  filtros($("#filtro-conf"), S.filtroConf, [["todos", `Todos (${todos.length})`, todos.length], ["pend", `Atenção (${pend.length})`, pend.length], ["ok", `Prontos (${todos.length - pend.length})`, todos.length - pend.length]], (v) => { S.filtroConf = v; renderConferir(); });
  const itens = todos.filter((i) => S.filtroConf === "todos" || (S.filtroConf === "ok") === !!i.pronto);
  const usaDemo = todos.some((i) => i.gabarito && i.gabarito.status === "demonstracao");
  $("#aviso-demo").hidden = !usaDemo;
  el.innerHTML = itens.length ? itens.map((i) => {
    const desconhecida = i.regra_status === "desconhecida";
    const precisaFormato = !desconhecida && (i.formato_escolher || !i.formato);
    const abrirEdicao = S.editando === i.id || desconhecida;
    return `<div class="conf-cartao ${i.pronto ? "pronto" : "pendente"}" data-id="${i.id}">
      ${i.arte && i.arte.caminho ? `<div class="miniatura"><img src="${imgUrl(i.arte.caminho, 200)}"></div>` : `<div class="miniatura vazia">sem arte</div>`}
      <div>
        <div class="pedido-num">Pedido ${esc(i.pedido)}</div>
        <div class="frase">${esc(fraseProduto(i))} <small>${esc(fraseKits(i))}</small></div>
        ${fraseConferencia(i)}
        ${frasePlano(i)}
        ${(i.avisos || []).filter((t) => t.startsWith("Resolução")).map((t) => `<p class="st erro">⚠ A arte é pequena e pode sair borrada (${esc(t.match(/≈ \d+ dpi/) ? t.match(/≈ \d+ dpi/)[0] : "")}). Se puder, peça a imagem original ao cliente.</p>`).join("")}
        ${precisaFormato ? `<div class="linha"><span>Formato combinado com o cliente:</span><span class="escolha">
          <button data-formato="redondo" class="${i.formato === "redondo" ? "sel" : ""}">● Redondo</button><button data-formato="quadrado" class="${i.formato === "quadrado" ? "sel" : ""}">■ Quadrado</button></span></div>` : ""}
        ${i.pendencias.length ? `<ul>${i.pendencias.filter((t) => !(precisaFormato && t.startsWith("Escolha o formato"))).map((t) => `<li>${esc(traduzPendencia(t))}</li>`).join("")}</ul>` : ""}
        ${i.pendencias.some((t) => t.startsWith("Sem gabarito") || t.startsWith("O arquivo de corte")) ? `<div class="linha"><button class="mini primario" data-ir-moldes>${i.pendencias.some((t) => t.startsWith("Sem gabarito")) ? "Cadastrar molde" : "Conferir o PLT do molde"}</button></div>` : ""}
        ${abrirEdicao ? `<div class="editar-item">
          ${desconhecida ? `<p><b>Não reconheci "${esc(i.variacao || i.sku)}".</b> Confirme o produto:</p>` : ""}
          <div class="campos">
            ${desconhecida ? `<label>Tamanho (cm) <input type="number" min="1" step="0.5" data-f="tam_cm" value="${i.tamanho_mm ? i.tamanho_mm / 10 : ""}"></label>
            <label>Adesivos por kit <input type="number" min="1" data-f="unidades_kit" value="${i.unidades_kit ?? ""}"></label>
            <label>Formato <select data-f="formato_conf"><option value="">escolher…</option><option value="redondo" ${i.formato === "redondo" ? "selected" : ""}>Redondo</option><option value="quadrado" ${i.formato === "quadrado" ? "selected" : ""}>Quadrado</option></select></label>` : ""}
            <label title="Quantidade que o cliente pediu (kits × unidades do kit). Aparece na mini legenda.">Total pedido (un.) <input type="number" min="1" data-f="unidades" value="${i.unidades ?? ""}"></label>
            ${i.gabaritos_opcoes && i.gabaritos_opcoes.length > 1 ? `<label>Molde <select data-f="gabarito_id">${i.gabaritos_opcoes.map((g) => `<option value="${g.id}" ${i.gabarito && i.gabarito.id === g.id ? "selected" : ""}>${esc(g.nome)}</option>`).join("")}</select></label>` : ""}
            <label>Última folha <select data-f="completar_folha" title="O que fazer com os espaços que sobram na última folha">
              <option value="">Padrão do lote (${S.lote.completar_folha ? "sobras de brinde" : "quantidade exata"})</option>
              <option value="1" ${i.completar_folha === true ? "selected" : ""}>Sempre folha cheia (sobras de brinde)</option>
              <option value="0" ${i.completar_folha === false ? "selected" : ""}>Quantidade exata (precisa de molde parcial)</option></select></label>
          </div>
          ${desconhecida ? `<div class="linha"><button class="primario" data-confirmar-var>Confirmar produto</button><label><input type="checkbox" data-salvar-regra checked> lembrar para os próximos pedidos</label>
            ${!(i.sugestao_variacao || {}).formato ? '<small class="dica">O anúncio não diz o formato: o Grafizza lembra o tamanho e a quantidade, e o formato continua sendo escolhido em cada pedido.</small>' : ""}</div>` : ""}
          ${i.unidades_manual ? `<button class="link" data-auto>voltar ao total calculado (${fmt(i.kits)} × ${fmt(i.unidades_kit)})</button>` : ""}
        </div>` : ""}
      </div>
      <div class="lado">
        ${i.pronto ? `<span class="st ok">✓ Pronto</span>` : `<span class="st atencao">⚠ Atenção</span>`}
        ${i.gabarito ? `<button class="mini" data-ajustar>Ver a folha</button>` : ""}
        ${desconhecida ? "" : `<button class="link" data-editar>${abrirEdicao ? "fechar" : "editar"}</button>`}
      </div>
    </div>`;
  }).join("") : `<div class="vazio">Nenhum pedido neste filtro.</div>`;
  $$(".conf-cartao", el).forEach((card) => {
    const id = card.dataset.id;
    const salvar = async (dados) => { const l = await tenta(() => api(`/api/lotes/${S.lote.id}/itens/${id}`, { method: "PATCH", json: dados })); if (l) setLote(l); };
    $$("[data-formato]", card).forEach((b) => b.addEventListener("click", () => salvar({ formato: b.dataset.formato })));
    $$("[data-f]", card).forEach((inp) => inp.addEventListener("change", () => {
      const f = inp.dataset.f; let v = inp.value;
      if (["tam_cm", "unidades_kit", "formato_conf"].includes(f)) return; // confirmados pelo botão
      if (f === "completar_folha") v = v === "" ? null : v === "1";
      else if (f === "unidades") v = v === "" ? null : parseInt(v, 10);
      else if (f === "gabarito_id") v = v || null;
      salvar({ [f]: v });
    }));
    const auto = $("[data-auto]", card); if (auto) auto.addEventListener("click", () => salvar({ unidades: null }));
    const ed = $("[data-editar]", card); if (ed) ed.addEventListener("click", () => { S.editando = S.editando === id ? null : id; renderConferir(); });
    const cv = $("[data-confirmar-var]", card);
    if (cv) cv.addEventListener("click", async () => {
      const g = (f) => (card.querySelector(`[data-f=${f}]`) || {}).value;
      const tam = parseFloat(String(g("tam_cm") || "").replace(",", "."));
      const l = await tenta(() => api(`/api/lotes/${S.lote.id}/itens/${id}/confirmar-variacao`, { method: "POST", json: {
        tamanho_mm: tam ? tam * 10 : null, unidades_kit: g("unidades_kit"), formato: g("formato_conf"), salvar_regra: $("[data-salvar-regra]", card).checked } }));
      if (l) { setLote(l); aviso("✓ Produto confirmado."); }
    });
    const aj = $("[data-ajustar]", card); if (aj) aj.addEventListener("click", () => abrirEditor(id));
    const im = $("[data-ir-moldes]", card); if (im) im.addEventListener("click", () => abrirAba("gabaritos"));
  });
}
$("#lote-completar").addEventListener("change", async (e) => { const l = await tenta(() => api(`/api/lotes/${S.lote.id}`, { method: "PATCH", json: { completar_folha: e.target.checked } })); if (l) setLote(l); });

/* ------------------------------------------------------------------ 4. imprimir */
/* Concluir o lote na tela de imprimir: sai da lista, o topo fica limpo e volta para começar um lote novo */
$("#btn-concluir-lote").addEventListener("click", async () => {
  const l = S.lote; if (!l) return;
  const gerou = (l.geracoes || []).length;
  if (!(await confirmar("Concluir este lote?", `<b>${esc(l.nome)}</b><br>${gerou ? "Os PDFs continuam guardados na pasta." : "⚠ Este lote ainda não teve PDFs gerados."}<br>Ele sai da lista e fica em <b>Concluídos</b> (dá para reabrir).`, "✓ Concluir", false))) return;
  const ls = await tenta(() => api(`/api/lotes/${l.id}/concluir`, { method: "POST", json: { concluido: true } }));
  if (!ls) return;
  LOTES.lista = ls; setLote(null); abrirAba("importar");
  avisoDesfazer(`✓ Lote "${l.nome}" concluído.`, async () => {
    const r = await tenta(() => api(`/api/lotes/${l.id}/concluir`, { method: "POST", json: { concluido: false } }));
    if (r) { LOTES.lista = r; renderLotes(); setLote(await api(`/api/lotes/${l.id}`)); abrirAba("gerar"); }
  });
});
/* Modo normal: também abre e fecha, como a folha compartilhada. Os dois começam FECHADOS a cada lote:
   o operador escolhe o modo de propósito, sem clicar no automático. */
const NORMAL = { aberto: false };
function fecharModos() {      // lote diferente: os dois modos fecham de novo
  NORMAL.aberto = false; COMP.aberto = false; aplicarNormal();
  $("#comp-area").hidden = true; $("#btn-comp").textContent = "🧩 Abrir folha compartilhada";
  limparResultados();
}
/* O resultado de uma geração (PDFs, Abrir PDF, Reimprimir) é SÓ do lote que gerou: trocou de lote, some.
   Assim nunca aparece o PDF de um lote antigo na tela do lote novo. */
function limparResultados() {
  const r = $("#resultado-gerar");
  r.innerHTML = ""; delete r.dataset.pasta; delete r.dataset.lote;
  $("#comp-area").innerHTML = ""; $("#progresso").hidden = true;
}
function aplicarNormal() {
  $("#normal-area").hidden = !NORMAL.aberto;
  $("#btn-normal").textContent = NORMAL.aberto ? "Fechar" : "🖨 Abrir modo normal";
}
$("#btn-normal").addEventListener("click", () => {
  NORMAL.aberto = !NORMAL.aberto; aplicarNormal();
});
aplicarNormal();
/* ------------------------------------------------------------------ folha compartilhada (modo separado) */
const COMP = { aberto: false, plano: null };
const CORES_COMP = ["#00d1c1", "#ff9f43", "#7c6cff", "#ff5c8a", "#3fb950", "#f2c94c", "#4aa3ff", "#c06cff"];
$("#btn-comp").addEventListener("click", () => { COMP.aberto = !COMP.aberto; renderComp(); });
async function renderComp() {
  const area = $("#comp-area");
  $("#btn-comp").textContent = COMP.aberto ? "Fechar" : "🧩 Abrir folha compartilhada";
  area.hidden = !COMP.aberto;
  if (!COMP.aberto || !S.lote) return;
  area.innerHTML = `<p class="dica">Calculando…</p>`;
  const p = await tenta(() => api(`/api/lotes/${S.lote.id}/compartilhada`));
  if (!p) return;
  COMP.plano = p;
  const cor = {}; let k = 0;
  p.grupos.forEach((g) => g.folhas.forEach((f) => f.blocos.forEach((b) => { if (!(b.pedido in cor)) cor[b.pedido] = CORES_COMP[k++ % CORES_COMP.length]; })));
  const economia = p.folhas_normal - p.folhas;
  const folhaHtml = (g, f, n) => `<div class="comp-folha"><div class="comp-folha-tit">Folha ${n}/${g.n_folhas}${f.tipo === "compartilhada" ? " · <b>compartilhada</b>" : f.tipo === "inteira" ? " · inteira" : " · só um pedido"}</div>
    <div class="comp-desenho" style="grid-template-rows:repeat(${g.n_fileiras},1fr)">${f.blocos.map((b) => `<div class="comp-bloco" style="grid-row:${b.fileira_de}/${b.fileira_ate + 1};background:${cor[b.pedido]}" title="Pedido ${esc(b.pedido)}"></div>`).join("")}</div>
    <ul class="comp-quem">${f.blocos.map((b) => `<li><i style="background:${cor[b.pedido]}"></i>${f.tipo === "inteira" ? "Folha inteira" : `Fileiras <b>${b.fileira_de}–${b.fileira_ate}</b>`} · ${esc(b.pedido)}${b.cliente ? ` <small>(${esc(b.cliente)})</small>` : ""}<br><small>${fmt(b.adesivos)} adesivos${b.brinde ? ` · ${b.brinde} de brinde` : ""}</small></li>`).join("")}</ul></div>`;
  area.innerHTML = !p.grupos.length ? `<p class="dica">Nenhum pedido pronto para a folha compartilhada. Termine a etapa <b>Conferir</b>.</p>` : `
    <div class="numeros comp-num">
      <div class="numero"><b>${p.folhas_normal}</b><span>folhas no modo normal</span></div>
      <div class="numero destaque-turq"><b>${p.folhas}</b><span>folhas com a compartilhada</span></div>
      <div class="numero ${economia > 0 ? "destaque-turq" : ""}"><b>${economia > 0 ? economia : "0"}</b><span>${economia > 0 ? (economia === 1 ? "folha economizada" : "folhas economizadas") : "nada a economizar neste lote"}</span></div>
      <div class="numero"><b>${fmt(p.adesivos)}</b><span>adesivos</span></div>
    </div>
    <details class="comp-como" open><summary><b>Como funciona</b></summary><ol>
      <li><b>Pedido grande</b> usa folhas inteiras só dele; só o que sobra vai para a folha compartilhada.</li>
      <li>Cada pedido ocupa <b>fileiras inteiras e seguidas</b>, sempre numa folha só (um cliente nunca fica dividido entre duas folhas).</li>
      <li>Na folha sai uma <b>linha tracejada fina</b> entre um cliente e outro (só impressa: a plotter não corta). A mini legenda diz as fileiras de cada pedido.</li>
      <li>Imprima e corte <b>igual ao normal</b> (mesmo molde e mesmo PLT). Depois do corte, separe a folha na linha tracejada e confira pela <b>lista da folha compartilhada</b>.</li>
      <li>O que passar do pedido vai de <b>brinde</b>, como hoje. Os PDFs saem numa pasta própria (<b>…-compartilhada</b>): a geração normal continua igual.</li></ol></details>
    ${p.grupos.map((g) => `<div class="comp-grupo"><div class="grupo-fila-cab"><b>${esc(g.gabarito)}</b><span class="corte-info">${esc(g.plt || "")}</span>
      <span>${g.n_folhas} ${g.n_folhas === 1 ? "folha" : "folhas"} <small>(normal: ${g.n_folhas_normal})</small> · ${g.por_fileira[0]} por fileira, ${g.n_fileiras} fileiras</span></div>
      <div class="comp-folhas">${g.folhas.map((f, i) => folhaHtml(g, f, i + 1)).join("")}</div></div>`).join("")}
    ${p.ignorados.length ? `<p class="dica">⏭ Fora da folha compartilhada (ainda não prontos): ${p.ignorados.map((x) => esc(x.pedido)).join(", ")}</p>` : ""}
    <div class="linha" style="margin-top:12px"><button id="btn-comp-gerar" class="primario grande">🧩 Gerar PDFs da folha compartilhada</button></div>
    ${p.ultima ? `<div class="comp-ultima"><b>Última geração da folha compartilhada:</b> ${esc(new Date(p.ultima.data).toLocaleString("pt-BR"))}
      <ul class="lista-simples">${p.ultima.grupos.map((g, i) => `<li><div style="flex:1">${esc(g.gabarito)} · ${g.n_folhas} folhas</div>
        <button class="mini" data-comp-reimp="${i}" data-total="${g.n_folhas}" data-pasta="${esc(p.ultima.pasta)}" data-folhas="${esc(JSON.stringify(g.folhas))}">Reimprimir folha</button></li>`).join("")}</ul></div>` : ""}
    <div id="comp-resultado"></div>`;
  const bg = $("#btn-comp-gerar"); if (bg) bg.addEventListener("click", gerarComp);
  ligarReimprimirComp(area);
}
function ligarReimprimirComp(raiz) {
  $$("[data-comp-reimp]", raiz).forEach((b) => b.addEventListener("click", async () => {
    const total = +b.dataset.total, quem = b.dataset.folhas ? JSON.parse(b.dataset.folhas) : [];
    const guia = quem.length ? "\n\n" + quem.map((q, k) => `Folha ${k + 1}: ${q}`).join("\n") : "";
    const resp = prompt(`Qual folha da folha compartilhada você quer reimprimir? (de 1 a ${total})\nPara mais de uma, separe por vírgula. Ex.: 3, 4${guia}`);
    if (!resp) return;
    const folhas = resp.split(/[,; ]+/).map((x) => parseInt(x, 10)).filter((n) => !isNaN(n));
    const r = await tenta(() => api(`/api/lotes/${S.lote.id}/compartilhada/reimprimir`, { method: "POST", json: { pasta: b.dataset.pasta, grupo: +b.dataset.compReimp, folhas } }));
    if (!r) return;
    const cam = r.pasta + (r.pasta.includes("\\") ? "\\" : "/") + r.pdf;
    const larg = Math.max(2, String(r.total).length), num = (f) => String(f).padStart(larg, "0");
    const caixa = document.createElement("div");
    caixa.className = "sucesso";
    caixa.innerHTML = `<h2>✓ Reposição pronta</h2>
      <p>Folha compartilhada · folha(s) <b>${r.folhas.map((f) => `F${num(f)}/${num(r.total)}-R`).join(", ")}</b> (${esc(r.pedido)}).
      Imprima a 100% e corte com <span class="corte-info">${r.plts.map(esc).join(" e ")}</span>.</p>
      <div class="linha"><a href="/api/arquivo?caminho=${encodeURIComponent(cam)}" target="_blank" data-pdf="${esc(cam)}"><button class="primario">Abrir PDF da reposição</button></a>
      <button data-abrir-rep>Abrir a pasta</button></div>`;
    $("#comp-resultado").prepend(caixa);
    $("[data-abrir-rep]", caixa).addEventListener("click", () => abrirPasta(r.pasta));
    caixa.scrollIntoView({ behavior: "smooth", block: "center" });
    aviso("✓ Reposição da folha compartilhada pronta.", false, 6000);
    S.lote.geracoes = (S.lote.geracoes || []).concat([{ pasta: r.pasta, data: r.data, gerados: 1, compartilhada: true, reposicao: `Folha compartilhada: folha(s) ${r.folhas.join(", ")}` }]);
    renderGerarHistorico();
  }));
}
async function gerarComp() {
  const b = $("#btn-comp-gerar"); b.disabled = true; b.textContent = "Gerando…";
  const r = await tenta(() => api(`/api/lotes/${S.lote.id}/compartilhada/gerar`, { method: "POST" }));
  b.disabled = false; b.textContent = "🧩 Gerar PDFs da folha compartilhada";
  if (!r) return;
  const cam = (n) => r.pasta + (r.pasta.includes("\\") ? "\\" : "/") + n;
  const arq = (n) => `/api/arquivo?caminho=${encodeURIComponent(cam(n))}`;
  $("#comp-resultado").innerHTML = `<div class="sucesso"><h2>✓ Pronto! ${plural(r.gerados, "PDF da folha compartilhada", "PDFs da folha compartilhada")}</h2>
    <p>Imprima a <b>100% (tamanho real)</b> e corte com o PLT de cada pasta, igual ao normal. Depois separe os clientes na linha tracejada, conferindo pela lista.</p>
    <p class="caminho">📁 <code>${esc(r.pasta)}</code></p>
    <ul class="lista-simples">${r.pdfs.map((x, i) => `<li><div style="flex:1"><b>${esc(x.grupo)}</b> · ${x.folhas} folhas <small>(normal: ${x.folhas_normal})</small></div>
      <a href="${arq(x.pdf)}" target="_blank" data-pdf="${esc(cam(x.pdf))}"><button class="mini">Abrir PDF</button></a>
      <button class="mini" data-comp-reimp="${i}" data-total="${x.folhas}" data-pasta="${esc(r.pasta)}" data-folhas="${esc(JSON.stringify(((r.plano.grupos[i] || {}).folhas || []).map((f) => f.blocos.map((q) => q.pedido).join(" + "))))}">Reimprimir folha</button></li>`).join("")}</ul>
    <div class="linha"><button class="primario" data-abrir-comp>📁 Abrir a pasta</button>
      <a href="${arq("lista_compartilhada.pdf")}" target="_blank" data-pdf="${esc(cam("lista_compartilhada.pdf"))}"><button>Lista da folha compartilhada</button></a></div></div>`;
  $("#comp-resultado [data-abrir-comp]").addEventListener("click", () => abrirPasta(r.pasta));
  ligarReimprimirComp($("#comp-resultado"));
  aviso("✓ PDFs da folha compartilhada gerados.", false, 6000);
  S.lote.geracoes = (S.lote.geracoes || []).concat([{ pasta: r.pasta, data: r.data, gerados: r.gerados, compartilhada: true }]);
  const hist = $("#historico"); if (hist) renderGerarHistorico();
}
function renderGerar() {
  const res = $("#resultado-gerar");      // segurança: resultado de outro lote nunca fica na tela
  if (res.innerHTML && (!S.lote || res.dataset.lote !== S.lote.id)) limparResultados();
  $("#btn-concluir-lote").hidden = !S.lote;
  $("#comp-caixa").hidden = !S.lote;
  $("#normal-caixa").hidden = !S.lote;
  $("#escolha-modo").hidden = !S.lote;
  if (COMP.aberto) renderComp();
  const el = $("#resumo-gerar"); if (!S.lote) { el.innerHTML = ""; $("#historico").innerHTML = ""; return; }
  const prontos = S.lote.itens.filter((i) => i.pronto), pend = S.lote.itens.filter((i) => !i.pronto);
  const folhas = prontos.reduce((t, i) => t + (i.plano ? i.plano.n_folhas : 0), 0);
  const adesivos = prontos.reduce((t, i) => t + (i.plano ? i.plano.impressas : 0), 0);
  el.innerHTML = prontos.length ? `
    <div class="numeros">
      <div class="numero destaque-turq"><b>${prontos.length}</b><span>${prontos.length === 1 ? "pedido pronto" : "pedidos prontos"}</span></div>
      <div class="numero"><b>${fmt(folhas)}</b><span>folhas SRA3</span></div>
      <div class="numero"><b>${fmt(adesivos)}</b><span>adesivos</span></div>
      ${pend.length ? `<div class="numero"><b>${pend.length}</b><span>ficam para depois</span></div>` : ""}
    </div>
    <div class="cartao">
      ${gruposDeImpressao(prontos).map((g, k) => `<div class="grupo-fila">
        <div class="grupo-fila-cab"><b>${k + 1}. ${esc(g.titulo)}</b><span class="corte-info">${esc(g.plt)}</span><span>${plural(g.folhas, "folha", "folhas")}</span></div>
        <ul class="lista-simples">${g.itens.map((i) => `<li><input type="checkbox" class="g-sel" value="${i.id}" checked>
        ${i.arte && i.arte.caminho ? `<img src="${imgUrl(i.arte.caminho, 120)}" style="width:44px;height:44px;object-fit:contain;border-radius:8px;border:1px solid var(--linha)">` : ""}
        <div style="flex:1"><b>Pedido ${esc(i.pedido)}</b><br><small>${esc(fraseProduto(i))}${i.canal ? " · " + seloCanal(i.canal) : ""}${i.cliente ? " · " + nomeCliente(i) : ""}</small></div>
        <div style="text-align:right"><b>${plural(i.plano.n_folhas, "folha", "folhas")}</b></div>
        ${(S.lote.geracoes || []).length ? `<button class="mini" data-reimp="${i.id}" data-total="${i.plano.n_folhas}" title="Reimprimir uma folha que deu problema">Reimprimir folha</button>` : ""}</li>`).join("")}</ul></div>`).join("")}
      <p class="dica">A impressão segue essa ordem: um tamanho de cada vez, para trocar o gabarito de corte uma vez só por tamanho.</p>
      ${pend.length ? `<p class="dica">⚠ ${plural(pend.length, "pedido ainda precisa", "pedidos ainda precisam")} de atenção na etapa Conferir e não ${pend.length === 1 ? "entra" : "entram"} agora.</p>` : ""}
      <div class="linha" style="margin-top:12px"><button id="btn-gerar" class="primario grande">🖨 Gerar PDFs para imprimir</button></div>
    </div>` : `<div class="cartao vazio">Nenhum pedido pronto ainda.<br>Termine a etapa <b>Conferir</b> para liberar a impressão.</div>`;
  const bg = $("#btn-gerar"); if (bg) bg.addEventListener("click", gerarLote);
  ligarReimprimir(el);
  renderGerarHistorico();
}
function renderGerarHistorico() {
  const hist = (S.lote.geracoes || []).slice().reverse();
  $("#historico").innerHTML = hist.length ? `<ul class="lista-simples">${hist.map((g) => `<li><div style="flex:1"><b>${esc(new Date(g.data).toLocaleString("pt-BR"))}</b> · ${g.reposicao ? `🔁 reposição · ${esc(g.reposicao)}` : g.compartilhada ? `🧩 folha compartilhada · ${plural(g.gerados, "PDF", "PDFs")}` : plural(g.gerados, "PDF", "PDFs")}</div><button class="mini" data-abrir="${esc(g.pasta)}">Abrir pasta</button><button class="mini perigo" data-apagar="${esc(g.pasta)}" data-quando="${esc(new Date(g.data).toLocaleString("pt-BR"))}">Apagar</button></li>`).join("")}</ul>` : `<p class="dica">Nenhuma ainda.</p>`;
  $$("#historico [data-abrir]").forEach((b) => b.addEventListener("click", () => abrirPasta(b.dataset.abrir)));
  $$("#historico [data-apagar]").forEach((b) => b.addEventListener("click", () => apagarGeracao(b.dataset.apagar, b.dataset.quando)));
}
/* Apagar uma geração anterior: pede a senha de confirmação */
function pedirSenha(texto, criar, titulo = "Apagar geração") {
  return new Promise((ok) => {
    const fundo = document.createElement("div");
    fundo.className = "senha-fundo";
    fundo.innerHTML = `<form class="senha-caixa"><h3>${esc(titulo)}</h3><p>${texto}</p>
      ${criar ? `<p class="dica">É a primeira vez: <b>crie a senha</b> que vai confirmar as próximas exclusões. Ela fica guardada só neste computador.</p>` : ""}
      <label>${criar ? "Nova senha" : "Senha"} <input type="password" autocomplete="off" required></label>
      ${criar ? `<label>Repita a senha <input type="password" autocomplete="off" required></label>` : ""}
      <label class="ver-senha"><input type="checkbox" data-ver> Mostrar a senha</label>
      <p class="erro-senha" hidden></p>
      <div class="linha"><button type="submit" class="perigo">Apagar</button><button type="button" data-cancelar>Cancelar</button></div></form>`;
    const fim = (v) => { fundo.remove(); ok(v); };
    const campos = fundo.querySelectorAll("input[type=password]");
    campos.forEach((c) => c.addEventListener("input", () => (fundo.querySelector(".erro-senha").hidden = true)));
    fundo.querySelector("[data-ver]").addEventListener("change", (e) => campos.forEach((c) => (c.type = e.target.checked ? "text" : "password")));
    fundo.querySelector("form").addEventListener("submit", (e) => {
      e.preventDefault();
      if (criar && campos[0].value !== campos[1].value) {
        const m = fundo.querySelector(".erro-senha"); m.textContent = "As duas senhas estão diferentes."; m.hidden = false; return;
      }
      fim(campos[0].value);
    });
    fundo.querySelector("[data-cancelar]").addEventListener("click", () => fim(null));
    fundo.addEventListener("keydown", (e) => { if (e.key === "Escape") fim(null); });
    document.body.appendChild(fundo);
    campos[0].focus();
  });
}
async function apagarGeracao(pasta, quando) {
  const est = await tenta(() => api("/api/senha-apagar"));
  if (!est) return;
  const senha = await pedirSenha(`Os PDFs gerados em <b>${esc(quando)}</b> serão apagados do computador.${est.definida ? " Digite a senha para confirmar." : ""}`, !est.definida);
  if (senha === null) return;
  const r = await tenta(() => api(`/api/lotes/${S.lote.id}/geracoes/apagar`, { method: "POST", json: { pasta, senha } }));
  if (!r) return;
  if ($("#resultado-gerar").dataset.pasta === pasta) $("#resultado-gerar").innerHTML = "";
  aviso("Geração apagada.");
  setLote(r);
}
/* Fila de impressão: agrupa por tamanho (3x3, 4x4...), formato e arquivo de corte, na ordem em que vai imprimir */
function gruposDeImpressao(itens) {
  const grupos = {};
  itens.forEach((i) => {
    const f0 = i.plano.folhas[0];
    const chave = `${String(i.tamanho_mm).padStart(4, "0")}|${i.formato === "redondo" ? 0 : 1}|${f0.plt}`;
    (grupos[chave] ||= { titulo: `${cm(i.tamanho_mm)} ${cap(i.formato)}`, plt: f0.plt, folhas: 0, itens: [] });
    grupos[chave].itens.push(i); grupos[chave].folhas += i.plano.n_folhas;
  });
  return Object.keys(grupos).sort().map((k) => { grupos[k].itens.sort((a, b) => a.pedido.localeCompare(b.pedido)); return grupos[k]; });
}
/* Reposição: reimprime folha(s) de um pedido, iguais às originais, com -R na legenda (ex.: F08/10-R) */
function ligarReimprimir(raiz) {
  $$("[data-reimp]", raiz).forEach((b) => b.addEventListener("click", async () => {
    const total = +b.dataset.total;
    const resp = prompt(`Qual folha você quer reimprimir? (de 1 a ${total})\nPara mais de uma, separe por vírgula. Ex.: 3, 8`);
    if (!resp) return;
    const folhas = resp.split(/[,; ]+/).map((x) => parseInt(x, 10)).filter((n) => !isNaN(n));
    const r = await tenta(() => api(`/api/lotes/${S.lote.id}/itens/${b.dataset.reimp}/reimprimir`, { method: "POST", json: { folhas } }));
    if (!r) return;
    const arq = `/api/arquivo?caminho=${encodeURIComponent(r.pasta + (r.pasta.includes("\\") ? "\\" : "/") + r.pdf)}`;
    const larg = Math.max(2, String(r.total).length), num = (f) => String(f).padStart(larg, "0");
    const caixa = document.createElement("div");
    caixa.className = "sucesso";
    caixa.innerHTML = `<h2>✓ Reposição pronta</h2>
      <p>Pedido <b>${esc(r.pedido)}</b> · folha(s) <b>${r.folhas.map((f) => `F${num(f)}/${num(r.total)}-R`).join(", ")}</b>.
      Imprima a 100% e corte com <span class="corte-info">${r.plts.map(esc).join(" e ")}</span>.</p>
      <div class="linha"><a href="${arq}" target="_blank" data-pdf="${esc(r.pasta + (r.pasta.includes("\\") ? "\\" : "/") + r.pdf)}"><button class="primario">Abrir PDF da reposição</button></a>
      <button data-abrir-rep>Abrir a pasta</button></div>`;
    $("#resultado-gerar").prepend(caixa); $("#resultado-gerar").dataset.lote = S.lote.id;
    $("[data-abrir-rep]", caixa).addEventListener("click", () => abrirPasta(r.pasta));
    caixa.scrollIntoView({ behavior: "smooth", block: "center" });
    setLote(await api(`/api/lotes/${S.lote.id}`));
  }));
}
async function abrirPasta(p) { await tenta(() => api("/api/abrir-pasta", { method: "POST", json: { caminho: p } })); }
async function gerarLote() {
  const ids = $$(".g-sel").filter((c) => c.checked).map((c) => c.value);
  if (!ids.length) return aviso("Marque pelo menos um pedido.", true);
  $("#btn-gerar").disabled = true; $("#progresso").hidden = false; $("#resultado-gerar").innerHTML = "";
  const t = await tenta(() => api(`/api/lotes/${S.lote.id}/gerar`, { method: "POST", json: { itens: ids } }));
  if (!t) { $("#btn-gerar").disabled = false; return; }
  const passo = async () => {
    const st = await api(`/api/tarefas/${t.tarefa}`);
    $("#progresso .barra div").style.width = (st.total ? (100 * st.feito) / st.total : 3) + "%";
    $("#progresso span").textContent = st.status === "rodando" ? `Gerando ${st.feito} de ${st.total || "?"}…` : "";
    if (st.status === "rodando") return setTimeout(passo, 400);
    $("#progresso").hidden = true;
    if (st.status === "erro") return aviso(st.msg, true);
    setLote(await api(`/api/lotes/${S.lote.id}`));
    mostrarResultado(st.resultado);
  };
  passo();
}
function mostrarResultado(r) {
  const grupos = {}; r.linhas.forEach((l) => ((grupos[String(l.grupo).padStart(3, "0")] ||= []).push(l)));
  const cam = (n) => r.pasta + (r.pasta.includes("\\") ? "\\" : "/") + n;
  const arq = (n) => `/api/arquivo?caminho=${encodeURIComponent(cam(n))}`;
  $("#resultado-gerar").dataset.pasta = r.pasta;
  $("#resultado-gerar").dataset.lote = S.lote ? S.lote.id : "";
  $("#resultado-gerar").innerHTML = `
    <div class="sucesso"><h2>✓ Pronto! ${plural(r.gerados, "PDF gerado", "PDFs gerados")}</h2>
      <p>Os PDFs estão em pastas numeradas, uma por tamanho. Imprima a <b>100% (tamanho real)</b> na Konica tudo da pasta 1, corte com o arquivo indicado, depois a pasta 2, e assim por diante.</p>
      <p class="caminho">📁 <span>${esc(r.pasta)}</span> <button class="mini" id="copiar-caminho">Copiar caminho</button></p>
      <div class="linha"><button class="primario" id="abrir-res">📂 Abrir a pasta dos PDFs</button>
        <a href="${arq("lista_producao.pdf")}" target="_blank" data-pdf="${esc(cam("lista_producao.pdf"))}"><button>Lista para imprimir</button></a></div></div>
    ${r.erros.length ? `<div class="cartao"><b class="erros">Não consegui gerar:</b><ul>${r.erros.map((e) => `<li>Pedido ${esc(e.pedido)}: ${esc(e.erro)}</li>`).join("")}</ul></div>` : ""}
    ${Object.keys(grupos).sort().map((k) => grupos[k]).map((ls) => `<div class="grupo-corte">
      <div class="cab"><span>${ls[0].grupo}. ${esc(cm(ls[0].tamanho_mm))} ${esc(cap(ls[0].formato))} · pasta <b>“${esc(ls[0].pasta_grupo)}”</b> · na plotter, selecione <b>${esc(ls[0].plt)}</b></span><span>${plural(ls.reduce((t, l) => t + l.folhas_neste_plt, 0), "folha", "folhas")}</span></div>
      <ul class="lista-simples">${ls.map((l) => `<li><div style="flex:1"><b>Pedido ${esc(l.pedido)}</b> <small>· ${l.paginas === "1" ? "página 1" : "páginas " + esc(l.paginas)}${l.extras ? ` · +${fmt(l.extras)} de brinde` : ""}</small></div>
        <a href="${arq(l.pdf)}" target="_blank" data-pdf="${esc(cam(l.pdf))}"><button class="mini">Abrir PDF</button></a>
        <button class="mini" data-reimp="${esc(l.item_id)}" data-total="${l.folhas_total}">Reimprimir folha</button></li>`).join("")}</ul></div>`).join("")}`;
  $("#abrir-res").addEventListener("click", () => abrirPasta(r.pasta));
  ligarReimprimir($("#resultado-gerar"));
  $("#copiar-caminho").addEventListener("click", () => copiarTexto(r.pasta));
  $("#resultado-gerar").scrollIntoView({ behavior: "smooth" });
}

/* ------------------------------------------------------------------ editor de arte + prévia da folha */
const ED = { item: null, img: null, aj: null, gab: null, pagina: 1, total: 1, gotas: false };
function gabDoItem(i) { return S.gabaritos.find((g) => i.gabarito && g.id === i.gabarito.id); }
async function abrirEditor(id) {
  const i = S.lote.itens.find((x) => x.id === id);
  // abre na hora com os moldes já carregados; só espera a lista se ainda não tiver o molde deste pedido
  const novos = tenta(() => api("/api/gabaritos")).then((g) => { if (g) S.gabaritos = g; return g; });
  if (!S.gabaritos || !gabDoItem(i)) await novos;
  // sem molde cadastrado, o adesivo ainda aparece com o tamanho e o formato do pedido (sangria padrão de 1 mm)
  ED.item = i; ED.pagina = 1;
  ED.gab = gabDoItem(i) || (i.tamanho_mm ? { corte_mm: { largura: i.tamanho_mm, altura: i.tamanho_mm }, sangria_mm: 1, formato: i.formato || "quadrado", provisorio: true } : null);
  // padrão "auto": o conteúdo da arte entra inteiro dentro do corte; fundo e sangria com a cor de fundo da arte
  const padrao = { modo: "auto", encaixe: "cobrir", zoom: 1, dx: 0, dy: 0, cor: (i.ajuste || {}).cor || "#ffffff", cor_definida: false };
  ED.aj = i.ajuste && i.ajuste.editado ? Object.assign(padrao, i.ajuste) : padrao;
  ED.auto = null; ED.prontos = []; ED.dpi = 0;
  if (i.arte && i.arte.caminho && ED.gab) {
    ED.prontos.push(api(`/api/imagem/enquadrar?caminho=${encodeURIComponent(i.arte.caminho)}&formato=${ED.gab.formato}&largura=${ED.gab.corte_mm.largura}&altura=${ED.gab.corte_mm.altura}&sangria=${ED.gab.sangria_mm ?? 1}`)
      .then((e) => {
        ED.auto = e; if (!ED.aj.cor_definida) { ED.aj.cor = e.cor; syncCampos(); }
        desenharAdesivo();
      }).catch(() => {}));
  }
  $("#modal-titulo").textContent = `Pedido ${i.pedido} · ${fraseProduto(i)}`;
  $("#modal").hidden = false;
  ED.img = null;
  if (i.arte && i.arte.caminho) {
    const im = new Image();
    ED.prontos.push(new Promise((ok) => { im.onload = () => { ED.img = im; ED.imgPx = null; zoomOriginalInteira(); desenharAdesivo(); ok(); }; im.onerror = ok; }));
    im.src = `/api/imagem?original=1&caminho=${encodeURIComponent(i.arte.caminho)}`;
    api(`/api/imagem/info?caminho=${encodeURIComponent(i.arte.caminho)}`).then((inf) => {
      ED.info = inf; $("#info-img").textContent = `${inf.largura_px} × ${inf.altura_px} px · ${inf.formato} · ${inf.tamanho_arquivo < 1048576 ? Math.max(1, Math.round(inf.tamanho_arquivo / 1024)) + " KB" : (inf.tamanho_arquivo / 1048576).toFixed(1).replace(".", ",") + " MB"}`;
      if (!ED.aj.cor_definida && !(i.ajuste && i.ajuste.cor)) { ED.aj.cor = inf.cor_borda; syncCampos(); desenharAdesivo(); }
    });
  }
  syncCampos(); desenharAdesivo();
  // o adesivo da esquerda vem primeiro; a folha inteira começa a montar logo depois (sem disputar o processador)
  Promise.race([Promise.all(ED.prontos || []), new Promise((ok) => setTimeout(ok, 1500))]).then(() => { if (ED.item === i) atualizarFolha(); });
  mostrarMelhorar();
}
/* Melhorar arte com IA: roda no computador; o resultado só é usado depois da comparação antes/depois */
function mostrarMelhorar() {
  const a = (ED.item && ED.item.arte) || {};
  $("#melhorar-caixa").hidden = !a.caminho;
  $("#btn-voltar-original").hidden = !a.original;
  $("#btn-melhorar").hidden = !!a.original;
  // a IA só ajuda abaixo de ~550 dpi: acima disso a impressão (600 dpi) não mostra diferença e só demora
  const basta = !a.original && ED.dpi >= 550;
  $("#btn-melhorar").disabled = basta;
  $("#btn-melhorar").title = basta ? `Esta arte já tem ≈ ${Math.round(ED.dpi)} dpi: não precisa melhorar (a impressão usa 600 dpi).`
    : "A IA amplia 4x, limpa a compressão do chat e redesenha letras e linhas. Você compara antes de usar.";
  if (!$("#melhorar-estado").dataset.rodando)
    $("#melhorar-estado").textContent = a.original ? "Usando a arte melhorada pela IA." : basta ? `✓ Arte com boa resolução (≈ ${Math.round(ED.dpi)} dpi): não precisa melhorar.` : "";
}
$("#btn-melhorar").addEventListener("click", async () => {
  const i = ED.item; if (!i || !i.arte || !i.arte.caminho) return;
  $("#btn-melhorar").disabled = true;
  const r = await tenta(() => api("/api/imagem/melhorar", { method: "POST", json: { caminho: i.arte.caminho, dpi: ED.dpi || 0 } }));
  if (!r) { $("#btn-melhorar").disabled = false; return; }
  $("#melhorar-estado").dataset.rodando = "1";
  const passo = async () => {
    const t = await tenta(() => api(`/api/imagem/melhorar/${r.tarefa}`));
    if (!t) { delete $("#melhorar-estado").dataset.rodando; mostrarMelhorar(); return; }
    if (t.status === "rodando") { $("#melhorar-estado").textContent = `${t.msg}${t.pct ? ` ${t.pct}%` : ""}`; setTimeout(passo, 700); return; }
    delete $("#melhorar-estado").dataset.rodando;
    if (t.status === "erro") { aviso(t.msg, true); mostrarMelhorar(); return; }
    $("#melhorar-estado").textContent = "";
    $("#btn-melhorar").disabled = false;
    abrirComparacao(i, t.resultado);
  };
  passo();
});
$("#btn-voltar-original").addEventListener("click", async () => {
  const i = ED.item;
  const l = await tenta(() => api(`/api/lotes/${S.lote.id}/itens/${i.id}/arte-melhorada`, { method: "POST", json: { voltar: true } }));
  if (l) { setLote(l); aviso("Voltou para a arte original do cliente."); abrirEditor(i.id); }
});
const CMP = { z: 1, x: 0, y: 0 };
function abrirComparacao(i, res) {
  const url = (c) => `/api/imagem?original=1&caminho=${encodeURIComponent(c)}`;
  const [ia, ib] = $$("#comparar .cmp-vista img");
  ia.src = url(i.arte.caminho); ib.src = url(res.caminho);
  $("#cmp-info-antes").textContent = ED.info ? `${ED.info.largura_px} × ${ED.info.altura_px} px` : "";
  $("#cmp-info-depois").textContent = `${res.largura_px} × ${res.altura_px} px`;
  CMP.res = res; CMP.item = i;
  $("#comparar").hidden = false;
  Object.assign(CMP, { z: 1, x: 0, y: 0 }); aplicarCmp();
  ia.onload = aplicarCmp;
}
function aplicarCmp() {
  $$("#comparar .cmp-vista").forEach((v) => {
    const img = $("img", v);
    img.style.transform = `translate(${CMP.x}px, ${CMP.y}px) scale(${CMP.z})`;
  });
  $("#cmp-zoom").textContent = `${Math.round(CMP.z * 100)}%`;
}
const zoomCmp = (f) => { CMP.z = Math.min(12, Math.max(1, CMP.z * f)); if (CMP.z === 1) { CMP.x = 0; CMP.y = 0; } aplicarCmp(); };
$("#cmp-mais").addEventListener("click", () => zoomCmp(1.5));
$("#cmp-menos").addEventListener("click", () => zoomCmp(1 / 1.5));
$("#cmp-ajustar").addEventListener("click", () => { Object.assign(CMP, { z: 1, x: 0, y: 0 }); aplicarCmp(); });
$$("#comparar .cmp-vista").forEach((v) => {
  v.addEventListener("wheel", (e) => {
    e.preventDefault();
    const r = v.getBoundingClientRect(), mx = e.clientX - r.left - r.width / 2, my = e.clientY - r.top - r.height / 2;
    const f = e.deltaY < 0 ? 1.25 : 0.8, z0 = CMP.z;
    CMP.z = Math.min(12, Math.max(1, CMP.z * f));
    const k = CMP.z / z0;
    CMP.x = mx - (mx - CMP.x) * k; CMP.y = my - (my - CMP.y) * k;
    if (CMP.z === 1) { CMP.x = 0; CMP.y = 0; }
    aplicarCmp();
  }, { passive: false });
  v.addEventListener("pointerdown", (e) => {
    const x0 = e.clientX - CMP.x, y0 = e.clientY - CMP.y; v.setPointerCapture(e.pointerId);
    const mover = (m) => { CMP.x = m.clientX - x0; CMP.y = m.clientY - y0; aplicarCmp(); };
    const soltar = () => { v.removeEventListener("pointermove", mover); v.removeEventListener("pointerup", soltar); };
    v.addEventListener("pointermove", mover); v.addEventListener("pointerup", soltar);
  });
});
const fecharCmp = () => { $("#comparar").hidden = true; };
$("#comparar-fechar").addEventListener("click", fecharCmp);
$("#cmp-manter").addEventListener("click", () => { fecharCmp(); aviso("Mantida a arte original."); });
$("#cmp-usar").addEventListener("click", async () => {
  const i = CMP.item;
  const l = await tenta(() => api(`/api/lotes/${S.lote.id}/itens/${i.id}/arte-melhorada`, { method: "POST", json: { caminho: CMP.res.caminho } }));
  if (!l) return;
  fecharCmp(); setLote(l); aviso("✓ Usando a arte melhorada. Dá para voltar à original quando quiser.");
  abrirEditor(i.id);
});
function syncCampos() {
  const usaCor = ED.aj.modo !== "preparada";   // a cor de fundo vale no automático e no "cor lisa"
  $("#orig-cor").style.visibility = usaCor ? "" : "hidden";
  $("#aj-encaixe").closest("label").style.display = ED.aj.modo === "auto" ? "none" : "";
  $("#aj-modo").value = ED.aj.modo; $("#aj-encaixe").value = ED.aj.encaixe; $("#aj-cor").value = ED.aj.cor; $("#aj-cor-txt").value = ED.aj.cor;
  $("#aj-zoom").value = ED.aj.zoom; $("#aj-dx").value = (+ED.aj.dx).toFixed(1); $("#aj-dy").value = (+ED.aj.dy).toFixed(1);
}
/* O adesivo é desenhado em alta definição (LUPA.S vezes) numa tela escondida e reduzido no quadro;
   a lupa mostra pedaços dessa versão grande, com a nitidez real da arte. */
const LUPA = { S: 4, ligada: false };
function desenharAdesivo() {
  const vis = $("#cv-adesivo"), L = vis.clientWidth || 276, dpr = window.devicePixelRatio || 1;
  if (vis.width !== Math.round(L * dpr)) { vis.width = Math.round(L * dpr); vis.height = Math.round(L * dpr); }
  const S = Math.max(LUPA.S, dpr);
  if (!ED.adHi) ED.adHi = document.createElement("canvas");
  const cv = ED.adHi;
  if (cv.width !== Math.round(L * S)) { cv.width = Math.round(L * S); cv.height = Math.round(L * S); }
  const c = cv.getContext("2d"), g = ED.gab;
  c.setTransform(1, 0, 0, 1, 0, 0); c.clearRect(0, 0, cv.width, cv.height);
  const vc = vis.getContext("2d"); vc.setTransform(1, 0, 0, 1, 0, 0); vc.clearRect(0, 0, vis.width, vis.height);
  if (!g) return;
  c.setTransform(S, 0, 0, S, 0, 0); c.imageSmoothingQuality = "high";
  const cw = g.corte_mm.largura, ch = g.corte_mm.altura, s = g.sangria_mm, redondo = g.formato === "redondo";
  const esc_ = (L - 40) / (Math.max(cw, ch) + 2 * s), cx = L / 2, cy = L / 2;
  const forma = (w, h) => { c.beginPath(); if (redondo) c.arc(cx, cy, (w * esc_) / 2, 0, Math.PI * 2); else c.rect(cx - (w * esc_) / 2, cy - (h * esc_) / 2, w * esc_, h * esc_); };
  const a = ED.aj;
  c.save();
  const auto = a.modo === "auto" && ED.auto;
  const corFundo = auto && !a.cor_definida ? ED.auto.cor : a.cor;
  if (a.modo === "cor" || a.modo === "auto") { c.fillStyle = corFundo; forma(cw + 2 * s, ch + 2 * s); c.fill(); }
  if (a.modo === "cor") forma(cw, ch); else forma(cw + 2 * s, ch + 2 * s);
  c.clip();
  const img = ED.img;
  if (img && (a.modo !== "auto" || auto)) {
    const iw = img.naturalWidth, ih = img.naturalHeight;
    let k, ox = a.dx, oy = a.dy;
    if (auto) { k = ED.auto.escala_mm_px * a.zoom; ox += ED.auto.dx_mm * a.zoom; oy += ED.auto.dy_mm * a.zoom; }
    else {
      const bw = a.modo === "preparada" ? cw + 2 * s : cw, bh = a.modo === "preparada" ? ch + 2 * s : ch;
      k = (a.encaixe === "cobrir" ? Math.max : Math.min)(bw / iw, bh / ih) * a.zoom;
    }
    const dw = iw * k * esc_, dh = ih * k * esc_;
    c.drawImage(img, cx + ox * esc_ - dw / 2, cy + oy * esc_ - dh / 2, dw, dh);
    const dpi = iw / ((iw * k) / 25.4);
    ED.dpi = dpi; mostrarMelhorar();
    // resolução da arte no tamanho impresso: sempre visível; abaixo de 300 dpi pede a original ao cliente
    const d = Math.round(dpi), px = `${iw}×${ih} px`;
    $("#folha-info").innerHTML = d < 300
      ? `· <span class="st erro">⚠ Arte ${px} · ≈ ${d} dpi: pequena, pode sair borrada. Peça a imagem original ao cliente.</span>`
      : `· <span class="st ${d < 450 ? "atencao" : "ok"}" title="Resolução da arte no tamanho em que vai ser impressa">Arte ${px} · ≈ ${d} dpi${d < 450 ? " (aceitável)" : " (boa)"}</span>`;
    if (auto && ED.auto.redonda) $("#folha-info").innerHTML += ` <span class="st arte-redonda" title="A arte já veio redonda: ela é encaixada pelo círculo até a borda dela cobrir o corte e a sangria, sem filete branco">◯ Arte redonda: borda até a sangria</span>`;
  }
  c.restore();
  c.setLineDash([5, 4]); c.strokeStyle = "red"; c.lineWidth = 1; forma(cw, ch); c.stroke(); c.setLineDash([]);
  c.fillStyle = "#555"; c.font = "11px sans-serif";
  c.fillText(`corte ${cw}×${ch} mm · sangria ${cw + 2 * s}×${ch + 2 * s} mm`, 8, L - 8);
  vc.imageSmoothingEnabled = true; vc.imageSmoothingQuality = "high";
  vc.drawImage(cv, 0, 0, vis.width, vis.height);
  if (LUPA.ultimo) mostrarLupa(LUPA.ultimo);
}
/* Lupa: ver de perto a arte como vai ser impressa (não muda nada no PDF) */
function mostrarLupa(ev) {
  const lente = $("#lupa"), vis = $("#cv-adesivo");
  if (!LUPA.ligada || !ED.adHi) { lente.hidden = true; return; }
  const r = vis.getBoundingClientRect(), L = vis.clientWidth, S = ED.adHi.width / L;
  const mx = ev.clientX - r.left, my = ev.clientY - r.top;
  if (mx < 0 || my < 0 || mx > r.width || my > r.height) { lente.hidden = true; return; }
  const tam = 200, dpr = window.devicePixelRatio || 1, cl = $("#lupa canvas");
  if (cl.width !== tam * dpr) { cl.width = tam * dpr; cl.height = tam * dpr; }
  const z = 4, lado = (tam / z) * S;              // pedaço da versão grande mostrado na lupa (4x)
  const c = cl.getContext("2d");
  c.fillStyle = "#fff"; c.fillRect(0, 0, cl.width, cl.height);
  c.imageSmoothingEnabled = true; c.imageSmoothingQuality = "high";
  c.drawImage(ED.adHi, mx * S - lado / 2, my * S - lado / 2, lado, lado, 0, 0, cl.width, cl.height);
  lente.hidden = false;
  lente.style.left = `${ev.clientX + 18}px`; lente.style.top = `${ev.clientY - tam / 2}px`;
}
$("#btn-lupa").addEventListener("click", () => {
  LUPA.ligada = !LUPA.ligada; $("#btn-lupa").classList.toggle("ativo", LUPA.ligada);
  $("#cv-adesivo").classList.toggle("com-lupa", LUPA.ligada);
  if (!LUPA.ligada) { $("#lupa").hidden = true; LUPA.ultimo = null; }
});
$("#cv-adesivo").addEventListener("mousemove", (e) => { if (LUPA.ligada) { LUPA.ultimo = { clientX: e.clientX, clientY: e.clientY }; mostrarLupa(e); } });
$("#cv-adesivo").addEventListener("mouseleave", () => { $("#lupa").hidden = true; LUPA.ultimo = null; });
/* Imagem do cliente: zoom com a rodinha (só com o mouse em cima), arrastar move; o conta-gotas pega a cor
   exata do pixel da imagem original (não da tela), então ampliar não muda a cor escolhida */
const OR = { z: 1, x: 0, y: 0 };
function prepararOriginal() {
  const cv = $("#cv-original"), dpr = window.devicePixelRatio || 1;
  const w = cv.clientWidth || 340, h = cv.clientHeight || 240;
  if (cv.width !== Math.round(w * dpr) || cv.height !== Math.round(h * dpr)) { cv.width = Math.round(w * dpr); cv.height = Math.round(h * dpr); }
  return { cv, w, h, dpr };
}
function baseOriginal(w, h) { return Math.min(w / ED.img.naturalWidth, h / ED.img.naturalHeight); }
function zoomOriginalInteira() {
  if (!ED.img) return;
  const { w, h } = prepararOriginal(), k = baseOriginal(w, h);
  OR.z = 1; OR.x = (w - ED.img.naturalWidth * k) / 2; OR.y = (h - ED.img.naturalHeight * k) / 2;
  desenharOriginal();
}
function desenharOriginal() {
  const { cv, w, h, dpr } = prepararOriginal(), c = cv.getContext("2d");
  c.setTransform(1, 0, 0, 1, 0, 0); c.clearRect(0, 0, cv.width, cv.height);
  if (!ED.img) return;
  const k = baseOriginal(w, h) * OR.z;
  c.setTransform(dpr, 0, 0, dpr, 0, 0);
  // ampliando muito, mostra os pixels nítidos (sem borrar) para escolher a cor com precisão
  c.imageSmoothingEnabled = k * dpr < 3; c.imageSmoothingQuality = "high";
  c.drawImage(ED.img, OR.x, OR.y, ED.img.naturalWidth * k, ED.img.naturalHeight * k);
  $("#or-nivel").textContent = `${Math.round(OR.z * 100)}%`;
}
function zoomOriginalEm(px, py, novo) {
  if (!ED.img) return;
  novo = Math.max(1, Math.min(40, novo));
  if (novo === 1) return zoomOriginalInteira();
  OR.x = px - (px - OR.x) * (novo / OR.z); OR.y = py - (py - OR.y) * (novo / OR.z); OR.z = novo;
  desenharOriginal();
}
$("#cv-original").addEventListener("wheel", (e) => {
  if (!ED.img) return;
  e.preventDefault();   // só amplia com o mouse em cima do quadro (fora dele a página rola normalmente)
  const r = e.currentTarget.getBoundingClientRect();
  zoomOriginalEm(e.clientX - r.left, e.clientY - r.top, OR.z * (e.deltaY < 0 ? 1.25 : 0.8));
}, { passive: false });
$("#or-mais").addEventListener("click", () => { const { w, h } = prepararOriginal(); zoomOriginalEm(w / 2, h / 2, OR.z * 1.5); });
$("#or-menos").addEventListener("click", () => { const { w, h } = prepararOriginal(); zoomOriginalEm(w / 2, h / 2, OR.z / 1.5); });
$("#or-ajustar").addEventListener("click", zoomOriginalInteira);
let orArraste = null;
$("#cv-original").addEventListener("pointerdown", (e) => {
  orArraste = { x0: e.clientX, y0: e.clientY, ox: OR.x, oy: OR.y, moveu: false };
  e.currentTarget.setPointerCapture(e.pointerId);
});
$("#cv-original").addEventListener("pointermove", (e) => {
  if (!orArraste || OR.z === 1) return;
  const dx = e.clientX - orArraste.x0, dy = e.clientY - orArraste.y0;
  if (Math.abs(dx) + Math.abs(dy) > 3) orArraste.moveu = true;
  if (orArraste.moveu) { OR.x = orArraste.ox + dx; OR.y = orArraste.oy + dy; desenharOriginal(); }
});
$("#cv-original").addEventListener("pointerup", (e) => {
  const a = orArraste; orArraste = null;
  if (!a || a.moveu || !ED.gotas || !ED.img) return;
  // pixel da imagem original sob o mouse
  const r = e.currentTarget.getBoundingClientRect(), { w, h } = prepararOriginal(), k = baseOriginal(w, h) * OR.z;
  const ix = Math.floor((e.clientX - r.left - OR.x) / k), iy = Math.floor((e.clientY - r.top - OR.y) / k);
  if (ix < 0 || iy < 0 || ix >= ED.img.naturalWidth || iy >= ED.img.naturalHeight) return;
  if (!ED.imgPx) { const o = document.createElement("canvas"); o.width = ED.img.naturalWidth; o.height = ED.img.naturalHeight; o.getContext("2d").drawImage(ED.img, 0, 0); ED.imgPx = o.getContext("2d"); }
  const px = ED.imgPx.getImageData(ix, iy, 1, 1).data;
  if (px[3] === 0) return;
  ED.aj.cor = "#" + [px[0], px[1], px[2]].map((v) => v.toString(16).padStart(2, "0")).join("");
  ED.aj.cor_definida = true; ED.gotas = false; $("#cv-original").classList.remove("gotas"); $("#btn-conta-gotas").classList.remove("ativo"); $("#dica-conta-gotas").hidden = true;
  syncCampos(); desenharAdesivo();
});
$("#btn-conta-gotas").addEventListener("click", () => { ED.gotas = !ED.gotas; $("#cv-original").classList.toggle("gotas", ED.gotas); $("#btn-conta-gotas").classList.toggle("ativo", ED.gotas); $("#dica-conta-gotas").hidden = !ED.gotas; });
$("#btn-cor-borda").addEventListener("click", () => { if (ED.info) { ED.aj.cor = ED.info.cor_borda; ED.aj.cor_definida = true; syncCampos(); desenharAdesivo(); } });
$("#aj-cor").addEventListener("input", (e) => { ED.aj.cor = e.target.value; ED.aj.cor_definida = true; $("#aj-cor-txt").value = e.target.value; desenharAdesivo(); });
$("#aj-cor-txt").addEventListener("change", (e) => { const v = e.target.value.trim(); if (/^#?[0-9a-f]{6}$/i.test(v)) { ED.aj.cor = v.startsWith("#") ? v : "#" + v; ED.aj.cor_definida = true; syncCampos(); desenharAdesivo(); } });
$("#aj-modo").addEventListener("change", (e) => { ED.aj.modo = e.target.value; ED.aj.encaixe = ED.aj.modo === "preparada" ? "cobrir" : "conter"; syncCampos(); desenharAdesivo(); });
$("#aj-encaixe").addEventListener("change", (e) => { ED.aj.encaixe = e.target.value; desenharAdesivo(); });
$("#aj-zoom").addEventListener("input", (e) => { ED.aj.zoom = +e.target.value; desenharAdesivo(); });
$("#aj-dx").addEventListener("input", (e) => { ED.aj.dx = +e.target.value || 0; desenharAdesivo(); });
$("#aj-dy").addEventListener("input", (e) => { ED.aj.dy = +e.target.value || 0; desenharAdesivo(); });
$("#aj-centro").addEventListener("click", () => { ED.aj.dx = 0; ED.aj.dy = 0; ED.aj.zoom = 1; syncCampos(); desenharAdesivo(); });
(() => { // arrastar e zoom com a roda
  const cv = $("#cv-adesivo"); let arr = null;
  const mmPorPx = () => (ED.gab ? (Math.max(ED.gab.corte_mm.largura, ED.gab.corte_mm.altura) + 2 * ED.gab.sangria_mm) / ((cv.clientWidth || 276) - 40) : 0.1);
  cv.addEventListener("mousedown", (e) => (arr = { x: e.clientX, y: e.clientY, dx: ED.aj.dx, dy: ED.aj.dy }));
  window.addEventListener("mouseup", () => (arr = null));
  window.addEventListener("mousemove", (e) => { if (!arr) return; ED.aj.dx = arr.dx + (e.clientX - arr.x) * mmPorPx(); ED.aj.dy = arr.dy + (e.clientY - arr.y) * mmPorPx(); syncCampos(); desenharAdesivo(); });
  cv.addEventListener("wheel", (e) => { e.preventDefault(); ED.aj.zoom = Math.max(0.2, Math.min(3, ED.aj.zoom * (e.deltaY < 0 ? 1.03 : 0.97))); syncCampos(); desenharAdesivo(); });
})();
async function atualizarFolha() {
  const i = ED.item;
  const semMolde = !i.gabarito;
  $("#folha-vazia").hidden = !semMolde; $("#img-folha").hidden = semMolde;
  $("#pg-ant").hidden = $("#pg-prox").hidden = semMolde; $("#pg-num").textContent = "";
  $("#zoom-ctrl").hidden = semMolde;
  if (semMolde) {
    $("#folha-plt").textContent = "";
    $("#folha-vazia").innerHTML = `<div class="sem-molde"><b>Ainda não há molde de ${esc(i.tamanho_mm ? cm(i.tamanho_mm) : "")} ${esc(i.formato || "")}</b>
      <p>A folha inteira aparece aqui depois que o molde desse tamanho for cadastrado (posições dos adesivos, marcas e arquivo de corte do Corel).
      O adesivo ao lado já pode ser ajustado.</p>
      <button class="primario" id="ir-cadastrar-molde">Cadastrar molde</button></div>`;
    $("#ir-cadastrar-molde").addEventListener("click", () => { $("#modal").hidden = true; abrirAba("gabaritos"); });
    return;
  }
  const url = `/api/lotes/${S.lote.id}/itens/${i.id}/previa.png?pagina=${ED.pagina}&largura=1100&ajuste=${encodeURIComponent(JSON.stringify(ED.aj))}`;
  $("#folha-plt").textContent = "montando a folha…";
  ED.urlFolha = url;
  const r = await fetch(url);
  if (!r.ok) { $("#folha-plt").textContent = "sem prévia"; return; }
  ED.total = +(r.headers.get("X-Total-Paginas") || 1);
  ZOOM.urlAlta = url.replace("largura=1100", "largura=3400"); ZOOM.alta = false;
  if (url !== ED.urlFolha) return;               // outra folha foi pedida enquanto esta carregava
  await trocarImagemFolha(URL.createObjectURL(await r.blob()));
  zoomAjustar();
  // já busca a versão em alta resolução: o zoom fica nítido na hora
  if (!ZOOM.carregandoAlta) carregarAlta();
  $("#pg-num").textContent = ` folha ${ED.pagina} de ${ED.total} `;
  $("#folha-plt").textContent = "Arquivo de corte: " + (r.headers.get("X-PLT") || i.gabarito.plt) + (i.gabarito.status === "demonstracao" ? " (molde de exemplo)" : "");
}
/* Zoom da folha inteira: rodinha do mouse amplia no ponto do mouse, arrastar move, "Ver legenda" vai direto nela */
const ZOOM = { z: 1, tx: 0, ty: 0, urlAlta: "", alta: false, carregandoAlta: false };
function trocarImagemFolha(src) {
  return new Promise((ok) => { const img = $("#img-folha"); img.onload = () => ok(); img.src = src; });
}
function encaixe() {
  const vista = $("#folha-vista"), img = $("#img-folha");
  const W = vista.clientWidth, H = vista.clientHeight, w = img.naturalWidth || 1, h = img.naturalHeight || 1;
  const s = Math.min((W - 24) / w, (H - 24) / h);
  return { W, H, s, fw: w * s, fh: h * s };
}
function aplicarZoom() {
  const e = encaixe();
  $("#folha-palco").style.transform = `translate(${ZOOM.tx}px, ${ZOOM.ty}px) scale(${e.s * ZOOM.z})`;
  $("#zoom-nivel").textContent = `${Math.round(ZOOM.z * 100)}%`;
  if (ZOOM.z > 1.4 && !ZOOM.alta && !ZOOM.carregandoAlta && ZOOM.urlAlta) carregarAlta();
}
async function carregarAlta() {   // troca pela imagem em alta resolução (letras miúdas nítidas no zoom)
  const url = ZOOM.urlAlta;
  ZOOM.carregandoAlta = true;
  const r = await fetch(url).catch(() => null);
  // só troca se ainda for a mesma folha (o ajuste pode ter mudado enquanto carregava)
  if (r && r.ok && url === ZOOM.urlAlta) { await trocarImagemFolha(URL.createObjectURL(await r.blob())); ZOOM.alta = true; aplicarZoom(); }
  ZOOM.carregandoAlta = false;
  if (url !== ZOOM.urlAlta && ZOOM.urlAlta && !ZOOM.alta) carregarAlta();
}
function zoomAjustar() {
  const e = encaixe();
  ZOOM.z = 1; ZOOM.tx = (e.W - e.fw) / 2; ZOOM.ty = (e.H - e.fh) / 2; aplicarZoom();
}
function zoomEm(px, py, novo) {
  novo = Math.max(1, Math.min(12, novo));
  ZOOM.tx = px - (px - ZOOM.tx) * (novo / ZOOM.z); ZOOM.ty = py - (py - ZOOM.ty) * (novo / ZOOM.z); ZOOM.z = novo;
  if (novo === 1) return zoomAjustar();
  aplicarZoom();
}
function zoomNoPonto(fx, fy, novo) {   // fx, fy = posição na folha (0 a 1)
  const e = encaixe(); ZOOM.z = novo;
  ZOOM.tx = e.W / 2 - fx * e.fw * novo; ZOOM.ty = e.H / 2 - fy * e.fh * novo; aplicarZoom();
}
(() => {
  const vista = $("#folha-vista"); let arr = null;
  vista.addEventListener("wheel", (ev) => {
    if ($("#img-folha").hidden) return;
    ev.preventDefault();
    const r = vista.getBoundingClientRect();
    zoomEm(ev.clientX - r.left, ev.clientY - r.top, ZOOM.z * (ev.deltaY < 0 ? 1.2 : 1 / 1.2));
  }, { passive: false });
  vista.addEventListener("mousedown", (ev) => { arr = { x: ev.clientX, y: ev.clientY, tx: ZOOM.tx, ty: ZOOM.ty }; vista.classList.add("arrastando"); });
  window.addEventListener("mouseup", () => { arr = null; vista.classList.remove("arrastando"); });
  window.addEventListener("mousemove", (ev) => { if (!arr) return; ZOOM.tx = arr.tx + ev.clientX - arr.x; ZOOM.ty = arr.ty + ev.clientY - arr.y; aplicarZoom(); });
  vista.addEventListener("dblclick", (ev) => {
    const r = vista.getBoundingClientRect();
    if (ZOOM.z > 1) zoomAjustar(); else zoomEm(ev.clientX - r.left, ev.clientY - r.top, 4);
  });
  const centro = () => [vista.clientWidth / 2, vista.clientHeight / 2];
  $("#zoom-mais").addEventListener("click", () => zoomEm(...centro(), ZOOM.z * 1.5));
  $("#zoom-menos").addEventListener("click", () => zoomEm(...centro(), ZOOM.z / 1.5));
  $("#zoom-ajustar").addEventListener("click", zoomAjustar);
  $("#zoom-legenda").addEventListener("click", () => {
    const g = ED.gab;
    if (!g || !g.legenda) return aviso("Este molde não tem área de legenda cadastrada.", true);
    const W = g.pagina.largura_mm, H = g.pagina.altura_mm;
    const y = g.origem === "inferior_esquerdo" ? H - g.legenda.y : g.legenda.y;
    zoomNoPonto(g.legenda.x / W, y / H, Math.min(12, Math.max(3, (W * 0.8) / g.legenda.largura * 1.6)));
  });
  window.addEventListener("resize", () => { if (!$("#modal").hidden) zoomAjustar(); });
})();
$("#pg-ant").addEventListener("click", () => { if (ED.pagina > 1) { ED.pagina--; atualizarFolha(); } });
$("#pg-prox").addEventListener("click", () => { if (ED.pagina < ED.total) { ED.pagina++; atualizarFolha(); } });
$("#btn-salvar-ajuste").addEventListener("click", async () => {
  const l = await tenta(() => api(`/api/lotes/${S.lote.id}/itens/${ED.item.id}`, { method: "PATCH", json: { ajuste: { ...ED.aj, editado: true } } }));
  if (l) { setLote(l); ED.item = l.itens.find((x) => x.id === ED.item.id); aviso("Ajuste salvo."); atualizarFolha(); }
});
$("#modal-fechar").addEventListener("click", () => { $("#modal").hidden = true; });

/* ------------------------------------------------------------------ SKUs */
async function carregarSkus() { S.skus = (await tenta(() => api("/api/skus"))) || []; renderSkus(); carregarCatalogo(); carregarLegenda(); }
async function carregarCatalogo(dados) {
  const r = dados || (await tenta(() => api("/api/catalogo"))); if (!r) return;
  const c = r.catalogo;
  $("#cat-tam").value = c.tamanhos_mm.join(", "); $("#cat-qtd").value = c.quantidades.join(", ");
  $("#cat-red").checked = c.formatos.includes("redondo"); $("#cat-qua").checked = c.formatos.includes("quadrado");
  $("#cat-extras").checked = !!r.completar_folha_padrao;
  $("#cat-nitidez").checked = r.nitidez_auto !== false;
  const cm = (mm) => `${mm / 10}×${mm / 10} cm`;
  $("#cobertura").innerHTML = `<div class="rolagem" style="overflow:auto"><table><tr><th>Formato</th><th>Tamanho</th><th>Gabarito cheio</th>${c.quantidades.map((q) => `<th>${fmt(q)} un.</th>`).join("")}</tr>
    ${r.cobertura.map((l) => `<tr><td>${esc(l.formato)}</td><td><b>${cm(l.tamanho_mm)}</b></td>
      <td>${l.gabarito ? `${esc(l.gabarito)}<br><small>${l.capacidade} por folha</small> <span class="plt">${esc(l.plt)}</span>${l.status === "demonstracao" ? ` <span class="tag demo">DEMO</span>` : l.status === "validado" ? ` <span class="tag ok">validado</span>` : ` <span class="tag pend">em validação</span>`}` : `<span class="tag erro">sem gabarito</span>`}</td>
      ${l.gabarito ? l.quantidades.map((q) => q.situacao === "exata" ? `<td><span class="tag ok">${q.cheias} folha(s)</span></td>`
        : q.situacao === "parcial" ? `<td><span class="tag ok">${q.cheias} + parcial ${q.resto}</span><br><span class="plt">${esc(q.parcial)}</span></td>`
        : `<td><span class="tag ok">${q.cheias + 1} folha(s)</span><br><small>+${q.extras_se_completar} de brinde</small></td>`).join("")
        : c.quantidades.map(() => "<td>—</td>").join("")}</tr>`).join("")}</table></div>`;
}
async function carregarLegenda(modelo) {
  const r = await tenta(() => api("/api/legenda/previa", { method: "POST", json: modelo !== undefined ? { modelo } : {} })); if (!r) return;
  if (modelo === undefined) $("#leg-modelo").value = r.modelo;
  $("#leg-campos").innerHTML = Object.entries(r.campos).map(([k, t]) => `<button class="mini" data-campo-leg="${k}" title="${esc(t)}">{${k}}</button>`).join("");
  $$("#leg-campos [data-campo-leg]").forEach((b) => b.addEventListener("click", () => {
    const inp = $("#leg-modelo"), pos = inp.selectionStart ?? inp.value.length;
    inp.value = inp.value.slice(0, pos) + `{${b.dataset.campoLeg}}` + inp.value.slice(pos); inp.focus(); carregarLegenda(inp.value);
  }));
  $("#leg-exemplos").innerHTML = r.exemplos.map((t) => `<div class="leg-amostra">${esc(t)}</div>`).join("");
  S.legPadrao = r.padrao;
}
$("#leg-modelo").addEventListener("input", (e) => carregarLegenda(e.target.value));
$("#btn-salvar-leg").addEventListener("click", async () => { const r = await tenta(() => api("/api/config", { method: "POST", json: { modelo_legenda: $("#leg-modelo").value } })); if (r) aviso("✓ Modelo da mini legenda salvo. Vale para os próximos PDFs."); });
$("#btn-leg-padrao").addEventListener("click", () => { $("#leg-modelo").value = S.legPadrao || ""; carregarLegenda($("#leg-modelo").value); });
$("#cat-extras").addEventListener("change", async (e) => {
  const r = await tenta(() => api("/api/config", { method: "POST", json: { completar_folha_padrao: e.target.checked } }));
  if (r) aviso(e.target.checked ? "Sobras de brinde ativado para lotes novos." : "Sobras de brinde desativado: lotes novos pedirão decisão na última folha.");
});
$("#cat-nitidez").addEventListener("change", async (e) => {
  const r = await tenta(() => api("/api/config", { method: "POST", json: { nitidez_auto: e.target.checked } }));
  if (r) aviso(e.target.checked ? "Nitidez automática ligada para os próximos PDFs." : "Nitidez automática desligada: o PDF usa a arte do cliente como veio.");
});
$("#btn-salvar-cat").addEventListener("click", async () => {
  const formatos = [["#cat-red", "redondo"], ["#cat-qua", "quadrado"]].filter(([i]) => $(i).checked).map(([, f]) => f);
  const r = await tenta(() => api("/api/catalogo", { method: "PUT", json: { tamanhos_mm: $("#cat-tam").value, quantidades: $("#cat-qtd").value, formatos } }));
  if (r) { carregarCatalogo(r); aviso("Catálogo salvo. Use 'Reaplicar tabela de SKUs' no lote aberto para reconhecer as variações."); }
});
function renderSkus() {
  const fmts = { variacao: "da variação", escolher: "escolher na linha", quadrado: "quadrado", redondo: "redondo" };
  $("#tabela-skus").innerHTML = `<table><tr><th>SKU</th><th>Variação (vazio = qualquer)</th><th>Tamanho (mm)</th><th>Adesivos por kit</th><th>Formato</th><th></th></tr>
  ${S.skus.map((r, k) => `<tr data-k="${k}"><td><input type="text" data-c="sku" value="${esc(r.sku)}"></td><td><input type="text" data-c="variacao" value="${esc(r.variacao)}" style="width:100%"></td>
    <td><input type="number" data-c="tamanho_mm" value="${r.tamanho_mm ?? ""}"></td><td><input type="number" data-c="unidades_kit" value="${r.unidades_kit ?? ""}"></td>
    <td><select data-c="formato">${Object.entries(fmts).map(([v, t]) => `<option value="${v}" ${r.formato === v ? "selected" : ""}>${t}</option>`).join("")}</select></td>
    <td><button class="mini" data-rm>remover</button></td></tr>`).join("")}</table>`;
  $$("#tabela-skus tr[data-k]").forEach((tr) => {
    const r = S.skus[+tr.dataset.k];
    $$("[data-c]", tr).forEach((i) => i.addEventListener("change", () => (r[i.dataset.c] = i.value)));
    $("[data-rm]", tr).addEventListener("click", () => { S.skus.splice(+tr.dataset.k, 1); renderSkus(); });
  });
}
$("#btn-add-sku").addEventListener("click", () => { S.skus.push({ sku: "", variacao: "", tamanho_mm: 40, unidades_kit: 50, formato: "variacao" }); renderSkus(); });
$("#btn-salvar-skus").addEventListener("click", async () => {
  const r = await tenta(() => api("/api/skus", { method: "PUT", json: S.skus }));
  if (r) { S.skus = r; renderSkus(); aviso("Tabela de SKUs salva. Use 'Reaplicar tabela de SKUs' no lote aberto."); }
});

/* ------------------------------------------------------------------ gabaritos */
/* Datas do molde: cadastrado em… e cada mudança de status (em teste -> validado) */
const NOME_STATUS = { demonstracao: "exemplo", em_validacao: "em teste", validado: "validado" };
const dataHora = (iso) => { const d = new Date(iso); return isNaN(d) ? "" : `${d.toLocaleDateString("pt-BR")} ${d.toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" })}`; };
function datasMolde(g) {
  if (g.status === "demonstracao") return "";
  const h = g.historico_status || [], val = [...h].reverse().find((x) => x.status === "validado");
  return `<small class="gab-datas">📅 Cadastrado em ${esc(dataHora(g.criado) || "?")}${g.status === "validado" && val ? `<br>✓ Validado em ${esc(dataHora(val.em))}` : ""}</small>`;
}
function historicoMolde(g) {
  const h = g.historico_status || [];
  if (!h.length) return "";
  return `<div class="gab-historico"><b>Histórico do molde</b><ul>${h.map((x, k) => `<li>${esc(dataHora(x.em))} · ${k === 0 ? "cadastrado" : "passou para"} <span class="tag ${({ demonstracao: "demo", em_validacao: "pend", validado: "ok" })[x.status] || ""}">${esc(NOME_STATUS[x.status] || x.status)}</span></li>`).join("")}</ul></div>`;
}
async function carregarGabaritos() {
  S.gabaritos = (await tenta(() => api("/api/gabaritos"))) || [];
  const st = { demonstracao: "demo", em_validacao: "pend", validado: "ok" };
  $("#lista-gabaritos").innerHTML = S.gabaritos.map((g) => `<div class="gab-item ${S.gabAtual === g.id ? "ativo" : ""}" data-id="${g.id}">
    <b>${esc(g.nome)}</b> <span class="tag ${st[g.status]}">${({ demonstracao: "exemplo", em_validacao: "em teste", validado: "validado" })[g.status] || g.status}</span><br>
    <small>${g.capacidade} posições · ${g.corte_mm.largura}×${g.corte_mm.altura} mm ${g.formato} · ${g.tipo}</small><br><span class="plt">${esc(g.plt || "sem PLT")}</span>
    ${datasMolde(g)}
    ${g.validacao.erros.length ? `<span class="tag erro">${g.validacao.erros.length} erro(s)</span>` : ""}
    ${g.status === "demonstracao" ? "" : g.plt_conferencia ? (g.plt_conferencia.ok ? `<span class="tag ok">✂ PLT conferido</span>` : g.plt_conferencia.ok === null ? `<span class="tag pend">✂ PLT não lido</span>` : `<span class="tag erro">✂ PLT não confere</span>`) : `<span class="tag pend">✂ PLT não conferido</span>`}</div>`).join("");
  $$(".gab-item").forEach((d) => d.addEventListener("click", () => { S.gabAtual = d.dataset.id; carregarGabaritos(); }));
  const g = S.gabaritos.find((x) => x.id === S.gabAtual);
  if (g || !$("#form-gab").innerHTML) formGab(g || null);
}
function resultadoBase(b) {
  const quando = b.data ? new Date(b.data).toLocaleString("pt-BR") : "";
  return `<p class="st ok">✓ PDF do molde atualizado <small>${b.arquivo ? `· ${esc(b.arquivo)} ` : ""}· ${esc(quando)}${b.adesivos ? ` · ${b.adesivos} adesivos` : ""}</small></p>`;
}
function resultadoPlt(c) {
  const quando = c.data ? new Date(c.data).toLocaleString("pt-BR") : "";
  return `<p class="st ${c.ok ? "ok" : c.ok === null ? "atencao" : "erro"}">${c.ok ? "✓" : "⚠"} ${esc(c.resumo)} <small>· ${esc(c.arquivo || "")} · ${esc(quando)}</small></p>
    <ul class="lista-ok">${(c.itens || []).map(([ok, t]) => `<li class="${ok ? "" : "avisos"}">${ok ? "✓" : "⚠"} ${esc(t)}</li>`).join("")}</ul>`;
}
function formGab(g) {
  const n = g || { nome: "", status: "em_validacao", tipo: "cheia", pagina: { largura_mm: 320, altura_mm: 450 }, origem: "superior_esquerdo", formato: "quadrado",
    corte_mm: { largura: 40, altura: 40 }, sangria_mm: 1, plt: "", camada_base: "acima", posicoes: [], legenda: { x: 160, y: 444, largura: 150, altura: 5, fonte_pt: 7, rotacao: 0, destacavel: false }, observacoes: "" };
  const lg = n.legenda || { x: "", y: "", largura: "", altura: "", fonte_pt: 7, rotacao: 0, destacavel: false };
  const sel = (id, ops, v) => `<select id="${id}">${ops.map(([a, b]) => `<option value="${a}" ${String(v) === String(a) ? "selected" : ""}>${b}</option>`).join("")}</select>`;
  $("#titulo-form-gab").textContent = g ? `Molde: ${g.nome}` : "Novo molde";
  S.legTopo = undefined;      // só muda quando um PDF do Corel novo é lido
  setTimeout(() => { const f = $("#form-gab"); if (g && f && !$(".gab-historico", f)) f.insertAdjacentHTML("afterbegin", historicoMolde(g)); }, 0);
  S.baseToken = null;
  $("#form-gab").innerHTML = `
  <div class="jeito-facil">
    <b>Jeito fácil: envie o PDF do Corel</b>
    <p>No Corel, exporte o layout da folha <b>com as marcas e com os contornos de corte</b> (Arquivo → Exportar → PDF, tamanho real).
      O Grafizza acha a posição de cada adesivo, gera o PDF-base sem os contornos e sugere a faixa da legenda.</p>
    <label class="soltar mini-soltar"><input type="file" id="g-ref" accept=".pdf" hidden><span>📄 <u>Escolher o PDF do Corel</u></span></label>
    ${g && g.base_info ? resultadoBase(g.base_info) : ""}
    <div id="g-ref-res"></div>
  </div>
  <fieldset><legend>Identificação</legend><div class="campos">
    <label>Nome <input type="text" id="g-nome" value="${esc(n.nome)}" placeholder="4×4 quadrado 70 (folha cheia) SRA3"></label>
    <label>Status ${sel("g-status", [["em_validacao", "em validação"], ["validado", "validado (impresso e recortado)"], ["demonstracao", "demonstração"]], n.status)}</label>
    <label>Tipo ${sel("g-tipo", [["cheia", "folha cheia"], ["parcial", "folha parcial"]], n.tipo)}</label>
    <label>Nome exato do PLT no U Disk <input type="text" id="g-plt" value="${esc(n.plt)}" placeholder="SRA3_4X4_Q70.PLT"></label>
  </div></fieldset>
  <fieldset><legend>Página e coordenadas</legend><div class="campos">
    <label>Largura da página (mm) <input type="number" step="0.01" id="g-pw" value="${n.pagina.largura_mm}"></label>
    <label>Altura da página (mm) <input type="number" step="0.01" id="g-ph" value="${n.pagina.altura_mm}"></label>
    <label>Origem das coordenadas ${sel("g-origem", [["superior_esquerdo", "canto superior esquerdo (y para baixo)"], ["inferior_esquerdo", "canto inferior esquerdo (y para cima)"]], n.origem)}</label>
    <label>Marcas do PDF-base ${sel("g-camada", [["acima", "por cima das artes"], ["abaixo", "por baixo das artes"]], n.camada_base)}</label>
    <label style="grid-column:span 2">PDF-base com as marcas (exportado do Corel, 1 página) <input type="file" id="g-base" accept=".pdf"><small id="g-base-info">${g && g.base_pdf ? "PDF-base cadastrado. Envie outro só para substituir." : "Nenhum PDF-base."}</small></label>
  </div><p class="dica">Orientação: ${n.pagina.altura_mm >= n.pagina.largura_mm ? "retrato" : "paisagem"} (definida por largura × altura). A página do PDF gerado terá exatamente esse tamanho.</p></fieldset>
  <fieldset><legend>Adesivo</legend><div class="campos">
    <label>Formato ${sel("g-formato", [["quadrado", "quadrado"], ["redondo", "redondo"]], n.formato)}</label>
    <label>Corte: largura / diâmetro (mm) <input type="number" step="0.01" id="g-cw" value="${n.corte_mm.largura}"></label>
    <label>Corte: altura (mm) <input type="number" step="0.01" id="g-ch" value="${n.corte_mm.altura}"></label>
    <label>Sangria por lado (mm) <input type="number" step="0.1" id="g-s" value="${n.sangria_mm}"></label>
  </div></fieldset>
  <fieldset><legend>Legenda (faixa de descarte)</legend><div class="campos">
    <label>Centro X (mm) <input type="number" step="0.01" id="g-lx" value="${lg.x}"></label><label>Centro Y (mm) <input type="number" step="0.01" id="g-ly" value="${lg.y}"></label>
    <label>Largura (mm) <input type="number" step="0.01" id="g-lw" value="${lg.largura}"></label><label>Altura (mm) <input type="number" step="0.01" id="g-lh" value="${lg.altura}"></label>
    <label>Fonte (pt) <input type="number" step="0.5" id="g-lf" value="${lg.fonte_pt}"></label>
    <label>Rotação ${sel("g-lr", [[0, "0°"], [90, "90°"], [180, "180°"], [270, "270°"]], lg.rotacao)}</label>
    <label style="grid-column:span 2"><span><input type="checkbox" id="g-ld" ${lg.destacavel ? "checked" : ""}> Legenda destacável (marque só se o PLT tem o contorno da legenda)</span></label>
  </div></fieldset>
  <fieldset><legend>Posições: centros dos adesivos em mm (<span id="g-npos">${n.posicoes.length}</span>)</legend>
    <p class="dica">Uma linha por posição: <code>n;x;y</code> (ou <code>x;y</code>), medidas do Corel na origem escolhida. Pode colar do Excel.</p>
    <textarea id="g-pos" rows="10">${n.posicoes.map((p) => `${p.n};${p.x};${p.y}`).join("\n")}</textarea>
    <div class="linha"><small>Ajudante de grade regular:</small> colunas <input type="number" id="gr-c" value="7" style="width:55px"> linhas <input type="number" id="gr-l" value="10" style="width:55px">
      1º centro X <input type="number" id="gr-x" step="0.01" style="width:75px"> Y <input type="number" id="gr-y" step="0.01" style="width:75px">
      passo X <input type="number" id="gr-px" step="0.01" style="width:75px"> passo Y <input type="number" id="gr-py" step="0.01" style="width:75px"> <button type="button" id="gr-ok" class="mini">Preencher</button></div>
  </fieldset>
  <label>Observações <textarea id="g-obs" rows="2">${esc(n.observacoes || "")}</textarea></label>
  ${g ? `<div class="jeito-facil conferir-plt"><b>✂ Conferir o arquivo de corte (PLT)</b>
    <p>Envie o PLT que vai no U Disk. O Grafizza confere se ele bate com este molde: quantidade, tamanho, formato,
      espaçamento dos adesivos e o contorno da mini legenda. Se for o PLT errado, ele avisa.</p>
    <label class="soltar mini-soltar"><input type="file" id="g-plt-arq" accept=".plt,.PLT,.hpgl,.hpg,.txt" hidden><span>✂ <u>Escolher o arquivo .PLT</u></span></label>
    <div id="g-plt-res">${g.plt_conferencia ? resultadoPlt(g.plt_conferencia) : ""}</div></div>` : ""}
  ${g ? `<div class="${g.validacao.erros.length ? "erros" : ""}"><b>Validação:</b> ${g.validacao.erros.length ? `<ul>${g.validacao.erros.map((e) => `<li>${esc(e)}</li>`).join("")}</ul>` : "sem erros."}</div>
    ${g.validacao.avisos.length ? `<ul class="avisos">${g.validacao.avisos.slice(0, 8).map((e) => `<li>${esc(e)}</li>`).join("")}</ul>` : ""}` : ""}
  <div class="linha"><button type="button" class="primario" id="g-salvar">Salvar e validar</button>
    ${g ? `<a href="/api/gabaritos/${g.id}/conferencia.pdf" target="_blank"><button type="button">PDF de conferência</button></a>
    <button type="button" id="g-dup">Duplicar (ex.: criar folha parcial)</button><button type="button" id="g-del">Excluir</button>` : ""}</div>
  ${g ? `<h4>Prévia (base + corte em vermelho + sangria em azul + legenda em verde)</h4><img src="/api/gabaritos/${g.id}/previa.png?largura=700&t=${Date.now()}" style="max-width:100%;border:1px solid #ccc">` : ""}`;
  // nome do PLT copiado da pasta costuma vir sem ".plt": completa sozinho (sem duplicar se já tiver)
  const completarPlt = () => { const c = $("#g-plt"), v = c.value.trim(); c.value = v && !/\.plt$/i.test(v) ? `${v.replace(/\.$/, "")}.plt` : v; };
  $("#g-plt").addEventListener("change", completarPlt);
  $("#g-plt").addEventListener("blur", completarPlt);
  $("#g-plt").addEventListener("paste", () => setTimeout(completarPlt, 0));
  $("#g-pos").addEventListener("input", (e) => ($("#g-npos").textContent = e.target.value.split("\n").filter((l) => /\d/.test(l)).length));
  $("#g-ref").addEventListener("change", async (e) => {
    const arq = e.target.files[0]; if (!arq) return;
    $("#g-ref-res").innerHTML = `<p class="dica">Lendo o PDF…</p>`;
    const fd = new FormData(); fd.append("arquivo", arq);
    const r = await tenta(() => api("/api/gabaritos/ler-referencia", { method: "POST", body: fd }));
    if (!r) { $("#g-ref-res").innerHTML = ""; return; }
    aviso(`✓ PDF do molde lido: ${r.posicoes.length} adesivos ${r.formato}s de ${String(r.tamanho_mm).replace(".", ",")} mm.`, false, 6000);
    S.baseToken = r.token; S.baseNome = arq.name; S.legTopo = r.legenda_topo || null;
    $("#g-pw").value = r.pagina.largura_mm; $("#g-ph").value = r.pagina.altura_mm; $("#g-origem").value = "superior_esquerdo";
    $("#g-formato").value = r.formato; $("#g-cw").value = r.tamanho_mm; $("#g-ch").value = r.tamanho_mm;
    $("#g-pos").value = r.posicoes.map((p) => `${p.n};${p.x};${p.y}`).join("\n"); $("#g-npos").textContent = r.posicoes.length;
    if (r.legenda) { $("#g-lx").value = r.legenda.x; $("#g-ly").value = r.legenda.y; $("#g-lw").value = r.legenda.largura; $("#g-lh").value = r.legenda.altura; $("#g-lf").value = r.legenda.fonte_pt; $("#g-lr").value = r.legenda.rotacao || 0; $("#g-ld").checked = !!r.legenda.destacavel; }
    if (!$("#g-nome").value.trim()) $("#g-nome").value = `${cm(r.tamanho_mm * 10 / 10)} ${r.formato} ${r.posicoes.length} (folha cheia) SRA3`.replace(" cm ", " ");
    const ok = (t) => `<li>✓ ${t}</li>`, av = (t) => `<li class="avisos">⚠ ${t}</li>`;
    $("#g-ref-res").innerHTML = `<ul class="lista-ok">
      ${ok(`Encontrei <b>${r.posicoes.length} adesivos ${esc(r.formato)}s de ${String(r.tamanho_mm).replace(".", ",")} mm</b>`)}
      ${ok(`Folha de ${String(r.pagina.largura_mm).replace(".", ",")} × ${String(r.pagina.altura_mm).replace(".", ",")} mm`)}
      ${r.contornos_removidos >= r.posicoes.length ? ok("PDF-base gerado sem os contornos (só marcas)") : av("Não consegui tirar os contornos do PDF (estão agrupados). Desagrupe no Corel ou envie o PDF-base separado abaixo.")}
      ${r.legenda_do_corel ? ok("Contorno da mini legenda encontrado: o texto vai entrar inteiro dentro dele (legenda destacável)")
        : r.legenda ? ok("Faixa da legenda sugerida junto da borda (sem contorno de corte)") : av("Não achei espaço livre para a legenda: preencha a faixa abaixo.")}
      ${r.legenda_topo ? ok("Mini legenda de cima também encontrada: na folha compartilhada ela identifica o pedido de cima") : ""}
      ${r.borda_descarte ? ok("Borda de descarte encontrada (é só corte, não vai ser impressa)") : ""}
      ${r.rotacao ? av(`O PDF veio com a página girada (${r.rotacao}°). Confira a orientação.`) : ""}
    </ul><p><b>Falta só:</b> escrever o <b>nome exato do arquivo de corte (PLT)</b>, clicar em <b>Salvar e validar</b> e depois conferir o PLT logo abaixo.</p>`;
    $("#g-plt").focus();
  });
  $("#g-base").addEventListener("change", async (e) => {
    const fd = new FormData(); fd.append("arquivo", e.target.files[0]);
    const inf = await tenta(() => api("/api/pdf-info", { method: "POST", body: fd }));
    if (inf) aviso(`✓ PDF-base recebido: ${e.target.files[0].name}`, false, 6000);
    if (inf) $("#g-base-info").textContent = `PDF: ${inf.paginas} página(s), ${inf.largura_mm} × ${inf.altura_mm} mm${inf.rotacao ? `, rotação ${inf.rotacao}°` : ""}`;
  });
  $("#gr-ok").addEventListener("click", () => {
    const v = (id) => parseFloat($(id).value.replace(",", "."));
    const [c, l, x, y, px, py] = ["#gr-c", "#gr-l", "#gr-x", "#gr-y", "#gr-px", "#gr-py"].map(v);
    if ([c, l, x, y, px, py].some(isNaN)) return aviso("Preencha todos os campos da grade.", true);
    const out = []; let k = 1; for (let r = 0; r < l; r++) for (let q = 0; q < c; q++) out.push(`${k++};${+(x + q * px).toFixed(4)};${+(y + r * py).toFixed(4)}`);
    $("#g-pos").value = out.join("\n"); $("#g-npos").textContent = out.length;
  });
  $("#g-salvar").addEventListener("click", () => salvarGab(g));
  const arqPlt = $("#g-plt-arq");
  if (arqPlt) arqPlt.addEventListener("change", async (e) => {
    const f = e.target.files[0]; if (!f) return;
    const fd = new FormData(); fd.append("arquivo", f);
    const r = await tenta(() => api(`/api/gabaritos/${g.id}/conferir-plt`, { method: "POST", body: fd }));
    if (!r) return;
    aviso(r.ok ? "✓ O PLT confere com o molde." : r.ok === null ? "⚠ Não consegui ler este PLT (formato diferente). A produção não fica travada." : "⚠ O PLT NÃO confere com o molde. Veja os detalhes.", r.ok === false, 9000);
    S.loteDesatualizado = true; S.gabAtual = g.id; $("#form-gab").innerHTML = ""; await carregarGabaritos();
    // mostra o resultado da conferência (confere / não confere) bem à vista
    const res = $("#g-plt-res");
    if (res) { res.classList.add("destaque-res"); res.scrollIntoView({ behavior: "smooth", block: "center" }); setTimeout(() => res.classList.remove("destaque-res"), 4000); }
  });
  if (g) {
    $("#g-del").addEventListener("click", async () => { if (await confirmar("Excluir este molde?", `<b>${esc(g.nome || "")}</b><br>Os lotes já gerados continuam guardados.`, "Excluir")) { await api(`/api/gabaritos/${g.id}`, { method: "DELETE" }); S.loteDesatualizado = true; S.gabAtual = null; $("#form-gab").innerHTML = ""; carregarGabaritos(); } });
    $("#g-dup").addEventListener("click", () => { formGab(null); preencherDe(g); });
  }
}
function preencherDe(g) {
  $("#g-nome").value = g.nome + " (cópia)"; $("#g-tipo").value = "parcial"; $("#g-pw").value = g.pagina.largura_mm; $("#g-ph").value = g.pagina.altura_mm;
  $("#g-origem").value = g.origem; $("#g-formato").value = g.formato; $("#g-cw").value = g.corte_mm.largura; $("#g-ch").value = g.corte_mm.altura; $("#g-s").value = g.sangria_mm;
  $("#g-pos").value = g.posicoes.map((p) => `${p.n};${p.x};${p.y}`).join("\n"); $("#g-npos").textContent = g.posicoes.length;
  if (g.legenda) { $("#g-lx").value = g.legenda.x; $("#g-ly").value = g.legenda.y; $("#g-lw").value = g.legenda.largura; $("#g-lh").value = g.legenda.altura; $("#g-lf").value = g.legenda.fonte_pt; $("#g-lr").value = g.legenda.rotacao; }
  aviso("Cópia criada no formulário: remova as posições que não existem no PLT parcial, envie o PDF-base parcial e informe o PLT.");
}
async function salvarGab(g) {
  const num = (id) => { const v = $(id).value; return v === "" ? null : parseFloat(String(v).replace(",", ".")); };
  const dados = {
    id: g ? g.id : undefined, nome: $("#g-nome").value.trim() || "Sem nome", status: $("#g-status").value, tipo: $("#g-tipo").value, plt: $("#g-plt").value.trim(),
    pagina: { largura_mm: num("#g-pw"), altura_mm: num("#g-ph") }, origem: $("#g-origem").value, camada_base: $("#g-camada").value,
    formato: $("#g-formato").value, corte_mm: { largura: num("#g-cw"), altura: num("#g-ch") }, sangria_mm: num("#g-s"),
    legenda: num("#g-lx") == null ? null : { x: num("#g-lx"), y: num("#g-ly"), largura: num("#g-lw"), altura: num("#g-lh"), fonte_pt: num("#g-lf"), rotacao: +$("#g-lr").value, destacavel: $("#g-ld").checked },
    legenda_topo: S.legTopo !== undefined ? S.legTopo : (g ? g.legenda_topo || null : null),
    posicoes_texto: $("#g-pos").value, observacoes: $("#g-obs").value, criado: g ? g.criado : undefined, validado_em: g ? g.validado_em : undefined,
  };
  if (g && g.base_pdf) dados.base_pdf = g.base_pdf;
  if (S.baseToken && !$("#g-base").files[0]) { dados.base_token = S.baseToken; dados.base_nome = S.baseNome || ""; }
  const fd = new FormData(); fd.append("gabarito", JSON.stringify(dados));
  if ($("#g-base").files[0]) fd.append("base_pdf", $("#g-base").files[0]);
  const r = await tenta(() => api("/api/gabaritos", { method: "POST", body: fd }));
  if (r) { S.loteDesatualizado = true; S.gabAtual = r.id; S.baseToken = null; aviso(r.validacao.erros.length ? `⚠ Molde salvo, mas com ${r.validacao.erros.length} problema(s): veja abaixo.` : "✓ Molde salvo e conferido.", !!r.validacao.erros.length, 6000); $("#form-gab").innerHTML = ""; carregarGabaritos(); }
}
$("#btn-novo-gab").addEventListener("click", () => { S.gabAtual = null; formGab(null); carregarGabaritos(); });
$("#btn-recriar-demo").addEventListener("click", async () => { await tenta(() => api("/api/gabaritos/demo", { method: "POST" })); S.loteDesatualizado = true; carregarGabaritos(); });

/* ------------------------------------------------------------------ clientes e contatos */
const CLI = { lista: [], aberto: null };
async function carregarClientes() {
  const r = await tenta(() => api("/api/clientes"));
  if (!r) return;
  CLI.lista = r; renderClientes();
}
function renderClientes() {
  const busca = $("#cli-busca").value.trim().toLowerCase(), soVolta = $("#cli-so-voltaram").checked, soCt = $("#cli-so-contato").checked;
  const temCt = (c) => c.contato && ["whatsapp", "instagram", "email", "obs"].some((k) => c.contato[k]);
  const lista = CLI.lista.filter((c) => (!soVolta || c.compras > 1) && (!soCt || temCt(c)) && (!busca ||
    [c.usuario, c.plataforma, ...c.pedidos.map((p) => p.pedido), ...Object.values(c.contato || {})].join(" ").toLowerCase().includes(busca)));
  const voltaram = CLI.lista.filter((c) => c.compras > 1).length;
  $("#cli-total").textContent = `${plural(CLI.lista.length, "cliente", "clientes")} · ${plural(voltaram, "voltou a comprar", "voltaram a comprar")}`;
  $("#cli-lista").innerHTML = lista.length ? `<ul class="lista-simples cli-itens">${lista.slice(0, 300).map((c) => {
    const ct = c.contato || {};
    const resumoCt = [ct.whatsapp && `📱 ${esc(ct.whatsapp)}`, ct.instagram && `📷 ${esc(ct.instagram)}`, ct.email && `✉ ${esc(ct.email)}`].filter(Boolean).join(" · ");
    const aberto = CLI.aberto === c.chave;
    return `<li class="cli-item ${aberto ? "aberto" : ""}"><div class="cli-linha">
      <div style="flex:1"><span class="${c.compras > 1 ? "cliente-volta" : ""}">👤 ${esc(c.usuario)}</span> ${seloCanal(c.plataforma)}
        ${c.compras > 1 ? `<b class="selo-volta cliente-volta">🔁 ${c.compras} compras</b>` : `<small class="dica">1 compra</small>`}
        <br><small class="dica">Última: ${esc(c.ultima_data ? fmtData(c.ultima_data) : (c.ultima ? new Date(c.ultima).toLocaleDateString("pt-BR") : ""))} · pedido ${esc(c.pedidos[0] ? c.pedidos[0].pedido : "")}</small>
        ${resumoCt || ct.obs ? `<div class="cli-ct">📇 ${resumoCt}${ct.obs ? `${resumoCt ? " · " : ""}<i>${esc(ct.obs)}</i>` : ""}</div>` : ""}</div>
      <button class="mini" data-cli="${esc(c.chave)}">${aberto ? "Fechar" : temCt(c) ? "📇 Editar contato" : "📇 Anotar contato"}</button></div>
      ${aberto ? `<div class="cli-form" data-form="${esc(c.chave)}">
        <div class="campos">
          <label>WhatsApp <input data-c="whatsapp" value="${esc(ct.whatsapp || "")}" placeholder="(14) 99999-9999"></label>
          <label>Instagram <input data-c="instagram" value="${esc(ct.instagram || "")}" placeholder="@perfil"></label>
          <label>E-mail <input data-c="email" value="${esc(ct.email || "")}" placeholder="nome@email.com"></label>
        </div>
        <label class="cli-obs">Observação <input data-c="obs" value="${esc(ct.obs || "")}" placeholder="ex.: chamou no WhatsApp em 22/12, gosta de arte dourada"></label>
        <p class="dica">Anote só o que o cliente te passou por vontade própria. Para apagar o contato, deixe os campos vazios e salve.</p>
        <div class="linha"><button class="primario" data-salvar-cli="${esc(c.chave)}">Salvar contato</button></div>
        <details><summary class="dica">Compras (${c.compras})</summary><ul class="cli-pedidos">${c.pedidos.map((p) => `<li>Pedido ${esc(p.pedido)}${p.data ? " · " + esc(fmtData(p.data)) : ""}${p.lote ? " · lote " + esc(p.lote) : ""}</li>`).join("")}</ul></details>
      </div>` : ""}</li>`;
  }).join("")}</ul>${lista.length > 300 ? `<p class="dica">… e mais ${lista.length - 300}. Use a busca.</p>` : ""}`
    : `<p class="dica">${CLI.lista.length ? "Nenhum cliente com esse filtro." : "Os clientes aparecem aqui conforme você importa os lotes."}</p>`;
  $$("#cli-lista [data-cli]").forEach((b) => b.addEventListener("click", () => { CLI.aberto = CLI.aberto === b.dataset.cli ? null : b.dataset.cli; renderClientes(); }));
  $$("#cli-lista [data-salvar-cli]").forEach((b) => b.addEventListener("click", async () => {
    const f = $(`#cli-lista [data-form="${CSS.escape(b.dataset.salvarCli)}"]`), dados = { chave: b.dataset.salvarCli };
    $$("[data-c]", f).forEach((x) => (dados[x.dataset.c] = x.value));
    const r = await tenta(() => api("/api/clientes/contato", { method: "PUT", json: dados }));
    if (r === undefined || r === null) return;
    const c = CLI.lista.find((x) => x.chave === b.dataset.salvarCli); c.contato = Object.keys(r).length ? r : null;
    CLI.aberto = null; renderClientes(); S.loteDesatualizado = true;    // o selo 📇 do lote aberto se atualiza
    aviso(Object.keys(r).length ? "✓ Contato salvo." : "Contato apagado.", false, 5000);
  }));
}
["#cli-busca", "#cli-so-voltaram", "#cli-so-contato"].forEach((s) => $(s).addEventListener("input", renderClientes));

/* ------------------------------------------------------------------ cópia de segurança */
$("#btn-copia").addEventListener("click", async () => {
  $("#menu-lista").hidden = true;
  const ok = await confirmar("Fazer cópia de segurança?", "Junta num arquivo .zip o programa e <b>todos os dados</b>: moldes, lotes, artes, clientes, Ajustes validados, Registro de produção e PDFs gerados.<br>Fica na pasta <b>Empresa Grafizza → Cópias de segurança Grafizza</b>. Pode levar 1 ou 2 minutos.", "💾 Fazer a cópia", false);
  if (!ok) return;
  const espera = aviso("💾 Fazendo a cópia de segurança… não feche o Grafizza.", false, 600000);
  const r = await tenta(() => api("/api/copia-seguranca", { method: "POST" }));
  espera.remove();
  if (!r) return;
  aviso(`✓ Cópia de segurança pronta: ${r.tamanho_mb} MB, ${fmt(r.arquivos)} arquivos.${r.saida_fora ? " (A Pasta dos PDFs está fora do Grafizza: os PDFs dela não entram.)" : ""}`, false, 12000);
  abrirPasta(r.pasta);
});

/* ------------------------------------------------------------------ encerrar */
$("#btn-encerrar").addEventListener("click", async () => {
  if (!confirm("Fechar o Grafizza? Tudo já está salvo. Para abrir de novo, use o atalho Grafizza.")) return;
  await fetch("/api/encerrar", { method: "POST" }).catch(() => {});
  document.body.innerHTML = `<div style="padding:60px;text-align:center;font:18px Segoe UI,sans-serif"><img src="/static/img/logo.png" style="height:120px"><p>Programa encerrado. Pode fechar esta aba.</p><p style="color:#666">Para abrir de novo, use o atalho <b>Grafizza</b> na Área de Trabalho, no Menu Iniciar ou na pasta da automação.</p></div>`;
});

/* ------------------------------------------------------------------ versão e atualização */
async function mostrarVersao() {
  const r = await api("/api/ping").catch(() => null); if (!r) return null;
  const v = r.instalada || {};
  // "Atualizado em 16/12/2026 às 23:45": hora em que esta versão foi instalada neste computador
  const m = String(v.instalado_em || "").match(/(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})/);
  $("#versao").textContent = m ? `Atualizado em ${m[3]}/${m[2]}/${m[1]} às ${m[4]}:${m[5]}` : (v.id ? `versão ${v.id}` : `versão ${r.versao}`);
  $("#versao").title = [v.mensagem, v.id ? `versão ${v.id}` : ""].filter(Boolean).join(" · ");
  $("#btn-atualizar").hidden = !v.automatica;
  return v.id || r.versao;
}
$("#btn-atualizar").addEventListener("click", async () => {
  $("#btn-atualizar").disabled = true; $("#btn-atualizar").textContent = "Verificando…";
  const checando = aviso("🔄 Verificando se tem atualização…", false, 60000);
  const antes = await mostrarVersao();
  const r = await tenta(() => api("/api/atualizar", { method: "POST" }));
  checando.remove();
  $("#btn-atualizar").disabled = false; $("#btn-atualizar").textContent = "Verificar atualização";
  if (!r) return;
  if (!r.atualizado) return aviso(r.motivo === "já está na versão mais recente" ? "✓ O Grafizza já está na versão mais recente." : r.motivo, false, 7000);
  aviso("Versão nova instalada. Reiniciando o Grafizza…");
  const espera = async () => { const v = await mostrarVersao(); if (v && v !== antes) location.reload(); else setTimeout(espera, 800); };
  setTimeout(espera, 2000);
});

/* ------------------------------------------------------------------ início */
(async () => {
  S.gabaritos = (await tenta(() => api("/api/gabaritos"))) || [];
  const est = await tenta(() => api("/api/estado"));
  if (est && est.config.ultima_pasta_artes) $("#pasta-artes").value = est.config.ultima_pasta_artes;
  const ult = localStorage.getItem("grafizza_lote");
  if (ult && est && est.lotes.some((l) => l.id === ult && !l.concluido_em)) setLote(await api(`/api/lotes/${ult}`));
  abrirAba("importar");
  mostrarVersao();
})();

/* Registro de produção: quantidades por dia e tudo o que aconteceu (para conferir o trabalho do dia) */
const diaISO = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
/* Mesmos filtros da lista de lotes: Hoje, Ontem, 7 dias, 30 dias, Período todo, Personalizado (lembrado) */
const REG = { per: localStorage.getItem("grafizza_registro_periodo") || "7" };
function datasRegistro() {
  const dia = (n) => { const x = new Date(); x.setDate(x.getDate() - n); return diaISO(x); };
  if (REG.per === "hoje") return [dia(0), dia(0)];
  if (REG.per === "ontem") return [dia(1), dia(1)];
  if (REG.per === "7") return [dia(6), dia(0)];
  if (REG.per === "30") return [dia(29), dia(0)];
  if (REG.per === "custom") return [$("#reg-de").value, $("#reg-ate").value];
  return ["", ""];
}
$$("[data-reg-per]").forEach((b) => b.addEventListener("click", () => {
  REG.per = b.dataset.regPer; localStorage.setItem("grafizza_registro_periodo", REG.per);
  if (REG.per === "custom" && !$("#reg-de").value) { const x = new Date(); x.setDate(x.getDate() - 6); $("#reg-de").value = diaISO(x); $("#reg-ate").value = diaISO(new Date()); }
  carregarRegistro();
}));
["#reg-de", "#reg-ate"].forEach((sel) => {
  $(sel).addEventListener("change", carregarRegistro);
  $(sel).addEventListener("click", (e) => { try { e.target.showPicker(); } catch { /* navegador sem showPicker */ } });
});
async function carregarRegistro() {
  $$("[data-reg-per]").forEach((b) => b.classList.toggle("ativo", b.dataset.regPer === REG.per));
  $("#reg-datas").hidden = REG.per !== "custom";
  const [de, ate] = datasRegistro();
  const r = await tenta(() => api(`/api/registro?de=${de}&ate=${ate}`));
  if (!r) return;
  const t = r.total, n = (x) => Number(x || 0).toLocaleString("pt-BR");
  const dataBR = (iso) => iso.slice(8, 10) + "/" + iso.slice(5, 7) + "/" + iso.slice(0, 4);
  $("#reg-totais").innerHTML = `
    <div class="numero"><b>${n(t.folhas)}</b><span>folhas SRA3 no total</span></div>
    <div class="numero"><b>${n(t.folhas_geradas)}</b><span>folhas geradas · ${plural(t.geracoes, "vez", "vezes")}</span></div>
    <div class="numero ${t.folhas_reimpressas ? "alerta" : ""}"><b>${n(t.folhas_reimpressas)}</b><span>folhas reimpressas · ${plural(t.reimpressoes, "vez", "vezes")}</span></div>
    <div class="numero ${t.apagadas ? "alerta" : ""}"><b>${n(t.apagadas)}</b><span>${t.apagadas === 1 ? "geração apagada" : "gerações apagadas"} · ${n(t.folhas_apagadas)} folhas</span></div>
    <div class="numero"><b>${n(t.adesivos)}</b><span>adesivos gerados</span></div>`;
  $("#reg-dias").innerHTML = r.dias.length ? `<table class="tabela"><thead><tr><th>Dia</th><th>Gerações</th><th>Folhas geradas</th><th>Reimpressões</th><th>Folhas reimpressas</th><th>Apagadas</th><th>Total de folhas</th><th>Adesivos</th></tr></thead><tbody>
    ${r.dias.map((d) => `<tr><td>${dataBR(d.dia)}</td><td>${d.geracoes}</td><td>${n(d.folhas_geradas)}</td><td>${d.reimpressoes}</td><td>${n(d.folhas_reimpressas)}</td><td>${d.apagadas ? `<b class="txt-alerta">${d.apagadas}</b>` : 0}</td><td><b>${n(d.folhas)}</b></td><td>${n(d.adesivos)}</td></tr>`).join("")}</tbody></table>`
    : `<p class="dica">Nada registrado nesse período.</p>`;
  const hora = (iso) => new Date(iso).toLocaleString("pt-BR", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" });
  const desc = (e) => {
    if (e.tipo === "geracao") return `🖨 <b>Gerou ${plural(e.pdfs, "PDF", "PDFs")}</b> · ${plural(e.folhas, "folha", "folhas")} · ${n(e.adesivos)} adesivos · ${esc(e.lote)}<br><small>Pedidos: ${esc((e.pedidos || []).join(", "))}</small>`;
    if (e.tipo === "reposicao") return `🔁 <b>Reimprimiu ${plural(e.folhas, "folha", "folhas")}</b> · pedido ${esc(e.pedido)} · folha(s) ${esc((e.numeros_folhas || []).join(", "))} de ${e.total_folhas} · ${esc(e.lote)}`;
    if (e.tipo === "geracao_apagada") return `🗑 <b class="txt-alerta">Apagou uma geração</b> · ${plural(e.folhas || 0, "folha", "folhas")} · gerada em ${esc(e.gerada_em ? hora(e.gerada_em) : "?")} · ${esc(e.lote)}${e.reposicao ? `<br><small>${esc(e.reposicao)}</small>` : ""}`;
    if (e.tipo === "lote_excluido") return `🗑 <b class="txt-alerta">Excluiu o lote</b> ${esc(e.lote)} · ${plural(e.pedidos, "pedido", "pedidos")} · tinha ${plural(e.geracoes, "geração", "gerações")}`;
    if (e.tipo === "lote_concluido") return `✓ <b>Concluiu o lote</b> ${esc(e.lote)}`;
    if (e.tipo === "lote_reaberto") return `↩ <b>Reabriu o lote</b> ${esc(e.lote)}`;
    return esc(e.tipo);
  };
  $("#reg-eventos").innerHTML = r.eventos.length ? `<ul class="lista-simples">${r.eventos.map((e) => `<li><div style="flex:0 0 110px"><b>${hora(e.data)}</b></div><div style="flex:1">${desc(e)}</div></li>`).join("")}</ul>`
    : `<p class="dica">Nada registrado nesse período.</p>`;
}

/* Pasta dos PDFs: onde o Grafizza grava o que é gerado (Ajustes) */
async function copiarTexto(t) {
  try { await navigator.clipboard.writeText(t); aviso("Caminho copiado. Cole na barra de endereço do Windows Explorer."); }
  catch { prompt("Copie o caminho:", t); }
}
$("#btn-pasta-pdfs").addEventListener("click", async () => {
  $("#menu-lista").hidden = true;
  const info = await tenta(() => api("/api/pasta-saida"));
  if (info) janelaPastaPdfs(info);
});
function janelaPastaPdfs(info) {
  document.querySelectorAll(".senha-fundo").forEach((x) => x.remove());
  const fundo = document.createElement("div");
  fundo.className = "senha-fundo";
  const padrao = info.atual === info.padrao, naSugestao = info.atual === info.sugestao;
  fundo.innerHTML = `<div class="senha-caixa pasta-caixa"><h3>Pasta dos PDFs</h3>
    <p>Os PDFs e as listas de produção são gravados em:</p>
    <p class="caminho"><span>${esc(info.atual)}</span></p>
    <div class="linha"><button class="mini" data-acao="abrir">📂 Abrir</button><button class="mini" data-acao="copiar">Copiar caminho</button></div>
    <hr>
    <p><b>Trocar a pasta</b> (vale para as próximas gerações; as antigas continuam onde estão):</p>
    <div class="pasta-opcoes">
      ${naSugestao ? "" : `<button class="primario" data-acao="sugestao">Usar “Grafizza - Impressão” na Área de Trabalho</button>`}
      <button data-acao="escolher">Escolher outra pasta…</button>
      ${padrao ? "" : `<button data-acao="padrao">Voltar ao padrão (dentro da pasta do Grafizza)</button>`}
    </div>
    <div class="linha" style="justify-content:flex-end"><button data-acao="fechar">Fechar</button></div></div>`;
  const fim = () => fundo.remove();
  const trocar = async (caminho) => {
    const r = await tenta(() => api("/api/pasta-saida", { method: "POST", json: { caminho } }));
    if (r) { aviso("Pasta dos PDFs alterada."); janelaPastaPdfs(r); }
  };
  fundo.addEventListener("click", async (e) => {
    const a = e.target.closest("[data-acao]"); if (!a) { if (e.target === fundo) fim(); return; }
    const acao = a.dataset.acao;
    if (acao === "fechar") fim();
    if (acao === "abrir") abrirPasta(info.atual);
    if (acao === "copiar") copiarTexto(info.atual);
    if (acao === "sugestao") trocar(info.sugestao);
    if (acao === "padrao") trocar(null);
    if (acao === "escolher") {
      const r = await tenta(() => api("/api/escolher-pasta", { method: "POST", json: { inicial: info.atual, titulo: "Pasta dos PDFs" } }));
      if (r && r.pasta) trocar(r.pasta);
    }
  });
  fundo.addEventListener("keydown", (e) => { if (e.key === "Escape") fim(); });
  document.body.appendChild(fundo);
}

/* PDFs gerados abrem no Adobe Acrobat do computador (fora do Windows, ou se der erro, no navegador) */
document.addEventListener("click", async (e) => {
  const a = e.target.closest("a[data-pdf]");
  if (!a) return;
  e.preventDefault();
  try {
    const r = await api("/api/abrir-pdf", { method: "POST", json: { caminho: a.dataset.pdf } });
    if (r.abriu === "acrobat") aviso("Abrindo no Adobe Acrobat…");
    else if (r.abriu === "padrao") aviso("Abrindo no programa de PDF do computador…");
    else window.open(a.href, "_blank");
  } catch { window.open(a.href, "_blank"); }
});

/* Ajustes validados: caderno com as configurações que funcionam (editável e imprimível) */
const VAL = { dados: null, editando: false };
async function carregarValidados() {
  const d = await tenta(() => api("/api/ajustes-validados"));
  if (!d) return;
  VAL.dados = d; VAL.editando = false; renderValidados();
}
const pendente = (v) => !v || v.trim().startsWith("?");
function renderValidados() {
  const d = VAL.dados, ed = VAL.editando;
  const faltam = d.secoes.reduce((t, s) => t + s.itens.filter((i) => pendente(i.valor)).length, 0);
  $("#val-info").innerHTML = (d.atualizado_em ? `Atualizado em <b>${esc(new Date(d.atualizado_em).toLocaleString("pt-BR"))}</b>.` : "Preenchido com o que foi validado nos testes.")
    + (faltam ? ` <span class="st atencao">${faltam} ${faltam === 1 ? "valor a preencher" : "valores a preencher"}</span>` : "");
  $("#val-editar").hidden = ed; $("#val-imprimir").hidden = ed;
  $(".val-salvar").hidden = !ed;
  $("#val-secoes").innerHTML = d.secoes.map((s, si) => `<div class="cartao val-secao">
    ${ed ? `<div class="linha"><input class="val-titulo" data-s="${si}" value="${esc(s.titulo)}"><button class="mini perigo" data-del-secao="${si}" title="Apagar esta parte">Apagar parte</button></div>`
      : `<h3>${esc(s.titulo)}</h3>`}
    <table class="val-tabela"><thead><tr><th>Ajuste</th><th>Valor que funciona</th><th>Observação</th>${ed ? "<th></th>" : ""}</tr></thead><tbody>
    ${s.itens.map((i, ii) => ed
      ? `<tr><td><input data-s="${si}" data-i="${ii}" data-c="ajuste" value="${esc(i.ajuste)}"></td>
          <td><input data-s="${si}" data-i="${ii}" data-c="valor" value="${esc(i.valor)}" class="${pendente(i.valor) ? "val-pend" : ""}" placeholder="a preencher"></td>
          <td><input data-s="${si}" data-i="${ii}" data-c="obs" value="${esc(i.obs)}"></td>
          <td><button class="mini" data-del="${si}:${ii}" title="Apagar linha">✕</button></td></tr>`
      : `<tr><td>${esc(i.ajuste)}</td><td class="val-valor">${pendente(i.valor) ? `<span class="st atencao">a preencher</span>` : esc(i.valor)}</td><td class="dica">${esc(i.obs)}</td></tr>`).join("")}
    </tbody></table>
    ${ed ? `<button class="mini" data-add="${si}">+ Linha</button>` : ""}</div>`).join("");
  if (!ed) return;
  $$("#val-secoes input[data-c]").forEach((x) => x.addEventListener("input", () => { d.secoes[+x.dataset.s].itens[+x.dataset.i][x.dataset.c] = x.value; if (x.dataset.c === "valor") x.classList.toggle("val-pend", pendente(x.value)); }));
  $$("#val-secoes .val-titulo").forEach((x) => x.addEventListener("input", () => { d.secoes[+x.dataset.s].titulo = x.value; }));
  $$("#val-secoes [data-add]").forEach((b) => b.addEventListener("click", () => { d.secoes[+b.dataset.add].itens.push({ ajuste: "", valor: "", obs: "" }); renderValidados(); }));
  $$("#val-secoes [data-del]").forEach((b) => b.addEventListener("click", async () => {
    const [si, ii] = b.dataset.del.split(":").map(Number), sec = d.secoes[si], item = sec.itens[ii];
    const nome = item.ajuste || item.valor;
    if ((item.ajuste || item.valor || item.obs) && !(await confirmar("Apagar esta linha?", `<b>${esc(nome)}</b>${item.valor && item.ajuste ? `<br>${esc(item.valor)}` : ""}`))) return;
    sec.itens.splice(ii, 1); renderValidados();
    if (item.ajuste || item.valor || item.obs) avisoDesfazer(`Linha "${nome}" apagada.`, () => voltarValidado(() => { const alvo = VAL.dados.secoes.find((x) => x.titulo === sec.titulo) || sec; alvo.itens.splice(Math.min(ii, alvo.itens.length), 0, item); if (!VAL.dados.secoes.includes(alvo)) VAL.dados.secoes.push(alvo); }));
  }));
  $$("#val-secoes [data-del-secao]").forEach((b) => b.addEventListener("click", async () => {
    const si = +b.dataset.delSecao, sec = d.secoes[si];
    if (!(await confirmar("Apagar esta parte inteira?", `<b>${esc(sec.titulo)}</b> com ${sec.itens.length} ${sec.itens.length === 1 ? "linha" : "linhas"}.`))) return;
    d.secoes.splice(si, 1); renderValidados();
    avisoDesfazer(`Parte "${sec.titulo}" apagada.`, () => voltarValidado(() => VAL.dados.secoes.splice(Math.min(si, VAL.dados.secoes.length), 0, sec)));
  }));
}
/* Desfazer uma exclusão: ainda editando, só volta na tela; se já salvou, volta e salva de novo */
async function voltarValidado(repor) {
  repor();
  if (VAL.editando) { renderValidados(); aviso("↩ Voltou. Lembre de clicar em Salvar."); return; }
  const r = await tenta(() => api("/api/ajustes-validados", { method: "PUT", json: VAL.dados }));
  if (r) { VAL.dados = r; renderValidados(); aviso("↩ Voltou e foi salvo."); }
}
$("#val-editar").addEventListener("click", () => { VAL.copia = JSON.stringify(VAL.dados); VAL.editando = true; renderValidados(); });
$("#val-cancelar").addEventListener("click", () => { VAL.dados = JSON.parse(VAL.copia); VAL.editando = false; renderValidados(); });
$("#val-nova-secao").addEventListener("click", () => { VAL.dados.secoes.push({ titulo: "Nova parte", itens: [{ ajuste: "", valor: "", obs: "" }] }); renderValidados(); });
$("#val-salvar").addEventListener("click", async () => {
  const d = await tenta(() => api("/api/ajustes-validados", { method: "PUT", json: VAL.dados }));
  if (!d) return;
  VAL.dados = d; VAL.editando = false; renderValidados(); aviso("✓ Ajustes validados salvos.");
});
$("#val-imprimir").addEventListener("click", () => { document.body.classList.add("imprimindo-validados"); window.print(); setTimeout(() => document.body.classList.remove("imprimindo-validados"), 500); });

/* Data e hora no topo e modo noturno (lembrado neste computador) */
function relogio() {
  const d = new Date();
  const dia = d.toLocaleDateString("pt-BR", { weekday: "short" }).replace(".", "");
  $("#relogio").innerHTML = `<span class="rel-dia">${esc(dia)}, ${esc(d.toLocaleDateString("pt-BR"))}</span> <b>${esc(d.toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" }))}</b>`;
}
relogio(); setInterval(relogio, 15000);
function aplicarTema(escuro) {
  document.body.classList.toggle("escuro", escuro);
  $("#btn-tema").textContent = escuro ? "☀️" : "🌙";
  $("#btn-tema").title = escuro ? "Voltar ao modo claro" : "Modo noturno";
}
aplicarTema(localStorage.getItem("grafizza_tema") === "escuro");
$("#btn-tema").addEventListener("click", () => {
  const escuro = !document.body.classList.contains("escuro");
  localStorage.setItem("grafizza_tema", escuro ? "escuro" : "claro"); aplicarTema(escuro);
  if (typeof desenharAdesivo === "function" && ED.gab) desenharAdesivo();
});

/* Botão de voltar ao topo: aparece no meio da lateral direita quando a página rola para baixo */
const mostrarTopo = () => { $("#btn-topo").hidden = window.scrollY < 300; };
window.addEventListener("scroll", mostrarTopo, { passive: true }); mostrarTopo();
$("#btn-topo").addEventListener("click", () => window.scrollTo({ top: 0, behavior: "smooth" }));
