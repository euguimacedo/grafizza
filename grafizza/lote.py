"""Lotes de produção: itens, pendências, plano de folhas e geração em lote."""
import csv
import hashlib
import hmac
import os
import shutil
import datetime as _dt
import re
import threading
import uuid
from pathlib import Path

from . import artes, config, store
from . import gabaritos as gab
from . import paginacao, pdfgen, registro, skus
from .importacao import extrair_itens


def _arq(lid) -> Path:
    return config.sub("lotes") / f"{lid}.json"


def listar() -> list:
    out = []
    for p in sorted(config.sub("lotes").glob("*.json"), reverse=True):
        l = store.ler_json(p)
        if l:
            concluido = l.get("concluido_em")
            abertos = sum(1 for x in out if not x["concluido_em"])
            try:   # lote concluído não precisa ser analisado (a lista abre mais rápido)
                prontos = analisar(l)["resumo"]["prontos"] if not concluido and abertos < 30 else None
            except Exception:  # noqa: BLE001
                prontos = None
            out.append({"id": l["id"], "nome": l["nome"], "criado": l["criado"], "itens": len(l["itens"]),
                        "geracoes": len(l.get("geracoes", [])), "prontos": prontos, "concluido_em": concluido})
    return out


def concluir(lid, concluido=True) -> dict:
    """Marca o lote como concluído (sai da lista principal, continua guardado para reimprimir) ou reabre."""
    l = carregar(lid)
    if not l:
        raise KeyError(lid)
    l["concluido_em"] = _dt.datetime.now().isoformat(timespec="seconds") if concluido else None
    salvar(l)
    registro.registrar("lote_concluido" if concluido else "lote_reaberto", lote=l["nome"], lote_id=lid)
    return l


def nome_canal(it, canal_planilha="", upseller=False) -> str:
    """Canal do pedido: coluna "Plataformas" do UpSeller, tipo da planilha ou formato do número do pedido."""
    from .importacao import canal_pelo_pedido
    upseller = upseller or canal_planilha == "UpSeller"
    plat = it.get("plataforma") or canal_pelo_pedido(it.get("pedido"))
    if plat:
        return f"{plat} (UpSeller)" if upseller else plat
    return canal_planilha or ("UpSeller" if upseller else "")


def _completar_canais(lote):
    """Lotes antigos (de antes da coluna Canal): descobre o canal de cada item."""
    mapa = " ".join((lote.get("mapeamento") or {}).values()).lower()
    upseller = "pedido da plataforma" in mapa or "upseller" in (lote.get("arquivo_origem") or "").lower()
    for it in lote.get("itens", []):
        if not it.get("canal"):
            it["canal"] = nome_canal(it, upseller=upseller)
    return lote


def carregar(lid):
    l = store.ler_json(_arq(lid))
    return _completar_canais(l) if l else l


def salvar(lote):
    store.gravar_json(_arq(lote["id"]), lote)
    return lote


def excluir(lid):
    l = carregar(lid)
    _arq(lid).unlink(missing_ok=True)
    if l:
        registro.registrar("lote_excluido", lote=l["nome"], lote_id=lid, pedidos=len(l.get("itens", [])),
                           geracoes=len(l.get("geracoes", [])))


def completar_padrao() -> bool:
    """Extras por padrão: novos lotes já saem autorizados a completar a última folha (configurável)."""
    return bool(store.carregar_config().get("completar_folha_padrao", True))


def criar(itens, nome=None, origem=None, mapeamento=None) -> dict:
    agora = _dt.datetime.now()
    lote = {
        "id": agora.strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:4],
        "nome": nome or f"Lote {agora:%d/%m/%Y %H:%M}",
        "criado": agora.isoformat(timespec="seconds"),
        "arquivo_origem": origem,
        "mapeamento": mapeamento,
        "completar_folha": completar_padrao(),
        "pasta_artes": None,
        "itens": [],
        "geracoes": [],
    }
    regras, cat = skus.listar(), skus.catalogo()
    for it in itens:
        it.setdefault("arte", {"status": "ausente", "caminho": None, "candidatos": [], "origem": None})
        it.setdefault("completar_folha", None)
        it.setdefault("gabarito_id", None)
        skus.resolver_item(it, regras, cat)
        lote["itens"].append(it)
    lote = salvar(lote)
    try:
        from . import clientes
        clientes.registrar_lote(lote)          # histórico de quem já comprou (para avisar quem voltou)
    except Exception:  # noqa: BLE001
        pass
    return lote


