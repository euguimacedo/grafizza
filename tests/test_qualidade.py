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
