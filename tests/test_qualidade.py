"""Qualidade da exportação: imagens sem reamostragem nem recompressão; PDF vetorial."""
from pathlib import Path

import pytest
from PIL import Image
from pypdf import PdfReader

from conftest import confirmar_arte, fazer_imagem, item
from pdfinspect import filtro, imagens_xobject


def _gerar(dados, arte, kits=7):
    from grafizza import lote as L
    it = item("900001", kits=kits)
    confirmar_arte(it, arte)
    r = L.gerar(L.criar([it])["id"])
    return next(Path(r["pasta"]).rglob("PED-*.pdf"))


def test_jpeg_embutido_byte_a_byte(dados):
    arte = fazer_imagem(dados / "foto.jpg", tamanho=(1600, 1200), borda=(10, 200, 30), qualidade=92)
    pdf = _gerar(dados, arte)
    (img,) = imagens_xobject(pdf)                  # uma única cópia para as 70 posições e 5 páginas
    assert filtro(img) == ["/DCTDecode"]
    assert (img["/Width"], img["/Height"]) == (1600, 1200)
    assert img._data == Path(arte).read_bytes()      # sem recompressão


def test_png_sem_perda_e_resolucao_original(dados):
    im = Image.effect_noise((900, 700), 80).convert("RGB")
    arte = dados / "ruido.png"
    im.save(arte)
    pdf = _gerar(dados, str(arte))
    (img,) = imagens_xobject(pdf)
    assert filtro(img) == ["/FlateDecode"] and (img["/Width"], img["/Height"]) == (900, 700)
    assert img.get_data() == im.tobytes()            # pixels idênticos


def test_pdf_nao_rasteriza_folha_e_e_compacto(dados):
    arte = fazer_imagem(dados / "a.png", tamanho=(1000, 1000))
    pdf = _gerar(dados, arte, kits=14)               # 10 páginas
    r = PdfReader(str(pdf))
    assert len(r.pages) == 10
    for p in r.pages:
        txt = p.extract_text()
        assert "ID Ped.: 900001" in txt              # legenda é texto vetorial
    assert pdf.stat().st_size < 2_000_000


def _arte_redonda(caminho, n=480):
    from PIL import Image, ImageDraw
    im = Image.new("RGB", (n, n), "white")
    d = ImageDraw.Draw(im)
    c, r = n / 2, n / 2 - 1
    for i in range(120):   # anel de listras vinho/branco (as brancas têm a cor do fundo)
        d.pieslice([c - r, c - r, c + r, c + r], 360 * i / 120, 360 * (i + 0.5) / 120, fill=(120, 20, 40))
    d.ellipse([c - r * 0.86, c - r * 0.86, c + r * 0.86, c + r * 0.86], fill=(247, 196, 222))
    im.save(caminho)
    return str(caminho)


def test_arte_redonda_pronta_cobre_corte_e_sangria(dados):
    from grafizza import enquadrar
    a = _arte_redonda(dados / "redonda.png")
    an = enquadrar.analisar(a)
    assert an["circular"]
    e = enquadrar.calcular(a, "redondo", 30, 30, sangria_mm=1)
    # o círculo da arte (raio em px x escala) cobre o corte (15 mm) e a sangria (1 mm)
    assert e["redonda"] and abs(an["circulo_px"][2] * e["escala_mm_px"] - 16.0) < 1e-6
    assert abs(e["dx_mm"]) < 0.2 and abs(e["dy_mm"]) < 0.2
    # quadrado no adesivo quadrado e arte com texto não usam a versão redonda
    assert not enquadrar.calcular(a, "quadrado", 30, 30).get("redonda")
    q = Image.new("RGB", (600, 600), "white")
    q.paste((200, 160, 60), (150, 250, 450, 350))
    q.save(dados / "texto.png")
    assert not enquadrar.analisar(str(dados / "texto.png"))["circular"]
    # quadrado cheio no centro (cantos para fora do círculo) também não
    q = Image.new("RGB", (600, 600), "white")
    q.paste((200, 30, 60), (20, 20, 580, 580))
    q.save(dados / "quadrado.png")
    assert not enquadrar.analisar(str(dados / "quadrado.png"))["circular"]


