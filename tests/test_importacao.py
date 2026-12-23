"""Importação de Excel/CSV, mapeamento salvo e IDs como texto."""
import openpyxl

from grafizza import importacao


def _xlsx(caminho):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["Nº de Pedido da Plataforma", "SKU", "Nome da Variação", "Quantidade", "ID do Item"])
    ws.append(["000123", "ADV40Q", "Quadrado", 2, "0099"])
    ws.append(["000123", "ADV40Q100", "Quadrado", 1, "0100"])   # mesmo pedido em outra linha
    ws.append([4567, "ADV40Q", "", 3, ""])
    ws.cell(4, 1).number_format = "000000"                      # número exibido com zeros no Excel
    ws.append([None, "ADV40", "Redondo", 1, ""])                # continuação do pedido anterior
    ws.append(["241216ABCD99", "ADV40Q", "", "1", ""])
    wb.save(caminho)
    return caminho


def test_xlsx_preserva_ids_e_mapeamento_salvo(dados):
    from grafizza import lote as L
    arq = _xlsx(dados / "upseller.xlsx")
    pv = importacao.previa(arq)
    assert pv["linha_cabecalho"] == 1 and pv["total_linhas"] == 5
    m = pv["mapeamento"]
    assert m == {"pedido": "Nº de Pedido da Plataforma", "sku": "SKU", "variacao": "Nome da Variação",
                 "quantidade": "Quantidade", "ident": "ID do Item"}
    lote = L.importar_arquivo(arq, m)
    peds = [(i["pedido"], i["sku"], i["kits"], i["ident"]) for i in lote["itens"]]
    assert peds == [("000123", "ADV40Q", 2, "0099"), ("000123", "ADV40Q100", 1, "0100"),
                    ("004567", "ADV40Q", 3, ""), ("004567", "ADV40", 1, ""), ("241216ABCD99", "ADV40Q", 1, "")]
    assert lote["itens"][0]["unidades"] == 100
    # o mapeamento fica salvo para o próximo lote, mesmo com nomes de coluna "estranhos"
    m2 = {"pedido": "Nº de Pedido da Plataforma", "sku": "SKU", "variacao": "ID do Item",
          "quantidade": "Quantidade"}
    L.importar_arquivo(arq, m2)
    assert importacao.previa(arq)["mapeamento"]["variacao"] == "ID do Item"


def test_csv_ponto_e_virgula_cp1252(dados):
    arq = dados / "pedidos.csv"
    arq.write_bytes("Pedido;SKU;Variação;Qtd\n0001;ADV40Q;Quadrado;2\n0001;ADV40Q;Redondo;1\n".encode("cp1252"))
    pv = importacao.previa(arq)
    assert pv["mapeamento"]["pedido"] == "Pedido" and pv["mapeamento"]["variacao"] == "Variação"
    itens = importacao.extrair_itens(arq, pv["mapeamento"])
    assert [(i["pedido"], i["kits"], i["variacao"]) for i in itens] == [("0001", 2, "Quadrado"), ("0001", 1, "Redondo")]


def test_interpretar_variacao():
    from grafizza.skus import interpretar_variacao as iv
    assert iv("Redondo 5x5cm - 50 unidades") == {"tamanho_mm": 50, "formato": "redondo", "unidades_kit": 50}
    assert iv("30x30 mm quadrado") == {"tamanho_mm": 30, "formato": "quadrado", "unidades_kit": None}
    assert iv("8 cm") ["tamanho_mm"] == 80


