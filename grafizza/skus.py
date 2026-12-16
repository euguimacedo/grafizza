"""Tabela editável de SKUs: tamanho (mm), adesivos por kit e formato."""
import re
import uuid

from . import config, store
from .importacao import normalizar_texto

FORMATOS = ("quadrado", "redondo")
# formato da regra: "quadrado" | "redondo" | "variacao" (ler da variação) | "escolher" (combinado no chat)
FORMATOS_REGRA = ("quadrado", "redondo", "variacao", "escolher")


def _arquivo():
    return config.pasta_dados() / "skus.json"


def listar() -> list:
    return store.ler_json(_arquivo(), []) or []


def salvar_tabela(regras: list) -> list:
    limpas = []
    for r in regras:
        sku = str(r.get("sku", "")).strip()
        if not sku:
            continue
        formato = r.get("formato") or "variacao"
        if formato not in FORMATOS_REGRA:
            raise ValueError(f"Formato inválido para {sku}: {formato}")
        limpas.append({
            "id": r.get("id") or uuid.uuid4().hex[:10],
            "sku": sku,
            "variacao": str(r.get("variacao", "") or "").strip(),
            "tamanho_mm": _num(r.get("tamanho_mm")),
            "unidades_kit": int(_num(r.get("unidades_kit")) or 0) or None,
            "formato": formato,
        })
    store.gravar_json(_arquivo(), limpas)
    return limpas


def adicionar_regra(regra: dict):
    regras = listar()
    chave = (regra["sku"].strip().lower(), normalizar_texto(regra.get("variacao", "")))
    regras = [r for r in regras
              if (r["sku"].strip().lower(), normalizar_texto(r.get("variacao", ""))) != chave]
    regras.append(regra)
    return salvar_tabela(regras)


def _num(v):
    if v in (None, ""):
        return None
    try:
        f = float(str(v).replace(",", "."))
    except ValueError:
        return None
    return int(f) if f.is_integer() else f


def interpretar_variacao(texto: str) -> dict:
    """Extrai tamanho, formato e unidades de textos como '4x4 cm - Quadrado - 50 un'."""
    t = normalizar_texto(texto)
    out = {"tamanho_mm": None, "formato": None, "unidades_kit": None}
    m = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:x|×)\s*(\d+(?:[.,]\d+)?)\s*(cm|mm)?", str(texto or "").lower())
    if m:
        a = float(m.group(1).replace(",", "."))
        unid = m.group(3)
        if unid == "mm" or (unid is None and a > 20):
            mm = a
        else:
            mm = a * 10
        out["tamanho_mm"] = int(mm) if float(mm).is_integer() else mm
    else:
        m = re.search(r"(\d+(?:[.,]\d+)?)\s*(cm|mm)\b", str(texto or "").lower())
        if m:
            a = float(m.group(1).replace(",", "."))
            mm = a if m.group(2) == "mm" else a * 10
            out["tamanho_mm"] = int(mm) if float(mm).is_integer() else mm
    if re.search(r"\b(redond|circul)", t):
        out["formato"] = "redondo"
    elif re.search(r"\bquadrad", t):
        out["formato"] = "quadrado"
    m = re.search(r"(\d+)\s*(?:un|und|unid|unidades|adesivos|pcs|pecas|pcs)\b", t)
    if m:
        out["unidades_kit"] = int(m.group(1))
    return out


def _numeros_soltos(texto: str) -> list:
    """Números que não fazem parte de uma medida (ex.: em 'Redondo,100' -> [100]; em '3x3-100' -> [100])."""
    t = str(texto or "").lower()
    t = re.sub(r"\d+(?:[.,]\d+)?\s*(?:x|×)\s*\d+(?:[.,]\d+)?\s*(?:cm|mm)?", " ", t)
    t = re.sub(r"\d+(?:[.,]\d+)?\s*(?:cm|mm)\b", " ", t)
    return [int(n) for n in re.findall(r"(?<!\d[.,])(?<!\d)\d+(?![.,]\d)(?!\d)", t)]