def importar_arquivo(caminho, mapeamento, linha_cabecalho=None, nome=None) -> dict:
    itens = extrair_itens(caminho, mapeamento, linha_cabecalho)
    if not itens:
        raise ValueError("Nenhum item encontrado no arquivo com o mapeamento escolhido.")
    from .importacao import guardar_mapeamento
    guardar_mapeamento(mapeamento)
    return criar(itens, nome=nome, origem=Path(caminho).name, mapeamento=mapeamento)


def importar_varios(entradas, nome=None) -> dict:
    """Um lote com várias planilhas (ex.: Shopee + TikTok Shop + Mercado Livre).

    entradas: [{"caminho", "mapeamento", "linha_cabecalho", "nome_arquivo", "canal"}].
    Cada item guarda o canal e o arquivo de origem. O mesmo pedido/SKU/variação vindo de duas planilhas
    (ex.: o pedido da Shopee também aparece no UpSeller) entra uma vez só."""
    from .importacao import guardar_mapeamento
    itens, vistos, repetidos, nomes = [], {}, [], []
    for e in entradas:
        nome_arq = e.get("nome_arquivo") or Path(e["caminho"]).name
        nomes.append(nome_arq)
        lidos = extrair_itens(e["caminho"], e["mapeamento"], e.get("linha_cabecalho"))
        ignorar = {str(x).strip() for x in (e.get("ignorar") or [])}       # desmarcados na prévia
        lidos = [it for it in lidos if str(it["pedido"]).strip() not in ignorar]
        for it in lidos:
            chave = (it["pedido"].strip().lower(), it.get("sku", "").strip().lower(), it.get("variacao", "").strip().lower())
            if chave in vistos and vistos[chave] != nome_arq:
                repetidos.append(it["pedido"])
                continue
            vistos.setdefault(chave, nome_arq)
            # canal de verdade: pela coluna "Plataformas" (UpSeller) ou pelo tipo da planilha
            it["canal"] = nome_canal(it, e.get("canal") or "")
            it["arquivo"] = nome_arq
            itens.append(it)
        guardar_mapeamento(e["mapeamento"])
    if not itens:
        raise ValueError("Nenhum pedido encontrado nas planilhas com as colunas escolhidas.")
    lote = criar(itens, nome=nome, origem=", ".join(nomes),
                 mapeamento=entradas[0]["mapeamento"] if len(entradas) == 1 else None)
    lote["repetidos_ignorados"] = repetidos
    lote["canais"] = sorted({e.get("canal") for e in entradas if e.get("canal")})
    return salvar(lote)


def pedidos_importados() -> dict:
    """Pedidos que já entraram em algum lote: {pedido: {"lote", "criado"}} (o primeiro lote em que apareceu).
    Inclui lotes concluídos e, pelo histórico de clientes, também os de lotes que já foram excluídos."""
    out = {}
    for p in sorted(config.sub("lotes").glob("*.json")):
        l = store.ler_json(p)
        for it in (l or {}).get("itens", []):
            ped = str(it.get("pedido") or "").strip()
            if ped and ped not in out:
                out[ped] = {"lote": l.get("nome", ""), "criado": l.get("criado", "")}
    try:
        from . import clientes
        for c in clientes._carregar().values():
            for ped, d in c.get("pedidos", {}).items():
                out.setdefault(str(ped).strip(), {"lote": d.get("lote", ""), "criado": d.get("importado", "")})
    except Exception:  # noqa: BLE001
        pass
    return out


def item(lote, iid):
    for it in lote["itens"]:
        if it["id"] == iid:
            return it
    raise KeyError(iid)


def reaplicar_skus(lote):
    regras, cat = skus.listar(), skus.catalogo()
    for it in lote["itens"]:
        skus.resolver_item(it, regras, cat)
    return lote


def completar_autorizado(lote, it) -> bool:
    if it.get("completar_folha") is not None:
        return bool(it["completar_folha"])
    return bool(lote.get("completar_folha"))


