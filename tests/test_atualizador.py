"""Atualização automática: aplica a versão nova sem tocar em dados/.venv e nunca impede o programa de abrir."""
import io
import json
import zipfile
from pathlib import Path

import pytest

from grafizza import atualizador as A


def _zip_github(arquivos: dict, topo="dono-grafizza-abc1234") -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for nome, conteudo in arquivos.items():
            z.writestr(f"{topo}/{nome}", conteudo)
    return buf.getvalue()


@pytest.fixture()
def instalacao(tmp_path, monkeypatch):
    raiz = tmp_path / "Grafizza"
    (raiz / "grafizza").mkdir(parents=True)
    (raiz / "grafizza" / "__init__.py").write_text("v1")
    (raiz / "grafizza" / "antigo.py").write_text("removido na v2")
    (raiz / "requirements.txt").write_text("flask\n")
    (raiz / "dados" / "lotes").mkdir(parents=True)
    (raiz / "dados" / "lotes" / "meu_lote.json").write_text("{}")
    (raiz / ".venv").mkdir()
    (raiz / ".venv" / "x").write_text("ambiente")
    (raiz / "atualizacao.json").write_text(json.dumps({"repositorio": "dono/grafizza", "ramo": "main"}))
    monkeypatch.setattr(A, "RAIZ", raiz)
    monkeypatch.setattr(A, "ARQ_CONFIG", raiz / "atualizacao.json")
    monkeypatch.setattr(A, "ARQ_VERSAO", raiz / "VERSAO_INSTALADA.txt")
    monkeypatch.setenv("GRAFIZZA_DADOS", str(raiz / "dados"))
    return raiz


V2 = {"grafizza/__init__.py": "v2", "grafizza/novo.py": "novo", "requirements.txt": "flask\nnovo-pacote\n",
      "dados/lotes/meu_lote.json": "NAO DEVE SOBRESCREVER", ".venv/x": "NAO DEVE SOBRESCREVER"}


def test_aplica_versao_nova_preservando_dados(instalacao, monkeypatch):
    pip = []
    monkeypatch.setattr(A, "ultima_versao", lambda cfg: {"id": "abc1234", "data": "2026-12-17T10:00:00Z",
                                                          "mensagem": "Extras por padrão"})
    monkeypatch.setattr(A, "baixar_pacote", lambda cfg, vid: _zip_github(V2))
    monkeypatch.setattr(A, "instalar_componentes", lambda: pip.append(1) or True)
    r = A.verificar_e_atualizar()
    assert r["atualizado"] is True
    raiz = instalacao
    assert (raiz / "grafizza" / "__init__.py").read_text() == "v2"
    assert (raiz / "grafizza" / "novo.py").exists()
    assert not (raiz / "grafizza" / "antigo.py").exists()
    assert (raiz / "dados" / "lotes" / "meu_lote.json").read_text() == "{}"
    assert (raiz / ".venv" / "x").read_text() == "ambiente"
    assert pip == [1]                                   # requirements mudou -> instala componentes
    assert A.versao_instalada() == "abc1234"
    assert A.info_versao()["mensagem"] == "Extras por padrão"
    import re as _re
    assert _re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}", A.info_versao()["instalado_em"])
    # segunda abertura: nada a fazer
    r = A.verificar_e_atualizar()
    assert r["atualizado"] is False and r["motivo"] == "já está na versão mais recente"


def test_sem_internet_abre_versao_atual(instalacao, monkeypatch):
    def falha(cfg):
        raise OSError("sem conexão")
    monkeypatch.setattr(A, "ultima_versao", falha)
    r = A.verificar_e_atualizar()
    assert r["atualizado"] is False and "sem acesso" in r["motivo"]
    assert (instalacao / "grafizza" / "__init__.py").read_text() == "v1"


def test_pacote_invalido_nao_estraga_instalacao(instalacao, monkeypatch):
    monkeypatch.setattr(A, "ultima_versao", lambda cfg: {"id": "zzz", "data": "", "mensagem": ""})
    monkeypatch.setattr(A, "baixar_pacote", lambda cfg, vid: _zip_github({"outra-coisa.txt": "x"}))
    r = A.verificar_e_atualizar()
    assert r["atualizado"] is False and "falha" in r["motivo"]
    assert (instalacao / "grafizza" / "antigo.py").exists() and A.versao_instalada() == ""


