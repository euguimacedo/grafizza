"""Servidor local (somente 127.0.0.1) que serve a tela do Grafizza."""
import json
import os
import threading
import sys
import tempfile
import uuid
from pathlib import Path

from flask import Flask, jsonify, request, send_file, abort, Response

from . import NOME_APP, __version__, artes, config, importacao, melhorar, paginacao, pdfgen, registro, skus, store
from . import gabaritos as gab
from . import lote as L

app = Flask(__name__, static_folder=str(Path(__file__).parent / "static"), static_url_path="/static")
app.config["MAX_CONTENT_LENGTH"] = 512 * 1024 * 1024


@app.errorhandler(ValueError)
@app.errorhandler(KeyError)
def _erro(e):
    return jsonify({"erro": str(e).strip("'")}), 400


@app.get("/")
def index():
    return send_file(Path(app.static_folder) / "index.html")


@app.get("/api/ping")
def ping():
    from . import atualizador
    return jsonify({"app": NOME_APP, "versao": __version__, "instalada": atualizador.info_versao()})


@app.post("/api/atualizar")
def atualizar():
    """Procura versão nova; se houver, aplica e reinicia o programa (a tela recarrega sozinha)."""
    from . import atualizador
    r = atualizador.verificar_e_atualizar()
    if r.get("atualizado"):
        porta = request.host.split(":")[-1]
        atualizador.reiniciar(["--porta", porta, "--sem-navegador", "--aguardar-porta"])
        import threading
        threading.Timer(0.8, lambda: os._exit(0)).start()
    return jsonify(r)


@app.get("/api/clientes")
def clientes_lista():
    from . import clientes
    return jsonify(clientes.listar())


@app.put("/api/clientes/contato")
def clientes_contato():
    from . import clientes
    d = request.get_json() or {}
    try:
        return jsonify(clientes.salvar_contato(d.get("chave", ""), d))
    except KeyError:
        return jsonify({"erro": "Cliente não encontrado."}), 404


@app.post("/api/copia-seguranca")
def copia_seguranca():
    """Faz o .zip com o programa e todos os dados (para levar para outro computador)."""
    from . import copia
    return jsonify(copia.fazer())


@app.post("/api/encerrar")
def encerrar():
    """Fecha o programa (o atalho roda sem janela preta, então o encerramento é pela tela)."""
    import threading
    threading.Timer(0.5, lambda: os._exit(0)).start()
    return jsonify({"ok": True})


@app.get("/favicon.ico")
def favicon():
    return send_file(Path(app.static_folder) / "grafizza.ico")


@app.get("/api/estado")
def estado():
    return jsonify({"app": NOME_APP, "versao": __version__, "dados": str(config.pasta_dados()),
                    "saida": str(config.pasta_saida()), "config": store.carregar_config(),
                    "lotes": L.listar(), "gabaritos": gab.listar(), "skus": skus.listar()})


# --------------------------------------------------------------------------- importação
@app.post("/api/importar/previa")
def importar_previa():
    f = request.files.get("arquivo")
    if f and f.filename:
        ext = Path(f.filename).suffix.lower()
        if ext not in (".xlsx", ".xlsm", ".csv", ".txt"):
            raise ValueError("Envie um arquivo .xlsx ou .csv")
        token = uuid.uuid4().hex[:12] + ext
        destino = config.sub("cache") / f"import_{token}"
        f.save(destino)
        nome = f.filename
    else:
        token = request.form["token"]
        destino = config.sub("cache") / f"import_{token}"
        nome = request.form.get("nome_arquivo", "")
    lc = request.form.get("linha_cabecalho")
    pv = importacao.previa(destino, int(lc) if lc else None)
    pv.update(token=token, nome_arquivo=nome)
    return jsonify(pv)


@app.post("/api/importar/interpretar")
def importar_interpretar():
    d = request.get_json()
    destino = config.sub("cache") / f"import_{Path(d['token']).name}"
    mapa = {k: v for k, v in (d.get("mapeamento") or {}).items() if v}
    r = importacao.interpretar_previa(destino, mapa, d.get("linha_cabecalho"), limite=500)
    if d.get("canal"):
        from . import clientes
        for it in r.get("itens") or []:
            it["canal"] = L.nome_canal(it, d["canal"])     # UpSeller: a plataforma de cada pedido
        clientes.anotar(r.get("itens") or [])
    ja = L.pedidos_importados()                       # já está em outro lote: vem desmarcado na prévia
    for it in r.get("itens") or []:
        it["ja_importado"] = ja.get(str(it.get("pedido") or "").strip())
    return jsonify(r)


