"""Enquadramento automático da arte no adesivo.

Regra (pedido do operador): nada importante (texto, logo, desenho) pode ficar fora do corte, e a sangria
sempre tem a cor de fundo da arte (a cor da borda, como no conta-gotas).

Como funciona:
1. Cor de fundo = mediana dos pixels da borda da imagem (transparente conta como branco).
2. Conteúdo = pixels que diferem do fundo (inclui o que estiver colado na borda).
3. O conteúdo é centralizado e ampliado/reduzido para caber inteiro dentro do corte com uma folga de
   segurança (no redondo, pela distância real ao centro do círculo).
4. O fundo do adesivo e a sangria são preenchidos com a cor de fundo.
Se a borda não for uniforme (foto, degradê), quase tudo vira conteúdo e a imagem inteira entra no corte.
"""
import math
import os
from functools import lru_cache

from PIL import Image, ImageFilter, ImageOps

TOLERANCIA = 48        # diferença de cor (0-255) para considerar "conteúdo"
LADO_ANALISE = 480     # a análise é feita numa cópia reduzida (a imagem impressa continua a original)
MARGEM_MM = 1.0        # folga entre o conteúdo e a linha de corte


def _rgb(im: Image.Image) -> Image.Image:
    im = ImageOps.exif_transpose(im)
    if im.mode in ("RGBA", "LA", "P"):
        im = im.convert("RGBA")
        fundo = Image.new("RGB", im.size, (255, 255, 255))
        fundo.paste(im, mask=im.split()[3])
        return fundo
    return im.convert("RGB")


@lru_cache(maxsize=256)
def _analisar(caminho: str, mtime: float, tamanho: int) -> dict:
    with Image.open(caminho) as im:
        im = _rgb(im)
    W, H = im.size                                   # já com a orientação EXIF aplicada
    peq = im.copy()
    peq.thumbnail((LADO_ANALISE, LADO_ANALISE), Image.BOX)
    w, h = peq.size
    px = peq.load()
    faixa = max(1, round(min(w, h) * 0.01))
    borda = [px[x, y] for x in range(w) for y in list(range(faixa)) + list(range(h - faixa, h))]
    borda += [px[x, y] for y in range(h) for x in list(range(faixa)) + list(range(w - faixa, w))]
    cor = tuple(sorted(p[c] for p in borda)[len(borda) // 2] for c in range(3))
    uniforme = sum(1 for p in borda if max(abs(p[c] - cor[c]) for c in range(3)) <= TOLERANCIA) / len(borda)

    # máscara do conteúdo (diferente do fundo); filtro de mediana tira pontinhos de compressão JPEG
    dif = Image.new("L", (w, h))
    dpx = dif.load()
    for y in range(h):
        for x in range(w):
            p = px[x, y]
            dpx[x, y] = 255 if max(abs(p[0] - cor[0]), abs(p[1] - cor[1]), abs(p[2] - cor[2])) > TOLERANCIA else 0
    dif = dif.filter(ImageFilter.MedianFilter(3))
    bbox = dif.getbbox()
    if not bbox:                                     # imagem lisa: usa a imagem inteira
        bbox = (0, 0, w, h)
    # pontos do contorno do conteúdo (para o redondo: maior distância ao centro do conteúdo)
    dpx = dif.load()
    cx, cy = (bbox[0] + bbox[2]) / 2, (bbox[1] + bbox[3]) / 2
    rmax = 0.0
    for y in range(bbox[1], bbox[3]):
        linha = [x for x in range(bbox[0], bbox[2]) if dpx[x, y]]
        if linha:
            for x in (linha[0], linha[-1] + 1):
                rmax = max(rmax, math.hypot(x - cx, (y + (0 if y < cy else 1)) - cy))
    if rmax == 0:
        rmax = math.hypot(bbox[2] - bbox[0], bbox[3] - bbox[1]) / 2
    k = W / w                                        # pixels da original por pixel da análise
    return {
        "cor": "#%02x%02x%02x" % cor,
        "fundo_uniforme": uniforme >= 0.85,
        "largura_px": W, "altura_px": H,
        "caixa_px": [bbox[0] * k, bbox[1] * k, bbox[2] * k, bbox[3] * k],
        "centro_px": [cx * k, cy * k],
        "raio_px": rmax * k,
    }


def analisar(caminho) -> dict:
    caminho = str(caminho)
    return _analisar(caminho, os.path.getmtime(caminho), os.path.getsize(caminho))


def calcular(caminho, formato: str, corte_w_mm: float, corte_h_mm: float, margem_mm: float = MARGEM_MM) -> dict:
    """Escala (mm por pixel) e deslocamento (mm, do centro da imagem ao centro do adesivo) para o conteúdo
    caber inteiro dentro do corte. dx positivo = direita, dy positivo = para baixo."""
    a = analisar(caminho)
    x0, y0, x1, y1 = a["caixa_px"]
    if formato == "redondo":
        raio_util = min(corte_w_mm, corte_h_mm) / 2 - margem_mm
        escala = raio_util / max(a["raio_px"], 1e-6)
    else:
        escala = min((corte_w_mm - 2 * margem_mm) / max(x1 - x0, 1e-6),
                     (corte_h_mm - 2 * margem_mm) / max(y1 - y0, 1e-6))
    W, H = a["largura_px"], a["altura_px"]
    ccx, ccy = a["centro_px"]
    return {
        "escala_mm_px": escala,
        "largura_mm": W * escala, "altura_mm": H * escala,
        "dx_mm": (W / 2 - ccx) * escala, "dy_mm": (H / 2 - ccy) * escala,
        "cor": a["cor"], "fundo_uniforme": a["fundo_uniforme"],
        "dpi": 25.4 / escala if escala else 0,
    }