def test_sem_repositorio_configurado(instalacao):
    (instalacao / "atualizacao.json").write_text(json.dumps({"repositorio": ""}))
    assert A.verificar_e_atualizar()["motivo"] == "atualização automática não configurada"


def test_atalho_desatualizado_quando_o_icone_muda(tmp_path):
    import hashlib
    ico = tmp_path / "grafizza" / "static" / "grafizza.ico"
    ico.parent.mkdir(parents=True)
    ico.write_bytes(b"icone v1")
    assert A.atalho_desatualizado(tmp_path) is True          # nunca criado
    marca = tmp_path / "dados" / "icone" / "atalho_versao.txt"
    marca.parent.mkdir(parents=True)
    marca.write_text(hashlib.sha1(b"icone v1").hexdigest()[:8] + "\r\n", encoding="ascii")
    assert A.atalho_desatualizado(tmp_path) is False         # já está em dia
    ico.write_bytes(b"icone v2")
    assert A.atalho_desatualizado(tmp_path) is True          # ícone mudou -> recriar


def test_ajustes_validados_padrao_e_salvar(tmp_path, monkeypatch):
    monkeypatch.setenv("GRAFIZZA_DADOS", str(tmp_path / "dados"))
    from grafizza import ajustes_validados as V
    d = V.carregar()
    assert any("Konica" in s["titulo"] for s in d["secoes"]) and d["atualizado_em"] is None
    corte = next(s for s in d["secoes"] if "CameraCut" in s["titulo"])
    item = next(i for i in corte["itens"] if i["ajuste"] == "Blade Offset")
    assert item["valor"] == "0,35 mm"
    item["valor"] = "0,30 mm"
    corte["itens"].append({"ajuste": "", "valor": "", "obs": ""})      # linha vazia some ao salvar
    s = V.salvar(d)
    assert s["atualizado_em"]
    corte2 = next(x for x in V.carregar()["secoes"] if "CameraCut" in x["titulo"])
    assert next(i for i in corte2["itens"] if i["ajuste"] == "Blade Offset")["valor"] == "0,30 mm"
    assert all(i["ajuste"] or i["valor"] for i in corte2["itens"])



def test_ajustes_validados_novidades_nao_apagam_o_que_o_operador_escreveu(tmp_path, monkeypatch):
    monkeypatch.setenv("GRAFIZZA_DADOS", str(tmp_path / "dados"))
    from grafizza import ajustes_validados as V, store
    # caderno salvo na versão 1: Blade Offset a preencher, OverCut escrito pelo operador, uma linha própria
    antigo = {"versao_padrao": 1, "atualizado_em": "2026-12-18T10:00:00", "secoes": [
        {"titulo": "Corte: CameraCut (Send to Cutter, a maçã vermelha)", "itens": [
            {"ajuste": "Blade Offset", "valor": "?", "obs": "Preencher com o valor que deu certo"},
            {"ajuste": "OverCut", "valor": "0,10 mm", "obs": "meu teste"},
            {"ajuste": "Minha anotação", "valor": "x", "obs": ""}]}]}
    store.gravar_json(V._arquivo(), antigo)
    d = V.carregar()
    corte = next(s for s in d["secoes"] if "CameraCut" in s["titulo"])
    val = {i["ajuste"]: i["valor"] for i in corte["itens"]}
    assert val["Blade Offset"] == "0,35 mm"          # preenchido pelo modelo
    assert val["OverCut"] == "0,10 mm"               # o que o operador escreveu fica
    assert val["Minha anotação"] == "x"
    assert "Turn knife" in val                       # linha nova incluída
    assert any("Auto Fill" in s["titulo"] for s in d["secoes"])   # parte nova incluída
    assert V.carregar()["versao_padrao"] == V.PADRAO_VERSAO



def test_ajustes_validados_perfil_plotter_2(tmp_path, monkeypatch):
    monkeypatch.setenv("GRAFIZZA_DADOS", str(tmp_path / "dados"))
    from grafizza import ajustes_validados as V
    d = V.carregar()
    p2 = next(s for s in d["secoes"] if s["titulo"].startswith("Plotter 2"))
    assert all(V._pendente(i["valor"]) for i in p2["itens"][1:])      # tudo a validar
    eq = next(s for s in d["secoes"] if s["titulo"] == "Equipamentos")
    assert any("Hybrid Dual Head" in i["valor"] for i in eq["itens"])


