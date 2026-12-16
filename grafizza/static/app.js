/* Grafizza — tela (JavaScript puro, sem dependências) */
"use strict";
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const fmt = (n) => (n == null ? "—" : Number(n).toLocaleString("pt-BR"));
const nomeArq = (p) => String(p || "").split(/[\\/]/).pop();
const imgUrl = (p, lado = 160) => `/api/imagem?lado=${lado}&caminho=${encodeURIComponent(p)}`;

const S = { lote: null, skus: [], gabaritos: [], selecionados: new Set(), gabAtual: null };

async function api(url, opts = {}) {
  const o = { ...opts };
  if (o.json !== undefined) { o.body = JSON.stringify(o.json); o.headers = { "Content-Type": "application/json" }; delete o.json; }
  const r = await fetch(url, o);
  const tipo = r.headers.get("content-type") || "";
  const dados = tipo.includes("json") ? await r.json() : await r.text();
  if (!r.ok) throw new Error((dados && dados.erro) || `Erro ${r.status}`);
  return dados;
}
function aviso(msg, erro = false) {
  const d = document.createElement("div"); d.textContent = msg; if (erro) d.className = "erro";
  $("#aviso").appendChild(d); setTimeout(() => d.remove(), erro ? 9000 : 4500);
}
async function tenta(fn) { try { return await fn(); } catch (e) { aviso(e.message, true); } }

/* ------------------------------------------------------------------ altura do topo (cabeçalhos de tabela fixos) */
function ajustarTopo() { document.documentElement.style.setProperty("--topo", $("header").offsetHeight + "px"); }
window.addEventListener("resize", ajustarTopo); setTimeout(ajustarTopo, 0);

/* ------------------------------------------------------------------ abas */
function abrirAba(nome) {
  $$("nav button").forEach((b) => b.classList.toggle("ativo", b.dataset.aba === nome));
  $$(".aba").forEach((a) => a.classList.toggle("ativa", a.id === "aba-" + nome));
  if (nome === "artes") renderArtes();
  if (nome === "conferir") renderConferir();
  if (nome === "gerar") renderGerar();
  if (nome === "gabaritos") carregarGabaritos();
  if (nome === "skus") carregarSkus();
  if (nome === "importar") carregarLotes();
}
$$("nav button").forEach((b) => b.addEventListener("click", () => abrirAba(b.dataset.aba)));

function precisaLote(el) {
  if (S.lote) return false;
  el.innerHTML = `<p class="dica">Importe pedidos ou abra um lote salvo na etapa 1.</p>`;
  return true;
}
function setLote(l) {
  S.lote = l;
  if (l) localStorage.setItem("grafizza_lote", l.id);
  $("#lote-atual").innerHTML = l ? `Lote: <b>${esc(l.nome)}</b> — ${l.resumo.prontos}/${l.resumo.itens} prontos` : "";
  const aba = $(".aba.ativa").id.replace("aba-", "");
  if (aba === "artes") renderArtes(); else if (aba === "conferir") renderConferir(); else if (aba === "gerar") renderGerar();
}

/* ------------------------------------------------------------------ 1. importar */
const zona = $("#soltar-import");
zona.addEventListener("dragover", (e) => { e.preventDefault(); zona.classList.add("sobre"); });
zona.addEventListener("dragleave", () => zona.classList.remove("sobre"));
zona.addEventListener("drop", (e) => { e.preventDefault(); zona.classList.remove("sobre"); if (e.dataTransfer.files[0]) enviarPlanilha(e.dataTransfer.files[0]); });
$("#arq-import").addEventListener("change", (e) => e.target.files[0] && enviarPlanilha(e.target.files[0]));