def analisar_item(lote, it, todos_gab=None) -> dict:
    """Pendências, gabarito escolhido e plano de folhas do item."""
    todos_gab = gab.listar() if todos_gab is None else todos_gab
    pend = []
    if it.get("regra_status") == "desconhecida":
        pend.append("Variação desconhecida: confirme tamanho, adesivos por kit e formato.")
    if not it.get("tamanho_mm"):
        pend.append("Tamanho não definido.")
    if it.get("formato") not in skus.FORMATOS:
        pend.append("Escolha o formato (redondo ou quadrado).")
    if not it.get("unidades") or it["unidades"] <= 0:
        pend.append("Unidades a produzir não definidas.")
    arte = it.get("arte") or {}
    st = arte.get("status")
    if st == "ausente" or not st:
        pend.append("Arte ausente.")
    elif st == "sugerida":
        pend.append("Arte sugerida: confirme a associação.")
    elif st == "ambigua":
        pend.append(f"Arte ambígua: {len(arte.get('candidatos', []))} candidatas — escolha uma.")
    elif st == "confirmada" and not (arte.get("caminho") and Path(arte["caminho"]).exists()):
        pend.append("Arquivo da arte não encontrado no computador.")
    g = paginacao.escolher_gabarito(it, todos_gab)
    plano = None
    if it.get("formato") in skus.FORMATOS and it.get("tamanho_mm"):
        if g is None:
            pend.append(f"Sem gabarito cadastrado para {it['tamanho_mm']:g} mm {it['formato']}.")
        elif it.get("unidades"):
            plano = paginacao.planejar(it["unidades"], g, todos_gab, completar_autorizado(lote, it))
            if plano["status"] != "ok":
                pend.append(plano["motivo"])
    avisos = []
    if g is not None and (g.get("plt_conferencia") or {}).get("ok") is False:
        pend.append(f"O arquivo de corte do molde \"{g.get('nome')}\" não confere com o layout. Confira o PLT em Ajustes → Moldes.")
    if g is not None and g.get("status") == "demonstracao":
        avisos.append("Gabarito de DEMONSTRAÇÃO (não validado para produção).")
    elif g is not None and g.get("status") == "em_validacao":
        avisos.append("Gabarito ainda em validação.")
    # sem molde cadastrado, a resolução é estimada com o tamanho do pedido (sangria padrão de 1 mm)
    g_res = g or ({"corte_mm": {"largura": it["tamanho_mm"], "altura": it["tamanho_mm"]}, "sangria_mm": 1.0,
                   "formato": it.get("formato") or "quadrado"} if it.get("tamanho_mm") else None)
    if g_res is not None and st == "confirmada" and arte.get("caminho") and Path(arte["caminho"]).exists():
        try:
            info = artes.abrir_info(arte["caminho"])
            geo = pdfgen.geometria_arte(g_res, pdfgen.ajuste_padrao(it), info, arte["caminho"])
            if geo["dpi"] < 300:
                avisos.append(f"Resolução efetiva da arte ≈ {geo['dpi']:.0f} dpi (abaixo de 300).")
        except Exception as e:  # noqa: BLE001
            pend.append(f"Arte ilegível: {e}")
    return {"pendencias": pend, "avisos": avisos, "pronto": not pend,
            "gabarito": {"id": g["id"], "nome": g["nome"], "plt": g.get("plt"), "status": g.get("status")}
            if g else None,
            "gabaritos_opcoes": [{"id": x["id"], "nome": x["nome"]} for x in
                                 paginacao.gabaritos_cheios(it["formato"], it["tamanho_mm"], todos_gab)]
            if it.get("formato") in skus.FORMATOS and it.get("tamanho_mm") else [],
            "plano": plano}


def analisar(lote) -> dict:
    todos = gab.listar()
    out = dict(lote)
    out["itens"] = []
    por_pedido = {}
    for it in lote["itens"]:
        por_pedido[it["pedido"]] = por_pedido.get(it["pedido"], 0) + 1
    prontos = 0
    for it in lote["itens"]:
        a = analisar_item(lote, it, todos)
        prontos += a["pronto"]
        out["itens"].append({**it, **a, "itens_no_pedido": por_pedido[it["pedido"]]})
    out["resumo"] = {"itens": len(lote["itens"]), "prontos": prontos, "pendentes": len(lote["itens"]) - prontos}
    try:
        from . import clientes
        clientes.anotar(out["itens"])
    except Exception:  # noqa: BLE001
        pass
    return out


# ---------------------------------------------------------------------------
# Geração
# ---------------------------------------------------------------------------

def _limpar(txt) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "-", str(txt or "")).strip("-")[:60] or "x"


