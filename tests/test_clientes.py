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
