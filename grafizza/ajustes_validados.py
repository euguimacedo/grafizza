"""Ajustes validados: o "caderno" com as configurações que funcionam (impressão, corte, molde).

Fica em dados/ajustes_validados.json. Começa com o que foi validado nos testes; o operador edita e completa.
Valor vazio ou começando com "?" aparece como "a preencher".

Quando o modelo do Grafizza ganha ajustes novos (PADRAO_VERSAO), eles entram no caderno de quem já tinha
salvo sem apagar nada: só preenchem o que estava "a preencher" e acrescentam partes e linhas novas.
"""
import datetime as _dt

from . import config, store

PADRAO_VERSAO = 11

PADRAO = [
    {"titulo": "Equipamentos", "itens": [
        ["Plotter de recorte", "Bannercut CamPro A3 Pro – WMS Single Head (usada)", "Adesivos (meio corte). Configurações nas partes de Corte abaixo"],
        ["Plotter de recorte 2", "CamPro A3 Pro – WMS Hybrid Dual Head", "Tags: corte total e vinco. Perfil próprio na parte \"Plotter 2\" (a validar)"],
        ["Impressora", "Konica Minolta C368 (driver PS)", ""],
        ["Papel", "Colacril Couchê 80 g / ADC200 / 90 g, 190 g/m², SRA3 320 × 450 mm", ""],
        ["Papel: produto comprado", "Adesivo Brilho Colacril ADC200 · 320 × 450 mm · pacote com 400 folhas", ""],
        ["Papel: fornecedor", "Camila Papéis", "Preço, frete e pagamento: escreva aqui (fica só neste computador)"],
    ]},
    {"titulo": "Moldes: espaçamento recomendado (menos folhas e menos sobra)", "itens": [
        ["Regra", "Padrão: Horizontal 3 mm / Vertical 2,5 mm (quando cabe a mesma quantidade); se não couber, 2 mm",
         "A matriz sai mais fácil. Quadrados com cantos arredondados de 2,0 mm"],
        ["3×3 (30 mm) Redondo e Quadrado", "Horizontal 3 mm / Vertical 2,5 mm · 117 por folha (9 × 13)",
         "13 fileiras com 2,5 mm = 420 mm: sobram 3,5 mm até as mini legendas de 4 mm"],
        ["4×4 (40 mm) Redondo e Quadrado", "Horizontal 3 mm / Vertical 2,5 mm · 70 por folha (7 × 10)",
         "Testado: com as mini legendas de 4 mm em Y ±215,5 sobram 2,25 mm até a fileira"],
        ["5×5 (50 mm) Redondo e Quadrado", "Horizontal 3 mm / Vertical 2,5 mm · 40 por folha (5 × 8)",
         "6 colunas (48) passariam das marcas da câmera e da área que a Konica imprime"],
        ["6×6 (60 mm) Redondo e Quadrado", "Horizontal 2 mm / Vertical 2,5 mm · 30 por folha (5 × 6) · a validar",
         "Com 3 mm na horizontal cai para 4 colunas (24). Conferir a margem no primeiro teste"],
        ["7×7 (70 mm) Redondo e Quadrado", "Horizontal 3 mm / Vertical 2,5 mm · 20 por folha (4 × 5)",
         "Com 2 mm também 20"],
        ["8×8 (80 mm) Redondo e Quadrado", "Horizontal 3 mm / Vertical 2,5 mm · 15 por folha (3 × 5)",
         "Com 2 mm também 15"],
        ["Margens usadas na conta", "Page edge left blank 5 mm / 12 mm (como no 3×3 Redondo)", "O Auto Fill do Corel confirma a quantidade na hora"],
    ]},
    {"titulo": "CorelDRAW: novo documento (Criar um novo documento)", "itens": [
        ["Largura × Altura", "320,0 × 450,0 mm", "SRA3"],
        ["Número de páginas", "1", ""],
        ["Orientação", "Retrato", ""],
        ["Modo de cores primárias", "CMYK", ""],
        ["Resolução", "600 dpi", ""],
        ["Tipo de papel", "Personalizado", ""],
        ["Sangramento", "Desmarcado", ""],
        ["Perfil RGB", "(Padrão) sRGB IEC61966-2.1", ""],
        ["Perfil CMYK", "(Padrão) U.S. Web Coated (SWOP) v2", ""],
    ]},
    {"titulo": "CorelDRAW: Auto Fill Page (molde 3×3 Redondo, 117 adesivos)", "itens": [
        ["Adesivos", "117 círculos de 30 mm (9 × 13)", ""],
        ["Spacing → Horizontal / Vertical", "2,0 mm / 2,0 mm", "Com 3 mm também cabem 117"],
        ["Page edge left blank → Horizontal / Vertical", "5 mm / 12 mm", ""],
        ["Add Marks", "Marcado", ""],
        ["Mark Type", "Right Angle", ""],
        ["Margins", "7,0 mm", ""],
        ["QR Code", "Desmarcado", ""],
        ["Quantity / QR Size", "2 / 10 mm", "Só valem com QR Code marcado"],
        ["Center to bottom distance", "14,0 mm", ""],
        ["Print mask around registration marks", "Desmarcado", ""],
        ["Add middle mark on paper", "Marcado", ""],
        ["Quick Copy / Copy to multiple documents / Batch cutting", "Desmarcados", ""],
        ["Camadas no painel Objetos", "sk_marks (marcas, travada) e Camada 1 (retângulo da legenda + elipses)", ""],
    ]},
    {"titulo": "CorelDRAW: contornos de corte e mini legenda", "itens": [
        ["Preenchimento dos contornos", "Nenhum", ""],
        ["Quadrados: cantos", "Arredondados 2,0 mm nos 4 cantos",
         "A matriz sai inteira (sem os piques que a voltinha da lâmina faz nos cantos retos)"],
        ["Cor do contorno que corta", "Magenta C:0 M:100 Y:0 K:0", "É a cor que a plotter corta"],
        ["Espessura do contorno", "0,200 mm", ""],
        ["Retângulo da mini legenda: tamanho", "110,0 × 4,0 mm",
         "Com 5 mm a matriz entre a legenda e a fileira ficava fina demais"],
        ["Retângulo da mini legenda: posição (barra de propriedades)", "X: −0,02 mm · Y: −215,5 mm",
         "Dentro da área imprimível da Konica, embaixo dos adesivos"],
        ["Retângulo da mini legenda: cantos", "Arredondados, 1,0 mm nos 4 cantos", ""],
        ["Retângulo da mini legenda de CIMA: posição", "X: −0,02 mm · Y: +215,5 mm (mesmo tamanho e cantos)",
         "Espelho do de baixo. Na folha compartilhada identifica o pedido de cima; no normal repete a legenda"],
        ["Borda de descarte", "Sem borda", "Com a borda a matriz do couché rasgava perto das bordas"],
        ["Exportar PDF para o Grafizza", "Tamanho real, com marcas e contornos, sem reduzir imagens", "Subir em Grafizza → Moldes → Escolher o PDF do Corel"],
    ]},
    {"titulo": "Corte: CameraCut (Send to Cutter, a maçã vermelha)", "itens": [
        ["Connection → Port Type", "U-File", "Gera o arquivo para o pendrive"],
        ["Cutting Options → Blade", "Marcado", ""],
        ["Blade Offset", "0,35 mm", ""],
        ["OverCut", "0,00 mm", ""],
        ["Turn knife", "Desmarcado", ""],
        ["Segment / Number Of Cuts / 2 Times Mode", "Desmarcados", ""],
        ["Pré-visualização", "306,0 × 436,0 mm", ""],
        ["Setting → Cutting Settings → Starting point of curve", "Default", ""],
        ["Setting → Cutting Settings → Processing direction", "Default", ""],
        ["Setting → Cutting Settings → Simplified blade direction", "Desmarcado", "Marcado: o círculo não fechava na fileira que corta da esquerda para a direita"],
        ["Setting → Cutting Order → Model", "None", ""],
        ["Nome do PLT no U Disk", "3x3cm_Red_Gabarito.plt", "Depois de gerar, conferir no Grafizza (Moldes → Conferir PLT)"],
    ]},
    {"titulo": "Corte: plotter (painel da CamPro A3 Pro)", "itens": [
        ["Como corta", "PLT direto no pendrive (U Disk)", "Pelo U Disk valem a velocidade e a força do painel"],
        ["Force/Speed → SPEED", "13 (1000 mm/s), o máximo", ""],
        ["Force/Speed → FORCE", "30",
         "Com 28 a matriz dos quadrados rasgava; 30 deu melhor resultado (o liner continua inteiro)"],
        ["Lâmina", "Vermelha (45°), minimamente exposta", "Bannerjet: amarela = 30°, vermelha = 45°, azul = 60°"],
        ["Advanced Options → Reverse Function", "Desmarcado", ""],
        ["Advanced Options → Jam mode", "Marcado", ""],
        ["Advanced Options → Skip when no scan", "Desmarcado", ""],
        ["Advanced Options → Reset count cutting", "Marcado", ""],
        ["Advanced Options → Auto original point", "Marcado", ""],
        ["Advanced Options → Roll material mode", "Desmarcado", ""],
        ["Advanced Options → QR Search Favorites / UDisk / WIFI", "Marcados", ""],
        ["Advanced Options → QR Search root directly", "Desmarcado", ""],
        ["Advanced Options → Alarm after completion", "Marcado", ""],
        ["Advanced Options → Overspeed mode", "Desmarcado", ""],
        ["Roletes de pressão", "Pressionados", ""],
    ]},
    {"titulo": "Plotter 2: CamPro A3 Pro – WMS Hybrid Dual Head (tags: corte total e vinco)", "itens": [
        ["Uso", "Tags com corte total; vinco quando precisar", ""],
        ["Como corta", "?", "U Disk ou cabo/Wi-Fi"],
        ["Lâmina de corte total: cor/ângulo", "?", ""],
        ["Lâmina de corte total: exposição", "?", "Tem que atravessar o papel inteiro"],
        ["Ferramenta de vinco", "?", ""],
        ["Force/Speed → SPEED (corte total)", "?", ""],
        ["Force/Speed → FORCE (corte total)", "?", ""],
        ["Force do vinco", "?", ""],
        ["CameraCut → Configure Dual Blades (Left Tool / Right Tool)", "?", "Qual ferramenta fica em cada lado e qual corta primeiro"],
        ["CameraCut → Blade Offset / OverCut / Turn knife", "?", "Validar se é igual à Single Head (0,35 / 0,00 / desmarcado)"],
        ["CameraCut → Simplified blade direction", "?", "Na Single Head: desmarcado"],
        ["Cor do contorno de corte total no Corel", "?", ""],
        ["Cor do contorno de vinco no Corel", "?", ""],
        ["Pontes (pontinhas) para o cliente destacar da folha", "?", "Largura e quantidade de pontes por círculo/quadrado"],
        ["Advanced Options (painel)", "?", "Anotar as opções que ficaram marcadas"],
    ]},
    {"titulo": "Impressão: Adobe Acrobat (janela Imprimir)", "itens": [
        ["Programa para abrir o PDF", "Adobe Acrobat (botão Abrir PDF do Grafizza)", "O Chrome deixa a impressão lenta e menos nítida"],
        ["Impressora", "Konica Minolta C368 PS", ""],
        ["Tamanho", "Tamanho real", "Nunca \"Ajustar\" nem \"Reduzir páginas muito grandes\""],
        ["Orientação", "Retrato", ""],
        ["Escala de cinza / Economizar tinta-toner", "Desmarcados", ""],
        ["Imprimir em ambos os lados / Escolher origem do papel", "Desmarcados", ""],
        ["Formulários e comentários", "Documento e marcações", ""],
        ["Avançado → Idioma PostScript", "Idioma de nível 3", ""],
        ["Avançado → Política de fontes e recursos", "Enviar por intervalo", ""],
        ["Avançado → Fazer download de fontes asiáticas", "Marcado", ""],
        ["Avançado → Permitir que a impressora determine as cores", "Desmarcado", ""],
        ["Avançado → Tratar cinzas como somente K / Preservar preto", "Marcados", ""],
        ["Avançado → Preservar CMYK primárias", "Desmarcado", ""],
        ["Avançado → Imprimir como imagem", "Desmarcado", ""],
        ["Avançado → Simular sobreposta / Imprimir no arquivo", "Desmarcados", ""],
    ]},
    {"titulo": "Impressão: driver da Konica (Propriedades)", "itens": [
        ["Favorite Setting", "UsarSempre", "Predefinição salva com tudo abaixo"],
        ["My Tab / Basic → Original Size", "SRA3", ""],
        ["Paper Size", "Same as Original Size", "Não pode ser A3"],
        ["Original Orientation", "Portrait", ""],
        ["Zoom", "Manual 100%", ""],
        ["Paper Tray", "Bypass Tray", "O tipo de papel no painel da Konica tem que ser o mesmo"],
        ["Paper Type", "Thick 2", "Thick 3 piorou a qualidade e os pontinhos"],
        ["Select Color", "Full Color", ""],
        ["Print Type", "1-Sided", ""],
        ["Output Method", "Print", ""],
        ["Quality → Resolution", "600 dpi", ""],
        ["Quality → Color Settings", "DTP", "Melhor qualidade. Rosa claro sai um pouco mais escuro (ajustar depois)"],
        ["Quality → Auto Trapping / Black Over Print / Toner Save", "Desmarcados", ""],
        ["Quality Adjustment (Detail) → Text", "Pure Black Off · Screen High Resolution", ""],
        ["Quality Adjustment (Detail) → Photo", "Pure Black Off · Screen Resolution · Smoothing Auto", ""],
        ["Quality Adjustment (Detail) → Figure/Table/Graph", "Pure Black Off · Screen High Resolution · Smoothing Auto", ""],
    ]},
    {"titulo": "Matriz e acabamento", "itens": [
        ["Como puxar a matriz", "Começar por um canto, devagar, dobrando para trás rente à folha", "Puxar para cima rasga a matriz de papel"],
    ]},
]


