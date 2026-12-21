"""Folha compartilhada (modo separado, em teste): pedidos do MESMO molde dividem a folha SRA3 por fileiras inteiras.

Não mexe na geração normal: tem o seu próprio plano, os seus PDFs e a sua pasta ("...-compartilhada").

Regras:
- Pedido grande usa folhas inteiras só dele; só o que sobra (menos de uma folha) vai para a folha compartilhada.
- Cada pedido ocupa fileiras inteiras e seguidas, sempre dentro de UMA folha (um cliente nunca fica dividido
  entre duas folhas compartilhadas). O que passar do pedido na última fileira dele vai de brinde.
- Fileiras que sobram no fim de uma folha compartilhada vão de brinde para o último pedido da folha.
- Na folha, uma linha tracejada fina (só impressa, a plotter não corta) mostra onde separar os clientes,
  e a mini legenda diz as fileiras de cada pedido.
"""
import datetime as _dt
import math
import re

from reportlab.lib.units import mm
from reportlab.pdfgen import canvas as rl_canvas

from . import artes, config, gabaritos as gab, paginacao, pdfgen, registro, store


MAX_PEDIDOS_POR_FOLHA = 2       # um em cima (legenda de cima) e um embaixo (legenda de baixo)


def fileiras(g) -> list:
    """Posições do molde agrupadas em fileiras, de cima para baixo (cada fileira da esquerda para a direita)."""
    pos = list(g.get("posicoes") or [])
    if not pos:
        return []
    alto = g["pagina"]["altura_mm"]
    topo = (lambda p: p["y"]) if g.get("origem") == "superior_esquerdo" else (lambda p: alto - p["y"])
    tol = max(1.0, float(g["corte_mm"]["altura"]) * 0.3)
    linhas = []
    for p in sorted(pos, key=topo):
        if linhas and abs(topo(p) - topo(linhas[-1][0])) <= tol:
            linhas[-1].append(p)
        else:
            linhas.append([p])
    return [sorted(l, key=lambda p: p["x"]) for l in linhas]


def _fileiras_para(qtd, fils, inicio=0) -> int:
    """Quantas fileiras (a partir de 'inicio') são precisas para 'qtd' adesivos."""
    n, soma = 0, 0
    while soma < qtd and inicio + n < len(fils):
        soma += len(fils[inicio + n])
        n += 1
    return n


def _elegivel(lote, it, todos):
    """Pedido que pode entrar: arte pronta e molde cheio; a única pendência aceita é a da 'última folha'."""
    from . import lote as L
    a = L.analisar_item(lote, it, todos)
    pend = [p for p in a["pendencias"] if not p.startswith("Última folha")]
    g = paginacao.escolher_gabarito(it, todos)
    if pend or g is None or not it.get("unidades") or g.get("tipo", "cheia") != "cheia":
        return None, a
    return g, a


