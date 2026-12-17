"""Qualidade da exportação: imagens sem reamostragem nem recompressão; PDF vetorial."""
from pathlib import Path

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


def test_arte_redonda_pronta_borda_no_corte_e_sangria_continuada(dados):
    from PIL import Image
    from grafizza import enquadrar
    a = _arte_redonda(dados / "redonda.png")
    assert enquadrar.analisar(a)["circular"]
    e = enquadrar.calcular(a, "redondo", 30, 30, sangria_mm=1)
    assert e["redonda"] and abs(e["dx_mm"]) < 1e-9 and e["largura_mm"] == 33.0
    im = Image.open(e["imagem"]).convert("RGB")
    n = im.size[0]
    ppm = n / e["largura_mm"]
    # na sangria (raio 15,5 mm) não pode haver branco em toda a volta: as listras continuam
    import math
    cores = [im.getpixel((int(n / 2 + 15.5 * ppm * math.cos(t / 100 * 2 * math.pi)),
                          int(n / 2 + 15.5 * ppm * math.sin(t / 100 * 2 * math.pi)))) for t in range(100)]
    assert sum(1 for c in cores if c[1] < 100) > 30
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