def _arquivo():
    return config.pasta_dados() / "ajustes_validados.json"


def _pendente(v) -> bool:
    v = str(v or "").strip()
    return not v or v.startswith("?")


def _padrao():
    return [{"titulo": s["titulo"], "itens": [{"ajuste": a, "valor": v, "obs": o} for a, v, o in s["itens"]]}
            for s in PADRAO]


def _chave(t) -> str:
    return " ".join(str(t or "").lower().split())


# valores do modelo que foram corrigidos depois: (ajuste, valor antigo) -> troca só se o operador não mexeu
CORRIGIDOS = {
    ('Regra', '3 mm só onde a quantidade é a mesma (pode ser só num sentido); nos outros, 2 mm'),
    ('3×3 (30 mm) Redondo e Quadrado', 'Horizontal 3 mm / Vertical 2 mm · 117 por folha (9 × 13)'),
    ('4×4 (40 mm) Redondo e Quadrado', 'Horizontal 3 mm / Vertical 2 mm · 70 por folha (7 × 10)'),
    ('5×5 (50 mm) Redondo e Quadrado', 'Horizontal 3 mm / Vertical 3 mm · 40 por folha (5 × 8)'),
    ('6×6 (60 mm) Redondo e Quadrado', '2 mm · 30 por folha'),
    ('7×7 (70 mm) Redondo e Quadrado', '3 mm · 20 por folha'),
    ('8×8 (80 mm) Redondo e Quadrado', '3 mm · 15 por folha'),
    ('Retângulo da mini legenda: tamanho', '110,0 × 5,0 mm'),
    ('Retângulo da mini legenda: posição (barra de propriedades)', 'X: −0,02 mm · Y: −215,0 mm'),
    ('Retângulo da mini legenda de CIMA: posição', 'X: −0,02 mm · Y: +215,0 mm (mesmo tamanho e cantos)'),
    ('Force/Speed → FORCE', '28'),
    ("3×3 (30 mm) Redondo e Quadrado", "3 mm · 117 por folha (9 × 13)"),
    ("4×4 (40 mm) Redondo e Quadrado", "2 mm · 70 por folha"),
    ("5×5 (50 mm) Redondo e Quadrado", "2 mm · 48 por folha"),
}


