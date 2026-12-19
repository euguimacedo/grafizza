"""Dados para o Assistente Grafizza 24h (versão grátis, sem IA): só LÊ o sistema e organiza.

O assistente nunca altera nada. As respostas de texto ficam na tela (static/assistente.js); aqui ficam as consultas
que precisam dos dados: pendências, diagnóstico dos PLTs e o relatório de produção para abrir ou baixar.
"""
import datetime as _dt
import io

from . import ajustes_validados, config, proximos_passos, registro, store
from . import gabaritos as gab
from . import lote as L


# --------------------------------------------------------------------------- pendências
def pendencias() -> dict:
    lotes, pedidos_sem_arte, pedidos_pendentes = [], [], []
    for resumo in L.listar():
        if resumo.get("concluido_em"):
            continue
        l = L.carregar(resumo["id"])
        if not l:
            continue
        a = L.analisar(l)
        sem_arte = [i for i in a["itens"] if (i.get("arte") or {}).get("status") != "confirmada"]
        outros = [i for i in a["itens"] if i not in sem_arte and not i.get("pronto")]
        lotes.append({"id": l["id"], "nome": l["nome"], "itens": a["resumo"]["itens"], "prontos": a["resumo"]["prontos"],
                      "sem_arte": len(sem_arte), "geracoes": len(l.get("geracoes", [])), "criado": l.get("criado")})
        for i in sem_arte:
            pedidos_sem_arte.append({"lote": l["nome"], "pedido": i["pedido"]})
        for i in outros:
            pedidos_pendentes.append({"lote": l["nome"], "pedido": i["pedido"], "pendencias": i.get("pendencias") or []})
    moldes = []
    for g in gab.listar():
        if g.get("status") == "demonstracao":
            continue
        v = gab.validar(g)
        c = g.get("plt_conferencia")
        moldes.append({"nome": g["nome"], "status": g.get("status"), "erros": v["erros"], "avisos": v["avisos"],
                       "plt_ok": None if not c else c.get("ok"), "plt_conferido": bool(c)})
    passos = [p["texto"] for p in proximos_passos.carregar() if not p.get("feito")]
    validados = ajustes_validados.carregar()
    a_preencher = [{"parte": s["titulo"], "ajuste": i["ajuste"]} for s in validados["secoes"] for i in s["itens"]
                   if ajustes_validados._pendente(i["valor"])]
    return {"lotes": lotes, "pedidos_sem_arte": pedidos_sem_arte, "pedidos_pendentes": pedidos_pendentes,
            "moldes": moldes, "proximos_passos": passos, "a_preencher": a_preencher}


# --------------------------------------------------------------------------- PLTs
_DICAS_PLT = [
    ("Formato", "O PLT tem círculos e o molde é quadrado (ou o contrário). Confira se gerou o PLT do layout certo no Corel."),
    ("Adesivos", "A quantidade de contornos no PLT é diferente do molde: no Corel, selecione todos os contornos de corte "
                 "(e só eles) antes do Send to Cutter, ou suba de novo o PDF do molde se o layout mudou."),
    ("Tamanho", "O tamanho do corte no PLT é diferente do molde: confira o tamanho do contorno no Corel (ex.: 30,0 × 30,0 mm)."),
    ("Posições", "Os adesivos do PLT não estão nas mesmas posições do molde: o PDF e o PLT vieram de versões diferentes do "
                 "layout. Exporte o PDF e gere o PLT do mesmo arquivo do Corel e suba os dois de novo."),
    ("Legenda", "O contorno da mini legenda do PLT não bate com o do molde: inclua o retângulo da legenda na seleção do "
                "Send to Cutter ou confira a posição dele no Corel."),
    ("Nome", "O nome do arquivo PLT é diferente do cadastrado no molde: renomeie o arquivo no pendrive ou corrija o nome no molde."),
    ("Arquivo", "O Grafizza não conseguiu ler o PLT: gere de novo pelo CameraCut (Port Type U-File) e confira de novo."),
]


def diagnostico_plt() -> list:
    out = []
    for g in gab.listar():
        if g.get("status") == "demonstracao":
            continue
        c = g.get("plt_conferencia")
        item = {"nome": g["nome"], "plt": g.get("plt") or "", "conferido": bool(c), "ok": None, "problemas": [], "data": None}
        if c:
            item.update(ok=c.get("ok"), data=c.get("data"), arquivo=c.get("arquivo"), resumo=c.get("resumo"))
            for ok, frase in c.get("itens") or []:
                if ok:
                    continue
                dica = next((d for chave, d in _DICAS_PLT if frase.lower().startswith(chave.lower())), "")
                item["problemas"].append({"frase": frase, "como_resolver": dica})
        out.append(item)
    return out


# --------------------------------------------------------------------------- relatório de produção
def periodo(nome: str):
    hoje = _dt.date.today()
    if nome == "ontem":
        d = hoje - _dt.timedelta(days=1)
        return d, d, "ontem"
    if nome == "semana":
        return hoje - _dt.timedelta(days=6), hoje, "últimos 7 dias"
    if nome == "mes":
        return hoje.replace(day=1), hoje, "este mês"
    if nome == "30":
        return hoje - _dt.timedelta(days=29), hoje, "últimos 30 dias"
    return hoje, hoje, "hoje"


def relatorio(nome_periodo="hoje") -> dict:
    de, ate, rotulo = periodo(nome_periodo)
    L.preencher_registro_antigo()
    r = registro.resumo(de.isoformat(), ate.isoformat())
    return {"de": de.isoformat(), "ate": ate.isoformat(), "rotulo": rotulo, **r}


