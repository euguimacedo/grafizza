"""Cadastro de molde a partir de UM PDF exportado do Corel (marcas + contornos de corte).

- Encontra os contornos dos adesivos (mesmo tamanho, redondos ou quadrados) e calcula os centros exatos (mm).
- Gera o PDF-base: o mesmo PDF sem esses contornos (ficam só as marcas e o que mais deve ser impresso).
- Sugere a faixa da legenda no espaço livre da margem (embaixo, ou em cima se não couber).
As coordenadas saem com origem no canto superior esquerdo (y para baixo), como no Corel.
"""
import ctypes
import math
from collections import defaultdict

import pypdfium2 as pdfium
import pypdfium2.raw as raw

PT_MM = 25.4 / 72


def _redondo(obj) -> bool:
    """Círculo/elipse: só curvas. Quadrado de cantos arredondados também tem curvas (nos cantos), mas tem LADOS
    RETOS compridos: esse continua sendo quadrado."""
    n = raw.FPDFPath_CountSegments(obj.raw)
    if n <= 0:
        return False
    pts, tipos = [], []
    for i in range(n):
        seg = raw.FPDFPath_GetPathSegment(obj.raw, i)
        x, y = ctypes.c_float(), ctypes.c_float()
        raw.FPDFPathSegment_GetPoint(seg, ctypes.byref(x), ctypes.byref(y))
        pts.append((x.value, y.value))
        tipos.append(raw.FPDFPathSegment_GetType(seg))
    if raw.FPDF_SEGMENT_BEZIERTO not in tipos:
        return False
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    lado = max(max(xs) - min(xs), max(ys) - min(ys)) or 1
    reto = 0.0
    for i in range(1, n):
        if tipos[i] == raw.FPDF_SEGMENT_LINETO:
            reto += math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1])
    return reto < 0.5 * lado          # lados retos somando menos que meio lado: é redondo


def _segmentos(obj):
    n = raw.FPDFPath_CountSegments(obj.raw)
    return {raw.FPDFPathSegment_GetType(raw.FPDFPath_GetPathSegment(obj.raw, i)) for i in range(max(n, 0))}


def _contorno(obj):
    """Largura da linha (pt) se o objeto tem contorno; 0 se é só preenchimento."""
    modo, contorno = ctypes.c_int(), ctypes.c_int()
    raw.FPDFPath_GetDrawMode(obj.raw, ctypes.byref(modo), ctypes.byref(contorno))
    if not contorno.value:
        return 0.0
    w = ctypes.c_float()
    raw.FPDFPageObj_GetStrokeWidth(obj.raw, ctypes.byref(w))
    return float(w.value)


def _caixa_geometrica(obj):
    """Caixa do desenho pelos pontos do caminho (sem a espessura da linha), já na posição da página (pt)."""
    n = raw.FPDFPath_CountSegments(obj.raw)
    if n <= 0:
        return None
    a, b, c, d, e, f = obj.get_matrix().get()
    xs, ys = [], []
    for i in range(n):
        seg = raw.FPDFPath_GetPathSegment(obj.raw, i)
        x, y = ctypes.c_float(), ctypes.c_float()
        if raw.FPDFPathSegment_GetPoint(seg, ctypes.byref(x), ctypes.byref(y)):
            xs.append(a * x.value + c * y.value + e)
            ys.append(b * x.value + d * y.value + f)
    if not xs:
        return None
    # objetos dentro de grupos (XObject) têm ainda a matriz do grupo: usa o centro da caixa do pdfium
    return min(xs), min(ys), max(xs), max(ys)


def _traco(obj):
    """(cor do contorno RGB, tem preenchimento?) de um caminho; cor None se não tem contorno."""
    modo, contorno = ctypes.c_int(), ctypes.c_int()
    raw.FPDFPath_GetDrawMode(obj.raw, ctypes.byref(modo), ctypes.byref(contorno))
    cor = None
    if contorno.value:
        r, g, b, a = (ctypes.c_uint() for _ in range(4))
        if raw.FPDFPageObj_GetStrokeColor(obj.raw, ctypes.byref(r), ctypes.byref(g), ctypes.byref(b), ctypes.byref(a)):
            cor = (r.value, g.value, b.value)
    return cor, modo.value != 0


def _objetos(pagina, H):
    """Todos os caminhos (vetores) da página com caixa em mm (origem superior esquerda)."""
    out = []
    for obj in pagina.get_objects(max_depth=8):
        if obj.type != raw.FPDF_PAGEOBJ_PATH:
            continue
        l, b, r, t = obj.get_bounds()                    # inclui a espessura da linha
        geo = _caixa_geometrica(obj)
        if geo and obj.level == 0:
            gl, gb, gr, gt = geo
            w, h = (gr - gl) * PT_MM, (gt - gb) * PT_MM
        else:                                           # aproximação: desconta a linha dos dois lados
            k = 2 * _contorno(obj)
            w, h = (r - l - k) * PT_MM, (t - b - k) * PT_MM
        cor, preenchido = _traco(obj)
        out.append({
            "obj": obj, "nivel": obj.level, "cor": cor, "preenchido": preenchido,
            "x0": l * PT_MM, "x1": r * PT_MM, "y0": H - t * PT_MM, "y1": H - b * PT_MM,
            "cx": (l + r) / 2 * PT_MM, "cy": H - (b + t) / 2 * PT_MM, "w": w, "h": h,
            "curvo": _redondo(obj),
        })
    return out