@app.post("/api/importar/confirmar")
def importar_confirmar():
    """Cria o lote a partir de uma ou várias planilhas (cada uma com o seu mapeamento de colunas)."""
    d = request.get_json()
    arquivos = d.get("arquivos") or [d]
    entradas = []
    for a in arquivos:
        caminho = config.sub("cache") / f"import_{Path(a['token']).name}"
        mapa = {k: v for k, v in (a.get("mapeamento") or {}).items() if v}
        faltando = [importacao.CAMPOS[c] for c in importacao.OBRIGATORIOS if not mapa.get(c)]
        if faltando:
            raise ValueError(f"{a.get('nome_arquivo', 'Planilha')}: escolha a coluna de " + " e ".join(faltando) + ".")
        canal = a.get("canal")
        if canal is None:
            canal = importacao.detectar_canal(importacao.previa(caminho, a.get("linha_cabecalho"))["cabecalhos"])
        entradas.append({"caminho": caminho, "mapeamento": mapa, "linha_cabecalho": a.get("linha_cabecalho"),
                         "nome_arquivo": a.get("nome_arquivo") or caminho.name, "canal": canal,
                         "ignorar": [str(x) for x in (a.get("ignorar") or [])]})
    lote = L.importar_varios(entradas, d.get("nome") or None)
    return jsonify(L.analisar(lote))


# --------------------------------------------------------------------------- lotes
@app.get("/api/lotes")
def lotes():
    return jsonify(L.listar())


def _lote(lid):
    lote = L.carregar(lid)
    if not lote:
        abort(404)
    return lote


@app.get("/api/lotes/<lid>")
def lote_get(lid):
    return jsonify(L.analisar(_lote(lid)))


@app.post("/api/lotes/<lid>/concluir")
def lote_concluir(lid):
    _lote(lid)
    L.concluir(lid, bool((request.get_json() or {}).get("concluido", True)))
    return jsonify(L.listar())


@app.delete("/api/lotes/<lid>")
def lote_del(lid):
    """Excluir lote pede a mesma senha de apagar gerações (criada na primeira vez)."""
    senha = (request.get_json(silent=True) or {}).get("senha", "")
    if not L.senha_definida():
        L.definir_senha(senha)
    elif not L.senha_confere(senha):
        return jsonify({"erro": "Senha incorreta. O lote não foi excluído."}), 403
    L.excluir(lid)
    return jsonify({"ok": True})


@app.patch("/api/lotes/<lid>")
def lote_patch(lid):
    lote = _lote(lid)
    d = request.get_json()
    for k in ("nome", "completar_folha", "pasta_artes"):
        if k in d:
            lote[k] = d[k]
    L.salvar(lote)
    return jsonify(L.analisar(lote))


CAMPOS_ITEM = ("unidades", "unidades_manual", "tamanho_mm", "unidades_kit", "formato", "gabarito_id",
               "completar_folha", "ajuste")


@app.patch("/api/lotes/<lid>/itens/<iid>")
def item_patch(lid, iid):
    lote = _lote(lid)
    it = L.item(lote, iid)
    d = request.get_json()
    for k in CAMPOS_ITEM:
        if k in d:
            it[k] = d[k]
    if "unidades" in d:
        it["unidades_manual"] = d["unidades"] not in (None, "")
        it["unidades"] = int(d["unidades"]) if it["unidades_manual"] else None
    if not it.get("unidades_manual") and it.get("unidades_kit"):
        it["unidades"] = int(it["kits"]) * int(it["unidades_kit"])
    L.salvar(lote)
    return jsonify(L.analisar(lote))


