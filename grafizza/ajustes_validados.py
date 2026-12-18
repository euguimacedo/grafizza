"""Ajustes validados: o "caderno" com as configurações que funcionam (impressão, corte, molde).

Fica em dados/ajustes_validados.json. Começa com o que foi validado nos testes; o operador edita e completa.
Valor vazio ou começando com "?" aparece como "a preencher".
"""
import datetime as _dt

from . import config, store

PADRAO = [
    {"titulo": "Impressão: Konica Minolta C368 (pelo Adobe Acrobat)", "itens": [
        ["Programa para abrir o PDF", "Adobe Acrobat (botão Abrir PDF do Grafizza)", "O Chrome deixa a impressão lenta e menos nítida"],
        ["Tamanho", "Tamanho real (escala 100%)", "Nunca \"Ajustar\" nem \"Reduzir páginas muito grandes\""],
        ["Orientação", "Retrato", ""],
        ["Avançado → Imprimir como imagem", "Desmarcado", ""],
        ["Escala de cinza / Economizar toner", "Desmarcados", ""],
        ["Propriedades → Tamanho do papel", "SRA3 (320 × 450 mm)", "Não pode ser A3"],
        ["Propriedades → Bandeja", "Bypass", "O tipo de papel no painel da Konica tem que ser o mesmo"],
        ["Propriedades → Tipo de papel", "Thick 2", "Thick 3 piorou a qualidade e os pontinhos"],
        ["Propriedades → Cor", "Full color", ""],
        ["Propriedades → Modo de cor", "DTP", "Melhor qualidade. Rosa claro sai um pouco mais escuro (ajustar depois)"],
        ["Papel", "Colacril Couchê 80 g / ADC200 / 90 g, 190 g/m², SRA3", ""],
    ]},
    {"titulo": "Corte: CameraCut (Send to Cutter)", "itens": [
        ["Lâmina", "Vermelha (45°)", "Bannerjet: amarela = 30°, vermelha = 45°, azul = 60°"],
        ["Blade Offset", "?", "Preencher com o valor que deu certo"],
        ["OverCut", "?", "Preencher com o valor que deu certo"],
        ["Turn knife", "?", "Preencher (ligado/desligado e o valor)"],
        ["Setting → Cutting Settings → Simplified blade direction", "Desmarcado", "Marcado: o círculo não fechava na fileira que corta da esquerda para a direita"],
        ["Setting → Cutting Order", "None", ""],
        ["Nome do PLT no U Disk", "3x3cm_Red_Gabarito.plt", "Depois de gerar, conferir no Grafizza (Moldes → Conferir PLT)"],
    ]},
    {"titulo": "Corte: painel da CamPro A3 Pro", "itens": [
        ["Force/Speed → SPEED", "?", "Pelo U Disk vale a velocidade do painel"],
        ["Force/Speed → FORCE", "?", "Menor força que destaca limpo (força alta prende a cabeça embaixo)"],
        ["Altura da lâmina no suporte", "?", "Ponta aparecendo só um fio; com a cabeça levantada não encosta no papel"],
        ["Advanced Options → Overspeed mode", "Desmarcado", ""],
        ["Roletes de pressão", "Pressionados", ""],
    ]},
    {"titulo": "Molde 3×3 Redondo (CorelDRAW)", "itens": [
        ["Folha", "SRA3 320 × 450 mm", ""],
        ["Adesivos", "117 círculos de 30 mm (9 × 13)", ""],
        ["Auto Fill → Spacing", "2 mm × 2 mm", "Com 3 mm também cabem 117"],
        ["Auto Fill → Page edge", "5 / 12 mm", ""],
        ["Marcas (sk_marks)", "Right Angle, margem 7 mm", ""],
        ["Contorno da mini legenda", "110 × 5 mm, cantos arredondados 1 mm", "Dentro da área imprimível da Konica"],
        ["Borda de descarte", "Sem borda", "Com a borda a matriz do couché rasgava perto das bordas"],
        ["Exportar PDF", "Tamanho real, com marcas e contornos, sem reduzir imagens", "Subir no Grafizza: Moldes → Escolher o PDF do Corel"],
    ]},
    {"titulo": "Matriz e acabamento", "itens": [
        ["Como puxar a matriz", "Começar por um canto, devagar, dobrando para trás rente à folha", "Puxar para cima rasga a matriz de papel"],
    ]},
]


def _arquivo():
    return config.pasta_dados() / "ajustes_validados.json"


def carregar() -> dict:
    d = store.ler_json(_arquivo())
    if not d:
        d = {"secoes": [{"titulo": s["titulo"], "itens": [{"ajuste": a, "valor": v, "obs": o} for a, v, o in s["itens"]]}
                        for s in PADRAO], "atualizado_em": None}
    return d


def salvar(dados: dict) -> dict:
    secoes = []
    for s in dados.get("secoes") or []:
        titulo = str(s.get("titulo") or "").strip()
        itens = [{"ajuste": str(i.get("ajuste") or "").strip(), "valor": str(i.get("valor") or "").strip(),
                  "obs": str(i.get("obs") or "").strip()} for i in s.get("itens") or []]
        itens = [i for i in itens if i["ajuste"] or i["valor"] or i["obs"]]
        if titulo or itens:
            secoes.append({"titulo": titulo or "Sem título", "itens": itens})
    d = {"secoes": secoes, "atualizado_em": _dt.datetime.now().isoformat(timespec="seconds")}
    store.gravar_json(_arquivo(), d)
    return d