def _ordenar(pos):
    """Linhas de cima para baixo e, em cada linha, da esquerda para a direita (tolerância de 1 mm)."""
    pos = sorted(pos, key=lambda p: (p["y"], p["x"]))
    linhas = []
    for p in pos:
        if linhas and abs(linhas[-1][0]["y"] - p["y"]) <= 1.0:
            linhas[-1].append(p)
        else:
            linhas.append([p])
    saida = []
    for ln in linhas:
        saida += sorted(ln, key=lambda p: p["x"])
    return [{"n": i + 1, "x": round(p["x"], 3), "y": round(p["y"], 3)} for i, p in enumerate(saida)]


def ler(caminho, sangria_mm=1.0) -> dict:
    doc = pdfium.PdfDocument(str(caminho))
    try:
        pg = doc[0]
        rot = pg.get_rotation()
        W, H = pg.get_width() * PT_MM, pg.get_height() * PT_MM
        objs = _objetos(pg, H)
    finally:
        doc.close()
    if rot % 180:
        W, H = H, W
    # candidatos: formas "quadradas" (largura ≈ altura) entre 15 e 95 mm
    grupos = defaultdict(list)
    for o in objs:
        if 15 <= o["w"] <= 95 and abs(o["w"] - o["h"]) <= 0.6:
            chave = ("redondo" if o["curvo"] else "quadrado", round(o["w"] * 2) / 2)  # agrupa de 0,5 em 0,5 mm
            grupos[chave].append(o)
    if not grupos:
        raise ValueError("Não encontrei contornos de adesivo no PDF. Exporte do Corel com os contornos de corte visíveis.")
    (formato, _), membros = max(grupos.items(), key=lambda kv: len(kv[1]))
    # tira duplicados (mesmo centro: contorno + preenchimento, por exemplo)
    unicos = []
    for o in membros:
        if not any(abs(o["cx"] - u["cx"]) < 0.2 and abs(o["cy"] - u["cy"]) < 0.2 for u in unicos):
            unicos.append(o)
    tamanho = round(sum(o["w"] for o in unicos) / len(unicos), 2)
    if abs(tamanho - round(tamanho)) <= 0.15:
        tamanho = float(round(tamanho))
    posicoes = _ordenar([{"x": o["cx"], "y": o["cy"]} for o in unicos])

    ids_contorno = {id(o["obj"]) for o in membros}
    outros = [o for o in objs if id(o["obj"]) not in ids_contorno]
    contorno_leg, contorno_topo = _contornos_legenda(outros, posicoes, tamanho, sangria_mm)
    legenda_topo = None
    if contorno_leg:
        legenda = _legenda_do_contorno(contorno_leg)
        if contorno_topo is not None:            # segunda mini legenda (em cima): identifica o pedido de cima
            legenda_topo = _legenda_do_contorno(contorno_topo)
        outros = [x for x in outros if x is not contorno_leg and x is not contorno_topo]
    else:
        legenda = _sugerir_legenda(W, H, posicoes, tamanho, sangria_mm, outros)
    dentro_de_grupo = any(o["nivel"] > 0 for o in membros)
    # cor dos contornos de corte (a mais comum entre os adesivos) e borda de descarte (retângulo em volta de tudo)
    cores = [o["cor"] for o in membros if o["cor"] is not None]
    cor_corte = max(set(cores), key=cores.count) if cores else None
    x0 = min(p["x"] for p in posicoes) - tamanho / 2
    x1 = max(p["x"] for p in posicoes) + tamanho / 2
    y0 = min(p["y"] for p in posicoes) - tamanho / 2
    y1 = max(p["y"] for p in posicoes) + tamanho / 2
    borda = any(not o["preenchido"] and o["cor"] is not None and
                o["x0"] <= x0 and o["x1"] >= x1 and o["y0"] <= y0 and o["y1"] >= y1 for o in outros)
    return {
        "pagina": {"largura_mm": round(W, 2), "altura_mm": round(H, 2)},
        "rotacao": rot,
        "formato": formato, "tamanho_mm": tamanho, "posicoes": posicoes,
        "legenda": legenda, "legenda_do_corel": bool(contorno_leg), "legenda_topo": legenda_topo,
        "outros_objetos": len(outros),
        "cor_corte": cor_corte, "borda_descarte": borda,
        "contornos_em_grupo": dentro_de_grupo,
    }


