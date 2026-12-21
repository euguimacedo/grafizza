"""Gabaritos: layout físico validado (PDF-base com marcas + posições em mm + PLT do U Disk).

O gabarito é a fonte de verdade. O programa nunca recalcula grade, margens ou centros:
as artes entram exatamente nos centros cadastrados.
"""
import datetime as _dt
import math
import re
import shutil
import uuid
from pathlib import Path

from reportlab.lib.units import mm
from reportlab.pdfgen import canvas as rl_canvas

from . import config, store

STATUS = ("demonstracao", "em_validacao", "validado")
ORIGENS = ("superior_esquerdo", "inferior_esquerdo")
ID_DEMO = "demo-sra3-4x4-quadrado-70"


def _pasta(gid) -> Path:
    return config.sub("gabaritos") / gid


def slug(txt: str) -> str:
    import unicodedata
    t = unicodedata.normalize("NFKD", str(txt)).encode("ascii", "ignore").decode()
    t = re.sub(r"[^A-Za-z0-9]+", "-", t).strip("-")
    return t or "x"


def nome_padrao(nome: str) -> str:
    """O nome começa pelo tamanho do molde e termina com o papel: "SRA3 3×3 redondo 117 (folha cheia)"
    vira "3×3 redondo 117 (folha cheia) SRA3"."""
    n = str(nome or "").strip()
    m = re.match(r"^(DEMO\s+)?SRA3\s+(.+)$", n)
    return f"{m.group(1) or ''}{m.group(2)} SRA3" if m else n


def _ajustar_nome(p, g):
    """Moldes já cadastrados: nome no padrão novo e PLT sempre com ".plt"."""
    novo = nome_padrao(g.get("nome"))
    plt = str(g.get("plt") or "").strip()
    plt_novo = plt.rstrip(".") + ".plt" if plt and not plt.lower().endswith(".plt") else plt
    if g and (novo != g.get("nome") or plt_novo != g.get("plt")):
        g["nome"], g["plt"] = novo, plt_novo
        store.gravar_json(p, g)
    return g


FORMATO_ORDEM = {"redondo": 0, "quadrado": 1}


def ordem_lista(g):
    """3×3 redondo, 3×3 quadrado, 4×4 redondo, 4×4 quadrado... (folha cheia antes da parcial; exemplo no fim)."""
    c = g.get("corte_mm") or {}
    return (g.get("status") == "demonstracao", float(c.get("largura") or 0), float(c.get("altura") or 0),
            FORMATO_ORDEM.get(g.get("formato"), 9), g.get("tipo", "cheia") != "cheia", -capacidade(g),
            str(g.get("nome") or "").lower())


def historico_status(g) -> list:
    """Quando o molde foi cadastrado e cada mudança de status (moldes antigos: montado com o que se sabe)."""
    h = list(g.get("historico_status") or [])
    if not h:
        if g.get("criado"):
            h.append({"status": "em_validacao" if g.get("status") != "demonstracao" else "demonstracao", "em": g["criado"]})
        if g.get("validado_em"):
            h.append({"status": "validado", "em": g["validado_em"]})
    return h


def registrar_status(novo: dict, antigo: dict = None) -> dict:
    """Guarda no molde a data e a hora de cada mudança de status (em teste -> validado...)."""
    agora = _dt.datetime.now().isoformat(timespec="seconds")
    h = historico_status(antigo) if antigo else []
    if not h:
        h = [{"status": novo.get("status") or "em_validacao", "em": (antigo or {}).get("criado") or agora}]
    elif h[-1]["status"] != novo.get("status"):
        h.append({"status": novo.get("status"), "em": agora})
    novo["historico_status"] = h
    if antigo and antigo.get("criado"):
        novo["criado"] = antigo["criado"]
    return novo


def listar() -> list:
    out = []
    for p in sorted(config.sub("gabaritos").glob("*/gabarito.json")):
        g = store.ler_json(p)
        if g:
            out.append(_ajustar_nome(p, g))
    return sorted(out, key=ordem_lista)


def carregar(gid):
    p = _pasta(gid) / "gabarito.json"
    g = store.ler_json(p)
    return _ajustar_nome(p, g) if g else g


def caminho_base(g):
    if not g.get("base_pdf"):
        return None
    p = _pasta(g["id"]) / g["base_pdf"]
    return p if p.exists() else None


