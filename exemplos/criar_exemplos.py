"""Cria uma planilha de exemplo (formato parecido com a exportação do UpSeller) e artes de teste.

Uso:  .venv\\Scripts\\python exemplos\\criar_exemplos.py
"""
from pathlib import Path

import openpyxl
from PIL import Image, ImageDraw

AQUI = Path(__file__).resolve().parent


def arte(nome, fundo, texto, lado=1200, redondo=False):
    im = Image.new("RGB", (lado, lado), fundo)
    d = ImageDraw.Draw(im)
    m = lado // 6
    if redondo:
        d.ellipse((m, m, lado - m, lado - m), fill=(255, 255, 255))
    else:
        d.rounded_rectangle((m, m, lado - m, lado - m), radius=lado // 10, fill=(255, 255, 255))
    d.text((lado // 2, lado // 2), texto, fill=fundo, anchor="mm", font_size=lado // 9)
    p = AQUI / "artes" / nome
    p.parent.mkdir(exist_ok=True)
    if p.suffix.lower() == ".png":
        im.save(p, dpi=(600, 600))
    else:
        im.save(p, quality=95, dpi=(600, 600))


def main():
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Pedidos"
    ws.append(["Nº de Pedido da Plataforma", "Loja", "SKU", "Nome da Variação", "Quantidade", "ID do Item"])
    linhas = [
        ("0241216AA01", "Shopee", "ADS-Q", "4x4 cm Quadrado - 100 unidades", 2, "1001"),   # 2 kits de 100 = 200
        ("0241216AA02", "Shopee", "ADS-Q", "4x4 cm Quadrado - 500 unidades", 1, "1002"),
        ("0241216AA03", "Shopee", "ADS-Q", "4x4 cm Quadrado - 200 unidades", 1, "1003"),   # 2 itens, 2 artes
        ("0241216AA03", "Shopee", "ADS-Q", "4x4 cm Quadrado - 300 unidades", 1, "1004"),
        ("0241216AA04", "Shopee", "ADS-Q", "4x4 cm Quadrado - 1000 unidades", 1, "1005"),  # 1.000 un.
        ("0241216AA05", "Shopee", "ADS-Q", "4x4 cm Quadrado - 200 unidades", 1, "1006"),   # arte ausente
        ("0241216AA06", "Shopee", "ADS-Q", "4x4 cm Quadrado - 100 unidades", 1, "1007"),   # arte ambígua
        ("0241216AA07", "Shopee", "ADS-C", "4x4 cm - 100 unidades", 1, "1008"),            # formato combinado no chat
        ("0241216AA08", "Shopee", "ADS-R", "5x5 cm Redondo - 100 unidades", 1, "1009"),    # sem gabarito 5x5
        ("0241216AA09", "Shopee", "ADS-Q", "4x4 cm Quadrado - 150 unidades", 1, "1010"),   # fora do catálogo
    ]
    for l in linhas:
        ws.append(list(l))
    ws.column_dimensions["A"].width = 26
    ws.column_dimensions["D"].width = 34
    wb.save(AQUI / "pedidos_exemplo.xlsx")
    arte("0241216AA01.png", (220, 0, 100), "AA01")
    arte("0241216AA02.jpg", (0, 120, 200), "AA02")
    arte("0241216AA03_1003.png", (0, 150, 80), "AA03 200")
    arte("0241216AA03_1004.png", (240, 140, 0), "AA03 300")
    arte("0241216AA04.jpg", (120, 40, 200), "1.000")
    arte("0241216AA06 opcao 1.png", (90, 90, 90), "AA06 v1")
    arte("0241216AA06 opcao 2.png", (60, 60, 160), "AA06 v2")
    arte("0241216AA07.png", (200, 60, 30), "AA07", redondo=True)
    arte("0241216AA09.png", (30, 30, 30), "AA09")
    print("Exemplos criados em", AQUI)
    print("As variações seguem o catálogo (3x3 a 8x8, 100/200/300/500/1000 un.): não é preciso cadastrar SKUs.")


if __name__ == "__main__":
    main()
