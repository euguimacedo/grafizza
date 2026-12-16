"""Ferramentas de teste para inspecionar os PDFs gerados."""
from pypdf import PdfReader
from pypdf.generic import ContentStream

MM = 72 / 25.4


def _mult(a, b):
    return [a[0] * b[0] + a[1] * b[2], a[0] * b[1] + a[1] * b[3],
            a[2] * b[0] + a[3] * b[2], a[2] * b[1] + a[3] * b[3],
            a[4] * b[0] + a[5] * b[2] + b[4], a[4] * b[1] + a[5] * b[3] + b[5]]


def operacoes(page):
    return ContentStream(page.get_contents(), page.pdf).operations


def colocacoes_imagens(page):
    """Lista (nome_xobject, centro_x_mm, centro_y_mm, largura_mm, altura_mm) de cada imagem desenhada."""
    ctm, pilha, out = [1, 0, 0, 1, 0, 0], [], []
    xobj = page["/Resources"].get("/XObject", {})
    for operands, op in operacoes(page):
        if op == b"q":
            pilha.append(ctm)
        elif op == b"Q":
            ctm = pilha.pop()
        elif op == b"cm":
            ctm = _mult([float(x) for x in operands], ctm)
        elif op == b"Do":
            nome = operands[0]
            obj = xobj[nome].get_object()
            if obj.get("/Subtype") == "/Image":
                cx = ctm[4] + (ctm[0] + ctm[2]) / 2
                cy = ctm[5] + (ctm[1] + ctm[3]) / 2
                w = (ctm[0] ** 2 + ctm[1] ** 2) ** 0.5
                h = (ctm[2] ** 2 + ctm[3] ** 2) ** 0.5
                out.append((str(nome), round(cx / MM, 3), round(cy / MM, 3), round(w / MM, 3), round(h / MM, 3)))
    return out


def estrutura_sem_texto(page):
    """Sequência de operações, ignorando o texto da legenda e os nomes das imagens."""
    out = []
    for operands, op in operacoes(page):
        if op in (b"Tj", b"TJ", b"Do", b"rg", b"RG", b"k", b"K", b"sc", b"scn", b"SC", b"SCN", b"g", b"G"):  # texto, imagem e cor variam por pedido
            out.append((op, None))
        else:
            out.append((op, tuple(str(o) for o in operands)))
    return out


def imagens_xobject(pdf_path):
    r = PdfReader(str(pdf_path))
    vistos = {}
    for p in r.pages:
        for nome, ref in p["/Resources"].get("/XObject", {}).items():
            o = ref.get_object()
            if o.get("/Subtype") == "/Image":
                vistos[ref.idnum if hasattr(ref, "idnum") else nome] = o
    return list(vistos.values())


def tamanho_pagina_mm(page):
    return round(float(page.mediabox.width) / MM, 3), round(float(page.mediabox.height) / MM, 3)


def renderizar(pdf_path, pagina=0, px_por_mm=10):
    import pypdfium2 as pdfium
    doc = pdfium.PdfDocument(str(pdf_path))
    img = doc[pagina].render(scale=px_por_mm / MM).to_pil().convert("RGB")
    doc.close()
    return img


def filtro(img):
    f = img.get("/Filter")
    return [str(x) for x in f] if isinstance(f, list) or hasattr(f, "__iter__") and not isinstance(f, str) else [str(f)]
