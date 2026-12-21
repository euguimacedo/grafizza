"""Geração dos PDFs de impressão (vetorial; imagens embutidas sem reamostragem).

- JPEG: o fluxo original do arquivo é embutido como está (DCTDecode, sem recompressão).
- PNG: pixels originais com compressão Flate (sem perda); transparência preservada (SMask).
- Nenhuma folha é rasterizada. Cada imagem é embutida uma única vez por PDF e reutilizada nas posições.
- O PDF-base do gabarito (marcas de registro do CameraCut) é mesclado como vetor, sem alteração.
"""
import re
from pathlib import Path

from pypdf import PdfReader, PdfWriter, Transformation
from reportlab import rl_config
from reportlab.lib.colors import HexColor
from reportlab.lib.units import mm
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen import canvas as rl_canvas

from . import artes, enquadrar, melhorar
from . import gabaritos as gab

FONTE_LEGENDA = "Helvetica-Bold"
rl_config.useA85 = 0  # fluxos binários (sem ASCII85, que só aumenta o arquivo)


def fmt_int(n) -> str:
    return f"{int(n):,}".replace(",", ".")


def fmt_mm(v) -> str:
    return f"{v:g}".replace(".", ",")


MODELO_LEGENDA_PADRAO = ">ID Ped.: {pedido}_{tamanho}_{formato_abrev}_{quantidade}un._F{folha}/{total_folhas}{reposicao}<"
CAMPOS_LEGENDA = {
    "pedido": "número do pedido", "sku": "SKU", "tamanho": "tamanho (ex.: 3x3cm)", "formato": "Redondo / Quadrado",
    "formato_abrev": "Red. / Quad.", "quantidade": "quantidade pedida", "folha": "número da folha (01)",
    "total_folhas": "total de folhas (10)", "reposicao": "-R quando a folha é reimpressa",
}


def modelo_legenda() -> str:
    from . import store
    return (store.carregar_config().get("modelo_legenda") or MODELO_LEGENDA_PADRAO).strip()


def texto_legenda(item, g, folha, total, modelo=None, reposicao=False) -> str:
    """Texto da mini legenda a partir do modelo (editável em Catálogo). Ex. do modelo padrão:
    >ID Ped.: 2612150BXN198N_3x3cm_Red._100un.<"""
    w, h = g["corte_mm"]["largura"], g["corte_mm"]["altura"]
    larg = max(2, len(str(total)))
    formato = g.get("formato") or ""
    valores = {
        "pedido": item.get("pedido", ""), "sku": item.get("sku", ""),
        "tamanho": f"{fmt_mm(w / 10)}x{fmt_mm(h / 10)}cm",
        "formato": formato.capitalize(), "formato_abrev": {"redondo": "Red.", "quadrado": "Quad."}.get(formato, formato),
        "quantidade": fmt_int(item.get("unidades") or 0),
        "folha": f"{folha:0{larg}d}", "total_folhas": f"{total:0{larg}d}",
        "reposicao": "-R" if reposicao else "",
    }
    modelo = modelo or modelo_legenda()
    txt = re.sub(r"\{(\w+)\}", lambda m: str(valores.get(m.group(1), m.group(0))), modelo)
    if g.get("status") == "demonstracao":
        txt = "DEMO " + txt
    return txt


PADRAO_AJUSTE = {"modo": "auto", "encaixe": "cobrir", "zoom": 1.0, "dx": 0.0, "dy": 0.0}


def ajuste_padrao(item) -> dict:
    """Ajuste da arte no adesivo.

    Padrão "auto" (sem o operador mexer): o conteúdo da arte (texto, logo, desenho) é centralizado e
    ampliado/reduzido para caber inteiro DENTRO do corte, com folga; o fundo e a sangria ficam com a cor
    de fundo da arte (borda, como no conta-gotas). Ver enquadrar.py.
    Só vale o que foi salvo no editor ("editado": True).
    modo: "auto" | "preparada" (arte cobre até a sangria) | "cor" (arte no corte + sangria de cor lisa)
    encaixe (preparada/cor): "cobrir" | "conter".  zoom: multiplica o tamanho.  dx/dy: mm, direita/baixo.
    cor: só vale se o operador escolheu ("cor_definida"); senão usa a cor de fundo detectada."""
    salvo = dict(item.get("ajuste") or {})
    a = dict(PADRAO_AJUSTE)
    if salvo.get("editado"):
        a.update(salvo)
    a["cor"] = salvo.get("cor") or "#ffffff"
    a["cor_definida"] = bool(salvo.get("editado") and salvo.get("cor_definida"))
    return a


def _caminho_forma(c, formato, cx, cy, w, h):
    p = c.beginPath()
    if formato == "redondo":
        p.circle(cx, cy, w / 2)
    else:
        p.rect(cx - w / 2, cy - h / 2, w, h)
    return p