let previa = null;
async function enviarPlanilha(arquivo, linhaCab) {
  const fd = new FormData();
  if (arquivo) fd.append("arquivo", arquivo); else { fd.append("token", previa.token); fd.append("nome_arquivo", previa.nome_arquivo); }
  if (linhaCab) fd.append("linha_cabecalho", linhaCab);
  previa = await tenta(() => api("/api/importar/previa", { method: "POST", body: fd }));
  if (previa) renderPrevia();
}
function renderPrevia() {
  const p = previa;
  const opc = (campo) => `<select data-campo="${campo}"><option value="">— não usar —</option>${p.cabecalhos.map((c) =>
    `<option ${p.mapeamento[campo] === c ? "selected" : ""}>${esc(c)}</option>`).join("")}</select>`;
  $("#previa-import").innerHTML = `
    <h4>Prévia: ${esc(p.nome_arquivo)} <small>(${p.total_linhas} linhas)</small></h4>
    ${p.mapeamento_salvo ? `<p class="dica">Mapeamento do último lote aplicado. Confira antes de importar.</p>` : `<p class="dica">Primeira importação: indique qual coluna corresponde a cada campo. O mapeamento será salvo.</p>`}
    <div class="campos">
      <label>Linha do cabeçalho <input type="number" id="linha-cab" min="1" value="${p.linha_cabecalho}"></label>
      ${Object.entries(p.campos).map(([k, v]) => `<label>${esc(v)}${["pedido", "quantidade"].includes(k) ? " *" : ""} ${opc(k)}</label>`).join("")}
      <label>Nome do lote <input type="text" id="nome-lote" placeholder="ex.: Shopee 16/12 manhã"></label>
    </div>
    <h4>Como o Grafizza vai ler</h4>
    <div id="leitura-import" class="rolagem leitura" style="overflow:auto;max-height:320px"></div>
    <div class="linha"><button class="primario grande" id="btn-importar">Importar ${p.total_linhas} ${p.total_linhas === 1 ? "linha" : "linhas"}</button></div>
    <details><summary class="dica">Ver a planilha original (${p.cabecalhos.length} colunas)</summary>
    <div class="rolagem" style="overflow:auto;max-height:360px;margin-top:10px"><table><tr>${p.cabecalhos.map((c) => `<th>${esc(c)}</th>`).join("")}</tr>
      ${p.linhas.map((l) => `<tr>${l.map((c) => `<td>${esc(c)}</td>`).join("")}</tr>`).join("")}</table></div></details>`;
  $("#linha-cab").addEventListener("change", (e) => enviarPlanilha(null, e.target.value));
  $$("#previa-import select[data-campo]").forEach((sel) => sel.addEventListener("change", atualizarLeitura));
  atualizarLeitura();
  $("#btn-importar").addEventListener("click", async () => {
    const mapeamento = {}; $$("#previa-import select[data-campo]").forEach((s) => (mapeamento[s.dataset.campo] = s.value));
    const l = await tenta(() => api("/api/importar/confirmar", { method: "POST", json: {
      token: p.token, nome_arquivo: p.nome_arquivo, mapeamento, linha_cabecalho: +$("#linha-cab").value, nome: $("#nome-lote").value } }));
    if (l) { aviso(`Lote importado: ${l.itens.length} itens.`); $("#previa-import").innerHTML = ""; setLote(l); abrirAba("artes"); }
  });
}
async function atualizarLeitura() {
  const mapeamento = {}; $$("#previa-import select[data-campo]").forEach((s) => (mapeamento[s.dataset.campo] = s.value));
  const r = await tenta(() => api("/api/importar/interpretar", { method: "POST", json: { token: previa.token, mapeamento, linha_cabecalho: +$("#linha-cab").value } }));
  const el = $("#leitura-import"); if (!r || !el) return;
  if (r.faltando.length) { el.innerHTML = `<p class="avisos">Escolha a coluna de: ${r.faltando.map(esc).join(", ")}.</p>`; return; }
  const st = { catalogo: `<span class="tag ok">catálogo</span>`, ok: `<span class="tag ok">tabela de SKUs</span>`, desconhecida: `<span class="tag pend">confirmar na etapa 3</span>` };
  el.innerHTML = `<table><tr><th>Pedido</th><th>SKU</th><th>Variação</th><th>Kits</th><th>Tamanho</th><th>Formato</th><th>Por kit</th><th>Unidades</th><th>Leitura</th></tr>
    ${r.itens.map((i) => `<tr><td><b>${esc(i.pedido)}</b></td><td>${esc(i.sku)}</td><td>${esc(i.variacao)}</td><td>${fmt(i.kits)}</td>
      <td>${i.tamanho_mm ? `${i.tamanho_mm / 10}×${i.tamanho_mm / 10} cm` : `<span class="tag erro">?</span>`}</td>
      <td>${i.formato ? esc(i.formato) : `<span class="tag pend">escolher</span>`}</td><td>${fmt(i.unidades_kit)}</td><td><b>${fmt(i.unidades)}</b></td>
      <td>${st[i.regra_status] || esc(i.regra_status)}</td></tr>`).join("")}</table>
    ${r.total > r.itens.length ? `<p class="dica">Mostrando ${r.itens.length} de ${r.total} itens.</p>` : ""}`;
}
async function carregarLotes() {
  const ls = await tenta(() => api("/api/lotes")); if (!ls) return;
  $("#lista-lotes").innerHTML = ls.length ? ls.map((l) => `<div class="lote-item ${S.lote && S.lote.id === l.id ? "ativo" : ""}" data-id="${l.id}">
      <b>${esc(l.nome)}</b><br><small>${l.itens} itens · ${l.geracoes} geração(ões) · ${esc(l.criado.replace("T", " "))}</small>
      <div class="linha"><button class="mini primario" data-abrir-lote>Abrir lote</button><button class="mini" data-excluir="${l.id}">excluir</button></div></div>`).join("") : `<p class="dica">Nenhum lote ainda.</p>`;
  $$("#lista-lotes .lote-item").forEach((d) => d.addEventListener("click", async (e) => {
    if (e.target.dataset.excluir) {
      if (confirm("Excluir este lote? (os PDFs já gerados continuam na pasta de saída)")) { await api(`/api/lotes/${e.target.dataset.excluir}`, { method: "DELETE" }); if (S.lote && S.lote.id === e.target.dataset.excluir) setLote(null); carregarLotes(); }
      return;
    }
    const l = await tenta(() => api(`/api/lotes/${d.dataset.id}`)); if (!l) return;
    setLote(l);
    // abre na etapa que precisa de atenção: artes pendentes -> etapa 2; senão -> etapa 3
    const faltaArte = l.itens.some((i) => (i.arte || {}).status !== "confirmada");
    aviso(`Lote "${l.nome}" aberto: ${l.resumo.prontos} de ${l.resumo.itens} itens prontos.`);
    abrirAba(faltaArte ? "artes" : "conferir");
  }));
}