def _incluir_novidades(d: dict) -> dict:
    """Junta os ajustes novos do modelo sem apagar nada do que o operador escreveu."""
    secoes = d.get("secoes") or []
    novos = {_chave(i["ajuste"]): i for s in _padrao() for i in s["itens"]}
    for sec in secoes:
        for i in sec.get("itens") or []:
            if (i.get("ajuste"), i.get("valor")) in CORRIGIDOS and _chave(i.get("ajuste")) in novos:
                i.update(valor=novos[_chave(i["ajuste"])]["valor"], obs=novos[_chave(i["ajuste"])]["obs"])
    for nova in _padrao():
        sec = next((s for s in secoes if _chave(s.get("titulo")) == _chave(nova["titulo"])), None)
        if sec is None:
            pos = next((i for i, p in enumerate(_padrao()) if p["titulo"] == nova["titulo"]), len(secoes))
            secoes.insert(min(pos, len(secoes)), nova)
            continue
        anterior = None
        for item in nova["itens"]:
            atual = next((i for i in sec["itens"] if _chave(i.get("ajuste")) == _chave(item["ajuste"])), None)
            if atual is None:
                # volta no lugar certo: logo depois da linha que vem antes dela no modelo
                pos = next((k + 1 for k, i in enumerate(sec["itens"]) if anterior is not None
                            and _chave(i.get("ajuste")) == _chave(anterior)), len(sec["itens"]))
                sec["itens"].insert(pos, item)
            elif _pendente(atual.get("valor")) and not _pendente(item["valor"]):
                atual["valor"] = item["valor"]
                if not atual.get("obs") or atual.get("obs", "").startswith("Preencher"):
                    atual["obs"] = item["obs"]
            anterior = item["ajuste"]
    d["secoes"] = secoes
    return d


def carregar() -> dict:
    d = store.ler_json(_arquivo())
    if not d:
        return {"secoes": _padrao(), "atualizado_em": None, "versao_padrao": PADRAO_VERSAO}
    if int(d.get("versao_padrao") or 1) < PADRAO_VERSAO:
        d = _incluir_novidades(d)
        d["versao_padrao"] = PADRAO_VERSAO
        store.gravar_json(_arquivo(), d)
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
    d = {"secoes": secoes, "atualizado_em": _dt.datetime.now().isoformat(timespec="seconds"),
         "versao_padrao": PADRAO_VERSAO}
    store.gravar_json(_arquivo(), d)
    return d