def geometria_arte(g, ajuste, info, caminho=None):
    """Tamanho da arte (mm), deslocamento do centro (mm), cor de fundo e DPI efetivo, sem esticar."""
    cw, ch, s = g["corte_mm"]["largura"], g["corte_mm"]["altura"], g.get("sangria_mm", 1.0)
    z = float(ajuste.get("zoom") or 1.0)
    iw, ih = info["largura_px"], info["altura_px"]
    if ajuste["modo"] == "auto" and caminho:
        e = enquadrar.calcular(caminho, g.get("formato") or "quadrado", cw, ch, sangria_mm=s)
        dw, dh = e["largura_mm"] * z, e["altura_mm"] * z
        ox, oy = e["dx_mm"] * z, e["dy_mm"] * z
        cor = ajuste["cor"] if ajuste.get("cor_definida") else e["cor"]
    else:
        if ajuste["modo"] in ("preparada", "auto"):
            bw, bh = cw + 2 * s, ch + 2 * s
        else:
            bw, bh = cw, ch
        enc = ajuste.get("encaixe") or ("cobrir" if ajuste["modo"] == "preparada" else "conter")
        esc = (max if enc == "cobrir" else min)(bw / iw, bh / ih)
        dw, dh = iw * esc * z, ih * esc * z
        ox = oy = 0.0
        cor = ajuste.get("cor") or "#ffffff"
    ox += float(ajuste.get("dx") or 0)
    oy += float(ajuste.get("dy") or 0)
    dpi = iw / (dw / 25.4) if dw else 0
    return {"largura_mm": dw, "altura_mm": dh, "dx_mm": ox, "dy_mm": oy, "cor": cor, "dpi": dpi}


def desenhar_adesivo(c, g, cx, cy, caminho_img, info, ajuste):
    """Desenha um adesivo centrado em (cx, cy) em pontos PDF."""
    cw, ch, s = g["corte_mm"]["largura"] * mm, g["corte_mm"]["altura"] * mm, g["sangria_mm"] * mm
    formato = g["formato"]
    geo = geometria_arte(g, ajuste, info, caminho_img)
    # versão de impressão: 600 dpi (amplia com nitidez ou reduz) e sem transparência (mesmo enquadramento)
    fundo = geo["cor"] if ajuste["modo"] in ("cor", "auto") else "#ffffff"
    caminho_img = melhorar.para_impressao(caminho_img, geo["dpi"], fundo) or caminho_img
    c.saveState()
    if ajuste["modo"] in ("cor", "auto"):
        # fundo de cor lisa até o fim da sangria, sem contorno
        c.setFillColor(HexColor(geo["cor"]))
        c.drawPath(_caminho_forma(c, formato, cx, cy, cw + 2 * s, ch + 2 * s), stroke=0, fill=1)
    if ajuste["modo"] == "cor":
        clip = _caminho_forma(c, formato, cx, cy, cw, ch)
    else:
        clip = _caminho_forma(c, formato, cx, cy, cw + 2 * s, ch + 2 * s)
    c.clipPath(clip, stroke=0, fill=0)
    dw, dh = geo["largura_mm"] * mm, geo["altura_mm"] * mm
    ax = cx + geo["dx_mm"] * mm
    ay = cy - geo["dy_mm"] * mm
    c.translate(ax, ay)
    ori = info.get("orientacao", 1)
    rot = {3: 180, 4: 180, 6: -90, 5: -90, 8: 90, 7: 90}.get(ori, 0)
    if rot:
        c.rotate(rot)
    if ori in (2, 4, 5, 7):
        c.scale(-1, 1)
    if ori in (5, 6, 7, 8):
        w, h = dh, dw
    else:
        w, h = dw, dh
    mask = "auto" if str(caminho_img).lower().endswith(".png") else None
    c.drawImage(str(caminho_img), -w / 2, -h / 2, width=w, height=h, mask=mask)
    c.restoreState()
    return geo


def desenhar_legenda(c, g, texto, lg=None):
    lg = lg or g.get("legenda")
    if not lg:
        return
    x, y = gab.para_pdf(g, lg["x"], lg["y"])
    # legenda destacável (com contorno de corte no PLT): o texto fica inteiro dentro, longe da faca
    margem = 1.5 if lg.get("destacavel") else 0.5          # mm nas pontas
    margem_v = 1.0 if lg.get("destacavel") else 0.3        # mm em cima e embaixo
    disp = (lg["largura"] - 2 * margem) * mm
    tam = float(lg.get("fonte_pt") or 7)
    larg = stringWidth(texto, FONTE_LEGENDA, tam)
    if larg > disp:
        tam = tam * disp / larg
    # maiúsculas e números ocupam ~0,72 do tamanho da fonte
    tam = max(3.0, min(tam, (lg["altura"] - 2 * margem_v) * mm / 0.72))
    c.saveState()
    c.translate(x, y)
    c.rotate(lg.get("rotacao", 0))
    c.setFillColorRGB(0, 0, 0)
    c.setFont(FONTE_LEGENDA, tam)
    c.drawCentredString(0, -tam * 0.36, texto)  # centraliza a altura das maiúsculas
    c.restoreState()