def nome_pdf(it, plano, usados: set) -> str:
    chave = it.get("sku") or it.get("ident") or f"item{it.get('linha', '')}"
    gabs = []
    for f in plano["folhas"]:
        if f["gabarito_id"] not in gabs:
            gabs.append(f["gabarito_id"])
    # a pasta já diz o molde e o PLT; o nome do PDF fica só com pedido e SKU
    base = f"PED-{_limpar(it['pedido'])}_{_limpar(chave)}"
    if len(gabs) > 1:
        base += f"_+{len(gabs) - 1}parcial"
    nome, k = base + ".pdf", 2
    while nome.lower() in usados:
        nome = f"{base}_{k}.pdf"
        k += 1
    usados.add(nome.lower())
    return nome


TAREFAS = {}


def gerar(lote_id, item_ids=None, progresso=None) -> dict:
    """Gera os PDFs dos itens prontos numa pasta nova (resultados anteriores são preservados)."""
    lote = carregar(lote_id)
    todos = gab.listar()
    gabs = {g["id"]: g for g in todos}
    selecionados = [it for it in lote["itens"] if item_ids is None or it["id"] in item_ids]
    prontos = []
    ignorados = []
    for it in selecionados:
        a = analisar_item(lote, it, todos)
        (prontos if a["pronto"] else ignorados).append((it, a))
    agora = _dt.datetime.now()
    pasta = config.pasta_saida() / _limpar(lote["nome"]) / agora.strftime("%Y%m%d-%H%M%S")
    k = 2
    while pasta.exists():
        pasta = pasta.with_name(agora.strftime("%Y%m%d-%H%M%S") + f"-{k}")
        k += 1
    pasta.mkdir(parents=True)
    # Fila de impressão agrupada por tamanho: 3x3 antes de 4x4..., e dentro do tamanho por formato e PLT.
    # Cada grupo (um arquivo de corte) vai numa pasta numerada: imprime tudo da pasta 1, corta com o PLT dela,
    # depois a pasta 2... trocando o gabarito de corte uma vez só por tamanho.
    grupos = {}
    for it, a in prontos:
        f0 = a["plano"]["folhas"][0]
        g0 = gabs[f0["gabarito_id"]]
        chave = (g0["corte_mm"]["largura"], g0["corte_mm"]["altura"], g0.get("formato", ""), f0["plt"] or "", g0["id"])
        grupos.setdefault(chave, []).append((it, a))
    ordem = sorted(grupos, key=lambda k: (k[0], k[1], {"redondo": 0, "quadrado": 1}.get(k[2], 2), k[3]))
    prontos = []
    nomes_grupo = {}
    for i, chave in enumerate(ordem, start=1):
        w, h, formato, plt, _ = chave
        nomes_grupo[chave] = (i, f"{i} - {pdfgen.fmt_mm(w / 10)}x{pdfgen.fmt_mm(h / 10)}cm {formato.capitalize()} - {plt}".strip(" -"))
        prontos += [(it, a, chave) for it, a in sorted(grupos[chave], key=lambda x: x[0]["pedido"])]
    usados, linhas, erros = set(), [], []
    total = len(prontos)
    for n, (it, a, chave) in enumerate(prontos, start=1):
        if progresso:
            progresso(n - 1, total, f"Pedido {it['pedido']} — {it.get('sku', '')}")
        plano = a["plano"]
        num_grupo, nome_grupo = nomes_grupo[chave]
        sub = re.sub(r'[<>:"/\\|?*]+', "-", nome_grupo)
        (pasta / sub).mkdir(exist_ok=True)
        nome = nome_pdf(it, plano, usados)
        try:
            r = pdfgen.gerar_pdf_item(it, plano, gabs, pasta / sub / nome)
            nome = f"{sub}/{nome}"
        except Exception as e:  # noqa: BLE001
            erros.append({"pedido": it["pedido"], "sku": it.get("sku"), "erro": str(e)})
            continue
        for s in paginacao.segmentos(plano):
            linhas.append({
                "gabarito": s["gabarito"], "gabarito_id": s["gabarito_id"], "plt": s["plt"],
                "status_gabarito": s["status"], "pdf": nome, "pedido": it["pedido"], "sku": it.get("sku", ""),
                "item_id": it["id"],
                "item": it.get("ident", ""), "variacao": it.get("variacao", ""),
                "kits": it.get("kits"), "qtd_pedida": plano["pedidas"], "qtd_impressa": plano["impressas"],
                "extras": plano["extras"], "folhas_total": plano["n_folhas"],
                "paginas": f"{s['de']}" if s["de"] == s["ate"] else f"{s['de']}-{s['ate']}",
                "folhas_neste_plt": s["folhas"], "unidades_neste_plt": s["unidades"],
                "varios_plts": len(paginacao.segmentos(plano)) > 1, "dpi": r["dpi_efetivo"],
                "grupo": num_grupo, "pasta_grupo": sub, "tamanho_mm": chave[0], "formato": chave[2],
                "canal": it.get("canal", ""),
            })
    if progresso:
        progresso(total, total, "Gravando lista de produção")
    linhas.sort(key=lambda l: (l["grupo"], l["pedido"], l["pdf"]))
    _lista_csv(pasta / "lista_producao.csv", linhas)
    _lista_xlsx(pasta / "lista_producao.xlsx", linhas, lote)
    _lista_pdf(pasta / "lista_producao.pdf", linhas, lote, ignorados)
    resultado = {
        "pasta": str(pasta), "data": agora.isoformat(timespec="seconds"), "gerados": len(prontos) - len(erros),
        "grupos": [{"numero": nomes_grupo[k][0], "pasta": re.sub(r'[<>:"/\\|?*]+', "-", nomes_grupo[k][1]),
                    "tamanho_mm": k[0], "formato": k[2], "plt": k[3]} for k in ordem],
        "erros": erros, "linhas": linhas,
        "pendentes": [{"pedido": it["pedido"], "sku": it.get("sku"), "pendencias": a["pendencias"]}
                      for it, a in ignorados],
    }
    store.gravar_json(pasta / "resumo.json", resultado)
    lote = carregar(lote_id)  # recarrega (pode ter mudado durante a geração)
    folhas = registro.folhas_da_geracao(resultado)
    lote.setdefault("geracoes", []).append({**{k: resultado[k] for k in ("pasta", "data", "gerados")}, "folhas": folhas})
    salvar(lote)
    pedidos = sorted({l["pedido"] for l in linhas})
    registro.registrar("geracao", lote=lote["nome"], lote_id=lote["id"], pasta=resultado["pasta"],
                       pdfs=resultado["gerados"], pedidos=pedidos, folhas=folhas,
                       adesivos=registro.adesivos_da_geracao(resultado))
    return resultado


