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
