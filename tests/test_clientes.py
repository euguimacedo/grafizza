"""Clientes que voltam a comprar: mesmo usuário + mesma plataforma."""
from conftest import item


def test_cliente_que_volta_a_comprar(dados):
    from grafizza import clientes
    from grafizza import lote as L
    a = item("261201AAA", kits=1); a.update(cliente="annalulli", canal="Shopee (UpSeller)")
    L.criar([a], nome="primeiro")
    b = item("261220BBB", kits=1); b.update(cliente="AnnaLulli ", canal="Shopee")       # mesmo usuário, pela Shopee direto
    c = item("261220CCC", kits=1); c.update(cliente="annalulli", canal="TikTok Shop")   # outra plataforma: cliente novo
    d = item("261220DDD", kits=1); d.update(cliente="novo_cliente", canal="Shopee")
    lote = L.analisar(L.criar([b, c, d], nome="segundo"))
    r = {i["pedido"]: i["recompra"] for i in lote["itens"]}
    assert r["261220BBB"]["vez"] == 2 and r["261220BBB"]["plataforma"] == "Shopee"
    assert r["261220BBB"]["anteriores"][0]["pedido"] == "261201AAA" and r["261220BBB"]["anteriores"][0]["lote"] == "primeiro"
    assert r["261220CCC"] is None and r["261220DDD"] is None
    # o primeiro pedido continua sendo a 1ª compra; excluir um lote não apaga o histórico
    primeiro = next(x for x in L.listar() if x["nome"] == "primeiro")
    assert L.analisar(L.carregar(primeiro["id"]))["itens"][0]["recompra"] is None
    L.excluir(primeiro["id"])
    assert clientes.anotar([{"pedido": "X9", "cliente": "annalulli", "canal": "Shopee"}])[0]["recompra"]["vez"] == 3


def test_historico_montado_com_os_lotes_antigos(dados):
    from grafizza import clientes, config
    from grafizza import lote as L
    a = item("1", kits=1); a.update(cliente="maria", canal="Mercado Livre")
    b = item("2", kits=1); b.update(cliente="maria", canal="Mercado Livre")
    L.criar([a]); L.criar([b])
    (config.pasta_dados() / "clientes.json").unlink()          # como se fosse a primeira vez com a versão nova
    assert clientes.anotar([{"pedido": "2", "cliente": "maria", "canal": "Mercado Livre"}])[0]["recompra"]["vez"] == 2


def test_mesma_plataforma_pelo_upseller_ou_direto():
    from grafizza import clientes
    for pelo_upseller, direto in (("Shopee (UpSeller)", "Shopee"), ("Mercado Livre (UpSeller)", "Mercado Livre"),
                                  ("Mercadolivre (UpSeller)", "Mercado Livre"), ("TikTok (UpSeller)", "TikTok Shop"),
                                  ("TikTok Shop (UpSeller)", "TikTok Shop")):
        assert clientes.chave(pelo_upseller, "Fulano") == clientes.chave(direto, "fulano")


def test_copia_de_seguranca_e_restaurar_em_outra_pasta(dados, tmp_path, monkeypatch):
    import json
    import zipfile
    from grafizza import config, copia, store
    from grafizza import lote as L
    from conftest import confirmar_arte, fazer_imagem
    arte = fazer_imagem(config.sub("artes") / "a.png")
    it = item("P1"); confirmar_arte(it, arte)
    lote = L.criar([it], nome="antes")
    empresa = tmp_path / "Empresa Grafizza" / "Sistema" / "Grafizza"
    empresa.mkdir(parents=True)
    (empresa / "INSTALAR.bat").write_text("rem")
    monkeypatch.setattr(config, "RAIZ_PROJETO", empresa)
    r = copia.fazer()
    assert r["arquivo"].startswith(str(tmp_path / "Empresa Grafizza" / "Cópias de segurança Grafizza"))
    with zipfile.ZipFile(r["arquivo"]) as z:
        nomes = z.namelist()
        assert "Grafizza/INSTALAR.bat" in nomes and "COMO RESTAURAR.txt" in nomes
        assert f"Grafizza/dados/lotes/{lote['id']}.json" in nomes and "Grafizza/dados/artes/a.png" in nomes
        novo = tmp_path / "notebook_novo"
        z.extractall(novo)
    # "computador novo": dados em outra pasta -> os caminhos das artes passam a apontar para lá
    novos_dados = novo / "Grafizza" / "dados"
    monkeypatch.setenv("GRAFIZZA_DADOS", str(novos_dados))
    monkeypatch.setattr(config, "RAIZ_PROJETO", novo / "Grafizza")
    assert copia.ajustar_caminhos() >= 1
    l2 = store.ler_json(novos_dados / "lotes" / f"{lote['id']}.json")
    assert l2["itens"][0]["arte"]["caminho"] == str(novos_dados / "artes" / "a.png")
    assert not (novos_dados / "copia_origem.json").exists()
    assert json.loads((novos_dados / "copia_origem_aplicada.json").read_text())["dados"] == str(dados / "dados")


def test_contato_que_o_cliente_passou(dados):
    from grafizza import clientes
    from grafizza import lote as L
    a = item("A1"); a.update(cliente="annalulli", canal="Shopee")
    b = item("A2"); b.update(cliente="annalulli", canal="Shopee")
    c = item("Z1"); c.update(cliente="outro", canal="TikTok Shop")
    L.criar([a, c]); L.criar([b])
    lst = clientes.listar()
    assert lst[0]["usuario"] == "annalulli" and lst[0]["compras"] == 2          # quem voltou vem primeiro
    k = lst[0]["chave"]
    ct = clientes.salvar_contato(k, {"whatsapp": "(14) 99999-0000", "obs": "chamou no WhatsApp"})
    assert ct["whatsapp"] == "(14) 99999-0000" and ct["atualizado"]
    r = clientes.anotar([{"pedido": "A3", "cliente": "annalulli", "canal": "Shopee"}])[0]["recompra"]
    assert r["vez"] == 3 and r["contato"]["obs"] == "chamou no WhatsApp"
    assert clientes.salvar_contato(k, {}) == {} and clientes.listar()[0]["contato"] is None   # campos vazios apagam
