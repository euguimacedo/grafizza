import sys
from pathlib import Path

import pytest
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


@pytest.fixture()
def dados(tmp_path, monkeypatch):
    """Cada teste usa uma pasta de dados isolada com o gabarito de demonstração."""
    monkeypatch.setenv("GRAFIZZA_DADOS", str(tmp_path / "dados"))
    from grafizza import gabaritos, skus, store
    gabaritos.criar_demo()
    # os testes de aceitação verificam o caso "sem autorização"; o padrão do programa (extras) é testado à parte
    store.atualizar_config(completar_folha_padrao=False)
    # os testes de fidelidade conferem a arte original no PDF; a nitidez automática é testada à parte
    store.atualizar_config(nitidez_auto=False)
    skus.salvar_tabela([
        {"sku": "ADV40Q", "variacao": "", "tamanho_mm": 40, "unidades_kit": 50, "formato": "quadrado"},
        {"sku": "ADV40Q100", "variacao": "", "tamanho_mm": 40, "unidades_kit": 100, "formato": "quadrado"},
        {"sku": "ADV40", "variacao": "", "tamanho_mm": 40, "unidades_kit": 50, "formato": "variacao"},
    ])
    return tmp_path


def fazer_imagem(caminho, cor=(255, 0, 0), tamanho=(600, 600), fmt=None, borda=None, qualidade=95):
    im = Image.new("RGB", tamanho, borda or cor)
    if borda:
        w, h = tamanho
        bw, bh = w // 4, h // 4
        im.paste(Image.new("RGB", (w - 2 * bw, h - 2 * bh), cor), (bw, bh))
    caminho = Path(caminho)
    caminho.parent.mkdir(parents=True, exist_ok=True)
    if caminho.suffix.lower() in (".jpg", ".jpeg"):
        im.save(caminho, "JPEG", quality=qualidade)
    else:
        im.save(caminho, "PNG")
    return str(caminho)


def item(pedido, sku="ADV40Q", kits=1, variacao="", ident="", linha=2):
    import uuid
    return {"id": uuid.uuid4().hex[:12], "linha": linha, "pedido": pedido, "sku": sku,
            "variacao": variacao, "ident": ident, "kits": kits}


def confirmar_arte(it, caminho):
    it["arte"] = {"status": "confirmada", "caminho": caminho, "candidatos": [caminho], "origem": "manual"}