def planejar(lote) -> dict:
    from . import lote as L
    todos = gab.listar()
    grupos, ignorados = {}, []
    for it in lote["itens"]:
        g, a = _elegivel(lote, it, todos)
        if g is None:
            ignorados.append({"pedido": it["pedido"], "motivo": "; ".join(a["pendencias"]) or "sem molde ou quantidade"})
            continue
        grupos.setdefault(g["id"], {"g": g, "itens": []})["itens"].append((it, a))
    saida = []
    ordem = sorted(grupos.values(), key=lambda x: gab.ordem_lista(x["g"]))
    for grp in ordem:
        g = grp["g"]
        fils = fileiras(g)
        C, R = gab.capacidade(g), len(fils)
        folhas, restos, normal = [], [], 0
        for it, a in sorted(grp["itens"], key=lambda x: x[0]["pedido"]):
            u = int(it["unidades"])
            normal += math.ceil(u / C)          # como seria no modo normal (folha cheia, sobras de brinde)
            cheias, resto = divmod(u, C)
            for _ in range(cheias):
                folhas.append({"tipo": "inteira", "blocos": [_bloco(it, 0, R - 1, C, None)]})
            if resto:
                restos.append((it, resto, _fileiras_para(resto, fils)))
        # empacota as sobras: maior primeiro, cada pedido inteiro dentro de uma folha (first-fit)
        compart = []
        for it, resto, nfil in sorted(restos, key=lambda r: (-r[2], r[0]["pedido"])):
            alvo = next((f for f in compart if f["livres"] >= nfil and len(f["blocos"]) < MAX_PEDIDOS_POR_FOLHA), None)
            if alvo is None:
                alvo = {"livres": R, "blocos": []}
                compart.append(alvo)
            de = R - alvo["livres"]
            alvo["blocos"].append({"item": it, "de": de, "ate": de + nfil - 1, "pedidas": resto})
            alvo["livres"] -= nfil
        for f in compart:
            if f["livres"]:                      # fileiras que sobraram: brinde para o último pedido da folha
                f["blocos"][-1]["ate"] = R - 1
            folhas.append({"tipo": "compartilhada" if len(f["blocos"]) > 1 else "sobra", "blocos": [
                _bloco(b["item"], b["de"], b["ate"], sum(len(fils[i]) for i in range(b["de"], b["ate"] + 1)), b["pedidas"])
                for b in f["blocos"]]})
        saida.append({
            "gabarito_id": g["id"], "gabarito": g["nome"], "plt": g.get("plt"), "status": g.get("status"),
            "tamanho_mm": g["corte_mm"]["largura"], "formato": g.get("formato"),
            "por_fileira": [len(f) for f in fils], "n_fileiras": R, "capacidade": C,
            "folhas": folhas, "n_folhas": len(folhas), "n_folhas_normal": normal,
            "adesivos": len(folhas) * C, "adesivos_normal": normal * C,
            "pedidas": sum(int(it["unidades"]) for it, _ in grp["itens"]),
            "pedidos": len(grp["itens"]),
        })
    return {"grupos": saida, "ignorados": ignorados,
            "folhas": sum(x["n_folhas"] for x in saida), "folhas_normal": sum(x["n_folhas_normal"] for x in saida),
            "adesivos": sum(x["adesivos"] for x in saida), "adesivos_normal": sum(x["adesivos_normal"] for x in saida),
            "pedidas": sum(x["pedidas"] for x in saida)}


def _bloco(it, de, ate, adesivos, pedidas):
    return {"item_id": it["id"], "pedido": it["pedido"], "cliente": it.get("cliente", ""), "canal": it.get("canal", ""),
            "fileira_de": de + 1, "fileira_ate": ate + 1, "adesivos": adesivos,
            "pedidas": pedidas if pedidas is not None else adesivos, "unidades_pedido": it.get("unidades"),
            "brinde": max(0, adesivos - (pedidas if pedidas is not None else adesivos))}