def _legenda_do_contorno(o) -> dict:
    vertical = o["h"] > o["w"]
    return {"x": round(o["cx"], 2), "y": round(o["cy"], 2),
            "largura": round(o["h"] if vertical else o["w"], 2), "altura": round(o["w"] if vertical else o["h"], 2),
            "fonte_pt": 7, "rotacao": 90 if vertical else 0, "destacavel": True}


def _contornos_legenda(outros, posicoes, tamanho, sangria):
    """A mini legenda de baixo e, se houver, a de cima (mesmo tamanho, do outro lado da folha).
    Uma só: é a "legenda", esteja onde estiver (como sempre foi)."""
    principal = _contorno_legenda(outros, posicoes, tamanho, sangria)
    if principal is None:
        return None, None
    resto = [o for o in outros if o is not principal]
    outra = _contorno_legenda(resto, posicoes, tamanho, sangria)
    if outra is None or abs(outra["w"] - principal["w"]) > 2 or abs(outra["h"] - principal["h"]) > 2:
        return principal, None
    baixo, cima = sorted((principal, outra), key=lambda o: -o["cy"])      # y cresce para baixo
    return baixo, cima


def _contorno_legenda(outros, posicoes, tamanho, sangria):
    """Contorno de corte da mini legenda desenhado no Corel: retângulo comprido (3 a 25 mm de altura, pelo menos
    3× mais comprido que alto), fora da área dos adesivos. Se houver mais de um, usa o maior."""
    meia = tamanho / 2 + sangria
    cands = []
    for o in outros:
        curto, longo = sorted((o["w"], o["h"]))           # retângulo comprido, de canto reto ou arredondado
        if not (3 <= curto <= 25 and longo >= 3 * curto and longo >= 20):
            continue
        invade = any(o["x0"] < p["x"] + meia and o["x1"] > p["x"] - meia and o["y0"] < p["y"] + meia and o["y1"] > p["y"] - meia
                     for p in posicoes)
        if not invade:
            cands.append(o)
    return max(cands, key=lambda o: o["w"] * o["h"]) if cands else None


def _sugerir_legenda(W, H, posicoes, tamanho, sangria, outros):
    """Faixa livre abaixo (ou acima) dos adesivos, longe das marcas e de outros desenhos."""
    meia = tamanho / 2 + sangria
    topo = min(p["y"] for p in posicoes) - meia
    base = max(p["y"] for p in posicoes) + meia
    for y0, y1, embaixo in ((base + 0.8, H - 1.5, True), (1.5, topo - 0.8, False)):
        alt_livre = y1 - y0
        if alt_livre < 3.0:
            continue
        altura = min(5.0, alt_livre - 0.4)
        cy = (y1 - altura / 2 - 0.5) if embaixo else (y0 + altura / 2 + 0.5)   # junto da borda da folha
        largura = min(200.0, W - 50)
        while largura >= 60:
            x0, x1 = W / 2 - largura / 2, W / 2 + largura / 2
            bate = any(o["x0"] < x1 and o["x1"] > x0 and o["y0"] < cy + altura / 2 and o["y1"] > cy - altura / 2
                       for o in outros)
            if not bate:
                return {"x": round(W / 2, 2), "y": round(cy, 2), "largura": round(largura, 1), "altura": round(altura, 1),
                        "fonte_pt": 7, "rotacao": 0, "destacavel": False}
            largura -= 10
    return None


def gerar_base(caminho_ref, destino) -> dict:
    """Salva o PDF-base: a referência sem os contornos dos adesivos (só marcas e o resto)."""
    info = ler(caminho_ref)
    doc = pdfium.PdfDocument(str(caminho_ref))
    try:
        pg = doc[0]
        H = pg.get_height() * PT_MM
        removidos = 0
        alvo = info["tamanho_mm"]
        lg = info["legenda"] if info.get("legenda_do_corel") else None
        lg2 = info.get("legenda_topo")
        cor_corte = tuple(info["cor_corte"]) if info.get("cor_corte") else None
        outros_cortes = 0
        for o in _objetos(pg, H):
            if o["nivel"] != 0:
                continue
            forma_ok = ("redondo" if o["curvo"] else "quadrado") == info["formato"]
            if forma_ok and abs(o["w"] - alvo) <= 0.6 and abs(o["h"] - alvo) <= 0.6:
                pg.remove_obj(o["obj"])
                removidos += 1
            elif any(l and abs(o["cx"] - l["x"]) < 0.3 and abs(o["cy"] - l["y"]) < 0.3 for l in (lg, lg2)) \
                    and not o["preenchido"]:
                pg.remove_obj(o["obj"])                    # contorno da legenda (é corte, não impressão)
            elif cor_corte and o["cor"] == cor_corte and not o["preenchido"]:
                pg.remove_obj(o["obj"])                    # qualquer outro corte (ex.: borda de descarte)
                outros_cortes += 1
        pg.gen_content()
        doc.save(str(destino))
    finally:
        doc.close()
    return {"removidos": removidos, "esperados": len(info["posicoes"]), "outros_cortes": outros_cortes}