def capacidade(g) -> int:
    return len(g.get("posicoes") or [])


def normalizar(g: dict) -> dict:
    g = dict(g)
    g.setdefault("id", uuid.uuid4().hex[:10])
    g.setdefault("status", "em_validacao")
    g.setdefault("tipo", "cheia")
    g.setdefault("origem", "superior_esquerdo")
    g.setdefault("sangria_mm", 1.0)
    g.setdefault("camada_base", "acima")
    g.setdefault("legenda", None)
    g.setdefault("observacoes", "")
    plt = str(g.get("plt") or "").strip()
    if plt and not plt.lower().endswith(".plt"):          # nome copiado da pasta sem a extensão
        plt = plt.rstrip(".") + ".plt"
    g["plt"] = plt
    pg = g.setdefault("pagina", {})
    pg["largura_mm"] = float(pg.get("largura_mm") or 320)
    pg["altura_mm"] = float(pg.get("altura_mm") or 450)
    pg["orientacao"] = "retrato" if pg["altura_mm"] >= pg["largura_mm"] else "paisagem"
    c = g.setdefault("corte_mm", {})
    c["largura"] = float(c.get("largura") or 40)
    c["altura"] = float(c.get("altura") or c["largura"])
    if g.get("formato") == "redondo":
        c["altura"] = c["largura"]
    g["sangria_mm"] = float(g["sangria_mm"])
    pos = []
    for i, p in enumerate(g.get("posicoes") or [], start=1):
        pos.append({"n": int(p.get("n") or i), "x": float(p["x"]), "y": float(p["y"])})
    g["posicoes"] = pos
    for chave in ("legenda", "legenda_topo"):
        if g.get(chave):
            lg = g[chave]
            g[chave] = {
                "x": float(lg.get("x", 0)), "y": float(lg.get("y", 0)),
                "largura": float(lg.get("largura", 100)), "altura": float(lg.get("altura", 5)),
                "fonte_pt": float(lg.get("fonte_pt", 7)), "rotacao": int(lg.get("rotacao", 0)) % 360,
                "destacavel": bool(lg.get("destacavel", False)),
            }
        else:
            g[chave] = None
    return g


def salvar(g: dict, base_pdf_origem=None) -> dict:
    g = normalizar(g)
    pasta = _pasta(g["id"])
    pasta.mkdir(parents=True, exist_ok=True)
    if base_pdf_origem:
        shutil.copyfile(base_pdf_origem, pasta / "base.pdf")
        g["base_pdf"] = "base.pdf"
    g.setdefault("criado", _dt.datetime.now().isoformat(timespec="seconds"))
    g["atualizado"] = _dt.datetime.now().isoformat(timespec="seconds")
    store.gravar_json(pasta / "gabarito.json", g)
    return g


def excluir(gid):
    shutil.rmtree(_pasta(gid), ignore_errors=True)


def para_pdf(g, x_mm, y_mm):
    """Converte coordenada do gabarito (mm, na origem cadastrada) para pontos PDF (origem inferior esquerda)."""
    if g.get("origem") == "superior_esquerdo":
        y_mm = g["pagina"]["altura_mm"] - y_mm
    return x_mm * mm, y_mm * mm


def ler_posicoes_texto(texto: str) -> list:
    """Aceita linhas 'n;x;y' ou 'x;y' (separador ; tab ou , — decimal com vírgula ou ponto)."""
    pos = []
    for linha in texto.splitlines():
        linha = linha.strip()
        if not linha or linha.startswith("#"):
            continue
        if ";" in linha or "\t" in linha:
            partes = [p.strip().replace(",", ".") for p in re.split(r"[;\t]", linha)]
        else:
            partes = [p.strip() for p in linha.split(",")]
        try:
            nums = [float(p) for p in partes if p != ""]
        except ValueError:
            continue  # cabeçalho
        if len(nums) == 2:
            pos.append({"n": len(pos) + 1, "x": nums[0], "y": nums[1]})
        elif len(nums) >= 3:
            pos.append({"n": int(nums[0]), "x": nums[1], "y": nums[2]})
    return pos