def _legenda(folha, n, total, g, reposicao=False, itens=None, fileiras_no_texto=False) -> str:
    """Mini legenda no MESMO padrão do modo normal (">ID Ped.: pedido_4x4cm_Red._100un._F01/03<").

    Folha de um pedido só: igual ao normal (usa o modelo de legenda do Catálogo).
    Folha compartilhada: cada pedido com as suas fileiras, e a folha no fim:
    ">ID Ped.: A_4x4cm_Red._100un._Fil.1-5 | B_4x4cm_Red._100un._Fil.6-10_F03/03<" (diminui a letra para caber)."""
    itens = itens or {}

    def item_de(b):
        it = dict(itens.get(b["item_id"]) or {})
        it.setdefault("pedido", b["pedido"])
        it["unidades"] = b.get("unidades_pedido") or it.get("unidades")
        return it

    if len(folha["blocos"]) == 1 and not fileiras_no_texto:
        return pdfgen.texto_legenda(item_de(folha["blocos"][0]), g, n, total, reposicao=reposicao)
    tam = f"{pdfgen.fmt_mm(g['corte_mm']['largura'] / 10)}x{pdfgen.fmt_mm(g['corte_mm']['altura'] / 10)}cm"
    abrev = {"redondo": "Red.", "quadrado": "Quad."}.get(g.get("formato"), str(g.get("formato") or ""))
    larg = max(2, len(str(total)))
    fim = f"_F{n:0{larg}d}/{total:0{larg}d}{'-R' if reposicao else ''}<"
    demo = "DEMO " if g.get("status") == "demonstracao" else ""
    blocos = folha["blocos"]
    # do mais completo ao mais curto: usa o primeiro que cabe no contorno da mini legenda com letra legível
    opcoes = [
        ">ID Ped.: " + " | ".join(f"{b['pedido']}_{tam}_{abrev}_{pdfgen.fmt_int(b.get('unidades_pedido') or 0)}un."
                                  f"_Fil.{b['fileira_de']}-{b['fileira_ate']}" for b in blocos) + fim,
        f">{tam}_{abrev} ID Ped.: " + " | ".join(f"{b['pedido']}_{pdfgen.fmt_int(b.get('unidades_pedido') or 0)}un."
                                                  f"_Fil.{b['fileira_de']}-{b['fileira_ate']}" for b in blocos) + fim,
        f">{tam}_{abrev} ID Ped.: " + " | ".join(f"{b['pedido']}_Fil.{b['fileira_de']}-{b['fileira_ate']}" for b in blocos) + fim,
        # muitos pedidos na mesma folha: cada um já tem o "ID Ped." completo na lateral, na altura das fileiras dele
        f">{tam}_{abrev} {len(blocos)} pedidos nesta folha: ID Ped. na lateral de cada um" + fim,
    ]
    for txt in opcoes:
        if cabe_na_legenda(g, demo + txt):
            return demo + txt
    return demo + opcoes[-1]


LETRA_MINIMA_PT = 3.5


def cabe_na_legenda(g, texto) -> bool:
    """O texto cabe no contorno de corte da mini legenda do molde com letra de pelo menos 3,5 pt?
    (mesma conta de pdfgen.desenhar_legenda: margem de 1,5 mm nas pontas quando a legenda é destacável)"""
    from reportlab.pdfbase.pdfmetrics import stringWidth
    lg = g.get("legenda")
    if not lg:
        return True
    margem = 1.5 if lg.get("destacavel") else 0.5
    disp = (float(lg["largura"]) - 2 * margem) * mm
    return stringWidth(texto, pdfgen.FONTE_LEGENDA, LETRA_MINIMA_PT) <= disp


def _separadores(c, g, fils, folha):
    """Linha tracejada fina entre um cliente e outro (só impressão: a plotter não corta)."""
    if len(folha["blocos"]) < 2:
        return
    xs = [p["x"] for l in fils for p in l]
    x0 = (min(xs) - g["corte_mm"]["largura"] / 2) * mm
    x1 = (max(xs) + g["corte_mm"]["largura"] / 2) * mm
    c.saveState()
    c.setStrokeColorRGB(0.2, 0.2, 0.2)
    c.setLineWidth(0.7)
    c.setDash(3, 2)
    for b in folha["blocos"][:-1]:
        de, ate = fils[b["fileira_ate"] - 1], fils[b["fileira_ate"]]       # última fileira dele e a primeira do próximo
        y_a = gab.para_pdf(g, de[0]["x"], de[0]["y"])[1]
        y_b = gab.para_pdf(g, ate[0]["x"], ate[0]["y"])[1]
        y = (y_a + y_b) / 2                       # no meio do espaço entre as duas fileiras
        c.line(x0, y, x1, y)
    c.restoreState()


MARGEM_IMPRESSORA_MM = 4.5     # a Konica não imprime colado na borda do papel


