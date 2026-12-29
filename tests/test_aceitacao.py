"""Testes de aceitação pedidos pelo cliente (casos 1 a 8)."""
from pathlib import Path

import pytest
from pypdf import PdfReader

from conftest import confirmar_arte, fazer_imagem, item
from pdfinspect import (MM, filtro, colocacoes_imagens, estrutura_sem_texto, imagens_xobject, renderizar,
                        tamanho_pagina_mm)


def _gabs():
    from grafizza import gabaritos
    return {g["id"]: g for g in gabaritos.listar()}


def _parcial(capacidade, status="demonstracao", plt="DEMO_4X4_Q20.PLT"):
    """Cadastra um gabarito parcial: mesmas coordenadas das primeiras N posições do cheio."""
    from grafizza import gabaritos
    cheio = gabaritos.carregar(gabaritos.ID_DEMO)
    g = dict(cheio)
    g.update(id=f"demo-parcial-{capacidade}", nome=f"DEMO SRA3 4×4 quadrado {capacidade} (parcial)",
             tipo="parcial", status=status, plt=plt, posicoes=cheio["posicoes"][:capacidade], base_pdf=None)
    return gabaritos.salvar(g, base_pdf_origem=gabaritos.caminho_base(cheio))


# 1 -------------------------------------------------------------------------
def test_dois_pedidos_4x4_mesmo_gabarito_marcas_e_posicoes_identicas(dados):
    from grafizza import lote as L
    a1 = fazer_imagem(dados / "artes" / "111111.png", cor=(255, 0, 0))
    a2 = fazer_imagem(dados / "artes" / "222222.jpg", cor=(0, 0, 255))
    i1, i2 = item("111111", kits=14), item("222222", kits=14)  # 14 × 50 = 700 = 10 folhas de 70
    confirmar_arte(i1, a1)
    confirmar_arte(i2, a2)
    lote = L.criar([i1, i2], nome="teste1")
    r = L.gerar(lote["id"])
    assert r["gerados"] == 2 and not r["erros"]
    pdfs = sorted(Path(r["pasta"]).rglob("PED-*.pdf"))
    assert [p.name.split("_")[0] for p in pdfs] == ["PED-111111", "PED-222222"]
    p1, p2 = (PdfReader(str(p)) for p in pdfs)
    assert len(p1.pages) == len(p2.pages) == 10
    for pg1, pg2 in zip(p1.pages, p2.pages):
        c1, c2 = colocacoes_imagens(pg1), colocacoes_imagens(pg2)
        assert len(c1) == len(c2) == 70
        assert [c[1:] for c in c1] == [c[1:] for c in c2]          # mesmas posições e tamanhos
        assert estrutura_sem_texto(pg1) == estrutura_sem_texto(pg2)  # mesmas marcas, formas e ordem
    # os centros desenhados são exatamente os cadastrados no gabarito
    g = _gabs()["demo-sra3-4x4-quadrado-70"]
    H = g["pagina"]["altura_mm"]
    esperados = [(p["x"], round(H - p["y"], 3)) for p in g["posicoes"]]
    obtidos = [(c[1], c[2]) for c in colocacoes_imagens(p1.pages[0])]
    for (ex, ey), (ox, oy) in zip(esperados, obtidos):
        assert abs(ex - ox) < 0.01 and abs(ey - oy) < 0.01
    # cada PDF contém apenas a sua arte
    assert len(imagens_xobject(pdfs[0])) == 1 and len(imagens_xobject(pdfs[1])) == 1
    # marcas: pixels idênticos nos cantos da folha renderizada
    r1, r2 = renderizar(pdfs[0], 0, 4), renderizar(pdfs[1], 0, 4)
    for caixa in ((0, 0, 40, 40), (r1.width - 40, 0, r1.width, 40), (0, r1.height - 40, 40, r1.height),
                  (r1.width - 40, r1.height - 40, r1.width, r1.height)):  # 10 × 10 mm em cada canto
        assert r1.crop(caixa).tobytes() == r2.crop(caixa).tobytes()
        assert r1.crop(caixa).convert("L").getextrema()[0] < 50  # a marca preta está lá


# 2 -------------------------------------------------------------------------
def test_dois_kits_de_50_resultam_em_100_adesivos(dados):
    from grafizza import lote as L
    it = item("300001", sku="ADV40Q", kits=2)
    lote = L.criar([it])
    it = lote["itens"][0]
    assert it["kits"] == 2 and it["unidades_kit"] == 50 and it["unidades"] == 100
    a = L.analisar_item(lote, it)
    assert a["plano"]["status"] == "pendente"  # 100 = 70 + 30, sem parcial e sem autorização
    lote["completar_folha"] = True
    a = L.analisar_item(lote, it)
    assert (a["plano"]["n_folhas"], a["plano"]["impressas"], a["plano"]["extras"]) == (2, 140, 40)


def test_formato_na_variacao_e_variacao_desconhecida(dados):
    from grafizza import lote as L
    lote = L.criar([item("1", sku="ADV40", variacao="Redondo"), item("2", sku="NOVO", variacao="4x4 cm Quadrado 25 un")])
    a, b = lote["itens"]
    assert a["formato"] == "redondo" and a["regra_status"] == "ok"
    assert b["regra_status"] == "desconhecida"
    assert b["sugestao_variacao"] == {"tamanho_mm": 40, "formato": "quadrado", "unidades_kit": 25}
    assert any("Variação desconhecida" in p for p in L.analisar_item(lote, b)["pendencias"])


# 3 -------------------------------------------------------------------------
def test_pedido_com_dois_itens_cada_um_com_sua_arte(dados):
    from grafizza import artes
    from grafizza import lote as L
    pasta = dados / "chat"
    fa = fazer_imagem(pasta / "400001_ADV40Q.png", cor=(255, 0, 0))
    fb = fazer_imagem(pasta / "400001_ADV40Q100.jpg", cor=(0, 160, 0))
    i1 = item("400001", sku="ADV40Q", kits=7)        # 350 = 5 folhas
    i2 = item("400001", sku="ADV40Q100", kits=7)     # 700 = 10 folhas
    lote = L.criar([i1, i2])
    artes.associar(lote["itens"], pasta)
    x1, x2 = lote["itens"]
    # vários itens no pedido: fica pendente até o operador confirmar
    assert x1["arte"]["status"] == "sugerida" and x1["arte"]["caminho"] == fa
    assert x2["arte"]["status"] == "sugerida" and x2["arte"]["caminho"] == fb
    assert not L.analisar_item(lote, x1)["pronto"]
    for x in (x1, x2):
        x["arte"]["status"] = "confirmada"
    L.salvar(lote)
    r = L.gerar(lote["id"])
    assert r["gerados"] == 2
    pdfs = {p.name: p for p in Path(r["pasta"]).rglob("PED-*.pdf")}
    pa = next(p for n, p in pdfs.items() if n.endswith("_ADV40Q.pdf"))
    pb = next(p for n, p in pdfs.items() if n.endswith("_ADV40Q100.pdf"))
    ia, ib = imagens_xobject(pa), imagens_xobject(pb)
    assert len(ia) == 1 and len(ib) == 1
    assert filtro(ia[0]) == ["/FlateDecode"]      # PNG
    assert filtro(ib[0]) == ["/DCTDecode"]        # JPEG
    # cor no centro de um adesivo: vermelho num, verde no outro
    ra, rb = renderizar(pa, 0, 4), renderizar(pb, 0, 4)
    g = _gabs()["demo-sra3-4x4-quadrado-70"]
    px, py = int(g["posicoes"][0]["x"] * 4), int(g["posicoes"][0]["y"] * 4)
    assert ra.getpixel((px, py))[0] > 200 and ra.getpixel((px, py))[1] < 60
    assert rb.getpixel((px, py))[1] > 120 and rb.getpixel((px, py))[0] < 60