@app.post("/api/lotes/<lid>/itens/<iid>/confirmar-variacao")
def confirmar_variacao(lid, iid):
    lote = _lote(lid)
    it = L.item(lote, iid)
    d = request.get_json()
    tam, uk, fmt = d.get("tamanho_mm"), d.get("unidades_kit"), d.get("formato")
    if not tam or not uk:
        raise ValueError("Informe tamanho e adesivos por kit.")
    it.update(tamanho_mm=float(tam) if float(tam) % 1 else int(float(tam)), unidades_kit=int(uk),
              formato=fmt if fmt in skus.FORMATOS else None, regra_status="confirmada")
    if not it.get("unidades_manual"):
        it["unidades"] = it["kits"] * it["unidades_kit"]
    if d.get("salvar_regra"):
        skus.adicionar_regra({"sku": it["sku"], "variacao": it.get("variacao", ""), "tamanho_mm": it["tamanho_mm"],
                              "unidades_kit": it["unidades_kit"],
                              # o anúncio não diz o formato (ex.: "4x4cm - 50 unidades"): a regra NÃO grava o formato
                              # deste cliente; nos próximos pedidos o operador escolhe de novo ("pergunte ao cliente")
                              "formato": d.get("formato_regra") or (fmt if fmt in skus.FORMATOS and
                                                                     (it.get("sugestao_variacao") or {}).get("formato")
                                                                     else "escolher")})
    L.salvar(lote)
    return jsonify(L.analisar(lote))


@app.post("/api/lotes/<lid>/reaplicar-skus")
def reaplicar(lid):
    lote = L.reaplicar_skus(_lote(lid))
    L.salvar(lote)
    return jsonify(L.analisar(lote))


# --------------------------------------------------------------------------- artes
@app.post("/api/lotes/<lid>/associar-pasta")
def associar_pasta(lid):
    lote = _lote(lid)
    pasta = (request.get_json() or {}).get("pasta") or lote.get("pasta_artes")
    if not pasta:
        raise ValueError("Escolha a pasta das artes.")
    res = artes.associar(lote["itens"], pasta)
    lote["pasta_artes"] = pasta
    store.atualizar_config(ultima_pasta_artes=pasta)
    L.salvar(lote)
    out = L.analisar(lote)
    out["associacao"] = res
    return jsonify(out)


@app.post("/api/lotes/<lid>/itens/<iid>/arte")
def item_arte(lid, iid):
    """Arte arrastada (upload) ou escolhida entre candidatas (JSON {caminho})."""
    lote = _lote(lid)
    it = L.item(lote, iid)
    if request.files.get("arquivo"):
        f = request.files["arquivo"]
        caminho = artes.guardar_arrastada(f.filename, f.read())
        origem = "arrastada"
    else:
        caminho = request.get_json()["caminho"]
        if not Path(caminho).exists():
            raise ValueError("Arquivo não encontrado.")
        origem = "manual"
    cands = (it.get("arte") or {}).get("candidatos") or []
    it["arte"] = {"status": "confirmada", "caminho": caminho, "candidatos": cands, "origem": origem}
    # arte nova = ajuste novo: volta ao padrão (arte cobrindo até a sangria); guarda a cor da borda para o modo "cor"
    it["ajuste"] = {"cor": artes.cor_da_borda(caminho)}
    L.salvar(lote)
    return jsonify(L.analisar(lote))


@app.post("/api/imagem/melhorar")
def imagem_melhorar():
    """Melhorar arte com IA (em segundo plano). Devolve o id da tarefa."""
    d = request.get_json() or {}
    p = Path(d.get("caminho", ""))
    if p.suffix.lower() not in artes.EXTENSOES or not p.exists():
        raise ValueError("Arte não encontrada.")
    dpi = float(d.get("dpi") or 0)
    if dpi >= melhorar.DPI_BASTA_IA:
        raise ValueError(f"Esta arte já tem ≈ {round(dpi)} dpi no tamanho impresso: a impressão usa 600 dpi, "
                         "então a IA não deixaria o adesivo melhor (só demoraria). Pode usar a arte como está.")
    return jsonify({"tarefa": melhorar.iniciar(str(p))})


@app.get("/api/imagem/melhorar/<tid>")
def imagem_melhorar_estado(tid):
    t = melhorar.TAREFAS.get(tid)
    if not t:
        abort(404)
    return jsonify(t)