def grade(colunas, linhas, x0, y0, passo_x, passo_y) -> list:
    """Ajuda a digitar uma grade regular (os valores devem vir do Corel, não de cálculo automático)."""
    pos, n = [], 1
    for r in range(int(linhas)):
        for c in range(int(colunas)):
            pos.append({"n": n, "x": round(x0 + c * passo_x, 4), "y": round(y0 + r * passo_y, 4)})
            n += 1
    return pos


def info_pdf(caminho) -> dict:
    from pypdf import PdfReader
    r = PdfReader(str(caminho))
    p = r.pages[0]
    rot = int(p.get("/Rotate", 0) or 0) % 360
    w = float(p.mediabox.width) / mm
    h = float(p.mediabox.height) / mm
    if rot in (90, 270):
        w, h = h, w
    return {"paginas": len(r.pages), "largura_mm": round(w, 3), "altura_mm": round(h, 3), "rotacao": rot}


def _caixa(cx, cy, w, h):
    return (cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2)


def validar(g: dict) -> dict:
    """Confere o cadastro. Retorna {'erros': [...], 'avisos': [...]}."""
    erros, avisos = [], []
    pg = g["pagina"]
    W, H = pg["largura_mm"], pg["altura_mm"]
    if not g.get("plt"):
        erros.append("Informe o nome exato do PLT no U Disk.")
    else:
        # o nome do PLT costuma trazer o tamanho (ex.: SRA3_3X3_R117.PLT): se indicar outro tamanho, avisa
        m = re.search(r"(\d+(?:[.,]\d+)?)\s*[xX×]\s*(\d+(?:[.,]\d+)?)", g["plt"])
        if m:
            a = float(m.group(1).replace(",", "."))
            mm_plt = a * 10 if a <= 20 else a
            corte = g.get("corte_mm", {}).get("largura")
            if corte and abs(mm_plt - corte) > 0.5:
                erros.append(f"O nome do PLT ({g['plt']}) indica {mm_plt / 10:g}×{mm_plt / 10:g} cm, mas este molde é de "
                             f"{corte / 10:g}×{corte / 10:g} cm. Confira se é o arquivo certo.".replace(".", ",", 0))
    if g.get("formato") not in ("quadrado", "redondo"):
        erros.append("Formato deve ser quadrado ou redondo.")
    if not g.get("posicoes"):
        erros.append("Nenhuma posição cadastrada.")
    base = caminho_base(g)
    if base is None:
        if g.get("status") == "validado":
            erros.append("Gabarito validado precisa do PDF-base com as marcas.")
        else:
            avisos.append("Sem PDF-base: as marcas não serão impressas.")
    else:
        try:
            inf = info_pdf(base)
            if abs(inf["largura_mm"] - W) > 0.3 or abs(inf["altura_mm"] - H) > 0.3:
                erros.append(f"PDF-base tem {inf['largura_mm']:.1f} × {inf['altura_mm']:.1f} mm, "
                             f"mas o gabarito declara {W:g} × {H:g} mm (verifique orientação).")
            if inf["rotacao"]:
                avisos.append(f"PDF-base tem rotação de página {inf['rotacao']}°; será aplicada ao conteúdo.")
        except Exception as e:  # noqa: BLE001
            erros.append(f"PDF-base ilegível: {e}")
    cw, ch, s = g["corte_mm"]["largura"], g["corte_mm"]["altura"], g["sangria_mm"]
    nums = [p["n"] for p in g.get("posicoes", [])]
    if len(set(nums)) != len(nums):
        erros.append("Há números de posição repetidos.")
    cent = []
    for p in g.get("posicoes", []):
        x, y = p["x"], p["y"]
        b = _caixa(x, y, cw + 2 * s, ch + 2 * s)
        if b[0] < -0.01 or b[1] < -0.01 or b[2] > W + 0.01 or b[3] > H + 0.01:
            erros.append(f"Posição {p['n']} ({x:g}; {y:g}) sai da página com a sangria.")
        cent.append((p["n"], x, y))
    # sobreposição entre adesivos
    for i in range(len(cent)):
        for j in range(i + 1, len(cent)):
            n1, x1, y1 = cent[i]
            n2, x2, y2 = cent[j]
            dx, dy = abs(x1 - x2), abs(y1 - y2)
            if g.get("formato") == "redondo":
                d = math.hypot(dx, dy)
                if d < cw - 1e-6:
                    erros.append(f"Posições {n1} e {n2} se sobrepõem no corte.")
                elif d < cw + s - 1e-6:
                    erros.append(f"Sangria da posição {n1} invade o corte da {n2}.")
                elif d < cw + 2 * s - 1e-6:
                    avisos.append(f"Sangrias das posições {n1} e {n2} se tocam (corredor < {2 * s:g} mm).")
            else:
                if dx < cw - 1e-6 and dy < ch - 1e-6:
                    erros.append(f"Posições {n1} e {n2} se sobrepõem no corte.")
                elif dx < cw + s - 1e-6 and dy < ch + s - 1e-6:
                    erros.append(f"Sangria da posição {n1} invade o corte da {n2}.")
                elif dx < cw + 2 * s - 1e-6 and dy < ch + 2 * s - 1e-6:
                    avisos.append(f"Sangrias das posições {n1} e {n2} se tocam (corredor < {2 * s:g} mm).")
    if not g.get("legenda"):
        avisos.append("Sem área de legenda cadastrada: a legenda não será impressa.")
    for chave, qual in (("legenda", "Área da legenda"), ("legenda_topo", "Área da legenda de cima")):
        lg = g.get(chave)
        if not lg:
            continue
        lw, lh = (lg["altura"], lg["largura"]) if lg["rotacao"] in (90, 270) else (lg["largura"], lg["altura"])
        lb = _caixa(lg["x"], lg["y"], lw, lh)
        if lb[0] < 0 or lb[1] < 0 or lb[2] > W or lb[3] > H:
            erros.append(f"{qual} sai da página.")
        for n, x, y in cent:
            b = _caixa(x, y, cw + 2 * s, ch + 2 * s)
            if lb[0] < b[2] and lb[2] > b[0] and lb[1] < b[3] and lb[3] > b[1]:
                erros.append(f"{qual} invade o adesivo da posição {n}.")
                break
    conf = g.get("plt_conferencia")
    if g.get("status") != "demonstracao":
        if not conf:
            avisos.append("Arquivo de corte (PLT) ainda não conferido com o molde.")
        elif conf.get("ok") is None:
            avisos.append(f"Não consegui ler o arquivo de corte {conf.get('arquivo', '')} para conferir.")
        elif not conf.get("ok"):
            erros.append(f"O arquivo de corte {conf.get('arquivo', '')} NÃO confere com o molde.")
    if g.get("status") == "demonstracao":
        avisos.append("Gabarito de DEMONSTRAÇÃO: não usar em produção.")
    return {"erros": erros, "avisos": avisos}