def _etiquetas(c, g, fils, folha):
    """Identifica cada pedido da folha compartilhada no próprio pedaço dele: depois de separar na tesoura,
    cada parte continua dizendo de qual pedido é.

    Onde houver margem do lado (3×3, 4×4, 7×7, 8×8), o texto vai em pé na margem esquerda, na altura das fileiras
    do pedido, sem encostar nos adesivos. Sem margem (5×5, 6×6), vai pequeno no espaço logo acima da linha tracejada,
    identificando o pedido de cima (o de baixo já tem a mini legenda no pé da folha)."""
    from reportlab.pdfbase.pdfmetrics import stringWidth
    if len(folha["blocos"]) < 2:
        return
    w, h = g["corte_mm"]["largura"], g["corte_mm"]["altura"]
    sang = float(g.get("sangria_mm") or 1.0)
    xs = [p["x"] for l in fils for p in l]
    livre = (min(xs) - w / 2 - sang - 0.8) - MARGEM_IMPRESSORA_MM          # mm livres na margem esquerda
    tam_txt = f"{pdfgen.fmt_mm(w / 10)}x{pdfgen.fmt_mm(h / 10)}cm"
    abrev = {"redondo": "Red.", "quadrado": "Quad."}.get(g.get("formato"), str(g.get("formato") or ""))
    fonte = pdfgen.FONTE_LEGENDA
    c.saveState()
    c.setFillColorRGB(0, 0, 0)
    for k, b in enumerate(folha["blocos"]):
        texto = (f"ID Ped.: {b['pedido']}_{tam_txt}_{abrev}_{pdfgen.fmt_int(b.get('unidades_pedido') or 0)}un."
                 f"_Fil.{b['fileira_de']}-{b['fileira_ate']}")             # mesmo padrão da mini legenda
        y_ini = gab.para_pdf(g, fils[b["fileira_de"] - 1][0]["x"], fils[b["fileira_de"] - 1][0]["y"])[1]
        y_fim = gab.para_pdf(g, fils[b["fileira_ate"] - 1][0]["x"], fils[b["fileira_ate"] - 1][0]["y"])[1]
        altura_bloco = abs(y_ini - y_fim) + h * mm - 4 * mm
        if livre >= 2.0:
            # em pé na margem: o tamanho cabe na largura da margem e na altura do bloco
            t0 = min(6.0, livre / 0.254 * 0.9)
            for texto in (texto, f"ID Ped.: {b['pedido']}_Fil.{b['fileira_de']}-{b['fileira_ate']}", f"{b['pedido']}_Fil.{b['fileira_de']}-{b['fileira_ate']}"):
                t = min(t0, t0 * altura_bloco / max(1, stringWidth(texto, fonte, t0)))
                if t >= 3.5:
                    break
            if t < 3.0:
                continue
            # o mais perto possível dos adesivos (longe da borda do papel, onde a impressora pode cortar):
            # a parte de cima das letras fica a 0,8 mm da sangria do primeiro adesivo
            borda_adesivo = (min(xs) - w / 2 - sang - 0.8) * mm
            x = borda_adesivo - t * 0.72 / 2 - t * 0.15          # centro da altura das letras
            c.saveState()
            c.translate(x, (y_ini + y_fim) / 2)
            c.rotate(90)
            c.setFont(fonte, t)
            c.drawCentredString(0, -t * 0.36, texto)
            c.restoreState()
        elif k < len(folha["blocos"]) - 1:
            # sem margem: no espaço entre as fileiras, logo acima da linha tracejada (pedido de cima)
            prox = fils[b["fileira_ate"]][0]
            y_b = gab.para_pdf(g, prox["x"], prox["y"])[1]
            y_linha = (y_fim + y_b) / 2
            vao = abs(y_fim - y_b) / mm - h                                    # mm entre um adesivo e outro
            t = max(3.0, min(5.0, (vao / 2 - 0.15) / 0.254))
            c.setFont(fonte, t)
            c.drawCentredString((min(xs) + max(xs)) / 2 * mm, y_linha + 0.25 * mm, "Pedido acima: " + texto)
    c.restoreState()