@app.post("/api/lotes/<lid>/itens/<iid>/arte-melhorada")
def item_arte_melhorada(lid, iid):
    """Usa a arte melhorada pela IA ({caminho}) ou volta à original ({voltar: true}). O ajuste é mantido."""
    lote = _lote(lid)
    it = L.item(lote, iid)
    a = it.get("arte") or {}
    d = request.get_json() or {}
    if d.get("voltar"):
        if not a.get("original"):
            raise ValueError("Esta arte não foi melhorada.")
        a["caminho"] = a.pop("original")
    else:
        novo = Path(d.get("caminho", ""))
        if not novo.exists() or not novo.resolve().is_relative_to(config.sub("artes_melhoradas").resolve()):
            raise ValueError("Arte melhorada não encontrada.")
        a.setdefault("original", a.get("caminho"))
        a["caminho"] = str(novo)
    it["arte"] = a
    L.salvar(lote)
    return jsonify(L.analisar(lote))


@app.post("/api/lotes/<lid>/aplicar-arte")
def aplicar_arte(lid):
    """Aplica intencionalmente a mesma arte (e ajuste) a vários itens."""
    lote = _lote(lid)
    d = request.get_json()
    origem = L.item(lote, d["de_item"])
    if (origem.get("arte") or {}).get("status") != "confirmada":
        raise ValueError("O item de origem precisa ter a arte confirmada.")
    for iid in d["itens"]:
        it = L.item(lote, iid)
        it["arte"] = {**origem["arte"], "origem": "aplicada"}
        it["ajuste"] = dict(origem.get("ajuste") or {})
    L.salvar(lote)
    return jsonify(L.analisar(lote))


@app.post("/api/lotes/<lid>/itens/<iid>/remover-arte")
def remover_arte(lid, iid):
    lote = _lote(lid)
    it = L.item(lote, iid)
    it["arte"] = {"status": "ausente", "caminho": None, "candidatos": (it.get("arte") or {}).get("candidatos", []),
                  "origem": None}
    if it["arte"]["candidatos"]:
        it["arte"]["status"] = "ambigua"
    L.salvar(lote)
    return jsonify(L.analisar(lote))


def _caminho_imagem():
    c = request.args.get("caminho", "")
    p = Path(c)
    if p.suffix.lower() not in artes.EXTENSOES or not p.exists():
        abort(404)
    return p


@app.get("/api/imagem")
def imagem():
    p = _caminho_imagem()
    if request.args.get("original"):
        return send_file(p)
    return send_file(artes.miniatura(p, int(request.args.get("lado", 256))), mimetype="image/png")


@app.get("/api/imagem/enquadrar")
def imagem_enquadrar():
    """Enquadramento automático (mesmo cálculo do PDF), para desenhar o adesivo na tela."""
    from . import enquadrar
    p = _caminho_imagem()
    return jsonify(enquadrar.calcular(p, request.args.get("formato", "quadrado"),
                                      float(request.args.get("largura", 40)), float(request.args.get("altura", 40)),
                                      sangria_mm=float(request.args.get("sangria", 1))))


@app.get("/api/imagem/info")
def imagem_info():
    p = _caminho_imagem()
    inf = artes.abrir_info(p)
    inf["cor_borda"] = artes.cor_da_borda(p)
    inf["tamanho_arquivo"] = p.stat().st_size
    return jsonify(inf)