# ---------------------------------------------------------------------------
# Gabarito de demonstração (SRA3, 4×4 cm quadrado, 70 posições)
# ---------------------------------------------------------------------------

def _desenhar_marcas_demo(caminho, W, H):
    c = rl_canvas.Canvas(str(caminho), pagesize=(W * mm, H * mm))
    c.setFillColorRGB(0, 0, 0)
    lado = 5
    for (x, y) in ((6, 6), (W - 6, 6), (6, H - 6), (W - 6, H - 6)):
        c.rect((x - lado / 2) * mm, (y - lado / 2) * mm, lado * mm, lado * mm, stroke=0, fill=1)
    c.setFont("Helvetica", 6)
    c.drawCentredString(W / 2 * mm, (H - 7) * mm, "GABARITO DE DEMONSTRAÇÃO — NÃO VALIDADO — "
                        "substitua pelo PDF-base do Corel")
    c.showPage()
    c.save()


def criar_demo(forcar=False) -> dict:
    existente = carregar(ID_DEMO)
    if existente and not forcar:
        return existente
    W, H = 320.0, 450.0
    pos = grade(7, 10, 32.5, 35.0, 42.5, 42.5)  # origem superior esquerda
    tmp = config.sub("cache") / "demo_base.pdf"
    _desenhar_marcas_demo(tmp, W, H)
    g = {
        "id": ID_DEMO,
        "nome": "DEMO 4×4 quadrado 70 (folha cheia) SRA3",
        "status": "demonstracao",
        "tipo": "cheia",
        "pagina": {"largura_mm": W, "altura_mm": H},
        "origem": "superior_esquerdo",
        "formato": "quadrado",
        "corte_mm": {"largura": 40, "altura": 40},
        "sangria_mm": 1.0,
        "posicoes": pos,
        "legenda": {"x": 160, "y": 444, "largura": 150, "altura": 5, "fonte_pt": 7,
                    "rotacao": 0, "destacavel": False},
        "plt": "DEMO_4X4_Q70.PLT",
        "camada_base": "acima",
        "observacoes": "Gabarito de demonstração para testar o programa. A produção depende do "
                       "PDF-base real do Corel, do PLT do CameraCut e de um teste impresso e recortado.",
    }
    return salvar(g, base_pdf_origem=tmp)