# 4 -------------------------------------------------------------------------
def test_mil_unidades_gabarito_70_com_autorizacao_50_extras(dados):
    from grafizza import lote as L
    a = fazer_imagem(dados / "a.png")
    it = item("500001", sku="ADV40Q100", kits=10)  # 10 × 100 = 1.000
    confirmar_arte(it, a)
    lote = L.criar([it])
    x = lote["itens"][0]
    assert x["unidades"] == 1000
    sem = L.analisar_item(lote, x)
    assert sem["plano"]["status"] == "pendente" and "sobram 20" in sem["plano"]["motivo"]
    x["completar_folha"] = True  # autorizado para este pedido
    L.salvar(lote)
    an = L.analisar_item(lote, x)["plano"]
    assert (an["n_folhas"], an["pedidas"], an["impressas"], an["extras"]) == (15, 1000, 1050, 50)
    r = L.gerar(lote["id"])
    pdf = next(Path(r["pasta"]).rglob("PED-*.pdf"))
    rd = PdfReader(str(pdf))
    assert len(rd.pages) == 15
    assert "ID Ped.: 500001_4x4cm_Quad._1.000un._F01/15" in rd.pages[0].extract_text()
    assert "ID Ped.: 500001_4x4cm_Quad._1.000un._F15/15" in rd.pages[14].extract_text()
    (ln,) = r["linhas"]
    assert (ln["qtd_pedida"], ln["qtd_impressa"], ln["extras"], ln["folhas_total"], ln["plt"]) == \
        (1000, 1050, 50, 15, "DEMO_4X4_Q70.PLT")


def test_mil_unidades_exatas_com_gabarito_parcial_de_20(dados):
    from grafizza import lote as L
    _parcial(20)
    a = fazer_imagem(dados / "a.png")
    it = item("500002", sku="ADV40Q100", kits=10)
    confirmar_arte(it, a)
    lote = L.criar([it])
    plano = L.analisar_item(lote, lote["itens"][0])["plano"]
    assert (plano["n_folhas"], plano["impressas"], plano["extras"]) == (15, 1000, 0)
    assert [f["plt"] for f in plano["folhas"]] == ["DEMO_4X4_Q70.PLT"] * 14 + ["DEMO_4X4_Q20.PLT"]
    r = L.gerar(lote["id"])
    # lista de produção: correspondência página -> PLT
    segs = sorted((l["paginas"], l["plt"], l["folhas_neste_plt"]) for l in r["linhas"])
    assert segs == [("1-14", "DEMO_4X4_Q70.PLT", 14), ("15", "DEMO_4X4_Q20.PLT", 1)]
    pdf = next(Path(r["pasta"]).rglob("PED-*.pdf"))
    rd = PdfReader(str(pdf))
    assert len(colocacoes_imagens(rd.pages[14])) == 20
    # as 20 posições da folha parcial são as do gabarito parcial (sem recentralizar)
    assert [c[1:3] for c in colocacoes_imagens(rd.pages[14])] == [c[1:3] for c in colocacoes_imagens(rd.pages[0])][:20]
    assert [o.title for o in rd.outline][-1].startswith("Folha 15/15 — PLT DEMO_4X4_Q20.PLT")


# 5 -------------------------------------------------------------------------
def test_folha_parcial_sem_plt_cadastrado_fica_pendente_e_outros_saem(dados):
    from grafizza import lote as L
    _parcial(20, plt="")  # gabarito parcial sem PLT não conta
    a = fazer_imagem(dados / "a.png")
    i1 = item("600001", sku="ADV40Q", kits=3)   # 150 = 2×70 + 10 -> pendente
    i2 = item("600002", sku="ADV40Q", kits=7)   # 350 = 5×70 -> ok
    confirmar_arte(i1, a)
    confirmar_arte(i2, a)
    lote = L.criar([i1, i2])
    an = L.analisar(lote)
    assert an["resumo"] == {"itens": 2, "prontos": 1, "pendentes": 1}
    pend = an["itens"][0]["pendencias"]
    assert any("sobram 10" in p and "completar" in p and "+60 extras" in p for p in pend)
    r = L.gerar(lote["id"])
    assert r["gerados"] == 1 and r["pendentes"][0]["pedido"] == "600001"
    assert (Path(r["pasta"]) / "lista_producao.pdf").exists()


# 6 -------------------------------------------------------------------------
def test_arte_ausente_e_ambigua_nao_bloqueiam_os_demais(dados):
    from grafizza import artes
    from grafizza import lote as L
    pasta = dados / "chat"
    fazer_imagem(pasta / "700001.png")                       # único -> confirmada automaticamente
    fazer_imagem(pasta / "700002 frente.png")                # duas candidatas -> ambígua
    fazer_imagem(pasta / "700002 verso.jpg")
    fazer_imagem(pasta / "7000011.png")                      # não deve casar com 700001 (ID exato)
    itens = [item("700001", kits=7), item("700002", kits=7), item("700003", kits=7)]
    lote = L.criar(itens)
    res = artes.associar(lote["itens"], pasta)
    L.salvar(lote)
    st = {x["pedido"]: x["arte"]["status"] for x in lote["itens"]}
    assert st == {"700001": "confirmada", "700002": "ambigua", "700003": "ausente"}
    assert res["confirmadas"] == 1 and res["ambiguas"] == 1 and res["ausentes"] == 1
    assert len(lote["itens"][1]["arte"]["candidatos"]) == 2
    r = L.gerar(lote["id"])
    assert r["gerados"] == 1
    assert {p["pedido"] for p in r["pendentes"]} == {"700002", "700003"}


def test_regerar_preserva_resultados_anteriores(dados):
    from grafizza import lote as L
    it = item("710001", kits=7)
    confirmar_arte(it, fazer_imagem(dados / "a.png"))
    lote = L.criar([it])
    r1, r2 = L.gerar(lote["id"]), L.gerar(lote["id"])
    assert r1["pasta"] != r2["pasta"]
    r2_folhas = L.registro.folhas_da_geracao(r2)
    assert r2_folhas >= 1
    assert Path(r1["pasta"], "lista_producao.xlsx").exists() and Path(r2["pasta"], "lista_producao.xlsx").exists()
    assert len(L.carregar(lote["id"])["geracoes"]) == 2

    # apagar uma geração pede a senha (criada na primeira vez); senha errada não apaga nada
    assert not L.senha_definida()
    L.definir_senha("teste123")
    assert "teste123" not in str(L.store.carregar_config())
    with pytest.raises(PermissionError):
        L.apagar_geracao(lote["id"], r1["pasta"], "errada")
    assert Path(r1["pasta"]).exists()
    L.apagar_geracao(lote["id"], r1["pasta"], "teste123")
    assert not Path(r1["pasta"]).exists() and Path(r2["pasta"]).exists()
    assert [g["pasta"] for g in L.carregar(lote["id"])["geracoes"]] == [r2["pasta"]]

    # o registro de produção guarda as gerações e a que foi apagada, com a quantidade de folhas
    from grafizza import registro
    L.reimprimir(lote["id"], it["id"], [1])
    L.preencher_registro_antigo()  # já existe: não duplica
    tipos = [e["tipo"] for e in registro.eventos()]
    assert tipos == ["geracao", "geracao", "geracao_apagada", "reposicao"]
    t = registro.resumo()["total"]
    assert t["geracoes"] == 2 and t["folhas_geradas"] == 2 * r2_folhas
    assert t["apagadas"] == 1 and t["folhas_apagadas"] == r2_folhas
    assert t["reimpressoes"] == 1 and t["folhas_reimpressas"] == 1 and t["folhas"] == 2 * r2_folhas + 1