/* ------------------------------------------------------------------ 2. artes */
function tagArte(a) {
  const st = (a && a.status) || "ausente";
  const m = { confirmada: ["ok", "confirmada"], sugerida: ["pend", "sugerida — confirmar"], ambigua: ["pend", "ambígua — escolher"], ausente: ["erro", "ausente"] };
  return `<span class="tag ${m[st][0]}">${m[st][1]}</span>${a && a.origem ? ` <small>${esc(a.origem)}</small>` : ""}`;
}
function renderArtes() {
  const el = $("#tabela-artes"); if (precisaLote(el)) return;
  if (S.lote.pasta_artes && !$("#pasta-artes").value) $("#pasta-artes").value = S.lote.pasta_artes;
  const soPend = $("#so-pendentes-artes").checked;
  const itens = S.lote.itens.filter((i) => !soPend || (i.arte || {}).status !== "confirmada");
  const pendArte = S.lote.itens.filter((i) => (i.arte || {}).status !== "confirmada").length;
  el.innerHTML = `<p><b>${S.lote.itens.length - pendArte}</b> com arte confirmada · <b class="avisos">${pendArte}</b> pendentes</p>
  <table><tr><th><input type="checkbox" id="sel-todos"></th><th>Pedido</th><th>SKU / variação</th><th>Item</th><th>Arte</th><th>Status</th><th>Candidatas / ações</th></tr>
  ${itens.map((i) => {
    const a = i.arte || {};
    const cands = (a.candidatos || []).filter((c) => c !== a.caminho);
    return `<tr data-id="${i.id}" class="${a.status === "confirmada" ? "pronto" : "pendente"} ${S.linhaAtiva === i.id ? "ativa" : ""}">
      <td><input type="checkbox" class="sel" ${S.selecionados.has(i.id) ? "checked" : ""}></td>
      <td><b>${esc(i.pedido)}</b>${i.itens_no_pedido > 1 ? `<br><span class="tag pend">${i.itens_no_pedido} itens no pedido</span>` : ""}</td>
      <td>${esc(i.sku)}<br><small>${esc(i.variacao)}</small></td><td>${esc(i.ident)}</td>
      <td><div class="drop-arte" title="Arraste uma imagem aqui">${a.caminho ? `<img class="mini-img" src="${imgUrl(a.caminho)}" title="${esc(a.caminho)}">` : "solte a imagem aqui"}</div></td>
      <td>${tagArte(a)}${a.caminho ? `<br><small>${esc(nomeArq(a.caminho))}</small>` : ""}</td>
      <td>
        ${a.status === "sugerida" ? `<button class="mini primario" data-confirmar="${esc(a.caminho)}">Confirmar esta arte</button>` : ""}
        ${cands.length ? `<div class="cands">${cands.map((c) => `<figure data-escolher="${esc(c)}"><img class="mini-img" src="${imgUrl(c)}"><figcaption>${esc(nomeArq(c))}</figcaption></figure>`).join("")}</div>` : ""}
        <div class="linha"><label class="mini"><input type="file" accept=".png,.jpg,.jpeg" hidden class="trocar"><button class="mini" type="button" onclick="this.previousElementSibling.click()">${a.caminho ? "Trocar arte…" : "Escolher arte…"}</button></label>
        <button class="mini" type="button" data-colar title="Copie a imagem no chat da Shopee (botão direito → Copiar imagem) e clique aqui">Colar imagem</button>
        ${a.caminho ? `<button class="mini" data-ajustar>Ajustar / prévia</button><button class="mini" data-remover>Remover</button>` : ""}</div>
      </td></tr>`;
  }).join("")}</table>`;
  $("#sel-todos").addEventListener("change", (e) => { $$(".sel", el).forEach((c) => { c.checked = e.target.checked; c.dispatchEvent(new Event("change")); }); });
  $$("tr[data-id]", el).forEach((tr) => {
    const id = tr.dataset.id;
    $(".sel", tr).addEventListener("change", (e) => { e.target.checked ? S.selecionados.add(id) : S.selecionados.delete(id); $("#contagem-sel").textContent = `${S.selecionados.size} selecionados`; });
    tr.addEventListener("click", (e) => { if (!e.target.closest("button, input, figure, a")) marcarLinhaAtiva(id); });
    $("[data-colar]", tr).addEventListener("click", () => colarDaAreaDeTransferencia(id));
    tr.addEventListener("dragover", (e) => { e.preventDefault(); tr.classList.add("arrastando"); });
    tr.addEventListener("dragleave", () => tr.classList.remove("arrastando"));
    tr.addEventListener("drop", (e) => { e.preventDefault(); tr.classList.remove("arrastando"); if (e.dataTransfer.files[0]) enviarArte(id, e.dataTransfer.files[0]); });
    $(".trocar", tr).addEventListener("change", (e) => e.target.files[0] && enviarArte(id, e.target.files[0]));
    $$("[data-escolher]", tr).forEach((f) => f.addEventListener("click", () => escolherArte(id, f.dataset.escolher)));
    const conf = $("[data-confirmar]", tr); if (conf) conf.addEventListener("click", () => escolherArte(id, conf.dataset.confirmar));
    const aj = $("[data-ajustar]", tr); if (aj) aj.addEventListener("click", () => abrirEditor(id));
    const rm = $("[data-remover]", tr); if (rm) rm.addEventListener("click", async () => setLote(await tenta(() => api(`/api/lotes/${S.lote.id}/itens/${id}/remover-arte`, { method: "POST" })) || S.lote));
  });
  $("#contagem-sel").textContent = `${S.selecionados.size} selecionados`;
}
/* Colar imagem (Ctrl+V): copiar no chat da Shopee e colar na linha do pedido, sem baixar arquivo */
function marcarLinhaAtiva(id) {
  S.linhaAtiva = id;
  $$("#tabela-artes tr[data-id]").forEach((t) => t.classList.toggle("ativa", t.dataset.id === id));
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
    aviso("Não há imagem copiada. No chat da Shopee: botão direito na imagem → Copiar imagem.", true);
  } catch (e) {
    aviso("O navegador não liberou a área de transferência. Clique na linha do pedido e aperte Ctrl+V.", true);
  }
}
document.addEventListener("paste", (e) => {
  if (!$("#aba-artes").classList.contains("ativa") || !S.lote) return;
  if (e.target.matches && e.target.matches("input, textarea")) return;
  const arq = [...(e.clipboardData ? e.clipboardData.files : [])].find((f) => f.type.startsWith("image/"));
  if (!arq) return;
  e.preventDefault();
  if (!S.linhaAtiva) return aviso("Clique primeiro na linha do pedido e depois aperte Ctrl+V.", true);
  enviarArte(S.linhaAtiva, new File([arq], nomeColado(S.linhaAtiva, arq.type), { type: arq.type }));
});

async function enviarArte(id, arquivo) {
  if (!/\.(png|jpe?g)$/i.test(arquivo.name)) return aviso("Use PNG ou JPG/JPEG.", true);
  const fd = new FormData(); fd.append("arquivo", arquivo);
  const l = await tenta(() => api(`/api/lotes/${S.lote.id}/itens/${id}/arte`, { method: "POST", body: fd }));
  if (l) { setLote(l); aviso("Arte vinculada (original preservado)."); }
}
async function escolherArte(id, caminho) {
  const l = await tenta(() => api(`/api/lotes/${S.lote.id}/itens/${id}/arte`, { method: "POST", json: { caminho } }));
  if (l) setLote(l);
}
$("#so-pendentes-artes").addEventListener("change", renderArtes);
$("#btn-escolher-pasta").addEventListener("click", async () => {
  const r = await tenta(() => api("/api/escolher-pasta", { method: "POST", json: { inicial: $("#pasta-artes").value } }));
  if (r && r.pasta) $("#pasta-artes").value = r.pasta;
});
$("#btn-associar").addEventListener("click", async () => {
  if (!S.lote) return aviso("Abra um lote primeiro.", true);
  const l = await tenta(() => api(`/api/lotes/${S.lote.id}/associar-pasta`, { method: "POST", json: { pasta: $("#pasta-artes").value.trim() } }));
  if (l) { const a = l.associacao; aviso(`${a.imagens} imagens: ${a.confirmadas} confirmadas, ${a.sugeridas} sugeridas, ${a.ambiguas} ambíguas, ${a.ausentes} sem arte, ${a.mantidas} mantidas.`); setLote(l); }
});
$("#btn-aplicar-mesma").addEventListener("click", async () => {
  const ids = S.lote.itens.map((i) => i.id).filter((id) => S.selecionados.has(id));
  if (ids.length < 2) return aviso("Selecione o item com a arte (primeiro) e os itens que vão recebê-la.", true);
  if (!confirm(`Aplicar a mesma arte a ${ids.length - 1} item(ns)? Use só quando for intencional.`)) return;
  const l = await tenta(() => api(`/api/lotes/${S.lote.id}/aplicar-arte`, { method: "POST", json: { de_item: ids[0], itens: ids.slice(1) } }));
  if (l) { S.selecionados.clear(); setLote(l); }
});