def interpretar_item(sku: str, variacao: str, cat=None) -> dict:
    """Lê tamanho, formato e quantidade da variação e completa o que faltar com o SKU.

    Ex. real do UpSeller: SKU 'Indiv-Adesiv-Redond-3x3-100' + variação 'Redondo,100'
    -> 30 mm, redondo, 100 por kit. Um número solto só vale como quantidade se for do catálogo.
    A variação (escolha do cliente) prevalece sobre o SKU quando os dois informam o mesmo dado."""
    cat = cat or catalogo()
    out = interpretar_variacao(variacao)
    do_sku = interpretar_variacao(sku)
    for k in out:
        if out[k] is None:
            out[k] = do_sku[k]
    if out["unidades_kit"] is None:
        for texto in (variacao, sku):
            cands = [n for n in _numeros_soltos(texto) if n in cat["quantidades"]]
            if len(cands) == 1:
                out["unidades_kit"] = cands[0]
                break
    return out


def encontrar_regra(sku: str, variacao: str, regras=None):
    regras = listar() if regras is None else regras
    s = (sku or "").strip().lower()
    v = normalizar_texto(variacao)
    exata = generica = None
    for r in regras:
        if r["sku"].strip().lower() != s:
            continue
        rv = normalizar_texto(r.get("variacao", ""))
        if rv and rv == v:
            exata = r
        elif not rv:
            generica = r
    return exata or generica


CATALOGO_PADRAO = {
    "tamanhos_mm": [30, 40, 50, 60, 70, 80],
    "quantidades": [100, 200, 300, 500, 1000],
    "formatos": ["redondo", "quadrado"],
}


def catalogo() -> dict:
    cat = dict(CATALOGO_PADRAO)
    cat.update(store.carregar_config().get("catalogo") or {})
    return cat


def salvar_catalogo(cat: dict) -> dict:
    def nums(v):
        if isinstance(v, str):
            v = [x for x in v.replace(";", ",").split(",") if x.strip()]
        return sorted({int(float(str(x).strip().replace(",", "."))) for x in v})
    limpo = {"tamanhos_mm": nums(cat.get("tamanhos_mm", [])), "quantidades": nums(cat.get("quantidades", [])),
             "formatos": [f for f in FORMATOS if f in (cat.get("formatos") or FORMATOS)]}
    store.atualizar_config(catalogo=limpo)
    return limpo


def no_catalogo(parse: dict, cat=None) -> bool:
    """True se tamanho e quantidade lidos da variação são do catálogo (o formato pode ser escolhido na linha)."""
    cat = cat or catalogo()
    return (parse.get("tamanho_mm") in cat["tamanhos_mm"] and parse.get("unidades_kit") in cat["quantidades"]
            and (parse.get("formato") is None or parse["formato"] in cat["formatos"]))


def resolver_item(item: dict, regras=None, cat=None) -> dict:
    """Preenche tamanho/unidades/formato do item a partir da tabela de SKUs.

    Não altera itens já confirmados pelo operador (regra_status == 'confirmada')."""
    if item.get("regra_status") == "confirmada":
        return item
    regra = encontrar_regra(item.get("sku", ""), item.get("variacao", ""), regras)
    cat = cat or catalogo()
    parse = interpretar_item(item.get("sku", ""), item.get("variacao", ""), cat)
    if regra:
        item["tamanho_mm"] = regra.get("tamanho_mm") or parse["tamanho_mm"]
        item["unidades_kit"] = regra.get("unidades_kit") or parse["unidades_kit"]
        fr = regra.get("formato")
        if fr in FORMATOS:
            item["formato"] = fr
            item["formato_escolher"] = False
        elif fr == "escolher":
            item["formato_escolher"] = True
            if item.get("formato") not in FORMATOS:
                item["formato"] = None
        else:
            if parse["formato"]:
                item["formato"] = parse["formato"]
            elif item.get("formato") not in FORMATOS:
                item["formato"] = None
            item["formato_escolher"] = parse["formato"] is None
        item["regra_status"] = "ok" if item["tamanho_mm"] and item["unidades_kit"] else "desconhecida"
    else:
        item["tamanho_mm"] = parse["tamanho_mm"]
        item["unidades_kit"] = parse["unidades_kit"]
        if parse["formato"]:
            item["formato"] = parse["formato"]
        elif item.get("formato") not in FORMATOS:  # mantém o formato escolhido na linha
            item["formato"] = None
        item["formato_escolher"] = parse["formato"] is None
        # variação do catálogo (ex.: "4x4 cm Redondo 100 un") é reconhecida sem confirmação
        item["regra_status"] = "catalogo" if no_catalogo(parse, cat) else "desconhecida"
    item["sugestao_variacao"] = parse
    if not item.get("unidades_manual"):
        item["unidades"] = (item["kits"] * item["unidades_kit"]) if item.get("unidades_kit") else None
    return item