_NOMES_EVENTO = {"geracao": "Gerou PDFs", "reposicao": "Reimpressão", "geracao_apagada": "Apagou geração",
                 "lote_excluido": "Excluiu lote", "lote_concluido": "Concluiu lote", "lote_reaberto": "Reabriu lote"}


def _linhas_eventos(r):
    for e in r["eventos"]:
        quando = _dt.datetime.fromisoformat(e["data"]).strftime("%d/%m/%Y %H:%M")
        if e["tipo"] == "geracao":
            det = f"{e.get('pdfs', '')} PDF(s) · pedidos: {', '.join(e.get('pedidos') or [])}"
        elif e["tipo"] == "reposicao":
            det = f"pedido {e.get('pedido', '')} · folha(s) {', '.join(map(str, e.get('numeros_folhas') or []))}"
        else:
            det = ""
        yield [quando, _NOMES_EVENTO.get(e["tipo"], e["tipo"]), e.get("lote", ""), int(e.get("folhas") or 0),
               int(e.get("adesivos") or 0), det]


def relatorio_xlsx(nome_periodo="hoje") -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Font
    r = relatorio(nome_periodo)
    wb = Workbook()
    ws = wb.active
    ws.title = "Resumo"
    t = r["total"]
    ws.append([f"Relatório de produção — {r['rotulo']} ({r['de']} a {r['ate']})"])
    ws["A1"].font = Font(bold=True, size=13)
    ws.append([])
    for rot, v in [("Folhas SRA3 no total", t["folhas"]), ("Folhas geradas", t["folhas_geradas"]),
                   ("Vezes que gerou PDFs", t["geracoes"]), ("Folhas reimpressas", t["folhas_reimpressas"]),
                   ("Reimpressões", t["reimpressoes"]), ("Gerações apagadas", t["apagadas"]),
                   ("Folhas apagadas", t["folhas_apagadas"]), ("Adesivos gerados", t["adesivos"])]:
        ws.append([rot, v])
    ws.column_dimensions["A"].width = 28
    d = wb.create_sheet("Por dia")
    d.append(["Dia", "Gerações", "Folhas geradas", "Reimpressões", "Folhas reimpressas", "Apagadas", "Total de folhas", "Adesivos"])
    for x in r["dias"]:
        d.append([x["dia"], x["geracoes"], x["folhas_geradas"], x["reimpressoes"], x["folhas_reimpressas"], x["apagadas"],
                  x["folhas"], x["adesivos"]])
    e = wb.create_sheet("Tudo o que aconteceu")
    e.append(["Quando", "O quê", "Lote", "Folhas", "Adesivos", "Detalhes"])
    for linha in _linhas_eventos(r):
        e.append(linha)
    for sh in (d, e):
        for c in sh[1]:
            c.font = Font(bold=True)
    e.column_dimensions["A"].width = 17
    e.column_dimensions["B"].width = 16
    e.column_dimensions["C"].width = 24
    e.column_dimensions["F"].width = 60
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def relatorio_pdf(nome_periodo="hoje") -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    r = relatorio(nome_periodo)
    est = getSampleStyleSheet()
    buf = io.BytesIO()
    titulo = f"Relatório de produção — {r['rotulo']}"
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=36, rightMargin=36, topMargin=36, bottomMargin=36,
                            title=titulo, author="Grafizza — Produção de Adesivos")
    de = _dt.date.fromisoformat(r["de"]).strftime("%d/%m/%Y")
    ate = _dt.date.fromisoformat(r["ate"]).strftime("%d/%m/%Y")
    t = r["total"]
    el = [Paragraph(titulo, est["Title"]), Paragraph(f"Período: {de}" + ("" if de == ate else f" a {ate}"), est["Normal"]),
          Spacer(1, 10)]
    tab = [["Folhas SRA3 no total", t["folhas"]], ["Folhas geradas", f"{t['folhas_geradas']} ({t['geracoes']} vezes)"],
           ["Folhas reimpressas", f"{t['folhas_reimpressas']} ({t['reimpressoes']} vezes)"],
           ["Gerações apagadas", f"{t['apagadas']} ({t['folhas_apagadas']} folhas)"], ["Adesivos gerados", t["adesivos"]]]
    tb = Table(tab, colWidths=[220, 200])
    tb.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.3, colors.grey), ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
                            ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#CFFAF5"))]))
    el += [tb, Spacer(1, 14)]
    linhas = list(_linhas_eventos(r))
    if linhas:
        el.append(Paragraph("Tudo o que aconteceu", est["Heading3"]))
        cel = est["Normal"].clone("cel", fontSize=8, leading=10)
        dados = [["Quando", "O quê", "Lote", "Folhas", "Detalhes"]] + [
            [Paragraph(a, cel), Paragraph(b, cel), Paragraph(c, cel), str(f), Paragraph(det, cel)]
            for a, b, c, f, _ad, det in linhas]
        te = Table(dados, colWidths=[70, 75, 105, 40, 233], repeatRows=1)
        te.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.3, colors.grey), ("FONTSIZE", (0, 0), (-1, -1), 8),
                                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#CFFAF5")), ("VALIGN", (0, 0), (-1, -1), "TOP")]))
        el.append(te)
    else:
        el.append(Paragraph("Nada registrado nesse período.", est["Normal"]))
    doc.build(el)
    return buf.getvalue()


def ajustes(parte: str) -> list:
    """Partes dos Ajustes validados cujo título contém a palavra (impressão, corte, corel, plotter...)."""
    p = (parte or "").lower()
    return [s for s in ajustes_validados.carregar()["secoes"] if p in s["titulo"].lower()]


def onde_ficam() -> dict:
    return {"pdfs": str(config.pasta_saida()), "dados": str(config.pasta_dados())}