/* ------------------------------------------------------------------ 3. conferir */
function planoHtml(i) {
  const p = i.plano; if (!p) return "—";
  const segs = []; p.folhas.forEach((f, k) => { const u = segs[segs.length - 1]; if (u && u.plt === f.plt) u.ate = k + 1; else segs.push({ plt: f.plt, de: k + 1, ate: k + 1 }); });
  return `<div class="plano">Pedidas <b>${fmt(p.pedidas)}</b> · Impressas <b>${fmt(p.impressas)}</b> · Extras <b>${fmt(p.extras)}</b><br>
    Folhas <b>${p.n_folhas || 0}</b> ${segs.map((s) => `<br><span class="plt">${esc(s.plt)}</span> pág. ${s.de === s.ate ? s.de : s.de + "–" + s.ate}`).join("")}</div>`;
}
function renderConferir() {
  const el = $("#tabela-conferir"); if (precisaLote(el)) return;
  $("#lote-completar").checked = !!S.lote.completar_folha;
  const soPend = $("#so-pendentes-conf").checked;
  const itens = S.lote.itens.filter((i) => !soPend || !i.pronto);
  el.innerHTML = `<p><b class="" style="color:var(--ok)">${S.lote.resumo.prontos}</b> prontos · <b class="avisos">${S.lote.resumo.pendentes}</b> pendentes.
    Itens prontos podem ser gerados mesmo com outros pendentes.</p>
  <table><tr><th>Pedido / SKU</th><th>Arte</th><th>Kits comprados</th><th>Adesivos/kit</th><th>Unidades a produzir</th><th>Tamanho (mm)</th><th>Formato</th><th>Gabarito / PLT</th><th>Completar folha</th><th>Plano</th><th>Pendências</th></tr>
  ${itens.map((i) => {
    const desconhecida = i.regra_status === "desconhecida";
    const editFmt = i.formato_escolher || desconhecida || !i.formato;
    return `<tr data-id="${i.id}" class="${i.pronto ? "pronto" : "pendente"}">
    <td><b>${esc(i.pedido)}</b><br>${esc(i.sku)}<br><small>${esc(i.variacao)}</small>${i.regra_status === "catalogo" ? `<br><span class="tag ok" title="Tamanho e quantidade reconhecidos pelo catálogo">catálogo</span>` : ""}</td>
    <td>${i.arte && i.arte.caminho ? `<img class="mini-img" src="${imgUrl(i.arte.caminho)}">` : `<span class="tag erro">sem arte</span>`}</td>
    <td>${fmt(i.kits)}</td>
    <td>${desconhecida ? `<input type="number" min="1" data-f="unidades_kit" value="${i.unidades_kit ?? ""}">` : fmt(i.unidades_kit)}</td>
    <td><input type="number" min="1" data-f="unidades" value="${i.unidades ?? ""}" title="Padrão = kits × adesivos por kit"> ${i.unidades_manual ? `<br><small>manual · <a href="#" data-auto>voltar ao cálculo</a></small>` : `<br><small>${fmt(i.kits)} × ${fmt(i.unidades_kit)}</small>`}</td>
    <td>${desconhecida ? `<input type="number" min="10" step="1" data-f="tamanho_mm" value="${i.tamanho_mm ?? ""}">` : `${i.tamanho_mm ?? "—"}`}</td>
    <td>${editFmt ? `<select data-f="formato"><option value="">escolher…</option><option value="redondo" ${i.formato === "redondo" ? "selected" : ""}>redondo</option><option value="quadrado" ${i.formato === "quadrado" ? "selected" : ""}>quadrado</option></select>` : esc(i.formato)}
      ${desconhecida ? `<div class="linha"><button class="mini primario" data-confirmar-var>Confirmar variação</button><label class="mini"><input type="checkbox" data-salvar-regra checked> salvar na tabela de SKUs</label></div>` : ""}</td>
    <td>${i.gabaritos_opcoes && i.gabaritos_opcoes.length > 1 ? `<select data-f="gabarito_id">${i.gabaritos_opcoes.map((g) => `<option value="${g.id}" ${i.gabarito && i.gabarito.id === g.id ? "selected" : ""}>${esc(g.nome)}</option>`).join("")}</select>` : (i.gabarito ? esc(i.gabarito.nome) : "—")}
      ${i.gabarito ? `<br><span class="plt">${esc(i.gabarito.plt)}</span> ${i.gabarito.status === "demonstracao" ? `<span class="tag demo">DEMO</span>` : ""}` : ""}</td>
    <td><select data-f="completar_folha"><option value="">do lote (${S.lote.completar_folha ? "sim" : "não"})</option><option value="1" ${i.completar_folha === true ? "selected" : ""}>autorizar</option><option value="0" ${i.completar_folha === false ? "selected" : ""}>não</option></select></td>
    <td>${planoHtml(i)}</td>
    <td>${i.pendencias.length ? `<ul class="pend-lista">${i.pendencias.map((p) => `<li>${esc(p)}</li>`).join("")}</ul>` : `<span class="tag ok">pronto</span>`}
      ${i.avisos.length ? `<ul class="aviso-lista">${i.avisos.map((p) => `<li>${esc(p)}</li>`).join("")}</ul>` : ""}
      ${i.gabarito ? `<button class="mini" data-ajustar>Prévia / ajustar arte</button>` : ""}</td></tr>`;
  }).join("")}</table>`;
  $$("tr[data-id]", el).forEach((tr) => {
    const id = tr.dataset.id;
    $$("[data-f]", tr).forEach((inp) => inp.addEventListener("change", async () => {
      const f = inp.dataset.f; let v = inp.value;
      if (tr.querySelector("[data-confirmar-var]") && ["unidades_kit", "tamanho_mm", "formato"].includes(f)) return; // confirmado pelo botão
      if (f === "completar_folha") v = v === "" ? null : v === "1";
      else if (f === "unidades") v = v === "" ? null : parseInt(v, 10);
      else if (f === "formato" || f === "gabarito_id") v = v || null;
      const l = await tenta(() => api(`/api/lotes/${S.lote.id}/itens/${id}`, { method: "PATCH", json: { [f]: v } })); if (l) setLote(l);
    }));
    const auto = $("[data-auto]", tr); if (auto) auto.addEventListener("click", async (e) => { e.preventDefault(); const l = await tenta(() => api(`/api/lotes/${S.lote.id}/itens/${id}`, { method: "PATCH", json: { unidades: null } })); if (l) setLote(l); });
    const cv = $("[data-confirmar-var]", tr);
    if (cv) cv.addEventListener("click", async () => {
      const g = (f) => (tr.querySelector(`[data-f=${f}]`) || {}).value;
      const l = await tenta(() => api(`/api/lotes/${S.lote.id}/itens/${id}/confirmar-variacao`, { method: "POST", json: {
        tamanho_mm: g("tamanho_mm"), unidades_kit: g("unidades_kit"), formato: g("formato"), salvar_regra: $("[data-salvar-regra]", tr).checked } }));
      if (l) { setLote(l); aviso("Variação confirmada."); }
    });
    const aj = $("[data-ajustar]", tr); if (aj) aj.addEventListener("click", () => abrirEditor(id));
  });
}
$("#so-pendentes-conf").addEventListener("change", renderConferir);
$("#lote-completar").addEventListener("change", async (e) => { const l = await tenta(() => api(`/api/lotes/${S.lote.id}`, { method: "PATCH", json: { completar_folha: e.target.checked } })); if (l) setLote(l); });
$("#btn-reaplicar-skus").addEventListener("click", async () => { const l = await tenta(() => api(`/api/lotes/${S.lote.id}/reaplicar-skus`, { method: "POST" })); if (l) { setLote(l); aviso("Tabela de SKUs reaplicada (variações já confirmadas foram mantidas)."); } });

