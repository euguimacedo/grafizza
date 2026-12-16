"""Paginação: quantas folhas, de quais gabaritos (e PLTs), quantas extras.

Regras:
- Cada folha usa TODAS as posições do seu gabarito (nada é redistribuído ou recentralizado).
- Sobra < capacidade: usa um gabarito PARCIAL com exatamente a sobra, se houver (PLT próprio).
- Sem parcial exato: só completa a folha (gerando extras) se o operador autorizar.
  Caso contrário a última folha fica PENDENTE de decisão.
"""
from . import gabaritos as gab

ORDEM_STATUS = {"validado": 0, "em_validacao": 1, "demonstracao": 2}


def mesmo_adesivo(g, formato, tamanho_mm) -> bool:
    c = g["corte_mm"]
    return (g.get("formato") == formato
            and abs(c["largura"] - float(tamanho_mm)) < 0.01
            and abs(c["altura"] - float(tamanho_mm)) < 0.01)


def gabaritos_cheios(formato, tamanho_mm, todos):
    lst = [g for g in todos if g.get("tipo", "cheia") == "cheia" and mesmo_adesivo(g, formato, tamanho_mm)
           and gab.capacidade(g) > 0]
    return sorted(lst, key=lambda g: (ORDEM_STATUS.get(g.get("status"), 9), -gab.capacidade(g), g.get("nome", "")))


def escolher_gabarito(item, todos):
    if not item.get("formato") or not item.get("tamanho_mm"):
        return None
    cands = gabaritos_cheios(item["formato"], item["tamanho_mm"], todos)
    if item.get("gabarito_id"):
        for g in cands:
            if g["id"] == item["gabarito_id"]:
                return g
    return cands[0] if cands else None


def parciais_compativeis(cheio, todos):
    out = []
    for g in todos:
        if g["id"] == cheio["id"] or g.get("tipo") != "parcial" or not g.get("plt"):
            continue
        if not mesmo_adesivo(g, cheio["formato"], cheio["corte_mm"]["largura"]):
            continue
        if g.get("status") == "validado" or (g.get("status") == "demonstracao"
                                             and cheio.get("status") == "demonstracao"):
            out.append(g)
    return out


def planejar(unidades: int, cheio: dict, todos: list, completar: bool) -> dict:
    C = gab.capacidade(cheio)
    plano = {"status": "ok", "motivo": "", "pedidas": int(unidades or 0), "folhas": [],
             "impressas": 0, "extras": 0, "decisao": None}
    if not unidades or unidades <= 0:
        plano.update(status="pendente", motivo="Quantidade a produzir não definida.")
        return plano
    n_cheias, resto = divmod(int(unidades), C)
    folhas = [cheio] * n_cheias
    if resto:
        parciais = parciais_compativeis(cheio, todos)
        exatos = sorted([p for p in parciais if gab.capacidade(p) == resto],
                        key=lambda g: ORDEM_STATUS.get(g.get("status"), 9))
        if exatos:
            folhas.append(exatos[0])
        elif completar:
            opcoes = [(C - resto, 1, cheio)] + [(gab.capacidade(p) - resto, 0, p) for p in parciais
                                                 if gab.capacidade(p) > resto]
            opcoes.sort(key=lambda o: (o[0], o[1]))
            folhas.append(opcoes[0][2])
        else:
            plano.update(
                status="pendente",
                motivo=(f"Última folha: sobram {resto} un. e não há gabarito parcial de {resto} posições "
                        f"com PLT cadastrado. Decida: autorizar completar a folha (+{C - resto} extras) "
                        f"ou cadastrar um gabarito parcial."),
                decisao={"resto": resto, "extras_se_completar": C - resto},
            )
    plano["folhas"] = [{"gabarito_id": g["id"], "gabarito": g.get("nome"), "plt": g.get("plt"),
                        "capacidade": gab.capacidade(g), "status": g.get("status")} for g in folhas]
    plano["impressas"] = sum(f["capacidade"] for f in plano["folhas"])
    plano["extras"] = max(0, plano["impressas"] - plano["pedidas"]) if plano["status"] == "ok" else 0
    plano["n_folhas"] = len(folhas)
    return plano


def segmentos(plano) -> list:
    """Agrupa páginas consecutivas com o mesmo gabarito/PLT: [{'de':1,'ate':14,'plt':..}, ...]."""
    segs = []
    for i, f in enumerate(plano["folhas"], start=1):
        if segs and segs[-1]["gabarito_id"] == f["gabarito_id"]:
            segs[-1]["ate"] = i
            segs[-1]["folhas"] += 1
            segs[-1]["unidades"] += f["capacidade"]
        else:
            segs.append({"gabarito_id": f["gabarito_id"], "gabarito": f["gabarito"], "plt": f["plt"],
                         "status": f["status"], "de": i, "ate": i, "folhas": 1, "unidades": f["capacidade"]})
    return segs


def cobertura(cat: dict, todos: list) -> list:
    """Para cada formato × tamanho do catálogo: gabarito cheio e o que cada quantidade exige.

    Mostra quais folhas parciais (com PLT próprio) faltam para produzir a quantidade exata."""
    linhas = []
    for formato in cat["formatos"]:
        for tam in cat["tamanhos_mm"]:
            cheios = gabaritos_cheios(formato, tam, todos)
            lin = {"formato": formato, "tamanho_mm": tam, "gabarito": None, "capacidade": None,
                   "status": None, "plt": None, "quantidades": []}
            if not cheios:
                linhas.append(lin)
                continue
            g = cheios[0]
            C = gab.capacidade(g)
            lin.update(gabarito=g["nome"], capacidade=C, status=g.get("status"), plt=g.get("plt"))
            parciais = parciais_compativeis(g, todos)
            for q in cat["quantidades"]:
                n, r = divmod(q, C)
                cel = {"quantidade": q, "cheias": n, "resto": r, "parcial": None, "extras_se_completar": 0,
                       "situacao": "exata"}
                if r:
                    exato = [p for p in parciais if gab.capacidade(p) == r]
                    if exato:
                        cel.update(parcial=exato[0]["plt"], situacao="parcial")
                    else:
                        cel.update(situacao="falta_parcial", extras_se_completar=C - r)
                lin["quantidades"].append(cel)
            linhas.append(lin)
    return linhas