def reimprimir(lote_id, item_id, folhas) -> dict:
    """Reposição: gera um PDF só com as folhas pedidas, iguais às originais e marcadas com -R na legenda.

    A folha 8 de 10 sai como F08/10-R, no mesmo molde e com o mesmo arquivo de corte (PLT)."""
    lote = carregar(lote_id)
    it = item(lote, item_id)
    todos = gab.listar()
    a = analisar_item(lote, it, todos)
    if not a["pronto"]:
        raise ValueError("O pedido tem pendências: " + "; ".join(a["pendencias"]))
    plano = a["plano"]
    total = plano["n_folhas"]
    folhas = sorted({int(f) for f in folhas})
    fora = [f for f in folhas if not 1 <= f <= total]
    if not folhas or fora:
        raise ValueError(f"Este pedido tem {total} folha(s). Escolha números de 1 a {total}.")
    agora = _dt.datetime.now()
    pasta = config.pasta_saida() / _limpar(lote["nome"]) / (agora.strftime("%Y%m%d-%H%M%S") + "-reposicao")
    pasta.mkdir(parents=True, exist_ok=True)
    larg = max(2, len(str(total)))
    sufixo = "-".join(f"F{f:0{larg}d}" for f in folhas)
    nome = nome_pdf(it, plano, set()).replace(".pdf", f"_REPOSICAO_{sufixo}.pdf")
    pdfgen.gerar_pdf_item(it, plano, {g["id"]: g for g in todos}, pasta / nome,
                          apenas_paginas=[f - 1 for f in folhas], reposicao=True)
    plts = sorted({plano["folhas"][f - 1]["plt"] for f in folhas})
    res = {"pasta": str(pasta), "pdf": nome, "folhas": folhas, "total": total, "plts": plts,
           "data": agora.isoformat(timespec="seconds"), "pedido": it["pedido"]}
    store.gravar_json(pasta / "resumo.json", res)
    lote = carregar(lote_id)
    lote.setdefault("geracoes", []).append({"pasta": str(pasta), "data": res["data"], "gerados": 1,
                                             "folhas": len(folhas),
                                             "reposicao": f"Pedido {it['pedido']}: folha(s) {', '.join(map(str, folhas))}"})
    salvar(lote)
    registro.registrar("reposicao", lote=lote["nome"], lote_id=lote["id"], pasta=str(pasta), pedido=it["pedido"],
                       sku=it.get("sku", ""), folhas=len(folhas), numeros_folhas=folhas, total_folhas=total)
    return res