def _gerar_pdf_grupo(lote, grp, destino, apenas=None, reposicao=False):
    from pypdf import PdfReader, PdfWriter, Transformation
    g = gab.carregar(grp["gabarito_id"])
    fils = fileiras(g)
    itens = {it["id"]: it for it in lote["itens"]}
    W, H = g["pagina"]["largura_mm"] * mm, g["pagina"]["altura_mm"] * mm
    tmp = destino.with_suffix(".camada.pdf")
    tmp_topo = destino.with_suffix(".topo.pdf")
    c = rl_canvas.Canvas(str(tmp), pageCompression=1)
    topo = rl_canvas.Canvas(str(tmp_topo), pageCompression=1)
    total = len(grp["folhas"])
    indices = list(range(total)) if apenas is None else [i for i in apenas if 0 <= i < total]
    cache = {}
    for i in indices:
        n, folha = i + 1, grp["folhas"][i]
        c.setPageSize((W, H))
        for b in folha["blocos"]:
            it = itens[b["item_id"]]
            cam = it["arte"]["caminho"]
            if cam not in cache:
                cache[cam] = artes.abrir_info(cam)
            pos = [p for i in range(b["fileira_de"] - 1, b["fileira_ate"]) for p in fils[i]]
            pdfgen.desenhar_bloco(c, g, pos, it, cam, cache[cam], pdfgen.ajuste_padrao(it))
        c.showPage()
        # camada de cima: textos e linha tracejada, sempre visíveis
        topo.setPageSize((W, H))
        _separadores(topo, g, fils, folha)
        if g.get("legenda_topo"):
            # cada pedido na sua mini legenda: o de cima na legenda de cima, o de baixo na de baixo
            cima, baixo = folha["blocos"][0], folha["blocos"][-1]
            pdfgen.desenhar_legenda(topo, g, _legenda({**folha, "blocos": [cima]}, n, total, g, reposicao, itens,
                                                      fileiras_no_texto=len(folha["blocos"]) > 1), g["legenda_topo"])
            pdfgen.desenhar_legenda(topo, g, _legenda({**folha, "blocos": [baixo]}, n, total, g, reposicao, itens,
                                                      fileiras_no_texto=len(folha["blocos"]) > 1))
        else:
            _etiquetas(topo, g, fils, folha)
            pdfgen.desenhar_legenda(topo, g, _legenda(folha, n, total, g, reposicao, itens))
        topo.showPage()
    c.save()
    topo.save()
    over = PdfReader(str(tmp))
    textos = PdfReader(str(tmp_topo))
    w = PdfWriter()
    bp = gab.caminho_base(g)
    base = gab.pagina_base(bp) if bp else None
    for k, i in enumerate(indices):
        folha = grp["folhas"][i]
        pagina = w.add_blank_page(width=W, height=H)
        camadas = ([over.pages[k]] if base is None else (
            [over.pages[k], base] if g.get("camada_base", "acima") == "acima" else [base, over.pages[k]])) + [textos.pages[k]]
        for cam in camadas:
            llx, lly = float(cam.mediabox.left), float(cam.mediabox.bottom)
            if llx or lly:
                pagina.merge_transformed_page(cam, Transformation().translate(-llx, -lly))
            else:
                pagina.merge_page(cam)
        pagina.compress_content_streams()
        quem = " + ".join(b["pedido"] for b in folha["blocos"])
        w.add_outline_item(title=f"Folha {i + 1:02d}/{total:02d}{'-R' if reposicao else ''} — {quem}", page_number=k)
    w.add_metadata({"/Title": f"Folha compartilhada — {grp['gabarito']}", "/Creator": "Grafizza — Produção de Adesivos"})
    with open(destino, "wb") as fh:
        w.write(fh)
    tmp.unlink(missing_ok=True)
    tmp_topo.unlink(missing_ok=True)


