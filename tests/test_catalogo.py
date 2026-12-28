"""Catálogo real: 3x3 a 8x8 cm, redondo/quadrado, kits de 100, 200, 300, 500 e 1000."""
from conftest import item


def test_variacoes_do_catalogo_sao_reconhecidas_sem_cadastrar_sku(dados):
    from grafizza import lote as L
    lote = L.criar([
        item("1", sku="SEM-CADASTRO", variacao="4x4 cm Redondo - 100 unidades"),
        item("2", sku="SEM-CADASTRO", variacao="Quadrado 8x8cm 1000un", kits=2),
        item("3", sku="SEM-CADASTRO", variacao="3x3 cm - 500 unidades"),          # formato combinado no chat
        item("4", sku="SEM-CADASTRO", variacao="4x4 cm Redondo - 150 unidades"),  # fora do catálogo
        item("5", sku="SEM-CADASTRO", variacao="9x9 cm Quadrado - 100 unidades"), # fora do catálogo
    ])
    a, b, c, d, e = lote["itens"]
    assert (a["regra_status"], a["tamanho_mm"], a["formato"], a["unidades"]) == ("catalogo", 40, "redondo", 100)
    assert (b["regra_status"], b["tamanho_mm"], b["formato"], b["unidades"]) == ("catalogo", 80, "quadrado", 2000)
    assert (c["regra_status"], c["tamanho_mm"], c["formato"], c["formato_escolher"]) == ("catalogo", 30, None, True)
    assert d["regra_status"] == e["regra_status"] == "desconhecida"
    pend = L.analisar_item(lote, c)["pendencias"]
    assert "Escolha o formato (redondo ou quadrado)." in pend and not any("Variação" in p for p in pend)
    # o formato escolhido na linha é mantido ao reaplicar a tabela
    c["formato"] = "quadrado"
    L.reaplicar_skus(lote)
    assert lote["itens"][2]["formato"] == "quadrado"


def test_cobertura_do_catalogo_com_gabarito_de_70(dados):
    from grafizza import gabaritos, paginacao, skus
    cat = skus.catalogo()
    lin = {(l["formato"], l["tamanho_mm"]): l for l in paginacao.cobertura(cat, gabaritos.listar())}
    assert lin[("redondo", 40)]["gabarito"] is None           # só existe o 4x4 quadrado (demo)
    q = {c["quantidade"]: (c["cheias"], c["resto"], c["situacao"]) for c in lin[("quadrado", 40)]["quantidades"]}
    assert q == {100: (1, 30, "falta_parcial"), 200: (2, 60, "falta_parcial"), 300: (4, 20, "falta_parcial"),
                 500: (7, 10, "falta_parcial"), 1000: (14, 20, "falta_parcial")}
    # cadastrando um parcial de 20, 300 e 1000 passam a sair exatos
    demo = gabaritos.carregar(gabaritos.ID_DEMO)
    gabaritos.salvar({**demo, "id": "p20", "tipo": "parcial", "plt": "Q20.PLT", "posicoes": demo["posicoes"][:20]})
    lin = {(l["formato"], l["tamanho_mm"]): l for l in paginacao.cobertura(cat, gabaritos.listar())}
    q = {c["quantidade"]: c["situacao"] for c in lin[("quadrado", 40)]["quantidades"]}
    assert q[300] == q[1000] == "parcial" and q[100] == "falta_parcial"


def test_salvar_catalogo(dados):
    from grafizza import skus
    c = skus.salvar_catalogo({"tamanhos_mm": "30, 40,50", "quantidades": "100;200", "formatos": ["redondo"]})
    assert c == {"tamanhos_mm": [30, 40, 50], "quantidades": [100, 200], "formatos": ["redondo"]}
    assert skus.catalogo()["quantidades"] == [100, 200]


def test_extras_por_padrao_em_lotes_novos(dados):
    from grafizza import lote as L
    from grafizza import store
    from conftest import confirmar_arte, fazer_imagem
    it = item("10", sku="X", variacao="4x4 cm Quadrado - 300 unidades")
    confirmar_arte(it, fazer_imagem(dados / "a.png"))
    store.atualizar_config(completar_folha_padrao=True)  # padrão do programa instalado
    lote = L.criar([it])
    assert lote["completar_folha"] is True
    plano = L.analisar_item(lote, lote["itens"][0])["plano"]
    assert (plano["status"], plano["n_folhas"], plano["impressas"], plano["extras"]) == ("ok", 5, 350, 50)
    # desligável por pedido
    lote["itens"][0]["completar_folha"] = False
    assert L.analisar_item(lote, lote["itens"][0])["plano"]["status"] == "pendente"
    # e desligável como padrão
    store.atualizar_config(completar_folha_padrao=False)
    assert L.criar([item("11", sku="X", variacao="4x4 cm Quadrado - 300 unidades")])["completar_folha"] is False


def test_pedido_real_upseller_tamanho_no_sku(dados):
    """Pedido real: SKU 'Indiv-Adesiv-Redond-3x3-100', variação 'Redondo,100', 1 kit."""
    from grafizza import lote as L
    from grafizza.skus import interpretar_item
    assert interpretar_item("Indiv-Adesiv-Redond-3x3-100", "Redondo,100") == \
        {"tamanho_mm": 30, "formato": "redondo", "unidades_kit": 100}
    assert interpretar_item("Indiv-Adesiv-Quad-5x5-500", "Quadrado,500") == \
        {"tamanho_mm": 50, "formato": "quadrado", "unidades_kit": 500}
    # a variação (escolha do cliente) prevalece sobre o SKU
    assert interpretar_item("Adesiv-Redond-3x3-100", "Quadrado,200")["formato"] == "quadrado"
    assert interpretar_item("Adesiv-Redond-3x3-100", "Quadrado,200")["unidades_kit"] == 200
    # número solto fora do catálogo não vira quantidade
    assert interpretar_item("Adesiv-3x3", "Redondo,150")["unidades_kit"] is None
    lote = L.criar([item("2612150BXN198N", sku="Indiv-Adesiv-Redond-3x3-100", variacao="Redondo,100")])
    it = lote["itens"][0]
    assert (it["pedido"], it["regra_status"], it["tamanho_mm"], it["formato"], it["unidades"]) == \
        ("2612150BXN198N", "catalogo", 30, "redondo", 100)


def test_regra_lembrada_sem_formato_quando_o_anuncio_nao_diz(dados):
    from conftest import item
    from grafizza import lote as L, skus, web
    it = item("P1", sku="Adesiv-4x4-50un", variacao="4x4cm - 50 unidades")
    lote = L.criar([it])
    c = web.app.test_client()
    r = c.post(f"/api/lotes/{lote['id']}/itens/{lote['itens'][0]['id']}/confirmar-variacao",
               json={"tamanho_mm": 40, "unidades_kit": 50, "formato": "redondo", "salvar_regra": True})
    assert r.status_code == 200 and r.get_json()["itens"][0]["formato"] == "redondo"
    regra = next(x for x in skus.listar() if x["sku"] == "Adesiv-4x4-50un")
    assert regra["formato"] == "escolher"                           # não grava o formato deste cliente
    novo = L.criar([item("P2", sku="Adesiv-4x4-50un", variacao="4x4cm - 50 unidades")])["itens"][0]
    assert novo["tamanho_mm"] == 40 and novo["unidades_kit"] == 50 and novo["formato_escolher"] and not novo["formato"]
