"""Folha compartilhada (modo separado): pedidos do mesmo molde dividem a folha por fileiras inteiras."""
from pathlib import Path

from pypdf import PdfReader

from conftest import confirmar_arte, fazer_imagem, item
from pdfinspect import colocacoes_imagens


def test_dois_pedidos_de_100_no_4x4_cabem_em_3_folhas(dados):
    from grafizza import compartilhada as C
    from grafizza import lote as L
    a1 = fazer_imagem(dados / "artes" / "A.png", cor=(255, 0, 0))
    a2 = fazer_imagem(dados / "artes" / "B.png", cor=(0, 0, 255))
    i1, i2 = item("PEDA", sku="ADV40Q100", kits=1), item("PEDB", sku="ADV40Q100", kits=1)   # 100 + 100
    confirmar_arte(i1, a1)
    confirmar_arte(i2, a2)
    lote = L.criar([i1, i2], nome="comp")
    p = C.planejar(lote)
    grp = p["grupos"][0]
    assert grp["por_fileira"] == [7] * 10
    assert (p["folhas_normal"], p["folhas"]) == (4, 3)
    tipos = [f["tipo"] for f in grp["folhas"]]
    assert tipos == ["inteira", "inteira", "compartilhada"]
    comp = grp["folhas"][2]["blocos"]
    # 30 de cada um = 5 fileiras (35 adesivos, 5 de brinde); um cliente nunca fica dividido entre folhas
    assert [(b["pedido"], b["fileira_de"], b["fileira_ate"], b["adesivos"], b["brinde"]) for b in comp] == \
        [("PEDA", 1, 5, 35, 5), ("PEDB", 6, 10, 35, 5)]
    r = C.gerar(lote["id"])
    pdf = next(Path(r["pasta"]).rglob("COMPARTILHADA_*.pdf"))
    leitor = PdfReader(str(pdf))
    assert len(leitor.pages) == 3
    assert len(colocacoes_imagens(leitor.pages[2])) == 70
    assert (Path(r["pasta"]) / "lista_compartilhada.pdf").exists()
    assert r["pasta"].endswith("-compartilhada")
    # a geração normal continua a mesma (nada muda fora do modo compartilhado)
    assert L.carregar(lote["id"])["geracoes"][-1]["compartilhada"] is True


def test_sobras_empacotadas_sem_dividir_cliente(dados):
    from grafizza import compartilhada as C
    from grafizza import lote as L
    its = []
    for n, kits in (("P1", 1), ("P2", 1), ("P3", 1)):      # 3 × 50 (kit ADV40Q = 50): 8 fileiras cada
        it = item(n, sku="ADV40Q", kits=kits)
        confirmar_arte(it, fazer_imagem(dados / "artes" / f"{n}.png"))
        its.append(it)
    lote = L.criar(its)
    p = C.planejar(lote)
    grp = p["grupos"][0]
    # 8 + 8 + 8 fileiras não cabem juntas em 10: cada pedido fica inteiro na sua folha
    assert all(len({b["pedido"] for b in f["blocos"]}) == 1 for f in grp["folhas"])
    assert p["folhas"] == 3


def test_reimprimir_folha_da_compartilhada(dados):
    from grafizza import compartilhada as C
    from grafizza import lote as L
    its = []
    for n in ("PEDA", "PEDB"):
        it = item(n, sku="ADV40Q100", kits=1)
        confirmar_arte(it, fazer_imagem(dados / "artes" / f"{n}.png"))
        its.append(it)
    lote = L.criar(its)
    r = C.gerar(lote["id"])
    ult = C.ultima_geracao(L.carregar(lote["id"]))
    assert ult["pasta"] == r["pasta"] and ult["grupos"][0]["folhas"][2] == "PEDA + PEDB"
    rep = C.reimprimir(lote["id"], r["pasta"], 0, [3])
    pdf = PdfReader(str(Path(rep["pasta"]) / rep["pdf"]))
    assert len(pdf.pages) == 1 and rep["folhas"] == [3] and rep["total"] == 3
    assert "F03/03-R" in pdf.pages[0].extract_text()
    assert rep["pedido"] == "PEDA + PEDB"