def _lista_pdf(caminho, plano, lote, pdfs):
    """Lista para separar, no MESMO padrão da lista de produção normal (fonte, cores, tabela e selo do canal),
    com as colunas da folha compartilhada: em cada folha, as fileiras de cada pedido."""
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    from . import lote as L
    est = getSampleStyleSheet()
    cel = ParagraphStyle("cel", parent=est["Normal"], fontName="Helvetica", fontSize=8, leading=10, wordWrap="CJK")
    cab = ParagraphStyle("cab", parent=cel, fontName="Helvetica-Bold")
    num = ParagraphStyle("num", parent=cel, alignment=2)
    txt = ParagraphStyle("txt", parent=cel, wordWrap=None)
    titulo = f"Lista de produção — {lote['nome']} · Folha compartilhada"
    doc = SimpleDocTemplate(str(caminho), pagesize=landscape(A4), leftMargin=24, rightMargin=24,
                            topMargin=24, bottomMargin=24, title=titulo, author="Grafizza — Produção de Adesivos")
    el = [Paragraph(titulo, est["Title"]),
          Paragraph("Imprimir a 100% (tamanho real) com as configurações do molde validado. Imprima e corte uma pasta "
                    "de cada vez, na ordem: na CamPro, selecione no U Disk o PLT indicado em cada grupo. Depois do corte, "
                    "separe os clientes na linha tracejada de cada folha, conferindo as fileiras abaixo.", est["Normal"]),
          Paragraph(f"<b>{plano['folhas']} folha(s)</b> com a folha compartilhada (no modo normal seriam "
                    f"{plano['folhas_normal']}).", est["Normal"])]
    itens = {it["id"]: it for it in lote["itens"]}
    larguras = [190, 42, 50, 96, 120, 105, 55, 70, 62]          # soma 790 pt, como na lista normal
    for n, (grp, info) in enumerate(zip(plano["grupos"], pdfs), start=1):
        pasta_g, pdf_nome = info["pdf"].split("/")[0], info["pdf"].split("/")[-1]
        el += [Spacer(1, 10), Paragraph(f"<b>{n}. Pasta:</b> {pasta_g} &nbsp; | &nbsp; <b>PLT:</b> {grp['plt']} "
                                        f"&nbsp; | &nbsp; {grp['n_folhas']} folha(s)", est["Heading3"])]
        dados = [[Paragraph(t, cab if i < 6 else ParagraphStyle("cn", parent=cab, alignment=2))
                  for i, t in enumerate(["PDF", "Folha", "Fileiras", "Pedido", "SKU", "Canal", "Pedida", "Nesta folha", "Brinde"])]]
        divisoes = []
        for k, f in enumerate(grp["folhas"], start=1):
            if k > 1:
                divisoes.append(len(dados))
            for b in f["blocos"]:
                it = itens.get(b["item_id"], {})
                fil = "todas" if f["tipo"] == "inteira" else f"{b['fileira_de']}–{b['fileira_ate']}"
                dados.append([Paragraph(pdf_nome, cel), Paragraph(f"{k:02d}/{grp['n_folhas']:02d}", cel), Paragraph(fil, cel),
                              Paragraph(str(b["pedido"]), cel), Paragraph(str(it.get("sku") or ""), cel),
                              L._selo_canal(b.get("canal") or "", txt),
                              Paragraph(pdfgen.fmt_int(b["pedidas"]), num), Paragraph(pdfgen.fmt_int(b["adesivos"]), num),
                              Paragraph(pdfgen.fmt_int(b["brinde"]), num)])
        t = Table(dados, repeatRows=1, colWidths=larguras)
        estilo = [("GRID", (0, 0), (-1, -1), 0.3, colors.grey),
                  ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#CFFAF5")),
                  ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                  ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]
        estilo += [("LINEABOVE", (0, r), (-1, r), 1.2, colors.HexColor("#16181c")) for r in divisoes]   # troca de folha
        t.setStyle(TableStyle(estilo))
        el.append(t)
    el += [Spacer(1, 6), Paragraph("Fileiras: contadas de cima para baixo na folha. \"todas\" = folha inteira de um pedido só. "
                                   "Linha mais grossa na tabela = começa outra folha.", est["Italic"])]
    if plano.get("ignorados"):
        el += [Spacer(1, 12), Paragraph("Itens pendentes (não gerados)", est["Heading3"])]
        for x in plano["ignorados"]:
            el.append(Paragraph(f"Pedido {x['pedido']}: {x['motivo']}", est["Normal"]))
    doc.build(el)