# 7 -------------------------------------------------------------------------
def test_pagina_sra3_exata_retrato_e_paisagem(dados):
    from grafizza import gabaritos
    from grafizza import lote as L
    a = fazer_imagem(dados / "a.png")
    # retrato (demo)
    it = item("800001", kits=7)
    confirmar_arte(it, a)
    r = L.gerar(L.criar([it])["id"])
    pg = PdfReader(str(next(Path(r["pasta"]).rglob("PED-*.pdf")))).pages[0]
    assert abs(float(pg.mediabox.width) - 320 * MM) < 0.01 and abs(float(pg.mediabox.height) - 450 * MM) < 0.01
    assert tamanho_pagina_mm(pg) == (320.0, 450.0)
    # paisagem cadastrada: 450 × 320
    gabaritos.salvar({"id": "sra3-paisagem-30r", "nome": "SRA3 paisagem 3×3 redondo", "status": "em_validacao",
                      "pagina": {"largura_mm": 450, "altura_mm": 320}, "origem": "inferior_esquerdo",
                      "formato": "redondo", "corte_mm": {"largura": 30}, "plt": "P30R.PLT",
                      "posicoes": gabaritos.grade(10, 7, 30, 30, 35, 35),
                      "legenda": {"x": 225, "y": 8, "largura": 160, "altura": 5}})
    it2 = item("800002", sku="X", variacao="3x3 cm redondo 70 un")
    it2["arte"] = {"status": "confirmada", "caminho": a, "origem": "manual"}
    lote2 = L.criar([it2])
    lote2["itens"][0]["regra_status"] = "confirmada"
    L.salvar(lote2)
    r = L.gerar(lote2["id"])
    pg = PdfReader(str(next(Path(r["pasta"]).rglob("PED-*.pdf")))).pages[0]
    assert tamanho_pagina_mm(pg) == (450.0, 320.0)
    assert gabaritos.validar(gabaritos.carregar("sra3-paisagem-30r"))["erros"] == []


# 8 -------------------------------------------------------------------------
@pytest.mark.parametrize("formato", ["quadrado", "redondo"])
def test_sangria_uniforme_1mm_centralizada(dados, formato):
    """Renderiza a 10 px/mm e mede: fundo de sangria 42 mm, arte/corte 40 mm, mesmo centro."""
    from grafizza import gabaritos, pdfgen
    g = gabaritos.salvar({"id": f"t-{formato}", "nome": "teste", "pagina": {"largura_mm": 100, "altura_mm": 100},
                          "origem": "superior_esquerdo", "formato": formato, "corte_mm": {"largura": 40},
                          "plt": "T.PLT", "posicoes": [{"n": 1, "x": 50, "y": 50}]})
    arte = fazer_imagem(dados / "vermelho.png", cor=(255, 0, 0), tamanho=(800, 800))
    it = {"pedido": "1", "sku": "x", "unidades": 1,
          "arte": {"caminho": arte}, "ajuste": {"modo": "cor", "cor": "#0000ff", "encaixe": "cobrir", "editado": True}}
    plano = {"folhas": [{"gabarito_id": g["id"], "gabarito": "t", "plt": "T.PLT", "capacidade": 1}]}
    pdf = dados / "s.pdf"
    pdfgen.gerar_pdf_item(it, plano, {g["id"]: g}, pdf)
    img = renderizar(pdf, 0, 10)
    px = img.load()

    def bbox(pred):
        xs, ys = [], []
        for y in range(0, img.height):
            for x in range(0, img.width):
                if pred(px[x, y]):
                    xs.append(x)
                    ys.append(y)
        return min(xs), min(ys), max(xs) + 1, max(ys) + 1

    def eh_azul(p):
        return p[2] > 180 and p[0] < 90

    def eh_vermelho(p):
        return p[0] > 180 and p[2] < 90

    tudo = bbox(lambda p: eh_azul(p) or eh_vermelho(p))
    verm = bbox(eh_vermelho)
    for b, esperado in ((tudo, 420), (verm, 400)):
        assert abs((b[2] - b[0]) - esperado) <= 3 and abs((b[3] - b[1]) - esperado) <= 3
        assert abs((b[0] + b[2]) / 2 - 500) <= 1.5 and abs((b[1] + b[3]) / 2 - 500) <= 1.5
    # anel de sangria uniforme: 1 mm (10 px) de azul em todas as direções
    for ang in range(0, 360, 30):
        import math
        if formato == "redondo":
            r = 205  # 20,5 mm do centro -> dentro da faixa de sangria
            x, y = 500 + r * math.cos(math.radians(ang)), 500 + r * math.sin(math.radians(ang))
        else:
            x, y = (500 + 205, 500) if ang % 180 == 0 else (500, 500 + 205)
        assert eh_azul(px[int(x), int(y)])
    # o fundo de sangria não tem contorno: nenhuma linha preta
    assert all(sum(px[x, 500]) > 60 for x in range(0, 1000))


def test_gabarito_demo_valido_e_pdf_de_conferencia(dados):
    from grafizza import gabaritos
    g = gabaritos.carregar(gabaritos.ID_DEMO)
    v = gabaritos.validar(g)
    assert v["erros"] == [] and any("DEMONSTRAÇÃO" in a for a in v["avisos"])
    assert gabaritos.capacidade(g) == 70 and g["pagina"]["orientacao"] == "retrato"
    destino = dados / "conf.pdf"
    gabaritos.pdf_conferencia(g, destino)
    pg = PdfReader(str(destino)).pages[0]
    assert tamanho_pagina_mm(pg) == (320.0, 450.0)
    assert "CONFERÊNCIA" in pg.extract_text()


def test_validacao_detecta_pdf_base_com_tamanho_errado_e_sobreposicao(dados, tmp_path):
    from reportlab.pdfgen import canvas
    from grafizza import gabaritos
    a4 = tmp_path / "a4.pdf"
    c = canvas.Canvas(str(a4), pagesize=(210 * MM, 297 * MM))
    c.showPage()
    c.save()
    g = gabaritos.salvar({"nome": "errado", "pagina": {"largura_mm": 320, "altura_mm": 450}, "formato": "quadrado",
                          "corte_mm": {"largura": 40}, "plt": "X.PLT",
                          "posicoes": [{"n": 1, "x": 50, "y": 50}, {"n": 2, "x": 85, "y": 50}]}, base_pdf_origem=a4)
    erros = gabaritos.validar(g)["erros"]
    assert any("PDF-base tem 210.0 × 297.0 mm" in e for e in erros)
    assert any("se sobrepõem" in e for e in erros)


