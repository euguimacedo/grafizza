"""Conferência do arquivo de corte (PLT) com o molde.

O PLT (HPGL) tem só o caminho da faca, em unidades da plotter (normalmente 40 por mm) e com a origem e a
orientação da plotter. Por isso a conferência compara a FORMA do layout, não as coordenadas absolutas:
- quantidade de contornos de adesivo, tamanho e formato (redondo/quadrado);
- distâncias entre os adesivos (aceita a folha deslocada, girada em 90°/180°/270° ou espelhada);
- contorno da mini legenda destacável, se o molde tiver.
"""
import math
import re

TOL_POSICAO_MM = 0.6
TOL_TAMANHO_MM = 0.8


def ler_hpgl(texto: str):
    """Lê comandos HPGL (IN, PU, PD, PA, PR...). Devolve lista de traçados [(x, y), ...] em unidades da plotter."""
    tracados, atual = [], []
    x = y = 0.0
    relativo = False
    caneta = False

    def fechar():
        nonlocal atual
        if len(atual) > 1:
            tracados.append(atual)
        atual = []

    for cmd in re.split(r"[;\n\r]+", texto):
        cmd = cmd.strip()
        if len(cmd) < 2:
            continue
        nome = cmd[:2].upper()
        nums = [float(n) for n in re.findall(r"-?\d+(?:\.\d+)?", cmd[2:])]
        pontos = list(zip(nums[0::2], nums[1::2]))
        if nome == "PU":
            caneta = False
        elif nome == "PD":
            caneta = True
        elif nome == "PA":
            relativo = False
        elif nome == "PR":
            relativo = True
        else:
            continue
        if not caneta:
            fechar()
        for px, py in pontos:
            x, y = (x + px, y + py) if relativo else (px, py)
            if caneta:
                if not atual:
                    atual = [(x, y)]
                atual.append((x, y)) if atual[-1] != (x, y) else None
            else:
                atual = [(x, y)]
        if caneta and not atual:
            atual = [(x, y)]
    fechar()
    return tracados


def ler_dmpl_gpgl(texto: str):
    """Formatos de outras plotters: DMPL/Roland (U x,y = sobe, D x,y = desce) e GPGL/Graphtec (M = move, D = desenha)."""
    tracados, atual = [], []
    for m in re.finditer(r"([UDMH])\s*(-?\d+(?:\.\d+)?(?:[\s,]+-?\d+(?:\.\d+)?)*)", texto.upper()):
        cmd = m.group(1)
        nums = [float(n) for n in re.findall(r"-?\d+(?:\.\d+)?", m.group(2))]
        pontos = list(zip(nums[0::2], nums[1::2]))
        if not pontos:
            continue
        if cmd in ("U", "M", "H"):
            if len(atual) > 1:
                tracados.append(atual)
            atual = [pontos[-1]]
        else:
            if not atual:
                atual = [pontos[0]]
            atual += pontos
    if len(atual) > 1:
        tracados.append(atual)
    return tracados


def ler_tracados(texto: str):
    """Lê o PLT em HPGL (o mais comum) e, se não achar traçados, tenta DMPL/GPGL."""
    # HPGL às vezes vem sem ';' entre os comandos (ex.: PU0,0PD10,10): separa pelos nomes dos comandos
    normal = re.sub(r"(?<![A-Z])(PU|PD|PA|PR|IN|SP|VS|FS|LT|CI)", r";\1", texto.upper())
    t = ler_hpgl(normal)
    if t:
        return t, "HPGL"
    t = ler_dmpl_gpgl(texto)
    return t, ("DMPL/GPGL" if t else "")


def _caixa(pontos):
    xs, ys = [p[0] for p in pontos], [p[1] for p in pontos]
    return min(xs), min(ys), max(xs), max(ys)


def _redondo(pontos, cx, cy):
    """Muitos pontos, todos à mesma distância do centro e espalhados na volta inteira -> círculo.
    (Um quadrado só tem pontos nos 4 cantos: também ficam à mesma distância do centro, mas em 4 direções.)"""
    if len(pontos) < 12:
        return False
    d = [math.hypot(px - cx, py - cy) for px, py in pontos]
    media = sum(d) / len(d)
    if not (media > 0 and (max(d) - min(d)) / media < 0.06):
        return False
    ang = sorted(math.atan2(py - cy, px - cx) for px, py in pontos)
    lacunas = [b - a for a, b in zip(ang, ang[1:])] + [ang[0] + 2 * math.pi - ang[-1]]
    return max(lacunas) < math.radians(40)