def test_previa_interpretada_pedido_real_upseller(dados):
    """Exportação do UpSeller (muitas colunas, cabeçalho vazio no meio, tamanho só no SKU)."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["Nº de Pedido da Plataforma", "Nº de Pedido", "Plataformas", "Estado do Pedido", None,
               "Nome do Anúncio", "SKU", "Variação", "Quantidade"])
    ws.append(["2612150BXN198N", "UPEPDS010307", "Shopee", "Enviado", "", "Adesivo",
               "Indiv-Adesiv-Redond-3x3-100", "Redondo,100", 1])
    arq = dados / "Export_Order.xlsx"
    wb.save(arq)
    pv = importacao.previa(arq)
    assert pv["mapeamento"]["pedido"] == "Nº de Pedido da Plataforma"   # número da Shopee, não o do UpSeller
    assert pv["mapeamento"]["quantidade"] == "Quantidade"
    r = importacao.interpretar_previa(arq, pv["mapeamento"])
    (it,) = r["itens"]
    assert (it["pedido"], it["tamanho_mm"], it["formato"], it["unidades"], it["regra_status"]) == \
        ("2612150BXN198N", 30, "redondo", 100, "catalogo")


def test_quantidade_em_formatos_variados():
    from grafizza.importacao import _qtd
    assert [_qtd(x) for x in ("1", "1,0", "x1", "× 2", "2 un.", "1.000", "", "abc", 3, 2.0)] == \
        [1, 1, 1, 2, 2, 1000, 0, 0, 3, 2]


def test_prefere_coluna_quantidade_exata():
    m = importacao.sugerir_mapeamento(["Nº de Pedido da Plataforma", "Quantidade de Produtos", "Valor Total", "Quantidade"])
    assert m["quantidade"] == "Quantidade"


def test_campos_de_conferencia_upseller(dados):
    """Data/hora, cliente e valor vêm junto, sem confundir com 'Frete do Comprador' ou 'Hora do Pagamento'."""
    import datetime as dt
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["Nº de Pedido da Plataforma", "Hora do Pedido", "Hora do Pagamento", "Valor do Pedido",
               "Valor Total de Produtos", "Frete do Comprador", "Nome de Usuário do Comprador", "SKU", "Variação", "Quantidade"])
    ws.append(["2612150BXN198N", dt.datetime(2026, 12, 15, 2, 47, 19), "2026-12-15 02:47:25", 15.9, 15.9, 0.0,
               "cliente_exemplo", "Indiv-Adesiv-Redond-3x3-100", "Redondo,100", 1])
    arq = dados / "Export_Order_completo.xlsx"
    wb.save(arq)
    pv = importacao.previa(arq)
    m = pv["mapeamento"]
    assert (m["data_pedido"], m["cliente"], m["valor"]) == ("Hora do Pedido", "Nome de Usuário do Comprador", "Valor do Pedido")
    (it,) = importacao.interpretar_previa(arq, m)["itens"]
    assert (it["data_pedido"], it["cliente"], it["valor"], it["unidades"]) == ("2026-12-15T02:47:19", "cliente_exemplo", "15.9", 100)


def test_upseller_quantidade_mapeada_vazia_e_notas_do_comprador(dados):
    """Planilha real: 'quantidade mapeada' vem vazia e 'Notas do Comprador' não é o nome do cliente."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["Nº de Pedido da Plataforma", "Hora do Pedido", "Valor do Pedido", "Notas do Comprador",
               "Nome do Comprador", "SKU", "Variação", "quantidade mapeada", "Qtd. do Produto"])
    ws.append(["2612150BXN198N", "2026-12-15 02:47:19", 15.9, "capricha!", "cliente_exemplo",
               "Indiv-Adesiv-Redond-3x3-100", "Redondo,100", "", "1"])
    arq = dados / "Export_Order_real.xlsx"
    wb.save(arq)
    m = importacao.previa(arq)["mapeamento"]
    assert m["quantidade"] == "Qtd. do Produto"
    assert m["cliente"] == "Nome do Comprador"
    (it,) = importacao.interpretar_previa(arq, m)["itens"]
    assert it["unidades"] == 100