def test_texto_da_legenda_formatos(dados):
    """Modelo padrão pedido pelo operador e modelo personalizado (com número da folha)."""
    from grafizza import store
    from grafizza.pdfgen import texto_legenda
    g = {"corte_mm": {"largura": 30, "altura": 30}, "formato": "redondo", "status": "validado"}
    assert texto_legenda({"pedido": "2612150BXN198N", "unidades": 100}, g, 1, 2) == \
        ">ID Ped.: 2612150BXN198N_3x3cm_Red._100un._F01/02<"
    g5 = {"corte_mm": {"largura": 50, "altura": 50}, "formato": "quadrado", "status": "validado"}
    assert texto_legenda({"pedido": "2612150BXN198N", "unidades": 500}, g5, 8, 10) == \
        ">ID Ped.: 2612150BXN198N_5x5cm_Quad._500un._F08/10<"
    assert texto_legenda({"pedido": "2612150BXN198N", "unidades": 500}, g5, 8, 10, reposicao=True) == \
        ">ID Ped.: 2612150BXN198N_5x5cm_Quad._500un._F08/10-R<"
    g35 = {"corte_mm": {"largura": 35, "altura": 35}, "formato": "quadrado", "status": "validado"}
    assert "_3,5x3,5cm_" in texto_legenda({"pedido": "1", "unidades": 1000}, g35, 1, 15)
    store.atualizar_config(modelo_legenda="{pedido} | {tamanho} | {formato} | FOLHA {folha}/{total_folhas} | {xyz}")
    assert texto_legenda({"pedido": "9", "unidades": 1}, g, 3, 12) == "9 | 3x3cm | Redondo | FOLHA 03/12 | {xyz}"


def test_aviso_de_arte_pequena_mesmo_sem_molde(dados):
    """Arte de 150 px num adesivo de 3 cm: avisa (abaixo de 300 dpi). Arte de 1200 px: não avisa."""
    from grafizza import lote as L
    pequena = fazer_imagem(dados / "pequena.png", tamanho=(150, 150))
    grande = fazer_imagem(dados / "grande.png", tamanho=(1200, 1200))
    i1 = item("1", sku="Indiv-Adesiv-Redond-3x3-100", variacao="Redondo,100")
    i2 = item("2", sku="Indiv-Adesiv-Redond-3x3-100", variacao="Redondo,100")
    confirmar_arte(i1, pequena)
    confirmar_arte(i2, grande)
    lote = L.criar([i1, i2])
    a1, a2 = (L.analisar_item(lote, x) for x in lote["itens"])
    assert any(t.startswith("Resolução efetiva da arte ≈") for t in a1["avisos"])
    assert not any(t.startswith("Resolução") for t in a2["avisos"])


@pytest.mark.parametrize("formato", ["quadrado", "redondo"])
@pytest.mark.parametrize("fundo", [(255, 255, 255), (250, 220, 40)])
def test_enquadramento_automatico_nada_importante_fora_do_corte(dados, formato, fundo):
    """Arte retangular com texto colado na borda: tudo o que não é fundo fica DENTRO do corte (com folga) e a
    sangria fica com a cor de fundo da arte (como o conta-gotas)."""
    import math
    from PIL import Image, ImageDraw
    from grafizza import gabaritos, pdfgen
    g = gabaritos.salvar({"id": f"e-{formato}", "nome": "t", "pagina": {"largura_mm": 100, "altura_mm": 100},
                          "origem": "superior_esquerdo", "formato": formato, "corte_mm": {"largura": 30},
                          "plt": "T.PLT", "posicoes": [{"n": 1, "x": 50, "y": 50}]})
    im = Image.new("RGB", (1600, 1000), fundo)
    d = ImageDraw.Draw(im)
    d.rectangle((0, 420, 260, 580), fill=(220, 0, 0))            # "texto" vermelho colado na borda esquerda
    d.rectangle((1500, 60, 1600, 160), fill=(220, 0, 0))         # e outro no canto superior direito
    d.ellipse((600, 300, 1000, 700), fill=(0, 60, 220))         # logo azul
    arte = dados / f"borda_{formato}_{fundo[1]}.png"
    im.save(arte)
    it = {"pedido": "1", "unidades": 1, "arte": {"caminho": str(arte)}}
    plano = {"folhas": [{"gabarito_id": g["id"], "gabarito": "t", "plt": "T.PLT", "capacidade": 1}]}
    pdf = dados / "e.pdf"
    pdfgen.gerar_pdf_item(it, plano, {g["id"]: g}, pdf)
    img = renderizar(pdf, 0, 10)                                 # 10 px por mm, centro em (500, 500)
    px = img.load()

    def conteudo(p):
        return max(abs(p[c] - fundo[c]) for c in range(3)) > 60 and sum(p) < 700

    dentro_da_sangria = (lambda x, y: math.hypot(x - 500, y - 500) <= 155) if formato == "redondo" else \
        (lambda x, y: 345 <= x <= 655 and 345 <= y <= 655)           # ignora a borda da sangria contra o papel
    pts = [(x, y) for y in range(300, 700) for x in range(300, 700) if dentro_da_sangria(x, y) and conteudo(px[x, y])]
    vermelhos = [q for q in pts if px[q][0] > 150 and px[q][2] < 80 and px[q][1] < 80]
    azuis = [q for q in pts if px[q][2] > 150 and px[q][0] < 80]
    assert vermelhos and azuis                                   # o texto da borda NÃO foi cortado
    if formato == "redondo":
        assert max(math.hypot(x - 500, y - 500) for x, y in pts) <= 141   # dentro de 14,1 mm (corte 15 mm)
    else:
        assert all(359 <= x <= 641 and 359 <= y <= 641 for x, y in pts)   # dentro do quadrado com folga
    # sangria (entre o corte e 1 mm além) com a cor de fundo da arte
    for ang in range(0, 360, 15):
        r = 155                                                  # 15,5 mm do centro
        if formato == "quadrado":
            x, y = (500 + r, 500) if ang % 90 == 0 else (500 + r * math.cos(math.radians(ang)) / max(abs(math.cos(math.radians(ang))), abs(math.sin(math.radians(ang)))),
                                                         500 + r * math.sin(math.radians(ang)) / max(abs(math.cos(math.radians(ang))), abs(math.sin(math.radians(ang)))))
        else:
            x, y = 500 + r * math.cos(math.radians(ang)), 500 + r * math.sin(math.radians(ang))
        p = px[int(x), int(y)]
        assert max(abs(p[c] - fundo[c]) for c in range(3)) <= 12, (ang, p)


