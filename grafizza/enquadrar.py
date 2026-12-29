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

Arte que já vem redonda (o cliente mandou o adesivo pronto, círculo encostando na borda da imagem):
no adesivo redondo, a arte é encaixada pelo círculo dela até cobrir o corte e a sangria (como "Arte cobre
até a sangria", mas medindo o círculo de verdade). A sangria é a própria borda da arte, sem filete branco.
"""
import math
import os
from functools import lru_cache

from PIL import Image, ImageFilter, ImageOps

TOLERANCIA = 48        # diferença de cor (0-255) para considerar "conteúdo"
TOLERANCIA_FINA = 18   # segunda tentativa, para arte redonda clarinha num fundo liso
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
    def mascara(tol):
        m = Image.new("L", (w, h))
        mp = m.load()
        for y in range(h):
            for x in range(w):
                p = px[x, y]
                mp[x, y] = 255 if max(abs(p[0] - cor[0]), abs(p[1] - cor[1]), abs(p[2] - cor[2])) > tol else 0
        return m.filter(ImageFilter.MedianFilter(3))

    dif = mascara(TOLERANCIA)
    bbox = dif.getbbox()
    uniforme_ok = uniforme >= 0.85
    if uniforme_ok and bbox and not _circulo(dif.load(), bbox, w, h):
        # arte clarinha perto da cor do fundo (ex.: xadrez rosa-claro num fundo cinza-claro): com a tolerância
        # normal só a parte escura entra e o enquadramento sai torto. Fundo bem liso? tenta com tolerância baixa.
        fina = mascara(TOLERANCIA_FINA)
        bfina = fina.getbbox()
        if bfina and _circulo(fina.load(), bfina, w, h):
            dif, bbox = fina, bfina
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
    circulo = _circulo(dpx, bbox, w, h) if uniforme >= 0.85 else None
    k = W / w                                        # pixels da original por pixel da análise
    return {
        "circular": bool(circulo),
        "circulo_px": [circulo[0] * k, circulo[1] * k, circulo[2] * k] if circulo else None,
        "cor": "#%02x%02x%02x" % cor,
        "fundo_uniforme": uniforme >= 0.85,
        "largura_px": W, "altura_px": H,
        "caixa_px": [bbox[0] * k, bbox[1] * k, bbox[2] * k, bbox[3] * k],
        "centro_px": [cx * k, cy * k],
        "raio_px": rmax * k,
    }


def _circulo(dpx, bbox, w, h):
    """A arte é um círculo pronto? (contorno do conteúdo é uma circunferência que ocupa a imagem)"""
    bw, bh = bbox[2] - bbox[0], bbox[3] - bbox[1]
    if abs(bw - bh) > 0.04 * max(bw, bh) or min(bw, bh) < 0.8 * min(w, h):
        return None
    cx, cy, r = (bbox[0] + bbox[2]) / 2, (bbox[1] + bbox[3]) / 2, (bw + bh) / 4
    # 1) a borda do círculo tem desenho em toda a volta (por setores: listras brancas não atrapalham)
    setores, bons = 72, 0
    for i in range(setores):
        achou = False
        for sub in range(12):
            a = 2 * math.pi * (i + sub / 12) / setores
            ca, sa = math.cos(a), math.sin(a)
            for f in (0.99, 0.97, 0.95, 0.93):
                x, y = int(cx + ca * r * f), int(cy + sa * r * f)
                if 0 <= x < w and 0 <= y < h and dpx[x, y]:
                    achou = True
                    break
            if achou:
                break
        bons += achou
    if bons < 0.95 * setores:
        return None
    # 2) quase nada de conteúdo fora do círculo (um quadrado, por exemplo, tem os cantos para fora)
    fora = 0
    for y in range(bbox[1], bbox[3]):
        for x in range(bbox[0], bbox[2]):
            if dpx[x, y] and math.hypot(x + 0.5 - cx, y + 0.5 - cy) > r * 1.05:
                fora += 1
    if fora > 0.01 * math.pi * r * r:
        return None
    return _ajustar_circulo(dpx, cx, cy, r, w, h)


def _ajustar_circulo(dpx, cx, cy, r, w, h):
    """Centro e raio exatos pela borda externa (mínimos quadrados nos pontos mais externos)."""
    pts = []
    for i in range(240):
        a = 2 * math.pi * i / 240
        ca, sa = math.cos(a), math.sin(a)
        d = r * 1.08
        while d > r * 0.85:
            x, y = cx + ca * d, cy + sa * d
            if 0 <= int(x) < w and 0 <= int(y) < h and dpx[int(x), int(y)]:
                pts.append((x, y, d))
                break
            d -= 0.25
    if len(pts) < 60:
        return cx, cy, r
    pts.sort(key=lambda p: -p[2])
    pts = pts[: len(pts) // 2]          # só os que bateram na borda (as listras claras dão pontos mais dentro)
    # círculo de Kasa: x² + y² + D x + E y + F = 0
    sxx = sxy = syy = sx = sy = sxz = syz = sz = 0.0
    n = len(pts)
    for x, y, _ in pts:
        z = x * x + y * y
        sxx += x * x; sxy += x * y; syy += y * y; sx += x; sy += y
        sxz += x * z; syz += y * z; sz += z
    m = [[sxx, sxy, sx], [sxy, syy, sy], [sx, sy, n]]
    b = [-sxz, -syz, -sz]
    try:
        D, E, F = _resolver3(m, b)
    except ZeroDivisionError:
        return cx, cy, r
    ncx, ncy = -D / 2, -E / 2
    nr = math.sqrt(max(ncx * ncx + ncy * ncy - F, 0))
    if abs(nr - r) > 0.08 * r or math.hypot(ncx - cx, ncy - cy) > 0.08 * r:
        return cx, cy, r
    return ncx, ncy, nr


def _resolver3(m, b):
    m = [row[:] + [v] for row, v in zip(m, b)]
    for c in range(3):
        piv = max(range(c, 3), key=lambda i: abs(m[i][c]))
        m[c], m[piv] = m[piv], m[c]
        if abs(m[c][c]) < 1e-12:
            raise ZeroDivisionError
        for i in range(3):
            if i != c:
                f = m[i][c] / m[c][c]
                m[i] = [a - f * bb for a, bb in zip(m[i], m[c])]
    return [m[i][3] / m[i][i] for i in range(3)]


def analisar(caminho) -> dict:
    caminho = str(caminho)
    return _analisar(caminho, os.path.getmtime(caminho), os.path.getsize(caminho))


def calcular(caminho, formato: str, corte_w_mm: float, corte_h_mm: float, margem_mm: float = MARGEM_MM,
             sangria_mm: float = 1.0) -> dict:
    """Escala (mm por pixel) e deslocamento (mm, do centro da imagem ao centro do adesivo) para o conteúdo
    caber inteiro dentro do corte. dx positivo = direita, dy positivo = para baixo."""
    a = analisar(caminho)
    if formato == "redondo" and a.get("circular"):
        # arte redonda pronta: o círculo da arte cobre o corte e a sangria
        cx, cy, r = a["circulo_px"]
        W, H = a["largura_px"], a["altura_px"]
        escala = (min(corte_w_mm, corte_h_mm) / 2 + sangria_mm) / r
        return {
            "escala_mm_px": escala, "largura_mm": W * escala, "altura_mm": H * escala,
            "dx_mm": (W / 2 - cx) * escala, "dy_mm": (H / 2 - cy) * escala,
            "cor": a["cor"], "fundo_uniforme": a["fundo_uniforme"], "dpi": 25.4 / escala, "redonda": True,
        }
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