def test_proximos_passos(tmp_path, monkeypatch):
    monkeypatch.setenv("GRAFIZZA_DADOS", str(tmp_path / "dados"))
    from grafizza import proximos_passos as P
    itens = P.carregar()
    assert itens[0]["texto"].startswith("⭐ IMPORTANTE: folha compartilhada") and not itens[0]["feito"]
    itens[1]["feito"] = True
    itens.append({"texto": "  ", "feito": False})          # vazio some
    s = P.salvar(itens)
    assert len(s) == len(itens) - 1 and s[1]["feito"] and s[1]["feito_em"]
    assert P.carregar()[1]["feito"]


def test_assistente_so_le_e_gera_relatorios(tmp_path, monkeypatch):
    monkeypatch.setenv("GRAFIZZA_DADOS", str(tmp_path / "dados"))
    from grafizza import assistente as A, web
    p = A.pendencias()
    assert isinstance(p, dict)
    assert isinstance(A.diagnostico_plt(), list)
    assert A.relatorio("hoje")
    assert A.relatorio_xlsx("7dias")[:2] == b"PK"
    assert A.relatorio_pdf("hoje")[:4] == b"%PDF"
    c = web.app.test_client()
    for tipo in ("pendencias", "plt", "relatorio", "ajustes", "pastas"):
        assert c.get(f"/api/assistente/{tipo}").status_code == 200
    assert c.get("/api/assistente/relatorio.pdf?periodo=hoje").status_code == 200


def test_ajustes_validados_linha_apagada_volta_no_lugar(tmp_path, monkeypatch):
    monkeypatch.setenv("GRAFIZZA_DADOS", str(tmp_path / "dados"))
    from grafizza import ajustes_validados as V, store
    d = V.carregar()
    eq = d["secoes"][0]
    eq["itens"] = [i for i in eq["itens"] if i["ajuste"] != "Papel: fornecedor"]
    eq["itens"].append({"ajuste": "Minha linha", "valor": "x", "obs": ""})
    d["versao_padrao"] = V.PADRAO_VERSAO - 1
    store.gravar_json(V._arquivo(), d)
    nomes = [i["ajuste"] for i in V.carregar()["secoes"][0]["itens"]]
    assert nomes.index("Papel: fornecedor") == nomes.index("Papel: produto comprado") + 1
    assert nomes[-1] == "Minha linha"


def test_molde_nome_e_plt_completado(tmp_path, monkeypatch):
    monkeypatch.setenv("GRAFIZZA_DADOS", str(tmp_path / "dados"))
    from grafizza import gabaritos as G
    assert G.nome_padrao("SRA3 3×3 redondo 117 (folha cheia)") == "3×3 redondo 117 (folha cheia) SRA3"
    assert G.normalizar({"nome": "x", "plt": "3x3cm_Quad_Gabarito"})["plt"] == "3x3cm_Quad_Gabarito.plt"
    assert G.normalizar({"nome": "x", "plt": "3x3cm_Quad_Gabarito.PLT"})["plt"] == "3x3cm_Quad_Gabarito.PLT"
    assert G.normalizar({"nome": "x", "plt": "3x3cm_Quad_Gabarito."})["plt"] == "3x3cm_Quad_Gabarito.plt"


def test_moldes_em_ordem_e_historico_de_status(tmp_path, monkeypatch):
    monkeypatch.setenv("GRAFIZZA_DADOS", str(tmp_path / "dados"))
    from grafizza import gabaritos as G
    pos = [{"n": 1, "x": 50, "y": 50}]
    for nome, mm, formato in [("4q", 40, "quadrado"), ("3q", 30, "quadrado"), ("4r", 40, "redondo"), ("3r", 30, "redondo")]:
        G.salvar(G.registrar_status({"nome": nome, "status": "em_validacao", "formato": formato,
                                     "corte_mm": {"largura": mm, "altura": mm}, "posicoes": pos}))
    assert [g["nome"] for g in G.listar()] == ["3r", "3q", "4r", "4q"]
    g = next(x for x in G.listar() if x["nome"] == "3r")
    novo = G.registrar_status({**g, "status": "validado"}, g)
    assert [h["status"] for h in novo["historico_status"]] == ["em_validacao", "validado"]
    assert novo["criado"] == g["criado"]
    # molde antigo, sem histórico: montado com a data de cadastro e a de validação
    assert [h["status"] for h in G.historico_status({"criado": "2026-12-17T10:00:00", "validado_em": "2026-12-18T09:00:00",
                                                     "status": "validado"})] == ["em_validacao", "validado"]