def _pdf_corel(destino, formato="redondo", tam=30, cols=9, linhas=12, passo=34, x0=24, y0=26, legenda=None, borda=False,
               raio=0):
    """Imita o PDF exportado do Corel: marcas pretas nos cantos + contornos de corte (traço fino, sem preenchimento)."""
    from reportlab.pdfgen import canvas
    c = canvas.Canvas(str(destino), pagesize=(320 * MM, 450 * MM))
    for x, y in ((6, 6), (314, 6), (6, 444), (314, 444)):
        c.rect((x - 2.5) * MM, (450 - y - 2.5) * MM, 5 * MM, 5 * MM, stroke=0, fill=1)
    c.setLineWidth(0.25)
    c.setStrokeColorRGB(1, 0, 1)
    centros = []
    for r in range(linhas):
        for k in range(cols):
            x, y = x0 + k * passo, y0 + r * passo
            centros.append((x, y))
            if formato == "redondo":
                c.circle(x * MM, (450 - y) * MM, tam / 2 * MM, stroke=1, fill=0)
            else:
                c.rect((x - tam / 2) * MM, (450 - y - tam / 2) * MM, tam * MM, tam * MM, stroke=1, fill=0)
    if borda:                                                     # borda de descarte em volta de todos os adesivos
        bx0, by0 = x0 - tam / 2 - 4, y0 - tam / 2 - 4
        bx1, by1 = x0 + (cols - 1) * passo + tam / 2 + 4, y0 + (linhas - 1) * passo + tam / 2 + 4
        if raio:
            c.roundRect(bx0 * MM, (450 - by1) * MM, (bx1 - bx0) * MM, (by1 - by0) * MM, raio * MM, stroke=1, fill=0)
        else:
            c.rect(bx0 * MM, (450 - by1) * MM, (bx1 - bx0) * MM, (by1 - by0) * MM, stroke=1, fill=0)
    for leg in (legenda if legenda and isinstance(legenda[0], (tuple, list)) else [legenda] if legenda else []):
        lx, ly, lw, lh = leg                                      # contorno de corte da mini legenda (x, y, larg, alt)
        if raio:
            c.roundRect((lx - lw / 2) * MM, (450 - ly - lh / 2) * MM, lw * MM, lh * MM, raio * MM, stroke=1, fill=0)
        else:
            c.rect((lx - lw / 2) * MM, (450 - ly - lh / 2) * MM, lw * MM, lh * MM, stroke=1, fill=0)
    c.showPage()
    c.save()
    return centros


@pytest.mark.parametrize("formato", ["redondo", "quadrado"])
def test_molde_a_partir_do_pdf_do_corel(dados, formato):
    from grafizza import gabaritos, referencia
    ref = dados / f"corel_{formato}.pdf"
    centros = _pdf_corel(ref, formato)
    r = referencia.ler(ref)
    assert (r["formato"], r["tamanho_mm"], len(r["posicoes"])) == (formato, 30.0, 108)
    assert r["pagina"] == {"largura_mm": 320.0, "altura_mm": 450.0}
    assert [(p["x"], p["y"]) for p in r["posicoes"]] == [(float(x), float(y)) for x, y in centros]  # ordem: linha a linha
    base = dados / "base.pdf"
    assert referencia.gerar_base(ref, base) == {"removidos": 108, "esperados": 108, "outros_cortes": 0}
    with pytest.raises(ValueError):                               # o PDF-base não tem mais contornos
        referencia.ler(base)
    g = gabaritos.salvar({"nome": "teste", "pagina": r["pagina"], "origem": "superior_esquerdo", "formato": formato,
                          "corte_mm": {"largura": r["tamanho_mm"]}, "posicoes": r["posicoes"], "legenda": r["legenda"],
                          "plt": "X.PLT"}, base_pdf_origem=base)
    v = gabaritos.validar(g)
    assert v["erros"] == [], v


def test_contorno_da_legenda_desenhado_no_corel(dados):
    """O retângulo da mini legenda vira a área da legenda (destacável) e sai do PDF-base."""
    from grafizza import referencia
    ref = dados / "corel_leg.pdf"
    _pdf_corel(ref, "redondo", legenda=(160, 438, 180, 8))
    r = referencia.ler(ref)
    assert r["legenda_do_corel"] is True and len(r["posicoes"]) == 108
    assert r["legenda"] == {"x": 160.0, "y": 438.0, "largura": 180.0, "altura": 8.0, "fonte_pt": 7, "rotacao": 0,
                            "destacavel": True}
    base = dados / "base_leg.pdf"
    referencia.gerar_base(ref, base)
    import pypdfium2 as pdfium
    d = pdfium.PdfDocument(str(base))
    assert len(list(d[0].get_objects())) == 4                     # só as 4 marcas
    d.close()


def _plt(centros, tam=30, formato="redondo", legenda=None, unid=40, transf=lambda x, y: (y, x), desloc=(800, 1200)):
    """Gera um PLT (HPGL) como a plotter veria: unidades de 1/40 mm, folha girada/espelhada e deslocada."""
    cmds = ["IN", "SP1"]

    def pt(x, y):
        tx, ty = transf(x, y)
        return f"{round((tx + desloc[0] / unid * 0 + desloc[0]) * unid)},{round((ty + desloc[1]) * unid)}"

    for cx, cy in centros:
        if formato == "redondo":
            pts = [(cx + tam / 2 * math.cos(2 * math.pi * k / 72), cy + tam / 2 * math.sin(2 * math.pi * k / 72)) for k in range(73)]
        else:
            h = tam / 2
            pts = [(cx - h, cy - h), (cx + h, cy - h), (cx + h, cy + h), (cx - h, cy + h), (cx - h, cy - h)]
        cmds.append("PU" + pt(*pts[0]))
        cmds.append("PD" + ",".join(pt(*q) for q in pts[1:]))
    for leg in (legenda if legenda and isinstance(legenda[0], (tuple, list)) else [legenda] if legenda else []):
        lx, ly, lw, lh = leg
        q = [(lx - lw / 2, ly - lh / 2), (lx + lw / 2, ly - lh / 2), (lx + lw / 2, ly + lh / 2), (lx - lw / 2, ly + lh / 2), (lx - lw / 2, ly - lh / 2)]
        cmds.append("PU" + pt(*q[0]))
        cmds.append("PD" + ",".join(pt(*v) for v in q[1:]))
    cmds.append("PU0,0")
    return ";".join(cmds) + ";"


import math  # noqa: E402


def test_conferencia_do_plt(dados):
    from grafizza import gabaritos, plt, referencia
    ref = dados / "corel_plt.pdf"
    centros = _pdf_corel(ref, "redondo", legenda=(160, 438, 180, 8))
    r = referencia.ler(ref)
    g = {"nome": "3x3", "formato": "redondo", "corte_mm": {"largura": 30, "altura": 30}, "posicoes": r["posicoes"],
         "legenda": r["legenda"], "plt": "SRA3_3X3_R108.PLT"}
    # PLT certo: folha girada na plotter e deslocada
    certo = plt.conferir(_plt(centros, legenda=(160, 438, 180, 8)), g, "SRA3_3X3_R108.PLT")
    assert certo["ok"], certo["itens"]
    # sem o contorno da legenda
    sem_leg = plt.conferir(_plt(centros), g, "SRA3_3X3_R108.PLT")
    assert not sem_leg["ok"] and any("legenda" in t for ok, t in sem_leg["itens"] if not ok)
    # PLT de outro tamanho (4x4)
    outro = plt.conferir(_plt(centros, tam=40), g, "SRA3_4X4.PLT")
    assert not outro["ok"] and "outro tamanho" in outro["resumo"]
    # espaçamento diferente (35 mm em vez de 34)
    errado = [(24 + (x - 24) * 35 / 34, 26 + (y - 26) * 35 / 34) for x, y in centros]
    esp = plt.conferir(_plt(errado, legenda=(160, 438, 180, 8)), g, "SRA3_3X3_R108.PLT")
    assert not esp["ok"] and any("NÃO conferem" in t for ok, t in esp["itens"])
    # quadrado no lugar de redondo
    quad = plt.conferir(_plt(centros, formato="quadrado", legenda=(160, 438, 180, 8)), g, "SRA3_3X3_R108.PLT")
    assert not quad["ok"] and any(t.startswith("Formato") for ok, t in quad["itens"] if not ok)
    # nome do arquivo diferente do cadastrado
    nome = plt.conferir(_plt(centros, legenda=(160, 438, 180, 8)), g, "OUTRO.PLT")
    assert not nome["ok"] and any("Nome do arquivo" in t for ok, t in nome["itens"])