def gerar(lote_id) -> dict:
    from . import lote as L
    lote = L.carregar(lote_id)
    plano = planejar(lote)
    if not plano["grupos"]:
        raise ValueError("Nenhum pedido pronto para a folha compartilhada.")
    agora = _dt.datetime.now()
    pasta = config.pasta_saida() / L._limpar(lote["nome"]) / (agora.strftime("%Y%m%d-%H%M%S") + "-compartilhada")
    pasta.mkdir(parents=True)
    pdfs, linhas = [], []
    for n, grp in enumerate(plano["grupos"], start=1):
        nome_grupo = f"{n} - {pdfgen.fmt_mm(grp['tamanho_mm'] / 10)}x{pdfgen.fmt_mm(grp['tamanho_mm'] / 10)}cm {str(grp['formato']).capitalize()} - {grp['plt']}"
        sub = re.sub(r'[<>:"/\\|?*]+', "-", nome_grupo)
        (pasta / sub).mkdir(exist_ok=True)
        arq = f"COMPARTILHADA_{pdfgen.fmt_mm(grp['tamanho_mm'] / 10)}x{pdfgen.fmt_mm(grp['tamanho_mm'] / 10)}cm_{str(grp['formato']).capitalize()}_{grp['pedidos']}pedidos.pdf"
        _gerar_pdf_grupo(lote, grp, pasta / sub / arq)
        pdfs.append({"pdf": f"{sub}/{arq}", "grupo": nome_grupo, "folhas": grp["n_folhas"],
                     "folhas_normal": grp["n_folhas_normal"], "plt": grp["plt"]})
        # linhas no formato do registro (uma por PDF): folhas e adesivos impressos
        linhas.append({"pdf": f"{sub}/{arq}", "folhas_total": grp["n_folhas"],
                       "qtd_impressa": grp["n_folhas"] * grp["capacidade"], "pedido": "",
                       "pedidos": sorted({b["pedido"] for f in grp["folhas"] for b in f["blocos"]})})
    _lista_pdf(pasta / "lista_compartilhada.pdf", plano, lote, pdfs)
    resultado = {"pasta": str(pasta), "data": agora.isoformat(timespec="seconds"), "gerados": len(pdfs),
                 "compartilhada": True, "pdfs": pdfs, "plano": plano, "linhas": linhas}
    store.gravar_json(pasta / "resumo.json", resultado)
    lote = L.carregar(lote_id)
    folhas = plano["folhas"]
    lote.setdefault("geracoes", []).append({"pasta": resultado["pasta"], "data": resultado["data"], "gerados": len(pdfs),
                                            "folhas": folhas, "compartilhada": True})
    L.salvar(lote)
    pedidos = sorted({p for l in linhas for p in l["pedidos"]})
    registro.registrar("geracao", lote=lote["nome"], lote_id=lote["id"], pasta=resultado["pasta"], pdfs=len(pdfs),
                       pedidos=pedidos, folhas=folhas, adesivos=sum(l["qtd_impressa"] for l in linhas),
                       compartilhada=True)
    return resultado