def gerar_em_segundo_plano(lote_id, item_ids=None) -> str:
    tid = uuid.uuid4().hex[:10]
    TAREFAS[tid] = {"status": "rodando", "feito": 0, "total": 0, "msg": "Iniciando", "resultado": None}

    def prog(feito, total, msg):
        TAREFAS[tid].update(feito=feito, total=total, msg=msg)

    def run():
        try:
            r = gerar(lote_id, item_ids, prog)
            TAREFAS[tid].update(status="concluido", resultado=r, msg="Concluído")
        except Exception as e:  # noqa: BLE001
            TAREFAS[tid].update(status="erro", msg=str(e))

    threading.Thread(target=run, daemon=True).start()
    return tid


CAB_LISTA = [("gabarito", "Gabarito"), ("plt", "PLT a selecionar no U Disk"), ("pdf", "PDF"),
             ("paginas", "Páginas do PDF"), ("folhas_neste_plt", "Folhas neste PLT"), ("pedido", "Pedido"),
             ("sku", "SKU"), ("canal", "Canal"), ("item", "Item"), ("qtd_pedida", "Qtd. pedida"), ("qtd_impressa", "Qtd. impressa"),
             ("extras", "Brinde (a mais)"), ("folhas_total", "Folhas (total do PDF)"),
             ("status_gabarito", "Status do gabarito")]