@app.get("/api/lotes/<lid>/itens/<iid>/previa.png")
def previa_folha(lid, iid):
    lote = _lote(lid)
    it = dict(L.item(lote, iid))
    todos = gab.listar()
    g = paginacao.escolher_gabarito(it, todos)
    if g is None:
        abort(404)
    largura = int(request.args.get("largura", 900))
    caminho = (it.get("arte") or {}).get("caminho")
    if not caminho or not Path(caminho).exists():
        tmp = config.sub("cache") / f"prev_{uuid.uuid4().hex[:8]}.pdf"
        gab.pdf_conferencia(g, tmp)
        png = pdfgen.renderizar_png(tmp, 0, largura)
        tmp.unlink(missing_ok=True)
        return Response(png, mimetype="image/png")
    plano = paginacao.planejar(it.get("unidades") or 1, g, todos, True)  # prévia: mostra a folha mesmo se pendente
    if plano["status"] != "ok" or not plano["folhas"]:
        plano = paginacao.planejar(gab.capacidade(g), g, todos, True)
    pagina = max(1, min(int(request.args.get("pagina", 1)), len(plano["folhas"])))
    if request.args.get("ajuste"):
        it["ajuste"] = {**json.loads(request.args["ajuste"]), "editado": True}  # prévia do que está no editor
    gabs = {x["id"]: x for x in todos}
    cab = {"X-Total-Paginas": str(len(plano["folhas"])), "X-PLT": plano["folhas"][pagina - 1]["plt"] or "",
           "Cache-Control": "no-store"}
    # a mesma folha (mesma arte, ajuste, molde e configurações) não é montada de novo: reabrir e dar zoom é instantâneo
    st = Path(caminho).stat()
    cfg = store.carregar_config()
    chave = json.dumps([it, plano["folhas"][pagina - 1], gabs.get(plano["folhas"][pagina - 1]["gabarito_id"]),
                        st.st_mtime, st.st_size, cfg.get("modelo_legenda"), cfg.get("nitidez_auto")],
                       sort_keys=True, default=str)
    pdf = _PREVIAS.pegar(("pdf", chave))
    if pdf is None:
        tmp = config.sub("cache") / f"prev_{uuid.uuid4().hex[:8]}.pdf"
        pdfgen.gerar_pdf_item(it, plano, gabs, tmp, apenas_paginas=[pagina - 1])
        pdf = tmp.read_bytes()
        tmp.unlink(missing_ok=True)
        _PREVIAS.por(("pdf", chave), pdf)
    img = _PREVIAS.pegar(("img", chave, largura))
    if img is None:
        img = pdfgen.renderizar_png(pdf, 0, largura, "JPEG")
        _PREVIAS.por(("img", chave, largura), img)
    return Response(img, mimetype="image/jpeg", headers=cab)


class _Cache:
    """Guarda as últimas prévias montadas (memória limitada)."""
    def __init__(self, maximo=40):
        from collections import OrderedDict
        self.d, self.maximo, self.lock = OrderedDict(), maximo, threading.Lock()

    def pegar(self, k):
        with self.lock:
            if k in self.d:
                self.d.move_to_end(k)
                return self.d[k]
        return None

    def por(self, k, v):
        with self.lock:
            self.d[k] = v
            self.d.move_to_end(k)
            while len(self.d) > self.maximo:
                self.d.popitem(last=False)


_PREVIAS = _Cache()


# --------------------------------------------------------------------------- geração
@app.post("/api/lotes/<lid>/gerar")
def gerar(lid):
    _lote(lid)
    d = request.get_json() or {}
    tid = L.gerar_em_segundo_plano(lid, d.get("itens"))
    return jsonify({"tarefa": tid})


@app.get("/api/lotes/<lid>/compartilhada")
def compartilhada_plano(lid):
    """Folha compartilhada (modo separado): como os pedidos dividiriam as folhas."""
    from . import compartilhada
    lote = _lote(lid)
    return jsonify({**compartilhada.planejar(lote), "ultima": compartilhada.ultima_geracao(lote)})


@app.post("/api/lotes/<lid>/compartilhada/reimprimir")
def compartilhada_reimprimir(lid):
    from . import compartilhada
    _lote(lid)
    d = request.get_json() or {}
    try:
        return jsonify(compartilhada.reimprimir(lid, d.get("pasta", ""), d.get("grupo", 0), d.get("folhas") or []))
    except ValueError as e:
        return jsonify({"erro": str(e)}), 400


@app.post("/api/lotes/<lid>/compartilhada/gerar")
def compartilhada_gerar(lid):
    from . import compartilhada
    _lote(lid)
    try:
        return jsonify(compartilhada.gerar(lid))
    except ValueError as e:
        return jsonify({"erro": str(e)}), 400


@app.post("/api/lotes/<lid>/itens/<iid>/reimprimir")
def reimprimir(lid, iid):
    """Reposição de folha(s) de um pedido: PDF só com essas folhas, marcadas com -R."""
    _lote(lid)
    folhas = (request.get_json() or {}).get("folhas") or []
    return jsonify(L.reimprimir(lid, iid, folhas))


@app.get("/api/tarefas/<tid>")
def tarefa(tid):
    t = L.TAREFAS.get(tid)
    if not t:
        abort(404)
    return jsonify(t)


@app.get("/api/proximos-passos")
def passos_get():
    from . import proximos_passos
    return jsonify(proximos_passos.carregar())


@app.put("/api/proximos-passos")
def passos_put():
    from . import proximos_passos
    return jsonify(proximos_passos.salvar(request.get_json() or []))


@app.get("/api/ajustes-validados")
def validados_get():
    from . import ajustes_validados
    return jsonify(ajustes_validados.carregar())