def test_nitidez_automatica_amplia_arte_pequena_a_600_dpi(dados):
    from PIL import Image
    from grafizza import lote as L, melhorar, store
    from conftest import confirmar_arte, fazer_imagem, item
    store.atualizar_config(nitidez_auto=True)
    pequena = fazer_imagem(dados / "pequena.jpg", tamanho=(400, 400), borda=(255, 255, 255))
    v = melhorar.com_nitidez(pequena, 300)
    assert v and Image.open(v).size == (800, 800)          # 300 -> 600 dpi
    assert melhorar.com_nitidez(pequena, 600) is None       # já está boa
    store.atualizar_config(nitidez_auto=False)
    assert melhorar.com_nitidez(pequena, 300) is None       # desligada
    store.atualizar_config(nitidez_auto=True)
    it = item("880001", kits=7)
    confirmar_arte(it, pequena)
    lote = L.criar([it])
    r = L.gerar(lote["id"])
    assert r["gerados"] == 1 and not r["erros"]


def test_melhorar_ia_amplia_4x(dados):
    pytest.importorskip("onnxruntime")
    from PIL import Image
    from grafizza import melhorar
    from conftest import fazer_imagem
    a = fazer_imagem(dados / "chat.jpg", tamanho=(100, 80), borda=(255, 255, 255), qualidade=50)
    r = melhorar.melhorar_ia(a)
    assert Image.open(r).size == (400, 320)
    assert melhorar.melhorar_ia(a) == r                     # guardada: não refaz


def test_arte_grande_com_transparencia_sai_leve_no_pdf(dados):
    """Arte melhorada pela IA (muito acima de 600 dpi, com transparência): vai para o PDF em 600 dpi, sem
    transparência. Transparência e excesso de pixels deixam o driver PostScript da Konica muito lento."""
    from grafizza import melhorar
    im = Image.new("RGBA", (1920, 1920), (0, 0, 0, 0))
    from PIL import ImageDraw
    ImageDraw.Draw(im).ellipse([0, 0, 1919, 1919], fill=(200, 30, 80, 255))
    a = dados / "ia.png"
    im.save(a)
    dpi = 1920 / (32 / 25.4)                                    # ~1524 dpi num adesivo de 32 mm
    v = melhorar.para_impressao(str(a), dpi, "#ffffff")
    saida = Image.open(v)
    assert saida.mode == "RGB" and abs(saida.size[0] - 756) <= 2   # 600 dpi em 32 mm
    assert saida.getpixel((2, 2)) == (255, 255, 255) or sum(saida.getpixel((2, 2))) > 740   # canto: fundo
    # arte comum (sem transparência, entre 552 e 700 dpi) continua sendo o arquivo do cliente
    q = Image.new("RGB", (800, 800), (10, 120, 200))
    q.save(dados / "ok.jpg", quality=95)
    assert melhorar.para_impressao(str(dados / "ok.jpg"), 640, "#ffffff") is None


def test_arte_redonda_clarinha_em_fundo_claro_fica_centralizada(dados):
    """Círculo rosa-claro (perto da cor do fundo cinza-claro) com texto escuro só em cima: o enquadramento
    tem que achar o círculo inteiro, e não só a parte escura (que deixava a arte torta)."""
    from PIL import Image, ImageDraw
    from grafizza import enquadrar
    desenho = Image.new("RGB", (400, 400), (252, 211, 219))
    d = ImageDraw.Draw(desenho)
    for k in range(0, 400, 40):                                   # xadrez clarinho
        d.rectangle((k, 0, k + 18, 400), fill=(255, 200, 212))
    d.rectangle((90, 150, 310, 180), fill=(101, 3, 26))           # "texto" escuro só na parte de cima
    mascara = Image.new("L", (400, 400), 0)
    ImageDraw.Draw(mascara).ellipse((17, 17, 383, 383), fill=255)
    im = Image.new("RGB", (400, 400), (244, 244, 244))
    im.paste(desenho, mask=mascara)
    caminho = dados / "clarinha.png"
    im.save(caminho)
    a = enquadrar.analisar(str(caminho))
    assert a["circular"]
    cx, cy, r = a["circulo_px"]
    assert abs(cx - 200) < 4 and abs(cy - 200) < 4 and abs(r - 183) < 5