def _shopee(caminho):
    """Planilha no formato da exportação da Central do Vendedor da Shopee (Meus Pedidos -> Exportar)."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["ID do pedido", "Status do pedido", "Motivo do cancelamento", "Status da Devolução / Reembolso",
               "Nome de usuário (comprador)", "Data de criação do pedido", "Hora do pagamento do pedido",
               "Nº de referência do SKU principal", "Nome do Produto", "Número de referência SKU", "Nome da variação",
               "Preço original", "Preço acordado", "Quantidade", "Returned quantity", "Subtotal do produto",
               "Valor Total", "Nome do destinatário", "Telefone", "Cidade", "UF"])
    ws.append(["2612150BXN198N", "Concluído", "", "", "cliente_exemplo", "2026-12-15 02:47", "2026-12-15 02:47",
               "Indiv-Adesiv", "Adesivos Personalizados 3x3cm", "Indiv-Adesiv-Redond-3x3-100", "Redondo,100",
               "15.9", "15.9", "1", "0", "15.9", "15.9", "", "", "", ""])
    ws.append(["2612160CYZ777A", "A enviar", "", "", "outro_cliente", "2026-12-16 10:10", "2026-12-16 10:11",
               "Indiv-Adesiv", "Adesivos Personalizados 5x5cm", "Indiv-Adesiv-Quad-5x5-500", "Quadrado,500",
               "59.9", "59.9", "2", "0", "119.8", "119.8", "", "", "", ""])
    wb.save(caminho)
    return caminho


def test_planilha_exportada_da_shopee(dados):
    arq = _shopee(dados / "Order.all.20261216.xlsx")
    pv = importacao.previa(arq)
    m = pv["mapeamento"]
    assert m["pedido"] == "ID do pedido" and m["quantidade"] == "Quantidade"
    assert m["cliente"] == "Nome de usuário (comprador)" and m["data_pedido"] == "Data de criação do pedido"
    assert m["valor"] == "Valor Total" and m["variacao"] == "Nome da variação"
    r = importacao.interpretar_previa(arq, m)["itens"]
    assert [(i["pedido"], i["tamanho_mm"], i["formato"], i["unidades"], i["regra_status"]) for i in r] == [
        ("2612150BXN198N", 30, "redondo", 100, "catalogo"), ("2612160CYZ777A", 50, "quadrado", 1000, "catalogo")]


def test_lembra_um_mapeamento_para_cada_planilha(dados):
    """Depois de importar do UpSeller e da Shopee, cada planilha volta com o seu próprio mapeamento."""
    from grafizza import lote as L
    up = _xlsx(dados / "upseller.xlsx")
    sh = _shopee(dados / "shopee.xlsx")
    m_up = dict(importacao.previa(up)["mapeamento"], variacao="ID do Item")   # escolha diferente do automático
    L.importar_arquivo(up, m_up)
    L.importar_arquivo(sh, importacao.previa(sh)["mapeamento"])
    assert importacao.previa(up)["mapeamento"]["variacao"] == "ID do Item"   # não foi apagado pela Shopee
    assert importacao.previa(sh)["mapeamento"]["pedido"] == "ID do pedido"


def _tiktok(caminho, ingles=True):
    """Exportação do TikTok Shop: cabeçalho e, logo abaixo, uma linha que descreve cada campo."""
    wb = openpyxl.Workbook()
    ws = wb.active
    if ingles:
        ws.append(["Order ID", "Order Status", "SKU ID", "Seller SKU", "Product Name", "Variation", "Quantity",
                   "Sku Quantity of return", "SKU Unit Original Price", "Order Amount", "Created Time", "Paid Time",
                   "Buyer Username", "Buyer Message", "Recipient", "Phone #"])
        ws.append(["Platform unique order ID.", "Order status.", "Platform SKU ID.", "Seller SKU.", "Product name.",
                   "Variation.", "Quantity of SKU.", "Returned quantity.", "Original price.", "Order amount.",
                   "Created time.", "Paid time.", "Buyer username.", "Buyer message.", "Recipient.", "Phone."])
    else:
        ws.append(["ID do pedido", "Status do pedido", "ID do SKU", "SKU do vendedor", "Nome do produto", "Variação",
                   "Quantidade", "Quantidade devolvida", "Preço original", "Valor do pedido", "Hora de criação",
                   "Hora do pagamento", "Nome de usuário do comprador", "Mensagem do comprador", "Destinatário", "Telefone"])
    ws.append(["577301234567890123", "Shipped", "1729384756", "Indiv-Adesiv-Redond-4x4-200", "Adesivo 4x4",
               "Redondo, 200", "1", "0", "29.90", "29.90", "16/12/2026 09:15:00", "16/12/2026 09:16:00",
               "cliente_tiktok", "faz caprichado", "", ""])
    wb.save(caminho)
    return caminho


def _mercado_livre(caminho):
    """Relatório de vendas do Mercado Livre: títulos, linha de grupos e depois o cabeçalho."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["Vendas"])
    ws.append(["Período: 01/12/2026 - 16/12/2026"])
    ws.append([])
    ws.append(["Vendas", None, None, None, "Anúncios", None, None, None, None, "Comprador"])
    ws.append(["N.º de venda", "Data da venda", "Estado", "Unidades", "SKU", "# de anúncio", "Título do anúncio",
               "Variação", "Receita por produtos (BRL)", "Comprador", "Total (BRL)"])
    ws.append([2000009876543210, "16 de dezembro de 2026 10:20 hs.", "Entregue", 2, "Indiv-Adesiv-Quad-6x6-300",
               "MLB1234567", "Adesivos personalizados", "Formato: Quadrado | Quantidade: 300", 89.8, "Cliente ML", 89.8])
    wb.save(caminho)
    return caminho