def ultima_geracao(lote) -> dict:
    """A última geração da folha compartilhada do lote (para reimprimir uma folha dela)."""
    from pathlib import Path
    for ger in reversed(lote.get("geracoes") or []):
        if ger.get("compartilhada") and not ger.get("reposicao"):
            arq = Path(ger["pasta"]) / "resumo.json"
            res = store.ler_json(arq) if arq.exists() else None
            if res and res.get("plano"):
                return {"pasta": ger["pasta"], "data": ger["data"],
                        "grupos": [{"gabarito": grp["gabarito"], "plt": grp["plt"], "n_folhas": grp["n_folhas"],
                                    "folhas": [" + ".join(b["pedido"] for b in f["blocos"]) for f in grp["folhas"]]}
                                   for grp in res["plano"]["grupos"]]}
    return None


def reimprimir(lote_id, pasta_geracao, grupo, folhas) -> dict:
    """Reposição de folha(s) da folha compartilhada: as mesmas folhas que foram impressas (do plano guardado
    na geração), marcadas com -R na legenda, no mesmo molde e com o mesmo PLT."""
    from pathlib import Path
    from . import lote as L
    lote = L.carregar(lote_id)
    pasta_geracao = Path(pasta_geracao)
    if not config.dentro_da_saida(pasta_geracao) or not (pasta_geracao / "resumo.json").exists():
        raise ValueError("Geração da folha compartilhada não encontrada.")
    res = store.ler_json(pasta_geracao / "resumo.json")
    grupos = (res.get("plano") or {}).get("grupos") or []
    if not 0 <= int(grupo) < len(grupos):
        raise ValueError("Tamanho não encontrado nessa geração.")
    grp = grupos[int(grupo)]
    total = grp["n_folhas"]
    folhas = sorted({int(f) for f in folhas})
    if not folhas or any(not 1 <= f <= total for f in folhas):
        raise ValueError(f"Esse PDF tem {total} folha(s). Escolha números de 1 a {total}.")
    agora = _dt.datetime.now()
    pasta = config.pasta_saida() / L._limpar(lote["nome"]) / (agora.strftime("%Y%m%d-%H%M%S") + "-reposicao-compartilhada")
    pasta.mkdir(parents=True, exist_ok=True)
    tam = pdfgen.fmt_mm(grp["tamanho_mm"] / 10)
    sufixo = "-".join(f"F{f:02d}" for f in folhas)
    nome = f"COMPARTILHADA_{tam}x{tam}cm_{str(grp['formato']).capitalize()}_REPOSICAO_{sufixo}.pdf"
    _gerar_pdf_grupo(lote, grp, pasta / nome, apenas=[f - 1 for f in folhas], reposicao=True)
    pedidos = sorted({b["pedido"] for f in folhas for b in grp["folhas"][f - 1]["blocos"]})
    out = {"pasta": str(pasta), "pdf": nome, "folhas": folhas, "total": total, "plts": [grp["plt"]],
           "data": agora.isoformat(timespec="seconds"), "pedido": " + ".join(pedidos)}
    store.gravar_json(pasta / "resumo.json", out)
    lote = L.carregar(lote_id)
    lote.setdefault("geracoes", []).append({"pasta": str(pasta), "data": out["data"], "gerados": 1, "folhas": len(folhas),
                                            "compartilhada": True,
                                            "reposicao": f"Folha compartilhada {grp['gabarito']}: folha(s) {', '.join(map(str, folhas))}"})
    L.salvar(lote)
    registro.registrar("reposicao", lote=lote["nome"], lote_id=lote["id"], pasta=str(pasta), pedido=" + ".join(pedidos),
                       sku="", folhas=len(folhas), numeros_folhas=folhas, total_folhas=total, compartilhada=True)
    return out