def _lista_csv(caminho, linhas):
    with open(caminho, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow([c[1] for c in CAB_LISTA])
        for l in linhas:
            w.writerow([l[c[0]] for c in CAB_LISTA])


def _lista_xlsx(caminho, linhas, lote):
    import openpyxl
    from openpyxl.styles import Font, PatternFill
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Produção"
    ws.append([f"Lista de produção — {lote['nome']}"])
    ws["A1"].font = Font(bold=True, size=13)
    atual = None
    for l in linhas:
        if l.get("grupo") != atual:
            atual = l.get("grupo")
            ws.append([])
            tot = sum(x["folhas_neste_plt"] for x in linhas if x.get("grupo") == atual)
            ws.append([f"{l.get('grupo', '')}. PASTA: {l.get('pasta_grupo', '')}   |   PLT: {l['plt']}   |   {tot} folha(s)"])
            ws.cell(ws.max_row, 1).font = Font(bold=True)
            ws.cell(ws.max_row, 1).fill = PatternFill("solid", fgColor="FFE08A")
            ws.append([c[1] for c in CAB_LISTA])
            for cell in ws[ws.max_row]:
                cell.font = Font(bold=True)
        row = []
        for c in CAB_LISTA:
            v = l[c[0]]
            row.append(str(v) if c[0] in ("pedido", "sku", "item", "paginas") else v)
        ws.append(row)
    for col, larg in zip("ABCDEFGHIJKLM", (30, 26, 46, 10, 10, 18, 16, 12, 10, 10, 8, 10, 14)):
        ws.column_dimensions[col].width = larg
    wb.save(caminho)


CORES_CANAL = {  # fundo, texto (cores de cada marketplace)
    "shopee": ("#EE4D2D", "#FFFFFF"), "mercado": ("#FFE600", "#2D3277"),
    "tiktok": ("#000000", "#FFFFFF"), "upseller": ("#1F6BFF", "#FFFFFF"),
}


def _cor_canal(nome):
    n = nome.lower()
    return next((v for k, v in CORES_CANAL.items() if k in n), None)


def _selo_canal(canal, estilo):
    """Célula do canal na lista em PDF: a mesma pílula da tela ("Shopee" laranja + "UpSeller" azul, lado a lado)."""
    from reportlab.lib import colors
    from reportlab.pdfbase.pdfmetrics import stringWidth
    from reportlab.platypus import Flowable, Paragraph
    m = re.match(r"^(.*?)\s*\((UpSeller)\)\s*$", canal, re.I)
    partes = [m.group(1), "UpSeller"] if m else [canal]
    cores = [_cor_canal(p) for p in partes]
    if not canal or not cores[0]:
        return Paragraph(canal, estilo)
    fonte, tams, pad, alt = "Helvetica-Bold", [7.5, 6.8], 4.2, 12.5
    larg = [stringWidth(p, fonte, tams[min(i, 1)]) + 2 * pad for i, p in enumerate(partes)]

    class Pilula(Flowable):
        def wrap(self, aw, ah):
            return sum(larg), alt

        def draw(self):
            c = self.canv
            w = sum(larg)
            c.saveState()
            caminho = c.beginPath()
            caminho.roundRect(0, 0, w, alt, alt / 2)
            c.clipPath(caminho, stroke=0, fill=0)
            x = 0
            for i, (p, (fundo, cor)) in enumerate(zip(partes, cores)):
                c.setFillColor(colors.HexColor(fundo))
                c.rect(x, 0, larg[i] + (0.6 if i < len(partes) - 1 else 0), alt, stroke=0, fill=1)
                c.setFillColor(colors.HexColor(cor))
                c.setFont(fonte, tams[min(i, 1)])
                c.drawString(x + pad, alt / 2 - tams[min(i, 1)] * 0.35, p)
                x += larg[i]
            c.restoreState()

    return Pilula()


def _lista_pdf(caminho, linhas, lote, ignorados):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    est = getSampleStyleSheet()
    cel = ParagraphStyle("cel", parent=est["Normal"], fontName="Helvetica", fontSize=8, leading=10, wordWrap="CJK")
    cab = ParagraphStyle("cab", parent=cel, fontName="Helvetica-Bold")
    num = ParagraphStyle("num", parent=cel, alignment=2)          # números alinhados à direita
    txt = ParagraphStyle("txt", parent=cel, wordWrap=None)       # quebra só entre palavras
    titulo = f"Lista de produção — {lote['nome']}"
    doc = SimpleDocTemplate(str(caminho), pagesize=landscape(A4), leftMargin=24, rightMargin=24,
                            topMargin=24, bottomMargin=24, title=titulo, author="Grafizza — Produção de Adesivos")
    el = [Paragraph(titulo, est["Title"]),
          Paragraph("Imprimir a 100% (tamanho real) com as configurações do molde validado. Imprima e corte uma pasta "
                    "de cada vez, na ordem: na CamPro, selecione no U Disk o PLT indicado em cada grupo.", est["Normal"])]
    grupos = {}
    for l in linhas:
        grupos.setdefault(l.get("grupo"), []).append(l)
    larguras = [240, 36, 40, 96, 130, 105, 48, 50, 45]          # soma 790 pt (A4 deitado, margens de 24 pt)
    for _, ls in grupos.items():
        tot = sum(x["folhas_neste_plt"] for x in ls)
        plt, pasta_g = ls[0]["plt"], ls[0].get("pasta_grupo", "")
        el += [Spacer(1, 10), Paragraph(f"<b>{ls[0].get('grupo', '')}. Pasta:</b> {pasta_g} &nbsp; | &nbsp; "
                                        f"<b>PLT:</b> {plt} &nbsp; | &nbsp; {tot} folha(s)", est["Heading3"])]
        dados = [[Paragraph(t, cab if i < 6 else ParagraphStyle("cn", parent=cab, alignment=2))
                  for i, t in enumerate(["PDF", "Págs.", "Folhas", "Pedido", "SKU", "Canal", "Pedida", "Impressa", "Brinde"])]]
        for l in ls:
            pdf_txt = l["pdf"].split("/")[-1] + (" *" if l["varios_plts"] else "")
            dados.append([Paragraph(pdf_txt, cel), Paragraph(str(l["paginas"]), cel), Paragraph(str(l["folhas_neste_plt"]), cel),
                          Paragraph(str(l["pedido"]), cel), Paragraph(str(l["sku"] or ""), cel),
                          _selo_canal(l.get("canal") or "", txt),
                          Paragraph(pdfgen.fmt_int(l["qtd_pedida"]), num), Paragraph(pdfgen.fmt_int(l["qtd_impressa"]), num),
                          Paragraph(pdfgen.fmt_int(l["extras"]), num)])
        t = Table(dados, repeatRows=1, colWidths=larguras)
        t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.3, colors.grey),
                               ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#CFFAF5")),
                               ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                               ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]))
        el.append(t)
    if any(l["varios_plts"] for l in linhas):
        el += [Spacer(1, 6), Paragraph("* PDF com páginas em mais de um PLT: siga a coluna Págs. de cada grupo.",
                                       est["Italic"])]
    if ignorados:
        el += [Spacer(1, 12), Paragraph("Itens pendentes (não gerados)", est["Heading3"])]
        for it, a in ignorados:
            el.append(Paragraph(f"Pedido {it['pedido']} — {it.get('sku', '')}: " + "; ".join(a["pendencias"]),
                                est["Normal"]))
    doc.build(el)