def test_planilha_tiktok_shop_ingles_com_linha_de_descricao(dados):
    arq = _tiktok(dados / "tiktok.xlsx")
    pv = importacao.previa(arq)
    m = pv["mapeamento"]
    assert pv["canal"] == "TikTok Shop"
    assert (m["pedido"], m["sku"], m["variacao"], m["quantidade"]) == ("Order ID", "Seller SKU", "Variation", "Quantity")
    assert (m["cliente"], m["data_pedido"], m["valor"]) == ("Buyer Username", "Created Time", "Order Amount")
    (it,) = importacao.interpretar_previa(arq, m)["itens"]       # a linha de descrição não vira pedido
    assert (it["pedido"], it["tamanho_mm"], it["formato"], it["unidades"]) == ("577301234567890123", 40, "redondo", 200)


def test_planilha_tiktok_shop_portugues(dados):
    arq = _tiktok(dados / "tiktok_pt.xlsx", ingles=False)
    pv = importacao.previa(arq)
    m = pv["mapeamento"]
    assert pv["canal"] == "TikTok Shop"
    assert (m["pedido"], m["sku"], m["quantidade"], m["cliente"]) == ("ID do pedido", "SKU do vendedor", "Quantidade",
                                                                      "Nome de usuário do comprador")
    (it,) = importacao.interpretar_previa(arq, m)["itens"]
    assert it["unidades"] == 200 and it["tamanho_mm"] == 40


def test_planilha_mercado_livre(dados):
    arq = _mercado_livre(dados / "Vendas_BR.xlsx")
    pv = importacao.previa(arq)
    m = pv["mapeamento"]
    assert pv["linha_cabecalho"] == 5 and pv["canal"] == "Mercado Livre"
    assert (m["pedido"], m["quantidade"], m["sku"], m["variacao"]) == ("N.º de venda", "Unidades", "SKU", "Variação")
    assert (m["cliente"], m["data_pedido"], m["valor"]) == ("Comprador", "Data da venda", "Total (BRL)")
    (it,) = importacao.interpretar_previa(arq, m)["itens"]
    assert (it["pedido"], it["kits"], it["tamanho_mm"], it["formato"], it["unidades"]) == \
        ("2000009876543210", 2, 60, "quadrado", 600)


def test_canais_reconhecidos(dados):
    assert importacao.previa(_xlsx(dados / "u.xlsx"))["canal"] == "UpSeller"  # tem "Nº de Pedido da Plataforma"
    assert importacao.previa(_shopee(dados / "s.xlsx"))["canal"] == "Shopee"