def test_apagar_geracao_compartilhada_com_senha(dados):
    import pytest
    from grafizza import compartilhada as C
    from grafizza import lote as L
    from grafizza import registro
    it = item("PEDA", sku="ADV40Q100", kits=1)
    confirmar_arte(it, fazer_imagem(dados / "artes" / "A.png"))
    lote = L.criar([it])
    r = C.gerar(lote["id"])
    L.definir_senha("teste-123")
    with pytest.raises(PermissionError):
        L.apagar_geracao(lote["id"], r["pasta"], "errada")
    assert Path(r["pasta"]).exists()
    L.apagar_geracao(lote["id"], r["pasta"], "teste-123")
    assert not Path(r["pasta"]).exists() and not L.carregar(lote["id"])["geracoes"]
    ev = [e for e in registro.eventos() if e["tipo"] == "geracao_apagada"][-1]
    assert ev["folhas"] == 2 and ev["pasta"] == r["pasta"]


def test_mini_legenda_cabe_no_contorno_mesmo_com_muitos_pedidos():
    from grafizza import compartilhada as C
    g = {"corte_mm": {"largura": 40, "altura": 40}, "formato": "redondo", "status": "em_validacao",
         "legenda": {"largura": 110, "altura": 5, "destacavel": True}}
    def folha(n):
        return {"tipo": "compartilhada", "blocos": [{"item_id": str(i), "pedido": f"26122{i}BM0KWQD{i}", "unidades_pedido": 100,
                                                       "fileira_de": i + 1, "fileira_ate": i + 1} for i in range(n)]}
    dois = C._legenda(folha(2), 3, 3, g)
    assert dois.startswith(">ID Ped.: ") and "_4x4cm_Red._100un._Fil.1-1 | " in dois and dois.endswith("_F03/03<")
    for n in range(2, 8):
        assert C.cabe_na_legenda(g, C._legenda(folha(n), 3, 3, g)), n


def test_com_legenda_de_cima_cada_pedido_tem_a_sua(dados):
    from grafizza import compartilhada as C
    from grafizza import gabaritos as G
    from grafizza import lote as L
    demo = G.carregar(G.ID_DEMO)
    lg = demo["legenda"]
    G.salvar({**demo, "legenda_topo": {**lg, "y": 3.5}})
    its = []
    for n in ("PEDA", "PEDB"):
        it = item(n, sku="ADV40Q100", kits=1)
        confirmar_arte(it, fazer_imagem(dados / "artes" / f"{n}.png"))
        its.append(it)
    r = C.gerar(L.criar(its)["id"])
    pdf = PdfReader(str(next(Path(r["pasta"]).rglob("COMPARTILHADA_*.pdf"))))
    txt = pdf.pages[2].extract_text()
    assert "PEDA_4x4cm_Quad._100un._Fil.1-5_F03/03" in txt and "PEDB_4x4cm_Quad._100un._Fil.6-10_F03/03" in txt
    assert "|" not in txt                                         # uma legenda para cada pedido, sem juntar
    assert "ID Ped.: PEDA" in txt and txt.count("ID Ped.:") == 2   # sem as identificações da lateral


def test_no_maximo_dois_pedidos_por_folha(dados):
    from grafizza import compartilhada as C
    from grafizza import lote as L
    its = []
    for n in ("P1", "P2", "P3"):                     # 3 sobras de 2 fileiras cabiam juntas, mas o limite é 2
        it = item(n, sku="ADV40Q", kits=1)
        it["unidades"] = 14
        confirmar_arte(it, fazer_imagem(dados / "artes" / f"{n}.png"))
        its.append(it)
    lote = L.criar(its)
    for it in lote["itens"]:
        it["unidades"] = 14
    p = C.planejar(lote)
    assert max(len(f["blocos"]) for g in p["grupos"] for f in g["folhas"]) <= 2