# Senha que confirma apagar uma geração. Fica só no computador (dados/config.json), como resumo
# PBKDF2-SHA256 com sal: a senha nunca é gravada nem vai para o repositório.
def senha_definida() -> bool:
    return bool(store.carregar_config().get("senha_apagar"))


def _resumo(senha, sal) -> str:
    return hashlib.pbkdf2_hmac("sha256", str(senha or "").encode(), bytes.fromhex(sal), 300000).hex()


def definir_senha(senha):
    """Primeira vez: grava a senha (só o resumo). Depois disso não pode ser trocada por aqui."""
    if senha_definida():
        raise PermissionError("A senha já foi criada.")
    if len(str(senha or "")) < 4:
        raise ValueError("A senha precisa ter pelo menos 4 caracteres.")
    sal = os.urandom(16).hex()
    store.atualizar_config(senha_apagar={"sal": sal, "hash": _resumo(senha, sal)})


def senha_confere(senha) -> bool:
    ref = store.carregar_config().get("senha_apagar")
    return bool(ref) and hmac.compare_digest(_resumo(senha, ref["sal"]), ref["hash"])


def _dentro(alvo, raiz) -> bool:
    try:
        alvo.relative_to(raiz)
        return True
    except ValueError:
        return False


def apagar_geracao(lote_id, pasta, senha) -> dict:
    """Apaga uma geração anterior: tira do histórico e apaga a pasta dos PDFs (só dentro da pasta de saída)."""
    if not senha_definida():
        definir_senha(senha)
    elif not senha_confere(senha):
        raise PermissionError("Senha incorreta. Nada foi apagado.")
    lote = carregar(lote_id)
    if not lote:
        raise KeyError(lote_id)
    ger = [g for g in lote.get("geracoes", []) if g.get("pasta") == pasta]
    if not ger:
        raise ValueError("Essa geração não está neste lote.")
    alvo = Path(pasta).resolve()
    if not config.dentro_da_saida(alvo):
        raise ValueError("Pasta fora da pasta dos PDFs: não apago.")
    if any(alvo == r or len(alvo.relative_to(r).parts) < 2 for r in config.raizes_saida() if _dentro(alvo, r)):
        raise ValueError("Pasta inesperada: não apago.")
    g = ger[0]
    folhas = g.get("folhas")
    if folhas is None:  # geração antiga: conta pelo resumo.json da pasta
        r = store.ler_json(alvo / "resumo.json", {}) or {}
        folhas = len(r["folhas"]) if isinstance(r.get("folhas"), list) else registro.folhas_da_geracao(r)
    if alvo.exists():
        shutil.rmtree(alvo)
    registro.registrar("geracao_apagada", lote=lote["nome"], lote_id=lote["id"], pasta=pasta,
                       gerada_em=g.get("data"), folhas=folhas, pdfs=g.get("gerados"),
                       reposicao=g.get("reposicao") or "")
    lote["geracoes"] = [g for g in lote["geracoes"] if g.get("pasta") != pasta]
    salvar(lote)
    return lote


def preencher_registro_antigo():
    """Primeira vez que o registro é aberto: inclui as gerações feitas antes de ele existir."""
    if registro.existe():
        return
    antigos = []
    for p in config.sub("lotes").glob("*.json"):
        l = store.ler_json(p) or {}
        for g in l.get("geracoes", []):
            r = store.ler_json(Path(g["pasta"]) / "resumo.json", {}) or {}
            if g.get("reposicao"):
                n = len(r["folhas"]) if isinstance(r.get("folhas"), list) else int(g.get("folhas") or 0)
                antigos.append({"data": g["data"], "tipo": "reposicao", "lote": l["nome"], "lote_id": l["id"],
                                "pasta": g["pasta"], "pedido": r.get("pedido", ""), "folhas": n,
                                "numeros_folhas": r.get("folhas") or [], "total_folhas": r.get("total")})
            else:
                antigos.append({"data": g["data"], "tipo": "geracao", "lote": l["nome"], "lote_id": l["id"],
                                "pasta": g["pasta"], "pdfs": g.get("gerados"),
                                "pedidos": sorted({x["pedido"] for x in r.get("linhas", [])}),
                                "folhas": registro.folhas_da_geracao(r), "adesivos": registro.adesivos_da_geracao(r)})
    registro.gravar_inicial(sorted(antigos, key=lambda e: e["data"]))