def test_sku_da_variacao_e_nunca_o_principal(dados):
    """Com as duas colunas, vale o SKU da variação; o principal só entra se for o único."""
    m = importacao.sugerir_mapeamento(["ID do pedido", "Nº de referência do SKU principal", "Número de referência SKU", "Quantidade"])
    assert m["sku"] == "Número de referência SKU"
    m = importacao.sugerir_mapeamento(["ID do pedido", "Nº de referência do SKU principal", "Quantidade"])
    assert m["sku"] == "Nº de referência do SKU principal"
    m = importacao.sugerir_mapeamento(["Order ID", "SKU ID", "Seller SKU", "Quantity"])
    assert m["sku"] == "Seller SKU"


def test_canal_pelo_numero_do_pedido(dados):
    from grafizza.importacao import canal_pelo_pedido
    from grafizza import lote as L
    assert canal_pelo_pedido("2612150BXN198N") == "Shopee"
    assert canal_pelo_pedido("578123456789012345") == "TikTok Shop"
    assert canal_pelo_pedido("#2000012345678901") == "Mercado Livre"
    assert canal_pelo_pedido("PED-001") == ""
    # lote antigo, importado do UpSeller antes de existir a coluna Canal
    lote = L.criar([{"id": "a1", "linha": 2, "pedido": "2612150BXN198N", "sku": "X", "variacao": "", "kits": 1}],
                   mapeamento={"pedido": "Nº de Pedido da Plataforma", "sku": "SKU", "quantidade": "Qtd."})
    assert L.carregar(lote["id"])["itens"][0]["canal"] == "Shopee (UpSeller)"


def test_shopee_direto_pula_cancelados_e_nao_pagos(dados):
    """Planilha exportada direto da Shopee (aba Todos): só entram os pedidos para produzir."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["ID do pedido", "Status do pedido", "Nº de referência do SKU principal", "Nome do Produto",
               "Número de referência SKU", "Nome da variação", "Quantidade", "Returned quantity",
               "Nome de usuário (comprador)", "Data de criação do pedido"])
    ws.append(["261220AAAAAAA1", "A Enviar", "", "Adesivos", "", "4x4cm Redondo,100", 1, 0, "cliente1", "2026-12-20 10:00"])
    ws.append(["261220AAAAAAA2", "Cancelado", "", "Adesivos", "", "4x4cm Redondo,100", 1, 0, "cliente2", "2026-12-20 11:00"])
    ws.append(["261220AAAAAAA3", "Não pago", "", "Adesivos", "", "4x4cm Redondo,100", 1, 0, "cliente3", "2026-12-20 12:00"])
    arq = dados / "Order.all.xlsx"
    wb.save(arq)
    pv = importacao.previa(arq)
    assert pv["canal"] == "Shopee"
    r = importacao.interpretar_previa(arq, pv["mapeamento"])
    assert [x["pedido"] for x in r["itens"]] == ["261220AAAAAAA1"]
    assert [x["pedido"] for x in r["pulados"]] == ["261220AAAAAAA2", "261220AAAAAAA3"]


def test_pedidos_desmarcados_na_previa_nao_entram(dados):
    from grafizza import lote as L
    arq = _xlsx(dados / "upseller.xlsx")
    pv = importacao.previa(arq)
    lote = L.importar_varios([{"caminho": arq, "mapeamento": pv["mapeamento"], "nome_arquivo": "upseller.xlsx",
                               "canal": "UpSeller", "ignorar": ["000123"]}])
    assert "000123" not in {it["pedido"] for it in lote["itens"]} and len(lote["itens"]) >= 1


def test_pedidos_ja_importados_sao_reconhecidos(dados):
    from conftest import item
    from grafizza import lote as L
    L.criar([item("PED-ANTIGO")], nome="lote velho")
    ja = L.pedidos_importados()
    assert ja["PED-ANTIGO"]["lote"] == "lote velho" and "PED-NOVO" not in ja