/* ------------------------------------------------------------------ editor de arte + prévia da folha */
const ED = { item: null, img: null, aj: null, gab: null, pagina: 1, total: 1, gotas: false };
function gabDoItem(i) { return S.gabaritos.find((g) => i.gabarito && g.id === i.gabarito.id); }
async function abrirEditor(id) {
  if (!S.gabaritos.length) S.gabaritos = await api("/api/gabaritos");
  const i = S.lote.itens.find((x) => x.id === id);
  ED.item = i; ED.gab = gabDoItem(i); ED.pagina = 1;
  ED.aj = Object.assign({ modo: "cor", cor: "#ffffff", encaixe: "conter", zoom: 1, dx: 0, dy: 0 }, i.ajuste || {});
  $("#modal-titulo").textContent = `Pedido ${i.pedido} — ${i.sku} ${i.variacao ? "· " + i.variacao : ""}`;
  $("#modal").hidden = false;
  ED.img = null;
  if (i.arte && i.arte.caminho) {
    const im = new Image(); im.onload = () => { ED.img = im; desenharOriginal(); desenharAdesivo(); };
    im.src = `/api/imagem?original=1&caminho=${encodeURIComponent(i.arte.caminho)}`;
    api(`/api/imagem/info?caminho=${encodeURIComponent(i.arte.caminho)}`).then((inf) => {
      ED.info = inf; $("#info-img").textContent = `${inf.largura_px} × ${inf.altura_px} px · ${inf.formato} · ${(inf.tamanho_arquivo / 1024 / 1024).toFixed(1)} MB`;
      if (!(i.ajuste && i.ajuste.cor)) { ED.aj.cor = inf.cor_borda; syncCampos(); desenharAdesivo(); }
    });
  }
  syncCampos(); desenharAdesivo(); atualizarFolha();
}
function syncCampos() {
  $("#aj-modo").value = ED.aj.modo; $("#aj-encaixe").value = ED.aj.encaixe; $("#aj-cor").value = ED.aj.cor; $("#aj-cor-txt").value = ED.aj.cor;
  $("#aj-zoom").value = ED.aj.zoom; $("#aj-dx").value = (+ED.aj.dx).toFixed(1); $("#aj-dy").value = (+ED.aj.dy).toFixed(1);
}
function desenharAdesivo() {
  const cv = $("#cv-adesivo"), c = cv.getContext("2d"), g = ED.gab; c.clearRect(0, 0, cv.width, cv.height);
  if (!g) return;
  const cw = g.corte_mm.largura, ch = g.corte_mm.altura, s = g.sangria_mm, redondo = g.formato === "redondo";
  const esc_ = (cv.width - 40) / (Math.max(cw, ch) + 2 * s), cx = cv.width / 2, cy = cv.height / 2;
  const forma = (w, h) => { c.beginPath(); if (redondo) c.arc(cx, cy, (w * esc_) / 2, 0, Math.PI * 2); else c.rect(cx - (w * esc_) / 2, cy - (h * esc_) / 2, w * esc_, h * esc_); };
  const a = ED.aj;
  c.save();
  if (a.modo === "cor") { c.fillStyle = a.cor; forma(cw + 2 * s, ch + 2 * s); c.fill(); forma(cw, ch); } else forma(cw + 2 * s, ch + 2 * s);
  c.clip();
  if (ED.img) {
    const bw = a.modo === "preparada" ? cw + 2 * s : cw, bh = a.modo === "preparada" ? ch + 2 * s : ch;
    const iw = ED.img.naturalWidth, ih = ED.img.naturalHeight;
    const k = (a.encaixe === "cobrir" ? Math.max : Math.min)(bw / iw, bh / ih) * a.zoom;
    const dw = iw * k * esc_, dh = ih * k * esc_;
    c.drawImage(ED.img, cx + a.dx * esc_ - dw / 2, cy + a.dy * esc_ - dh / 2, dw, dh);
    const dpi = iw / ((iw * k) / 25.4);
    $("#folha-info").innerHTML = `· resolução efetiva ≈ <b style="color:${dpi < 300 ? "var(--erro)" : "var(--ok)"}">${Math.round(dpi)} dpi</b>`;
  }
  c.restore();
  c.setLineDash([5, 4]); c.strokeStyle = "red"; c.lineWidth = 1; forma(cw, ch); c.stroke(); c.setLineDash([]);
  c.fillStyle = "#555"; c.font = "11px sans-serif";
  c.fillText(`corte ${cw}×${ch} mm · sangria ${cw + 2 * s}×${ch + 2 * s} mm`, 8, cv.height - 8);
}
function desenharOriginal() {
  const cv = $("#cv-original"), c = cv.getContext("2d"); c.clearRect(0, 0, cv.width, cv.height);
  if (!ED.img) return;
  const k = Math.min(cv.width / ED.img.naturalWidth, cv.height / ED.img.naturalHeight);
  ED.origK = k; c.drawImage(ED.img, 0, 0, ED.img.naturalWidth * k, ED.img.naturalHeight * k);
}
$("#cv-original").addEventListener("click", (e) => {
  if (!ED.gotas || !ED.img) return;
  const r = e.target.getBoundingClientRect();
  const px = $("#cv-original").getContext("2d").getImageData(Math.floor(e.clientX - r.left), Math.floor(e.clientY - r.top), 1, 1).data;
  if (px[3] === 0) return;
  ED.aj.cor = "#" + [px[0], px[1], px[2]].map((v) => v.toString(16).padStart(2, "0")).join("");
  ED.aj.cor_definida = true; ED.gotas = false; $("#cv-original").classList.remove("gotas"); $("#dica-conta-gotas").hidden = true;
  syncCampos(); desenharAdesivo();
});
$("#btn-conta-gotas").addEventListener("click", () => { ED.gotas = !ED.gotas; $("#cv-original").classList.toggle("gotas", ED.gotas); $("#dica-conta-gotas").hidden = !ED.gotas; });
$("#btn-cor-borda").addEventListener("click", () => { if (ED.info) { ED.aj.cor = ED.info.cor_borda; ED.aj.cor_definida = true; syncCampos(); desenharAdesivo(); } });
$("#aj-cor").addEventListener("input", (e) => { ED.aj.cor = e.target.value; ED.aj.cor_definida = true; $("#aj-cor-txt").value = e.target.value; desenharAdesivo(); });
$("#aj-cor-txt").addEventListener("change", (e) => { const v = e.target.value.trim(); if (/^#?[0-9a-f]{6}$/i.test(v)) { ED.aj.cor = v.startsWith("#") ? v : "#" + v; ED.aj.cor_definida = true; syncCampos(); desenharAdesivo(); } });
$("#aj-modo").addEventListener("change", (e) => { ED.aj.modo = e.target.value; if (ED.aj.modo === "preparada") ED.aj.encaixe = "cobrir"; syncCampos(); desenharAdesivo(); });
$("#aj-encaixe").addEventListener("change", (e) => { ED.aj.encaixe = e.target.value; desenharAdesivo(); });
$("#aj-zoom").addEventListener("input", (e) => { ED.aj.zoom = +e.target.value; desenharAdesivo(); });
$("#aj-dx").addEventListener("input", (e) => { ED.aj.dx = +e.target.value || 0; desenharAdesivo(); });
$("#aj-dy").addEventListener("input", (e) => { ED.aj.dy = +e.target.value || 0; desenharAdesivo(); });
$("#aj-centro").addEventListener("click", () => { ED.aj.dx = 0; ED.aj.dy = 0; ED.aj.zoom = 1; syncCampos(); desenharAdesivo(); });
(() => { // arrastar e zoom com a roda
  const cv = $("#cv-adesivo"); let arr = null;
  const mmPorPx = () => (ED.gab ? (Math.max(ED.gab.corte_mm.largura, ED.gab.corte_mm.altura) + 2 * ED.gab.sangria_mm) / (cv.width - 40) : 0.1);
  cv.addEventListener("mousedown", (e) => (arr = { x: e.clientX, y: e.clientY, dx: ED.aj.dx, dy: ED.aj.dy }));
  window.addEventListener("mouseup", () => (arr = null));
  window.addEventListener("mousemove", (e) => { if (!arr) return; ED.aj.dx = arr.dx + (e.clientX - arr.x) * mmPorPx(); ED.aj.dy = arr.dy + (e.clientY - arr.y) * mmPorPx(); syncCampos(); desenharAdesivo(); });
  cv.addEventListener("wheel", (e) => { e.preventDefault(); ED.aj.zoom = Math.max(0.2, Math.min(3, ED.aj.zoom * (e.deltaY < 0 ? 1.03 : 0.97))); syncCampos(); desenharAdesivo(); });
})();
async function atualizarFolha() {
  const i = ED.item; if (!i.gabarito) { $("#img-folha").removeAttribute("src"); return; }
  const url = `/api/lotes/${S.lote.id}/itens/${i.id}/previa.png?pagina=${ED.pagina}&largura=1100&ajuste=${encodeURIComponent(JSON.stringify(ED.aj))}`;
  $("#folha-plt").textContent = "gerando prévia…";
  const r = await fetch(url);
  if (!r.ok) { $("#folha-plt").textContent = "sem prévia"; return; }
  ED.total = +(r.headers.get("X-Total-Paginas") || 1);
  $("#img-folha").src = URL.createObjectURL(await r.blob());
  $("#pg-num").textContent = ` folha ${ED.pagina} de ${ED.total} `;
  $("#folha-plt").textContent = "PLT: " + (r.headers.get("X-PLT") || i.gabarito.plt) + (i.gabarito.status === "demonstracao" ? "  (DEMONSTRAÇÃO)" : "");
}
$("#pg-ant").addEventListener("click", () => { if (ED.pagina > 1) { ED.pagina--; atualizarFolha(); } });
$("#pg-prox").addEventListener("click", () => { if (ED.pagina < ED.total) { ED.pagina++; atualizarFolha(); } });
$("#btn-salvar-ajuste").addEventListener("click", async () => {
  const l = await tenta(() => api(`/api/lotes/${S.lote.id}/itens/${ED.item.id}`, { method: "PATCH", json: { ajuste: ED.aj } }));
  if (l) { setLote(l); ED.item = l.itens.find((x) => x.id === ED.item.id); aviso("Ajuste salvo."); atualizarFolha(); }
});
$("#modal-fechar").addEventListener("click", () => { $("#modal").hidden = true; });

/* ------------------------------------------------------------------ 4. gerar */
function renderGerar() {
  const el = $("#resumo-gerar"); if (precisaLote(el)) { $("#historico").innerHTML = ""; return; }
  const prontos = S.lote.itens.filter((i) => i.pronto), pend = S.lote.itens.filter((i) => !i.pronto);
  const folhas = prontos.reduce((t, i) => t + (i.plano ? i.plano.n_folhas : 0), 0);
  el.innerHTML = `<p><b>${prontos.length}</b> itens prontos (${folhas} folhas) · <b class="avisos">${pend.length}</b> pendentes (não serão gerados).</p>
    <table><tr><th><input type="checkbox" id="g-todos" checked></th><th>Pedido</th><th>SKU</th><th>Gabarito</th><th>PLT</th><th>Folhas</th><th>Pedidas</th><th>Impressas</th><th>Extras</th></tr>
    ${prontos.map((i) => `<tr><td><input type="checkbox" class="g-sel" value="${i.id}" checked></td><td>${esc(i.pedido)}</td><td>${esc(i.sku)}</td><td>${esc(i.gabarito.nome)}</td>
      <td>${[...new Set(i.plano.folhas.map((f) => f.plt))].map((p) => `<span class="plt">${esc(p)}</span>`).join(" ")}</td><td>${i.plano.n_folhas}</td><td>${fmt(i.plano.pedidas)}</td><td>${fmt(i.plano.impressas)}</td><td>${fmt(i.plano.extras)}</td></tr>`).join("")}</table>
    ${pend.length ? `<h4>Pendentes</h4><ul class="pend-lista">${pend.map((i) => `<li><b>${esc(i.pedido)}</b> ${esc(i.sku)}: ${esc(i.pendencias.join(" · "))}</li>`).join("")}</ul>` : ""}`;
  $("#g-todos").addEventListener("change", (e) => $$(".g-sel").forEach((c) => (c.checked = e.target.checked)));
  $("#btn-gerar").disabled = !prontos.length;
  $("#historico").innerHTML = (S.lote.geracoes || []).slice().reverse().map((g) => `<div class="lote-item"><b>${esc(g.data.replace("T", " "))}</b> — ${g.gerados} PDF(s)<br>
    <small>${esc(g.pasta)}</small><br><button class="mini" data-abrir="${esc(g.pasta)}">Abrir pasta</button></div>`).join("") || `<p class="dica">Nenhuma geração ainda.</p>`;
  $$("#historico [data-abrir]").forEach((b) => b.addEventListener("click", () => abrirPasta(b.dataset.abrir)));
}
async function abrirPasta(p) { await tenta(() => api("/api/abrir-pasta", { method: "POST", json: { caminho: p } })); }
$("#btn-gerar").addEventListener("click", async () => {
  const ids = $$(".g-sel").filter((c) => c.checked).map((c) => c.value);
  if (!ids.length) return aviso("Selecione ao menos um item.", true);
  $("#btn-gerar").disabled = true; $("#progresso").hidden = false; $("#resultado-gerar").innerHTML = "";
  const t = await tenta(() => api(`/api/lotes/${S.lote.id}/gerar`, { method: "POST", json: { itens: ids } }));
  if (!t) { $("#btn-gerar").disabled = false; return; }
  const passo = async () => {
    const st = await api(`/api/tarefas/${t.tarefa}`);
    $("#progresso .barra div").style.width = (st.total ? (100 * st.feito) / st.total : 3) + "%";
    $("#progresso span").textContent = `${st.feito}/${st.total || "?"} — ${st.msg}`;
    if (st.status === "rodando") return setTimeout(passo, 400);
    $("#btn-gerar").disabled = false;
    if (st.status === "erro") return aviso(st.msg, true);
    mostrarResultado(st.resultado); setLote(await api(`/api/lotes/${S.lote.id}`));
  };
  passo();
});
function mostrarResultado(r) {
  const grupos = {}; r.linhas.forEach((l) => ((grupos[l.gabarito + "|" + l.plt] ||= []).push(l)));
  const arq = (n) => `/api/arquivo?caminho=${encodeURIComponent(r.pasta + (r.pasta.includes("\\") ? "\\" : "/") + n)}`;
  $("#resultado-gerar").innerHTML = `<h4>${r.gerados} PDF(s) gerados</h4><p><small>${esc(r.pasta)}</small></p>
    <div class="linha"><button class="primario" id="abrir-res">Abrir pasta</button><a href="${arq("lista_producao.pdf")}" target="_blank">Lista de produção (PDF)</a> · <a href="${arq("lista_producao.xlsx")}">Lista (Excel)</a></div>
    ${r.erros.length ? `<ul class="pend-lista">${r.erros.map((e) => `<li>${esc(e.pedido)}: ${esc(e.erro)}</li>`).join("")}</ul>` : ""}
    ${Object.values(grupos).map((ls) => `<div class="grupo-gab">${esc(ls[0].gabarito)} — PLT <span class="plt">${esc(ls[0].plt)}</span> — ${ls.reduce((t, l) => t + l.folhas_neste_plt, 0)} folha(s)</div>
      <table><tr><th>PDF</th><th>Páginas</th><th>Pedido</th><th>SKU</th><th>Pedida</th><th>Impressa</th><th>Extras</th></tr>${ls.map((l) => `<tr><td><a href="${arq(l.pdf)}" target="_blank">${esc(l.pdf)}</a>${l.varios_plts ? ` <span class="tag pend">vários PLTs</span>` : ""}</td><td>${esc(l.paginas)}</td><td>${esc(l.pedido)}</td><td>${esc(l.sku)}</td><td>${fmt(l.qtd_pedida)}</td><td>${fmt(l.qtd_impressa)}</td><td>${fmt(l.extras)}</td></tr>`).join("")}</table>`).join("")}`;
  $("#abrir-res").addEventListener("click", () => abrirPasta(r.pasta));
}

/* ------------------------------------------------------------------ SKUs */
async function carregarSkus() { S.skus = (await tenta(() => api("/api/skus"))) || []; renderSkus(); carregarCatalogo(); }
async function carregarCatalogo(dados) {
  const r = dados || (await tenta(() => api("/api/catalogo"))); if (!r) return;
  const c = r.catalogo;
  $("#cat-tam").value = c.tamanhos_mm.join(", "); $("#cat-qtd").value = c.quantidades.join(", ");
  $("#cat-red").checked = c.formatos.includes("redondo"); $("#cat-qua").checked = c.formatos.includes("quadrado");
  $("#cat-extras").checked = !!r.completar_folha_padrao;
  const cm = (mm) => `${mm / 10}×${mm / 10} cm`;
  $("#cobertura").innerHTML = `<div class="rolagem" style="overflow:auto"><table><tr><th>Formato</th><th>Tamanho</th><th>Gabarito cheio</th>${c.quantidades.map((q) => `<th>${fmt(q)} un.</th>`).join("")}</tr>
    ${r.cobertura.map((l) => `<tr><td>${esc(l.formato)}</td><td><b>${cm(l.tamanho_mm)}</b></td>
      <td>${l.gabarito ? `${esc(l.gabarito)}<br><small>${l.capacidade} por folha</small> <span class="plt">${esc(l.plt)}</span>${l.status === "demonstracao" ? ` <span class="tag demo">DEMO</span>` : l.status === "validado" ? ` <span class="tag ok">validado</span>` : ` <span class="tag pend">em validação</span>`}` : `<span class="tag erro">sem gabarito</span>`}</td>
      ${l.gabarito ? l.quantidades.map((q) => q.situacao === "exata" ? `<td><span class="tag ok">${q.cheias} folha(s)</span></td>`
        : q.situacao === "parcial" ? `<td><span class="tag ok">${q.cheias} + parcial ${q.resto}</span><br><span class="plt">${esc(q.parcial)}</span></td>`
        : `<td><span class="tag pend">${q.cheias} + sobra ${q.resto}</span><br><small>falta parcial de ${q.resto} ou +${q.extras_se_completar} extras</small></td>`).join("")
        : c.quantidades.map(() => "<td>—</td>").join("")}</tr>`).join("")}</table></div>`;
}
$("#cat-extras").addEventListener("change", async (e) => {
  const r = await tenta(() => api("/api/config", { method: "POST", json: { completar_folha_padrao: e.target.checked } }));
  if (r) aviso(e.target.checked ? "Extras por padrão ativado para lotes novos." : "Extras por padrão desativado: lotes novos pedirão decisão na última folha.");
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
async function carregarGabaritos() {
  S.gabaritos = (await tenta(() => api("/api/gabaritos"))) || [];
  const st = { demonstracao: "demo", em_validacao: "pend", validado: "ok" };
  $("#lista-gabaritos").innerHTML = S.gabaritos.map((g) => `<div class="gab-item ${S.gabAtual === g.id ? "ativo" : ""}" data-id="${g.id}">
    <b>${esc(g.nome)}</b> <span class="tag ${st[g.status]}">${g.status.replace("_", " ")}</span><br>
    <small>${g.capacidade} posições · ${g.corte_mm.largura}×${g.corte_mm.altura} mm ${g.formato} · ${g.tipo}</small><br><span class="plt">${esc(g.plt || "sem PLT")}</span>
    ${g.validacao.erros.length ? `<span class="tag erro">${g.validacao.erros.length} erro(s)</span>` : ""}</div>`).join("");
  $$(".gab-item").forEach((d) => d.addEventListener("click", () => { S.gabAtual = d.dataset.id; carregarGabaritos(); }));
  const g = S.gabaritos.find((x) => x.id === S.gabAtual);
  if (g || !$("#form-gab").innerHTML) formGab(g || null);
}
function formGab(g) {
  const n = g || { nome: "", status: "em_validacao", tipo: "cheia", pagina: { largura_mm: 320, altura_mm: 450 }, origem: "superior_esquerdo", formato: "quadrado",
    corte_mm: { largura: 40, altura: 40 }, sangria_mm: 1, plt: "", camada_base: "acima", posicoes: [], legenda: { x: 160, y: 444, largura: 150, altura: 5, fonte_pt: 7, rotacao: 0, destacavel: false }, observacoes: "" };
  const lg = n.legenda || { x: "", y: "", largura: "", altura: "", fonte_pt: 7, rotacao: 0, destacavel: false };
  const sel = (id, ops, v) => `<select id="${id}">${ops.map(([a, b]) => `<option value="${a}" ${String(v) === String(a) ? "selected" : ""}>${b}</option>`).join("")}</select>`;
  $("#titulo-form-gab").textContent = g ? `Gabarito: ${g.nome}` : "Novo gabarito";
  $("#form-gab").innerHTML = `
  <fieldset><legend>Identificação</legend><div class="campos">
    <label>Nome <input type="text" id="g-nome" value="${esc(n.nome)}" placeholder="SRA3 4×4 quadrado 70 (folha cheia)"></label>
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
  ${g ? `<div class="${g.validacao.erros.length ? "erros" : ""}"><b>Validação:</b> ${g.validacao.erros.length ? `<ul>${g.validacao.erros.map((e) => `<li>${esc(e)}</li>`).join("")}</ul>` : "sem erros."}</div>
    ${g.validacao.avisos.length ? `<ul class="avisos">${g.validacao.avisos.slice(0, 8).map((e) => `<li>${esc(e)}</li>`).join("")}</ul>` : ""}` : ""}
  <div class="linha"><button type="button" class="primario" id="g-salvar">Salvar e validar</button>
    ${g ? `<a href="/api/gabaritos/${g.id}/conferencia.pdf" target="_blank"><button type="button">PDF de conferência</button></a>
    <button type="button" id="g-dup">Duplicar (ex.: criar folha parcial)</button><button type="button" id="g-del">Excluir</button>` : ""}</div>
  ${g ? `<h4>Prévia (base + corte em vermelho + sangria em azul + legenda em verde)</h4><img src="/api/gabaritos/${g.id}/previa.png?largura=700&t=${Date.now()}" style="max-width:100%;border:1px solid #ccc">` : ""}`;
  $("#g-pos").addEventListener("input", (e) => ($("#g-npos").textContent = e.target.value.split("\n").filter((l) => /\d/.test(l)).length));
  $("#g-base").addEventListener("change", async (e) => {
    const fd = new FormData(); fd.append("arquivo", e.target.files[0]);
    const inf = await tenta(() => api("/api/pdf-info", { method: "POST", body: fd }));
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
  if (g) {
    $("#g-del").addEventListener("click", async () => { if (confirm("Excluir gabarito?")) { await api(`/api/gabaritos/${g.id}`, { method: "DELETE" }); S.gabAtual = null; $("#form-gab").innerHTML = ""; carregarGabaritos(); } });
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
    posicoes_texto: $("#g-pos").value, observacoes: $("#g-obs").value, criado: g ? g.criado : undefined, validado_em: g ? g.validado_em : undefined,
  };
  if (g && g.base_pdf) dados.base_pdf = g.base_pdf;
  const fd = new FormData(); fd.append("gabarito", JSON.stringify(dados));
  if ($("#g-base").files[0]) fd.append("base_pdf", $("#g-base").files[0]);
  const r = await tenta(() => api("/api/gabaritos", { method: "POST", body: fd }));
  if (r) { S.gabAtual = r.id; aviso(r.validacao.erros.length ? `Salvo com ${r.validacao.erros.length} erro(s) de validação.` : "Gabarito salvo e validado."); $("#form-gab").innerHTML = ""; carregarGabaritos(); }
}
$("#btn-novo-gab").addEventListener("click", () => { S.gabAtual = null; formGab(null); carregarGabaritos(); });
$("#btn-recriar-demo").addEventListener("click", async () => { await tenta(() => api("/api/gabaritos/demo", { method: "POST" })); carregarGabaritos(); });

/* ------------------------------------------------------------------ encerrar */
$("#btn-encerrar").addEventListener("click", async () => {
  if (!confirm("Fechar o Grafizza? Tudo já está salvo. Para abrir de novo, use o atalho Grafizza.")) return;
  await fetch("/api/encerrar", { method: "POST" }).catch(() => {});
  document.body.innerHTML = `<div style="padding:60px;text-align:center;font:18px Segoe UI,sans-serif"><b style="color:#e0006c;font-size:28px">Grafizza</b><p>Programa encerrado. Pode fechar esta aba.</p><p style="color:#666">Para abrir de novo, use o atalho <b>Grafizza</b> na Área de Trabalho, no Menu Iniciar ou na pasta da automação.</p></div>`;
});

/* ------------------------------------------------------------------ versão e atualização */
async function mostrarVersao() {
  const r = await api("/api/ping").catch(() => null); if (!r) return null;
  const v = r.instalada || {};
  $("#versao").textContent = v.id ? `versão ${v.data ? v.data.slice(0, 10).split("-").reverse().join("/") : ""} (${v.id})` : `versão ${r.versao}`;
  $("#versao").title = v.mensagem || "";
  $("#btn-atualizar").hidden = !v.automatica;
  return v.id || r.versao;
}
$("#btn-atualizar").addEventListener("click", async () => {
  $("#btn-atualizar").disabled = true; $("#btn-atualizar").textContent = "Verificando…";
  const antes = await mostrarVersao();
  const r = await tenta(() => api("/api/atualizar", { method: "POST" }));
  $("#btn-atualizar").disabled = false; $("#btn-atualizar").textContent = "Verificar atualização";
  if (!r) return;
  if (!r.atualizado) return aviso(r.motivo === "já está na versão mais recente" ? "O Grafizza já está na versão mais recente." : r.motivo);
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
  if (ult && est && est.lotes.some((l) => l.id === ult)) setLote(await api(`/api/lotes/${ult}`));
  carregarLotes();
  mostrarVersao();
})();