def test_reimprimir_folha_com_marca_de_reposicao(dados):
    """Folha 8 de 15 com problema: sai um PDF só com ela, igual à original e marcada F08/15-R."""
    from grafizza import lote as L
    it = item("510001", sku="ADV40Q100", kits=10)                 # 1.000 un. -> 15 folhas de 70 (com brinde)
    confirmar_arte(it, fazer_imagem(dados / "a.png"))
    lote = L.criar([it])
    lote["completar_folha"] = True
    L.salvar(lote)
    original = L.gerar(lote["id"])
    pdf_orig = PdfReader(str(next(Path(original["pasta"]).rglob("PED-*.pdf"))))
    r = L.reimprimir(lote["id"], lote["itens"][0]["id"], [8])
    assert r["folhas"] == [8] and r["total"] == 15 and r["plts"] == ["DEMO_4X4_Q70.PLT"]
    assert r["pdf"].endswith("_REPOSICAO_F08.pdf") and r["pasta"] != original["pasta"]
    rep = PdfReader(str(Path(r["pasta"]) / r["pdf"]))
    assert len(rep.pages) == 1
    assert "_F08/15-R" in rep.pages[0].extract_text()
    assert "_F08/15" in pdf_orig.pages[7].extract_text() and "-R" not in pdf_orig.pages[7].extract_text()
    assert [c[1:] for c in colocacoes_imagens(rep.pages[0])] == [c[1:] for c in colocacoes_imagens(pdf_orig.pages[7])]
    assert L.carregar(lote["id"])["geracoes"][-1]["reposicao"] == "Pedido 510001: folha(s) 8"
    with pytest.raises(ValueError):
        L.reimprimir(lote["id"], lote["itens"][0]["id"], [16])