def desenhar_bloco(c, g, posicoes, item, caminho_img, info, ajuste):
    """Desenha a mesma arte em um conjunto de posições do gabarito.

    Ponto de extensão: um gabarito futuro com blocos fixos (dois pedidos na mesma folha)
    chamará esta função uma vez por bloco, cada um com suas posições e sua legenda."""
    geo = None
    for p in posicoes:
        cx, cy = gab.para_pdf(g, p["x"], p["y"])
        geo = desenhar_adesivo(c, g, cx, cy, caminho_img, info, ajuste)
    return geo


def gerar_pdf_item(item, plano, gabs_por_id, destino, apenas_paginas=None, reposicao=False) -> dict:
    """Gera o PDF de um item: uma página por folha do plano, na ordem certa."""
    destino = Path(destino)
    destino.parent.mkdir(parents=True, exist_ok=True)
    caminho_img = item["arte"]["caminho"]
    info = artes.abrir_info(caminho_img)
    ajuste = ajuste_padrao(item)
    folhas = plano["folhas"]
    total = len(folhas)
    indices = list(range(total)) if apenas_paginas is None else [i for i in apenas_paginas if i < total]
    tmp = destino.with_suffix(".camada.pdf")
    c = rl_canvas.Canvas(str(tmp), pageCompression=1)
    geo = None
    for i in indices:
        g = gabs_por_id[folhas[i]["gabarito_id"]]
        W, H = g["pagina"]["largura_mm"] * mm, g["pagina"]["altura_mm"] * mm
        c.setPageSize((W, H))
        geo = desenhar_bloco(c, g, g["posicoes"], item, caminho_img, info, ajuste)
        txt = texto_legenda(item, g, i + 1, total, reposicao=reposicao)
        desenhar_legenda(c, g, txt)
        if g.get("legenda_topo"):                         # molde com mini legenda também em cima: o mesmo texto
            desenhar_legenda(c, g, txt, g["legenda_topo"])
        c.showPage()
    c.save()

    over = PdfReader(str(tmp))
    w = PdfWriter()
    bases = {}
    for k, i in enumerate(indices):
        g = gabs_por_id[folhas[i]["gabarito_id"]]
        W, H = g["pagina"]["largura_mm"] * mm, g["pagina"]["altura_mm"] * mm
        pagina = w.add_blank_page(width=W, height=H)
        base = None
        bp = gab.caminho_base(g)
        if bp:
            if g["id"] not in bases:
                bases[g["id"]] = gab.pagina_base(bp)
            base = bases[g["id"]]
        camadas = [over.pages[k]]
        if base is not None:
            if g.get("camada_base", "acima") == "acima":
                camadas = [over.pages[k], base]
            else:
                camadas = [base, over.pages[k]]
        for cam in camadas:
            llx, lly = float(cam.mediabox.left), float(cam.mediabox.bottom)
            if llx or lly:
                pagina.merge_transformed_page(cam, Transformation().translate(-llx, -lly))
            else:
                pagina.merge_page(cam)
        pagina.compress_content_streams()
        f = folhas[i]
        w.add_outline_item(title=f"Folha {i + 1:02d}/{total:02d} — PLT {f['plt']} — {f['gabarito']}", page_number=k)
    w.add_metadata({"/Title": f"Pedido {item['pedido']} — {item.get('sku', '')}",
                    "/Creator": "Grafizza — Produção de Adesivos"})
    with open(destino, "wb") as fh:
        w.write(fh)
    tmp.unlink(missing_ok=True)
    return {"paginas": len(indices), "dpi_efetivo": round(geo["dpi"]) if geo else None}


def renderizar_png(pdf, pagina=0, largura_px=900, formato="PNG") -> bytes:
    """Renderiza uma página do PDF (somente para a prévia na tela). pdf: caminho ou bytes.
    formato "JPEG" é bem mais rápido para a prévia grande (zoom)."""
    import io
    import pypdfium2 as pdfium
    doc = pdfium.PdfDocument(pdf if isinstance(pdf, (bytes, bytearray)) else str(pdf))
    try:
        pg = doc[pagina]
        escala = largura_px / pg.get_width()
        img = pg.render(scale=escala).to_pil()
        buf = io.BytesIO()
        if formato == "JPEG":
            img.convert("RGB").save(buf, "JPEG", quality=90, optimize=False)
        else:
            img.save(buf, "PNG")
        return buf.getvalue()
    finally:
        doc.close()
