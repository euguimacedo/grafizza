"""Geração dos PDFs de impressão (vetorial; imagens embutidas sem reamostragem).

- JPEG: o fluxo original do arquivo é embutido como está (DCTDecode, sem recompressão).
- PNG: pixels originais com compressão Flate (sem perda); transparência preservada (SMask).
- Nenhuma folha é rasterizada. Cada imagem é embutida uma única vez por PDF e reutilizada nas posições.
- O PDF-base do gabarito (marcas de registro do CameraCut) é mesclado como vetor, sem alteração.
"""
from pathlib import Path

from pypdf import PdfReader, PdfWriter, Transformation
from reportlab import rl_config
from reportlab.lib.colors import HexColor
from reportlab.lib.units import mm
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen import canvas as rl_canvas

from . import artes
from . import gabaritos as gab

FONTE_LEGENDA = "Helvetica-Bold"
rl_config.useA85 = 0  # fluxos binários (sem ASCII85, que só aumenta o arquivo)


def fmt_int(n) -> str:
    return f"{int(n):,}".replace(",", ".")


def fmt_mm(v) -> str:
    return f"{v:g}".replace(".", ",")


def texto_legenda(item, g, folha, total) -> str:
    w, h = g["corte_mm"]["largura"], g["corte_mm"]["altura"]
    larg = max(2, len(str(total)))
    # Ex.: PEDIDO 2612150BXN198N | 4×4 cm | QUADRADO | 1.000 un. pedidas | FOLHA 01/15
    txt = (f"PEDIDO {item['pedido']} | {fmt_mm(w / 10)}×{fmt_mm(h / 10)} cm | {g['formato'].upper()} | "
           f"{fmt_int(item.get('unidades') or 0)} un. pedidas | FOLHA {folha:0{larg}d}/{total:0{larg}d}")
    if g.get("status") == "demonstracao":
        txt = "DEMO | " + txt
    return txt


PADRAO_AJUSTE = {"modo": "preparada", "encaixe": "cobrir", "zoom": 1.0, "dx": 0.0, "dy": 0.0}


def ajuste_padrao(item) -> dict:
    """Ajuste da arte no adesivo.

    Padrão (sem o operador mexer): a arte é ampliada/reduzida para cobrir o adesivo inteiro até o fim da
    sangria (corte + 1 mm por lado), centralizada, sem esticar. A própria borda da arte vira a sangria.
    Só vale o que foi salvo no editor ("editado": True); a cor da borda fica guardada para o modo "cor".
    modo: "preparada" (arte até a sangria) | "cor" (arte no corte + sangria de cor lisa)
    encaixe: "cobrir" (preenche, corta o excesso) | "conter" (arte inteira visível)
    dx/dy: mm, positivo = direita/baixo."""
    salvo = dict(item.get("ajuste") or {})
    a = dict(PADRAO_AJUSTE)
    if salvo.get("editado"):
        a.update(salvo)
    a["cor"] = salvo.get("cor") or "#ffffff"
    return a


def _caminho_forma(c, formato, cx, cy, w, h):
    p = c.beginPath()
    if formato == "redondo":
        p.circle(cx, cy, w / 2)
    else:
        p.rect(cx - w / 2, cy - h / 2, w, h)
    return p


def geometria_arte(g, ajuste, info):
    """Calcula caixa da arte (mm) e DPI efetivo, preservando a proporção."""
    cw, ch, s = g["corte_mm"]["largura"], g["corte_mm"]["altura"], g["sangria_mm"]
    if ajuste["modo"] == "preparada":
        bw, bh = cw + 2 * s, ch + 2 * s
    else:
        bw, bh = cw, ch
    iw, ih = info["largura_px"], info["altura_px"]
    enc = ajuste.get("encaixe") or ("cobrir" if ajuste["modo"] == "preparada" else "conter")
    esc = (max if enc == "cobrir" else min)(bw / iw, bh / ih)
    z = float(ajuste.get("zoom") or 1.0)
    dw, dh = iw * esc * z, ih * esc * z
    dpi = iw / (dw / 25.4) if dw else 0
    return {"largura_mm": dw, "altura_mm": dh, "dpi": dpi, "caixa": (bw, bh)}


def desenhar_adesivo(c, g, cx, cy, caminho_img, info, ajuste):
    """Desenha um adesivo centrado em (cx, cy) em pontos PDF."""
    cw, ch, s = g["corte_mm"]["largura"] * mm, g["corte_mm"]["altura"] * mm, g["sangria_mm"] * mm
    formato = g["formato"]
    geo = geometria_arte(g, ajuste, info)
    c.saveState()
    if ajuste["modo"] == "cor":
        # fundo uniforme até a sangria, sem contorno
        c.setFillColor(HexColor(ajuste.get("cor") or "#ffffff"))
        c.drawPath(_caminho_forma(c, formato, cx, cy, cw + 2 * s, ch + 2 * s), stroke=0, fill=1)
        clip = _caminho_forma(c, formato, cx, cy, cw, ch)
    else:
        clip = _caminho_forma(c, formato, cx, cy, cw + 2 * s, ch + 2 * s)
    c.clipPath(clip, stroke=0, fill=0)
    dw, dh = geo["largura_mm"] * mm, geo["altura_mm"] * mm
    ax = cx + float(ajuste.get("dx") or 0) * mm
    ay = cy - float(ajuste.get("dy") or 0) * mm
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


def desenhar_legenda(c, g, texto):
    lg = g.get("legenda")
    if not lg:
        return
    x, y = gab.para_pdf(g, lg["x"], lg["y"])
    margem = 1.5 if lg.get("destacavel") else 0.5
    disp = (lg["largura"] - 2 * margem) * mm
    tam = float(lg.get("fonte_pt") or 7)
    larg = stringWidth(texto, FONTE_LEGENDA, tam)
    if larg > disp:
        tam = tam * disp / larg
    tam = min(tam, (lg["altura"] - 2 * margem * 0.5) * mm * 0.8)
    c.saveState()
    c.translate(x, y)
    c.rotate(lg.get("rotacao", 0))
    c.setFillColorRGB(0, 0, 0)
    c.setFont(FONTE_LEGENDA, tam)
    c.drawCentredString(0, -tam * 0.35, texto)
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


def gerar_pdf_item(item, plano, gabs_por_id, destino, apenas_paginas=None) -> dict:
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
        desenhar_legenda(c, g, texto_legenda(item, g, i + 1, total))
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


def renderizar_png(pdf, pagina=0, largura_px=900) -> bytes:
    """Renderiza uma página do PDF (somente para a prévia na tela)."""
    import io
    import pypdfium2 as pdfium
    doc = pdfium.PdfDocument(str(pdf))
    try:
        pg = doc[pagina]
        escala = largura_px / pg.get_width()
        img = pg.render(scale=escala).to_pil()
        buf = io.BytesIO()
        img.save(buf, "PNG")
        return buf.getvalue()
    finally:
        doc.close()