@app.put("/api/ajustes-validados")
def validados_put():
    from . import ajustes_validados
    return jsonify(ajustes_validados.salvar(request.get_json() or {}))


# --------------------------------------------------------------------------- assistente (só leitura)
@app.get("/api/assistente/<tipo>")
def assistente_dados(tipo):
    from . import assistente
    if tipo == "pendencias":
        return jsonify(assistente.pendencias())
    if tipo == "plt":
        return jsonify(assistente.diagnostico_plt())
    if tipo == "relatorio":
        return jsonify(assistente.relatorio(request.args.get("periodo", "hoje")))
    if tipo == "ajustes":
        return jsonify(assistente.ajustes(request.args.get("parte", "")))
    if tipo == "pastas":
        return jsonify(assistente.onde_ficam())
    abort(404)


@app.get("/api/assistente/relatorio.<ext>")
def assistente_relatorio_arquivo(ext):
    from . import assistente
    per = request.args.get("periodo", "hoje")
    nome = f"relatorio_producao_{per}_{__import__('datetime').date.today().isoformat()}"
    if ext == "xlsx":
        return Response(assistente.relatorio_xlsx(per), headers={"Content-Disposition": f'attachment; filename="{nome}.xlsx"'},
                        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    if ext == "pdf":
        return Response(assistente.relatorio_pdf(per), mimetype="application/pdf",
                        headers={"Content-Disposition": f'inline; filename="{nome}.pdf"'})
    abort(404)


@app.get("/api/registro")
def registro_get():
    L.preencher_registro_antigo()
    return jsonify(registro.resumo(request.args.get("de") or None, request.args.get("ate") or None))


@app.get("/api/senha-apagar")
def senha_apagar_estado():
    return jsonify({"definida": L.senha_definida()})


@app.post("/api/lotes/<lid>/geracoes/apagar")
def apagar_geracao(lid):
    d = request.get_json() or {}
    try:
        L.apagar_geracao(lid, d.get("pasta", ""), d.get("senha", ""))
    except PermissionError as e:
        return jsonify({"erro": str(e)}), 403
    return jsonify(L.analisar(_lote(lid)))


@app.get("/api/arquivo")
def arquivo():
    p = Path(request.args.get("caminho", ""))
    if not config.dentro_da_saida(p):
        abort(403)
    if not p.exists():
        abort(404)
    return send_file(p)


@app.post("/api/abrir-pdf")
def abrir_pdf():
    """Abre um PDF gerado no Adobe Acrobat (no Windows). Só PDFs da pasta dos PDFs."""
    p = Path((request.get_json() or {}).get("caminho", ""))
    if p.suffix.lower() != ".pdf" or not p.exists() or not config.dentro_da_saida(p):
        raise ValueError("PDF não encontrado.")
    from . import janelas
    return jsonify({"abriu": janelas.abrir_pdf(p)})


@app.post("/api/abrir-pasta")
def abrir_pasta():
    p = request.get_json()["caminho"]
    if not Path(p).exists():
        raise ValueError("Pasta não encontrada.")
    from . import janelas
    janelas.abrir_pasta(p)
    return jsonify({"ok": True})


@app.post("/api/escolher-pasta")
def escolher_pasta():
    """Abre a janela do Windows para escolher pasta (o navegador não informa caminhos)."""
    try:
        import tkinter
        from tkinter import filedialog
        root = tkinter.Tk()
        root.withdraw()
        root.attributes("-topmost", True)
        inicial = (request.get_json() or {}).get("inicial") or store.carregar_config().get("ultima_pasta_artes")
        titulo = (request.get_json() or {}).get("titulo") or "Pasta das artes"
        pasta = filedialog.askdirectory(initialdir=inicial or None, title=titulo)
        root.destroy()
    except Exception as e:  # noqa: BLE001
        raise ValueError(f"Não foi possível abrir a janela de pastas ({e}). Digite o caminho.")
    return jsonify({"pasta": pasta or ""})


@app.get("/api/pasta-saida")
def pasta_saida_get():
    return jsonify({"atual": str(config.pasta_saida()), "padrao": str(config.pasta_saida_padrao()),
                    "sugestao": str(config.sugestao_pasta_saida())})


@app.post("/api/pasta-saida")
def pasta_saida_set():
    config.definir_pasta_saida((request.get_json() or {}).get("caminho") or None)
    return pasta_saida_get()


@app.post("/api/config")
def config_set():
    d = request.get_json()
    permitido = {k: d[k] for k in ("completar_folha_padrao", "modelo_legenda", "nitidez_auto") if k in d}
    if "pasta_saida" in d:
        config.definir_pasta_saida(d["pasta_saida"] or None)
    return jsonify(store.atualizar_config(**permitido))


# --------------------------------------------------------------------------- catálogo
@app.post("/api/legenda/previa")
def legenda_previa():
    """Mostra como fica a mini legenda com o modelo digitado (exemplos 3x3 redondo e 5x5 quadrado)."""
    modelo = (request.get_json() or {}).get("modelo") or pdfgen.modelo_legenda()
    ex = [({"pedido": "2612150BXN198N", "sku": "Indiv-Adesiv-Redond-3x3-100", "unidades": 100},
           {"corte_mm": {"largura": 30, "altura": 30}, "formato": "redondo"}, 1, 1),
          ({"pedido": "2612150BXN198N", "sku": "Indiv-Adesiv-Quad-5x5-500", "unidades": 500},
           {"corte_mm": {"largura": 50, "altura": 50}, "formato": "quadrado"}, 2, 11)]
    return jsonify({"modelo": modelo, "padrao": pdfgen.MODELO_LEGENDA_PADRAO, "campos": pdfgen.CAMPOS_LEGENDA,
                    "exemplos": [pdfgen.texto_legenda(i, g, f, t, modelo) for i, g, f, t in ex]})


@app.get("/api/catalogo")
def catalogo_get():
    cat = skus.catalogo()
    return jsonify({"catalogo": cat, "cobertura": paginacao.cobertura(cat, gab.listar()),
                    "completar_folha_padrao": L.completar_padrao(), "nitidez_auto": melhorar.nitidez_ligada()})


@app.put("/api/catalogo")
def catalogo_put():
    skus.salvar_catalogo(request.get_json())
    return catalogo_get()


# --------------------------------------------------------------------------- SKUs
@app.get("/api/skus")
def skus_get():
    return jsonify(skus.listar())


@app.put("/api/skus")
def skus_put():
    return jsonify(skus.salvar_tabela(request.get_json()))


# --------------------------------------------------------------------------- gabaritos
@app.get("/api/gabaritos")
def gabs():
    return jsonify([{**g, "capacidade": gab.capacidade(g), "validacao": gab.validar(g), "base_info": _base_info(g),
                     "historico_status": gab.historico_status(g)} for g in gab.listar()])


def _base_info(g):
    """Quando o PDF do molde foi atualizado (para mostrar data e hora, como na conferência do PLT)."""
    if g.get("base_atualizacao"):
        return g["base_atualizacao"]
    p = gab.caminho_base(g)
    if p:
        import datetime as _dt
        return {"arquivo": "", "data": _dt.datetime.fromtimestamp(Path(p).stat().st_mtime).isoformat(timespec="seconds")}
    return None


@app.post("/api/gabaritos")
def gab_salvar():
    import json
    dados = json.loads(request.form["gabarito"])
    if dados.get("posicoes_texto") is not None:
        dados["posicoes"] = gab.ler_posicoes_texto(dados.pop("posicoes_texto"))
    base = None
    f = request.files.get("base_pdf")
    token = Path(str(dados.pop("base_token", "") or "")).name
    if f and f.filename:
        base = Path(tempfile.mkdtemp()) / "base.pdf"
        f.save(base)
    elif token and (config.sub("cache") / f"base_{token}.pdf").exists():
        base = config.sub("cache") / f"base_{token}.pdf"     # PDF-base gerado a partir do PDF do Corel
    existente = gab.carregar(dados["id"]) if dados.get("id") else None
    nome_base = str(dados.pop("base_nome", "") or "")
    if existente and existente.get("base_pdf") and not base:
        dados["base_pdf"] = existente["base_pdf"]
    if base:   # PDF novo: guarda de qual arquivo veio e quando, para mostrar que a atualização deu certo
        import datetime as _dt
        dados["base_atualizacao"] = {"arquivo": (f.filename if f and f.filename else nome_base) or "PDF do Corel",
                                     "data": _dt.datetime.now().isoformat(timespec="seconds"),
                                     "adesivos": len(gab.normalizar(dados).get("posicoes") or [])}
    elif existente and existente.get("base_atualizacao"):
        dados["base_atualizacao"] = existente["base_atualizacao"]
    if existente and existente.get("plt_conferencia"):
        mesmo = (gab.normalizar(dados)["posicoes"] == existente["posicoes"] and dados.get("plt") == existente.get("plt")
                 and gab.normalizar(dados)["corte_mm"] == existente["corte_mm"] and dados.get("formato") == existente.get("formato"))
        if mesmo:
            dados["plt_conferencia"] = existente["plt_conferencia"]
    if dados.get("status") == "validado" and not dados.get("validado_em"):
        import datetime as _dt
        dados["validado_em"] = _dt.datetime.now().isoformat(timespec="seconds")
    gab.registrar_status(dados, existente)
    g = gab.salvar(dados, base_pdf_origem=base)
    return jsonify({**g, "capacidade": gab.capacidade(g), "validacao": gab.validar(g)})


@app.post("/api/gabaritos/<gid>/conferir-plt")
def gab_conferir_plt(gid):
    """Confere o arquivo de corte (PLT) com o molde e guarda o resultado no molde."""
    import datetime as _dt
    from . import plt
    g = gab.carregar(gid) or abort(404)
    f = request.files["arquivo"]
    bruto = f.read()
    # alguns programas do Windows gravam o PLT em UTF-16 (um byte zero entre cada letra)
    if bruto[:2] in (b"\xff\xfe", b"\xfe\xff") or bruto[:200].count(b"\x00") > 20:
        try:
            texto = bruto.decode("utf-16")
        except UnicodeDecodeError:
            texto = bruto.replace(b"\x00", b"").decode("latin-1", errors="ignore")
    else:
        texto = bruto.decode("latin-1", errors="ignore")
    r = plt.conferir(texto, g, Path(f.filename or "").name)
    g["plt_conferencia"] = {"arquivo": Path(f.filename or "").name, "data": _dt.datetime.now().isoformat(timespec="seconds"),
                            "ok": r["ok"], "resumo": r["resumo"], "itens": r["itens"]}
    g = gab.salvar(g)
    return jsonify({**r, "gabarito": {**g, "capacidade": gab.capacidade(g), "validacao": gab.validar(g)}})


@app.post("/api/gabaritos/ler-referencia")
def gab_ler_referencia():
    """Lê o PDF do Corel (marcas + contornos): posições, tamanho, formato, legenda e gera o PDF-base."""
    from . import referencia
    f = request.files["arquivo"]
    token = uuid.uuid4().hex[:12]
    ref = config.sub("cache") / f"ref_{token}.pdf"
    f.save(ref)
    info = referencia.ler(ref)
    res = referencia.gerar_base(ref, config.sub("cache") / f"base_{token}.pdf")
    info.update(token=token, contornos_removidos=res["removidos"])
    return jsonify(info)


@app.post("/api/pdf-info")
def pdf_info():
    f = request.files["arquivo"]
    tmp = Path(tempfile.mkdtemp()) / "x.pdf"
    f.save(tmp)
    return jsonify(gab.info_pdf(tmp))


@app.delete("/api/gabaritos/<gid>")
def gab_del(gid):
    gab.excluir(gid)
    return jsonify({"ok": True})


@app.get("/api/gabaritos/<gid>/conferencia.pdf")
def gab_conf(gid):
    g = gab.carregar(gid) or abort(404)
    destino = config.sub("cache") / f"conferencia_{gab.slug(g['nome'])}.pdf"
    gab.pdf_conferencia(g, destino)
    return send_file(destino, as_attachment=bool(request.args.get("baixar")),
                     download_name=destino.name)


@app.get("/api/gabaritos/<gid>/previa.png")
def gab_previa(gid):
    g = gab.carregar(gid) or abort(404)
    tmp = config.sub("cache") / f"gprev_{uuid.uuid4().hex[:8]}.pdf"
    gab.pdf_conferencia(g, tmp)
    png = pdfgen.renderizar_png(tmp, 0, int(request.args.get("largura", 700)))
    tmp.unlink(missing_ok=True)
    return Response(png, mimetype="image/png")


@app.post("/api/gabaritos/demo")
def gab_demo():
    return jsonify(gab.criar_demo(forcar=True))