def _lados_retos(pontos, x0, y0, x1, y1):
    """Retângulo pelos lados retos (verticais e horizontais longos), ignorando as voltinhas do blade offset nos
    cantos, que passam alguns décimos de mm do canto. Devolve (x0, y0, x1, y1) ou None se não for retângulo."""
    lx, ly = x1 - x0, y1 - y0
    vert, hor = [], []
    for (ax, ay), (bx, by) in zip(pontos, pontos[1:]):
        if abs(ax - bx) <= 1 and abs(by - ay) > 0.3 * ly:
            vert.append((ax + bx) / 2)
        elif abs(ay - by) <= 1 and abs(bx - ax) > 0.3 * lx:
            hor.append((ay + by) / 2)
    if len(vert) < 2 or len(hor) < 2 or max(vert) - min(vert) < 0.3 * lx or max(hor) - min(hor) < 0.3 * ly:
        return None
    return min(vert), min(hor), max(vert), max(hor)


def formas(tracados, unid_por_mm):
    out = []
    for t in tracados:
        x0, y0, x1, y1 = _caixa(t)
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        redondo = _redondo(t, cx, cy)
        if not redondo:
            r = _lados_retos(t, x0, y0, x1, y1)
            if r:
                x0, y0, x1, y1 = r
                cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        w, h = (x1 - x0) / unid_por_mm, (y1 - y0) / unid_por_mm
        out.append({"cx": cx / unid_por_mm, "cy": cy / unid_por_mm, "w": w, "h": h, "redondo": redondo})
    return out


TRANSFORMACOES = [
    ("normal", lambda x, y: (x, y)), ("girada 90°", lambda x, y: (-y, x)), ("girada 180°", lambda x, y: (-x, -y)),
    ("girada 270°", lambda x, y: (y, -x)), ("espelhada", lambda x, y: (x, -y)), ("espelhada e girada 90°", lambda x, y: (y, x)),
    ("espelhada e girada 180°", lambda x, y: (-x, y)), ("espelhada e girada 270°", lambda x, y: (-y, -x)),
]


def _centralizar(pts):
    mx = sum(p[0] for p in pts) / len(pts)
    my = sum(p[1] for p in pts) / len(pts)
    return [(x - mx, y - my) for x, y in pts], (mx, my)


def _melhor_encaixe(molde_pts, plt_pts, extras=None):
    """Procura a orientação em que os centros do PLT caem sobre os do molde. Devolve (erro máx mm, nome, func, média).

    A grade de adesivos é simétrica: girada 90° e "girada 90° e espelhada" encaixam igualmente bem. Para desempatar,
    `extras` traz pontos que não são simétricos (o centro da mini legenda): [(ponto_no_molde, [pontos_candidatos_no_plt])]."""
    m, media_molde = _centralizar(molde_pts)
    p, media_plt = _centralizar(plt_pts)
    opcoes = []
    for nome, f in TRANSFORMACOES:
        tp = [f(x, y) for x, y in p]
        erro = max(min(math.hypot(mx - x, my - y) for x, y in tp) for mx, my in m)
        erro_extra = 0.0
        for (ax, ay), cands in (extras or []):
            alvo = (ax - media_molde[0], ay - media_molde[1])
            dist = [math.hypot(fx - alvo[0], fy - alvo[1])
                    for fx, fy in (f(cx - media_plt[0], cy - media_plt[1]) for cx, cy in cands)]
            erro_extra = max(erro_extra, min(dist) if dist else float("inf"))
        opcoes.append((round(erro, 2), erro_extra, nome, f))
    opcoes.sort(key=lambda o: (o[0], o[1]))
    erro, _, nome, f = opcoes[0]
    return erro, nome, f, media_plt