# ---------------------------------------------------------------------------
# PDF de conferência: base + contornos/centros/legenda para sobrepor à referência no Corel
# ---------------------------------------------------------------------------

def pdf_conferencia(g: dict, destino) -> Path:
    from pypdf import PdfReader, PdfWriter
    W, H = g["pagina"]["largura_mm"], g["pagina"]["altura_mm"]
    tmp = config.sub("cache") / f"conf_{g['id']}.pdf"
    c = rl_canvas.Canvas(str(tmp), pagesize=(W * mm, H * mm))
    cw, ch, s = g["corte_mm"]["largura"], g["corte_mm"]["altura"], g["sangria_mm"]
    for p in g["posicoes"]:
        x, y = para_pdf(g, p["x"], p["y"])
        c.setLineWidth(0.25)
        c.setStrokeColorRGB(0, 0.6, 0.9)
        c.setDash(2, 1.5)
        _forma(c, g["formato"], x, y, (cw + 2 * s) * mm, (ch + 2 * s) * mm, stroke=1, fill=0)
        c.setDash()
        c.setStrokeColorRGB(1, 0, 0)
        _forma(c, g["formato"], x, y, cw * mm, ch * mm, stroke=1, fill=0)
        c.line(x - 1.5 * mm, y, x + 1.5 * mm, y)
        c.line(x, y - 1.5 * mm, x, y + 1.5 * mm)
        c.setFillColorRGB(1, 0, 0)
        c.setFont("Helvetica", 6)
        c.drawCentredString(x, y - 5 * mm, f"{p['n']}  ({p['x']:g}; {p['y']:g})")
    for lg in (g.get("legenda"), g.get("legenda_topo")):
        if not lg:
            continue
        x, y = para_pdf(g, lg["x"], lg["y"])
        c.saveState()
        c.translate(x, y)
        c.rotate(lg["rotacao"])  # anti-horário, como visto na folha
        c.setStrokeColorRGB(0, 0.6, 0)
        c.rect(-lg["largura"] / 2 * mm, -lg["altura"] / 2 * mm, lg["largura"] * mm, lg["altura"] * mm)
        c.restoreState()
    c.setFillColorRGB(1, 0, 0)
    c.setFont("Helvetica", 7)
    c.drawString(10 * mm, 1.5 * mm, f"CONFERÊNCIA {g['nome']} | PLT {g.get('plt', '')} | "
                 f"origem {g['origem']} | {W:g}×{H:g} mm | vermelho = corte, azul = sangria")
    c.showPage()
    c.save()
    w = PdfWriter()
    over = PdfReader(str(tmp)).pages[0]
    pagina = w.add_blank_page(width=W * mm, height=H * mm)
    base = caminho_base(g)
    if base:
        pagina.merge_page(pagina_base(base))
    pagina.merge_page(over)
    with open(destino, "wb") as f:
        w.write(f)
    return Path(destino)


def pagina_base(caminho):
    """Primeira página do PDF-base, com eventual rotação aplicada ao conteúdo."""
    from pypdf import PdfReader, PdfWriter
    pg = PdfReader(str(caminho)).pages[0]
    if int(pg.get("/Rotate", 0) or 0) % 360:
        w = PdfWriter(clone_from=str(caminho))
        pg = w.pages[0]
        pg.transfer_rotation_to_content()
    return pg


def _forma(c, formato, cx, cy, w, h, stroke=0, fill=1):
    if formato == "redondo":
        c.circle(cx, cy, w / 2, stroke=stroke, fill=fill)
    else:
        c.rect(cx - w / 2, cy - h / 2, w, h, stroke=stroke, fill=fill)