def _molde(tam, formato, plt):
    from grafizza import gabaritos
    n = int(300 // (tam + 4))
    return gabaritos.salvar({"id": f"m{tam}{formato[0]}", "nome": f"SRA3 {tam // 10}x{tam // 10} {formato}",
                             "status": "validado", "pagina": {"largura_mm": 320, "altura_mm": 450},
                             "origem": "superior_esquerdo", "formato": formato, "corte_mm": {"largura": tam},
                             "plt": plt, "posicoes": gabaritos.grade(n, 2, 12 + tam / 2, 30, tam + 4, tam + 4)})


def test_impressao_agrupada_por_tamanho_em_pastas(dados):
    """Pedidos de tamanhos misturados saem em pastas numeradas na ordem 3x3 -> 4x4 -> 5x5, uma por PLT."""
    from grafizza import lote as L
    _molde(30, "redondo", "SRA3_3X3_R.PLT")
    _molde(50, "quadrado", "SRA3_5X5_Q.PLT")
    a = fazer_imagem(dados / "a.png")
    itens = [item("A5", sku="X", variacao="5x5 cm Quadrado - 100 unidades"),
             item("B3", sku="X", variacao="3x3 cm Redondo - 100 unidades"),
             item("C4", sku="X", variacao="4x4 cm Quadrado - 100 unidades"),   # molde de exemplo (70)
             item("D3", sku="X", variacao="3x3 cm Redondo - 200 unidades"),
             item("E5", sku="X", variacao="5x5 cm Quadrado - 300 unidades")]
    for it in itens:
        confirmar_arte(it, a)
    lote = L.criar(itens)
    lote["completar_folha"] = True
    L.salvar(lote)
    r = L.gerar(lote["id"])
    assert r["gerados"] == 5
    assert [g["pasta"] for g in r["grupos"]] == ["1 - 3x3cm Redondo - SRA3_3X3_R.PLT",
                                                 "2 - 4x4cm Quadrado - DEMO_4X4_Q70.PLT",
                                                 "3 - 5x5cm Quadrado - SRA3_5X5_Q.PLT"]
    assert [(l["grupo"], l["pedido"]) for l in r["linhas"]] == [(1, "B3"), (1, "D3"), (2, "C4"), (3, "A5"), (3, "E5")]
    for g in r["grupos"]:
        assert (Path(r["pasta"]) / g["pasta"]).is_dir()
    assert sorted(p.parent.name[0] for p in Path(r["pasta"]).rglob("PED-*.pdf")) == ["1", "1", "2", "3", "3"]
    assert (Path(r["pasta"]) / r["linhas"][0]["pdf"]).exists()          # caminho relativo usado pela tela


def test_varias_planilhas_num_lote_sem_repetir_pedido(dados):
    """Shopee + TikTok + Mercado Livre num lote só; o pedido que vem também pelo UpSeller entra uma vez."""
    import openpyxl
    from grafizza import importacao
    from grafizza import lote as L
    import test_importacao as ti
    sh = ti._shopee(dados / "shopee.xlsx")
    tk = ti._tiktok(dados / "tiktok.xlsx")
    ml = ti._mercado_livre(dados / "ml.xlsx")
    wb = openpyxl.Workbook()                                           # UpSeller com o mesmo pedido da Shopee
    ws = wb.active
    ws.append(["Nº de Pedido da Plataforma", "Plataformas", "Nome da Loja no UpSeller", "SKU", "Variação", "Qtd. do Produto"])
    ws.append(["2612150BXN198N", "Shopee", "Shopee - Gui", "Indiv-Adesiv-Redond-3x3-100", "Redondo,100", "1"])
    ws.append(["2612170TTK0001", "TikTok", "TikTok - Gui", "Indiv-Adesiv-Quad-4x4-100", "Quadrado,100", "1"])
    up = dados / "upseller.xlsx"
    wb.save(up)
    entradas = []
    for arq in (sh, tk, ml, up):
        pv = importacao.previa(arq)
        entradas.append({"caminho": arq, "mapeamento": pv["mapeamento"], "linha_cabecalho": pv["linha_cabecalho"],
                         "nome_arquivo": arq.name, "canal": pv["canal"]})
    lote = L.importar_varios(entradas, nome="Dia 17")
    peds = [(i["pedido"], i["canal"]) for i in lote["itens"]]
    assert peds == [("2612150BXN198N", "Shopee"), ("2612160CYZ777A", "Shopee"), ("577301234567890123", "TikTok Shop"),
                    ("2000009876543210", "Mercado Livre"), ("2612170TTK0001", "TikTok (UpSeller)")]
    assert lote["repetidos_ignorados"] == ["2612150BXN198N"]
    assert lote["canais"] == ["Mercado Livre", "Shopee", "TikTok Shop", "UpSeller"]


def test_borda_de_descarte_nao_e_impressa(dados):
    """Retângulo de corte em volta dos adesivos (para soltar a matriz) sai do PDF-base; as marcas ficam."""
    from grafizza import referencia
    import pypdfium2 as pdfium
    ref = dados / "corel_borda.pdf"
    _pdf_corel(ref, "redondo", legenda=(160, 438, 180, 8), borda=True)
    r = referencia.ler(ref)
    assert r["borda_descarte"] is True and len(r["posicoes"]) == 108 and r["legenda_do_corel"] is True
    base = dados / "base_borda.pdf"
    res = referencia.gerar_base(ref, base)
    assert res["removidos"] == 108 and res["outros_cortes"] == 1
    d = pdfium.PdfDocument(str(base))
    assert len(list(d[0].get_objects())) == 4                     # só as 4 marcas
    d.close()


def test_padrao_sugerido_legenda_e_borda_arredondadas(dados):
    """Padrão sugerido: 3x3 com 3 mm entre adesivos, legenda 110 x 7 mm e borda de descarte, cantos de 1 mm."""
    from grafizza import referencia
    import pypdfium2 as pdfium
    ref = dados / "padrao.pdf"
    # 9 x 12 adesivos de 30 mm com passo de 33 mm; legenda 3 mm abaixo da última linha
    y_ult = 26 + 11 * 33
    _pdf_corel(ref, "redondo", cols=9, linhas=12, passo=33, x0=28, y0=26,
               legenda=(160, y_ult + 15 + 3 + 3.5, 110, 7), borda=True, raio=1)
    r = referencia.ler(ref)
    assert len(r["posicoes"]) == 108 and r["tamanho_mm"] == 30.0
    assert r["legenda_do_corel"] and (r["legenda"]["largura"], r["legenda"]["altura"]) == (110.0, 7.0)
    assert r["borda_descarte"] is True
    base = dados / "padrao_base.pdf"
    res = referencia.gerar_base(ref, base)
    assert res["removidos"] == 108
    d = pdfium.PdfDocument(str(base))
    assert len(list(d[0].get_objects())) == 4                     # só as marcas
    d.close()


def test_nome_do_plt_de_outro_tamanho_gera_alerta(dados):
    from grafizza import gabaritos
    base = {"nome": "t", "pagina": {"largura_mm": 320, "altura_mm": 450}, "formato": "redondo",
            "corte_mm": {"largura": 30}, "posicoes": [{"n": 1, "x": 50, "y": 50}]}
    errado = gabaritos.validar(gabaritos.normalizar({**base, "plt": "SRA3_4X4_Q70.PLT"}))["erros"]
    assert any("indica 4×4 cm" in e and "3×3 cm" in e for e in errado)
    certo = gabaritos.validar(gabaritos.normalizar({**base, "plt": "SRA3_3X3_R117.PLT"}))["erros"]
    assert not any("indica" in e for e in certo)
    sem_tamanho = gabaritos.validar(gabaritos.normalizar({**base, "plt": "redondo_pequeno.PLT"}))["erros"]
    assert not any("indica" in e for e in sem_tamanho)


def test_plt_em_outros_formatos_e_ilegivel_nao_trava(dados):
    """DMPL (U/D) e HPGL sem ';' são lidos; arquivo que não dá para ler só avisa, não bloqueia."""
    from grafizza import plt, referencia, gabaritos
    ref = dados / "corel_fmt.pdf"
    centros = _pdf_corel(ref, "redondo")
    r = referencia.ler(ref)
    g = {"nome": "3x3", "formato": "redondo", "corte_mm": {"largura": 30, "altura": 30}, "posicoes": r["posicoes"],
         "legenda": None, "plt": "X.PLT"}
    hpgl = _plt(centros)
    sem_ponto_virgula = hpgl.replace(";", "")
    assert plt.conferir(sem_ponto_virgula, g, "X.PLT")["ok"]
    dmpl = hpgl.replace("IN;SP1;", "").replace("PU", "U").replace("PD", "D").replace(";", " ")
    assert plt.conferir(dmpl, g, "X.PLT")["ok"]
    il = plt.conferir("\x00\x01lixo binario sem comandos", g, "X.PLT")
    assert il["ok"] is None and il["ilegivel"]
    v = gabaritos.validar(gabaritos.normalizar({**g, "pagina": {"largura_mm": 320, "altura_mm": 450},
                                                "plt_conferencia": {"ok": None, "arquivo": "X.PLT"}}))
    assert not any("NÃO confere" in e for e in v["erros"]) and any("Não consegui ler" in a for a in v["avisos"])


def test_plt_formato_camerapro_cameracut(dados):
    """Formato real do CameraCut/CamPro: 'IN FSIZE... CMD:...;TB26,... U x,y D x,y' em 1/40 mm, folha girada."""
    from grafizza import plt, referencia
    ref = dados / "corel_cc.pdf"
    centros = _pdf_corel(ref, "redondo", legenda=(160, 438, 110, 5), borda=True)
    r = referencia.ler(ref)
    g = {"nome": "3x3", "formato": "redondo", "corte_mm": {"largura": 30, "altura": 30}, "posicoes": r["posicoes"],
         "legenda": r["legenda"], "plt": "3x3cm_Red_Gabarito.plt"}
    hpgl = _plt(centros, legenda=(160, 438, 110, 5), transf=lambda x, y: (450 - y, x))
    corpo = hpgl.replace("IN;SP1;", "").replace("PU", "U").replace("PD", "D").replace(";", " ")
    cc = "IN FSIZE17440,12240 CMD:32,18000,12800,280,280;CMD:18,1;CMD:103,0;CMD:35,2,1,0;TB26,17440,12240 " + corpo
    res = plt.conferir(cc, g, "3x3cm_Red_Gabarito.plt")
    assert res["ok"], res["itens"]


def test_registro_inclui_geracoes_antigas(dados):
    from grafizza import lote as L, registro
    it = item("710002", kits=7)
    confirmar_arte(it, fazer_imagem(dados / "a.png"))
    lote = L.criar([it])
    r = L.gerar(lote["id"])
    registro._arquivo().unlink()  # como se a geração fosse de antes do registro existir
    L.preencher_registro_antigo()
    evs = registro.eventos()
    assert [e["tipo"] for e in evs] == ["geracao"] and evs[0]["folhas"] == registro.folhas_da_geracao(r) >= 1
    assert evs[0]["pedidos"] == ["710002"]


def test_trocar_pasta_dos_pdfs(dados):
    from grafizza import config, lote as L
    it = item("710003", kits=7)
    confirmar_arte(it, fazer_imagem(dados / "a.png"))
    lote = L.criar([it])
    r1 = L.gerar(lote["id"])
    nova = dados / "Area de Trabalho" / "Grafizza - Impressão"
    config.definir_pasta_saida(str(nova))
    r2 = L.gerar(lote["id"])
    assert Path(r2["pasta"]).resolve().is_relative_to(nova.resolve())
    assert config.dentro_da_saida(r1["pasta"]) and config.dentro_da_saida(r2["pasta"])
    assert not config.dentro_da_saida(dados / "outra")
    L.definir_senha("teste123")
    L.apagar_geracao(lote["id"], r1["pasta"], "teste123")  # a geração da pasta antiga ainda pode ser apagada
    assert not Path(r1["pasta"]).exists()
    with pytest.raises(ValueError):
        config.definir_pasta_saida("pasta-sem-caminho-completo")
    config.definir_pasta_saida(None)
    assert config.pasta_saida() == config.pasta_saida_padrao()


def test_plt_quadrado_com_voltinhas_do_blade_offset():
    """Quadrado no PLT do CameraCut: só pontos nos cantos (todos à mesma distância do centro) e voltinhas do
    blade offset que passam ~0,35 mm do canto. Tem que ser lido como quadrado de 70 mm, não como círculo de 70,7."""
    from grafizza import plt
    def quadrado(x0, y0, L=2800, o=14):     # unidades de 1/40 mm, mesmo desenho do CameraCut
        x1, y1 = x0 + L, y0 + L
        return [(x0, y0 - o), (x0, y1 + o - 0), (x0 + 7, y1 - 2), (x0 + 12, y1 - 7), (x0 + o, y1),
                (x1 + o, y1), (x1 + 12, y1 - 7), (x1 + 7, y1 - 12), (x1, y1 - o),
                (x1, y0 - o + 0), (x1 - 7, y0 - 12 + 2), (x1 - 12, y0 - 7), (x1 - o, y0),
                (x0 - o, y0), (x0 - 12, y0 + 7), (x0 - 7, y0 + 12), (x0, y0 + o), (x0, y0 + 28)]
    fs = plt.formas([quadrado(1560, 400), quadrado(4440, 400)], 40)
    for f in fs:
        assert not f["redondo"]
        assert abs(f["w"] - 70.0) < 0.05 and abs(f["h"] - 70.0) < 0.05
    assert abs((fs[1]["cx"] - fs[0]["cx"]) - 72.0) < 0.05


def test_concluir_e_reabrir_lote(dados):
    from grafizza import lote as L, registro
    lote = L.criar([item("990001", kits=7)])
    assert next(x for x in L.listar() if x["id"] == lote["id"])["concluido_em"] is None
    L.concluir(lote["id"])
    x = next(x for x in L.listar() if x["id"] == lote["id"])
    assert x["concluido_em"] and x["prontos"] is None          # concluído não é analisado
    L.concluir(lote["id"], False)
    assert next(x for x in L.listar() if x["id"] == lote["id"])["concluido_em"] is None
    assert [e["tipo"] for e in registro.eventos()][-2:] == ["lote_concluido", "lote_reaberto"]


def test_duas_mini_legendas_em_cima_e_embaixo(dados):
    """Molde com a mini legenda também em cima: o Grafizza acha as duas, tira as duas do PDF-base,
    confere as duas no PLT e, no modo normal, imprime o mesmo texto nas duas."""
    from grafizza import gabaritos, plt, referencia
    ref = dados / "corel_2leg.pdf"
    legs = [(160, 438, 110, 5), (160, 12, 110, 5)]
    centros = _pdf_corel(ref, "redondo", y0=40, linhas=11, legenda=legs)
    r = referencia.ler(ref)
    assert r["legenda"]["y"] == 438.0 and r["legenda_topo"]["y"] == 12.0 and r["legenda_topo"]["destacavel"]
    base = dados / "base_2leg.pdf"
    referencia.gerar_base(ref, base)
    import pypdfium2 as pdfium
    d = pdfium.PdfDocument(str(base))
    assert len(list(d[0].get_objects())) == 4                     # só as 4 marcas: as duas legendas saíram
    d.close()
    g = gabaritos.salvar({"nome": "2leg", "pagina": r["pagina"], "origem": "superior_esquerdo", "formato": "redondo",
                          "corte_mm": {"largura": 30}, "posicoes": r["posicoes"], "legenda": r["legenda"],
                          "legenda_topo": r["legenda_topo"], "plt": "X.PLT"}, base_pdf_origem=base)
    assert gabaritos.validar(g)["erros"] == []
    certo = plt.conferir(_plt(centros, legenda=legs), g, "X.PLT")
    assert certo["ok"], certo["itens"]
    assert any("mini legenda de cima: confere" in t for _, t in certo["itens"])
    sem_cima = plt.conferir(_plt(centros, legenda=legs[:1]), g, "X.PLT")
    assert not sem_cima["ok"] and any("de cima: não encontrado" in t for _, t in sem_cima["itens"])


def test_quadrado_de_cantos_arredondados_e_quadrado(dados):
    """Quadrado com cantos arredondados tem curvas nos cantos, mas lados retos: é quadrado, não redondo."""
    from reportlab.pdfgen import canvas
    from grafizza import referencia
    ref = dados / "quad_arred.pdf"
    c = canvas.Canvas(str(ref), pagesize=(320 * MM, 450 * MM))
    for x, y in ((6, 6), (314, 6), (6, 444), (314, 444)):
        c.rect((x - 2.5) * MM, (450 - y - 2.5) * MM, 5 * MM, 5 * MM, stroke=0, fill=1)
    c.setLineWidth(0.5); c.setStrokeColorRGB(1, 0, 1)
    for r in range(4):
        for k in range(4):
            x, y = 40 + k * 45, 40 + r * 45
            c.roundRect((x - 20) * MM, (450 - y - 20) * MM, 40 * MM, 40 * MM, 2 * MM, stroke=1, fill=0)
    c.showPage(); c.save()
    r = referencia.ler(ref)
    assert (r["formato"], r["tamanho_mm"], len(r["posicoes"])) == ("quadrado", 40.0, 16)


@pytest.mark.parametrize("tam", [30, 40, 50, 60, 70, 80])
@pytest.mark.parametrize("raio", [0, 1, 1.5, 2, 3, 5])
def test_quadrado_arredondado_em_qualquer_tamanho(dados, tam, raio):
    from reportlab.pdfgen import canvas
    from grafizza import referencia
    ref = dados / f"q{tam}_{raio}.pdf"
    c = canvas.Canvas(str(ref), pagesize=(320 * MM, 450 * MM))
    for x, y in ((6, 6), (314, 6), (6, 444), (314, 444)):
        c.rect((x - 2.5) * MM, (450 - y - 2.5) * MM, 5 * MM, 5 * MM, stroke=0, fill=1)
    c.setLineWidth(0.5); c.setStrokeColorRGB(1, 0, 1)
    for r in range(2):
        for k in range(2):
            x, y = 40 + k * (tam + 3), 60 + r * (tam + 3)
            if raio:
                c.roundRect((x - tam / 2) * MM, (450 - y - tam / 2) * MM, tam * MM, tam * MM, raio * MM, stroke=1, fill=0)
            else:
                c.rect((x - tam / 2) * MM, (450 - y - tam / 2) * MM, tam * MM, tam * MM, stroke=1, fill=0)
    c.showPage(); c.save()
    r = referencia.ler(ref)
    assert (r["formato"], r["tamanho_mm"]) == ("quadrado", float(tam))