def conferir(texto_plt: str, molde: dict, nome_arquivo: str = "") -> dict:
    """Compara o PLT com o molde. Devolve {'ok': bool, 'itens': [(ok, frase), ...], 'resumo': str}."""
    itens = []
    tracados, formato_arq = ler_tracados(texto_plt)
    cw, ch = molde["corte_mm"]["largura"], molde["corte_mm"]["altura"]
    formato = molde["formato"]
    n_molde = len(molde["posicoes"])
    if not tracados:
        # não conseguir ler NÃO é o mesmo que "não confere": não trava a produção, só avisa
        return {"ok": None, "ilegivel": True,
                "itens": [(False, "Não consegui ler este PLT: o formato do arquivo é diferente do esperado. "
                                  "Isso não significa que ele esteja errado; envie o arquivo ao suporte para ajustar a leitura.")],
                "resumo": "Não consegui ler o PLT"}

    # escala: 40 unidades por mm é o padrão HPGL; tenta outras se o tamanho não bater
    escolha = None
    for unid in (40.0, 10.0, 20.0, 100.0, 1.0):
        fs = formas(tracados, unid)
        adesivos = [f for f in fs if abs(f["w"] - cw) <= TOL_TAMANHO_MM and abs(f["h"] - ch) <= TOL_TAMANHO_MM]
        if adesivos:
            escolha = (unid, fs, adesivos)
            break
    if not escolha:
        fs = formas(tracados, 40.0)
        tamanhos = sorted({round(min(f["w"], f["h"])) for f in fs if 10 <= min(f["w"], f["h"]) <= 100})
        return {"ok": False, "itens": [(False, f"Nenhum contorno de {cw:g} × {ch:g} mm no PLT. "
                                                f"Tamanhos encontrados: {', '.join(f'{t} mm' for t in tamanhos) or 'nenhum'}. "
                                                "Este PLT parece ser de outro molde.")],
                "resumo": "PLT de outro tamanho"}
    unid, fs, adesivos = escolha
    redondos = sum(1 for a in adesivos if a["redondo"])
    formato_plt = "redondo" if redondos > len(adesivos) / 2 else "quadrado"

    itens.append((formato_plt == formato, f"Formato: {formato_plt} (molde: {formato})"))
    itens.append((len(adesivos) == n_molde, f"Adesivos: {len(adesivos)} contornos no PLT (molde: {n_molde})"))
    tam = sum((a["w"] + a["h"]) / 2 for a in adesivos) / len(adesivos)
    itens.append((abs(tam - cw) <= 0.5, f"Tamanho do corte: {tam:.1f} mm (molde: {cw:g} mm)".replace(".", ",")))

    legs = [(nome, l) for nome, l in (("", molde.get("legenda")), (" de cima", molde.get("legenda_topo")))
            if l and l.get("destacavel")]
    extras = []
    cands_por_leg = []
    for _, lg in legs:
        longo, curto = max(lg["largura"], lg["altura"]), min(lg["largura"], lg["altura"])
        cands_leg = [x for x in fs if abs(max(x["w"], x["h"]) - longo) <= 1.0 and abs(min(x["w"], x["h"]) - curto) <= 1.0]
        cands_por_leg.append(cands_leg)
        if cands_leg:
            extras.append(((lg["x"], lg["y"]), [(c["cx"], c["cy"]) for c in cands_leg]))
    erro, orient, f, media_plt = _melhor_encaixe([(p["x"], p["y"]) for p in molde["posicoes"]],
                                                 [(a["cx"], a["cy"]) for a in adesivos], extras)
    if len(adesivos) == n_molde:
        itens.append((erro <= TOL_POSICAO_MM,
                      f"Posições: conferem (diferença máxima {erro:.2f} mm, folha {orient} na plotter)".replace(".", ",")
                      if erro <= TOL_POSICAO_MM else
                      f"Posições NÃO conferem: diferença de até {erro:.1f} mm. O espaçamento do PLT é diferente do molde.".replace(".", ",")))

    for (nome, lg), cands in zip(legs, cands_por_leg):
        ok_leg = False
        if cands and f is not None:
            mx = sum(p["x"] for p in molde["posicoes"]) / n_molde
            my = sum(p["y"] for p in molde["posicoes"]) / n_molde
            alvo = (lg["x"] - mx, lg["y"] - my)
            for c in cands:
                tx, ty = f(c["cx"] - media_plt[0], c["cy"] - media_plt[1])
                if math.hypot(tx - alvo[0], ty - alvo[1]) <= 1.0:
                    ok_leg = True
        itens.append((ok_leg, f"Contorno da mini legenda{nome}: confere" if ok_leg else
                      f"Contorno da mini legenda{nome}: não encontrado no lugar esperado"))

    plt_nome = (molde.get("plt") or "").strip().lower()
    if nome_arquivo and plt_nome and nome_arquivo.strip().lower() != plt_nome:
        itens.append((False, f"Nome do arquivo: '{nome_arquivo}', mas o molde diz '{molde.get('plt')}'. "
                             "Confira qual arquivo vai no U Disk."))
    ok = all(i[0] for i in itens)
    return {"ok": ok, "itens": itens, "unidades_por_mm": unid,
            "resumo": "PLT confere com o molde" if ok else "PLT NÃO confere com o molde"}
