"""Importação de pedidos (Excel .xlsx do UpSeller e CSV) com prévia e mapeamento de colunas.

Todos os valores são lidos como TEXTO: IDs de pedido mantêm zeros iniciais.
"""
import csv
import datetime as _dt
import io
import re
import unicodedata
import uuid
from pathlib import Path

from . import store

CAMPOS = {
    "pedido": "Nº do pedido da plataforma",
    "sku": "SKU",
    "variacao": "Descrição da variação",
    "quantidade": "Quantidade comprada (kits)",
    "ident": "Identificação do item (opcional)",
    "data_pedido": "Data e hora do pedido (opcional)",
    "cliente": "Cliente / usuário (opcional)",
    "valor": "Valor do pedido (opcional)",
}
# Campos só para conferência na tela (não vão para o PDF impresso).
CAMPOS_CONFERENCIA = ("data_pedido", "cliente", "valor")
OBRIGATORIOS = ("pedido", "quantidade")

# Palavras-chave para sugerir o mapeamento quando ainda não há um salvo.
# Nomes de coluna de cada canal (UpSeller, Shopee, TikTok Shop, Mercado Livre), do mais específico ao mais genérico.
_PALAVRAS = {
    "pedido": ["pedido da plataforma", "n o de venda", "no de venda", "n de venda", "numero de venda", "n do pedido", "no do pedido",
               "numero do pedido", "order sn", "order id", "id do pedido", "pedido", "venda"],
    "sku": ["numero de referencia sku", "sku da variacao", "seller sku", "sku do vendedor", "sku"],
    "variacao": ["nome da variacao", "variacao", "variation", "modelo"],
    "quantidade": ["quantidade", "qtd", "qty", "quantity", "unidades"],
    "ident": ["id do item", "item id", "identificacao do item", "id do produto", "item"],
    "data_pedido": ["hora do pedido", "data do pedido", "data da venda", "data de criacao", "hora de criacao",
                    "created time", "criado em", "order time", "data"],
    "cliente": ["nome de usuario do comprador", "usuario do comprador", "buyer username", "nome de usuario",
                "usuario", "nome do comprador", "comprador", "cliente", "buyer"],
    "valor": ["valor do pedido", "total do pedido", "valor total do pedido", "order amount", "order total",
              "valor total", "total brl", "total"],
}
# Colunas que parecem certas pelo nome, mas não são (ex.: "Frete do Comprador" não é o cliente).
_EXCLUIR = {
    "pedido": ["status", "estado", "data", "hora", "valor", "tipo", "motivo", "pacote", "anuncio", "hora"],
    "quantidade": ["valor", "total", "mapead", "devolv", "estoque", "reembols", "cancel", "returned", "return",
                   "produtos"],
    "sku": ["principal", "armazem", "sku id", "id do sku", "id da sku"],
    "variacao": ["id ", "id da", "id do"],
    "cliente": ["frete", "valor", "total", "endereco", "telefone", "cpf", "cep", "cidade", "estado", "email",
                "nota", "observ", "mensagem", "message", "comentario", "obs", "documento", "note"],
    "valor": ["produto", "frete", "desconto", "comissao", "lucro", "tarifa", "imposto", "envio", "shipping",
              "unitario", "original", "acordado"],
    "data_pedido": ["pagamento", "envio", "saida", "retirada", "prazo", "programado", "etiqueta", "entrega",
                    "paid", "shipped", "delivered", "cancel"],
}

# Colunas típicas de cada canal, para dizer na tela de onde veio a planilha.
_ASSINATURAS = {
    "UpSeller": ["nome da loja no upseller", "pedido da plataforma", "status de armazem 3pl"],
    "Shopee": ["numero de referencia sku", "nome de usuario comprador", "n de referencia do sku principal"],
    "TikTok Shop": ["seller sku", "sku do vendedor", "order id", "buyer username", "created time"],
    "Mercado Livre": ["n o de venda", "no de venda", "de anuncio", "titulo do anuncio", "receita por produtos brl"],
}


def canal_pelo_pedido(pedido) -> str:
    """Reconhece o canal pelo formato do número do pedido (quando a planilha não diz)."""
    p = re.sub(r"[\s#]", "", str(pedido or "")).upper()
    if re.fullmatch(r"\d{6}[A-Z0-9]{8}", p) and re.search(r"[A-Z]", p):
        return "Shopee"            # ex.: 2612150BXN198N (AAMMDD + 8 letras/números)
    if re.fullmatch(r"[57]\d{17}", p):
        return "TikTok Shop"       # 18 dígitos, começa com 5 ou 7
    if re.fullmatch(r"2000\d{9,14}", p):
        return "Mercado Livre"     # começa com 2000
    return ""


def detectar_canal(cabecalhos) -> str:
    norm = [normalizar_texto(c) for c in cabecalhos]
    pontos = {canal: sum(1 for a in sinais if any(a in n for n in norm)) for canal, sinais in _ASSINATURAS.items()}
    canal, p = max(pontos.items(), key=lambda kv: kv[1])
    return canal if p else ""


def normalizar_texto(s: str) -> str:
    s = unicodedata.normalize("NFKD", str(s or ""))
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = s.lower().replace("º", "o").replace("°", "o")
    s = re.sub(r"[^a-z0-9]+", " ", s)
    return s.strip()


def _celula_para_texto(cell) -> str:
    v = cell.value
    if v is None:
        return ""
    if isinstance(v, bool):
        return "VERDADEIRO" if v else "FALSO"
    if isinstance(v, (int, float)):
        if isinstance(v, float) and not v.is_integer():
            return repr(v)
        txt = str(int(v))
        fmt = str(getattr(cell, "number_format", "") or "")
        # Formato "000000" no Excel: o número é exibido com zeros à esquerda.
        if re.fullmatch(r"0+", fmt) and len(fmt) > len(txt):
            txt = txt.zfill(len(fmt))
        return txt
    if isinstance(v, (_dt.datetime, _dt.date)):
        return v.isoformat()
    return str(v).strip()


def ler_linhas(caminho) -> list:
    """Lê todas as linhas como listas de texto."""
    caminho = Path(caminho)
    ext = caminho.suffix.lower()
    if ext in (".xlsx", ".xlsm"):
        import openpyxl
        wb = openpyxl.load_workbook(caminho, data_only=True, read_only=False)
        ws = wb.worksheets[0]
        linhas = [[_celula_para_texto(c) for c in row] for row in ws.iter_rows()]
        wb.close()
    elif ext in (".csv", ".txt"):
        bruto = caminho.read_bytes()
        for enc in ("utf-8-sig", "cp1252", "latin-1"):
            try:
                texto = bruto.decode(enc)
                break
            except UnicodeDecodeError:
                continue
        amostra = texto[:4096]
        try:
            dialeto = csv.Sniffer().sniff(amostra, delimiters=";,\t")
            delim = dialeto.delimiter
        except csv.Error:
            delim = ";" if amostra.count(";") >= amostra.count(",") else ","
        linhas = [[c.strip() for c in r] for r in csv.reader(io.StringIO(texto), delimiter=delim)]
    else:
        raise ValueError("Formato não suportado. Use .xlsx ou .csv")
    # remove linhas totalmente vazias do fim
    while linhas and not any(linhas[-1]):
        linhas.pop()
    return linhas


def detectar_cabecalho(linhas) -> int:
    """Linha do cabeçalho (0-based): a primeira bem preenchida, pulando títulos e linhas de grupo
    (o relatório do Mercado Livre começa com títulos e uma linha "Vendas | Comprador | ...")."""
    amostra = linhas[:50]
    cheias = [sum(1 for c in l if str(c).strip()) for l in amostra]
    maior = max(cheias) if cheias else 0
    for i, n in enumerate(cheias):
        if n >= 2 and n >= 0.6 * maior:
            return i
    return 0


def mapeamento_salvo_para(cabecalhos, cfg=None) -> dict:
    """Escolhe, entre os mapeamentos já usados (UpSeller, Shopee...), o que serve para esta planilha:
    todas as colunas dele existem aqui; havendo mais de um, o que usa mais colunas."""
    cfg = store.carregar_config() if cfg is None else cfg
    salvos = list(cfg.get("mapeamentos") or [])
    if cfg.get("mapeamento_colunas"):                 # formato antigo (um só)
        salvos.append(cfg["mapeamento_colunas"])
    cab = set(cabecalhos)
    servem = [m for m in salvos if m and all(col in cab for col in m.values())]
    return servem[0] if servem else {}                # o mais recente que serve


def guardar_mapeamento(mapeamento: dict):
    """Lembra o mapeamento desta planilha sem apagar o das outras (guarda os 10 mais recentes)."""
    cfg = store.carregar_config()
    salvos = [m for m in (cfg.get("mapeamentos") or []) if set(m.values()) != set(mapeamento.values())]
    if cfg.get("mapeamento_colunas") and set(cfg["mapeamento_colunas"].values()) != set(mapeamento.values()):
        salvos.append(cfg["mapeamento_colunas"])
    salvos.insert(0, dict(mapeamento))
    store.atualizar_config(mapeamentos=salvos[:10], mapeamento_colunas=None)


def sugerir_mapeamento(cabecalhos, salvo=None) -> dict:
    mapa = {}
    usados = set()
    salvo = salvo or {}
    norm = [normalizar_texto(c) for c in cabecalhos]
    for campo, nome in salvo.items():
        if nome in cabecalhos:
            mapa[campo] = nome
            usados.add(nome)
    for campo, palavras in _PALAVRAS.items():
        if campo in mapa:
            continue
        achou = None
        for p in palavras:                       # 1º: nome exatamente igual
            for c, n in zip(cabecalhos, norm):
                if c and c not in usados and n == p:
                    achou = c
                    break
            if achou:
                break
        for p in ([] if achou else palavras):    # 2º: nome que contém a palavra
            for c, n in zip(cabecalhos, norm):
                if c and c not in usados and p in n and not any(x in n for x in _EXCLUIR.get(campo, [])):
                    achou = c
                    break
            if achou:
                break
        if achou:
            mapa[campo] = achou
            usados.add(achou)
    # SKU: vale o da variação (o que o cliente escolheu). O SKU principal do anúncio só entra
    # se for a única coluna de SKU da planilha.
    if "sku" not in mapa:
        for c, n in zip(cabecalhos, norm):
            if c and c not in usados and "sku" in n and "armazem" not in n and not any(x in n for x in ("sku id", "id do sku")):
                mapa["sku"] = c
                usados.add(c)
                break
    return mapa


def previa(caminho, linha_cabecalho=None, n=20) -> dict:
    linhas = ler_linhas(caminho)
    idx = detectar_cabecalho(linhas) if linha_cabecalho is None else max(0, int(linha_cabecalho) - 1)
    cab = linhas[idx] if idx < len(linhas) else []
    cab = [c or f"Coluna {i + 1}" for i, c in enumerate(cab)]
    cfg = store.carregar_config()
    amostra = [l + [""] * (len(cab) - len(l)) for l in linhas[idx + 1: idx + 1 + n]]
    mapa = sugerir_mapeamento(cab, mapeamento_salvo_para(cab, cfg))
    mapa = ajustar_por_conteudo(cab, amostra, mapa)
    return {
        "linha_cabecalho": idx + 1,
        "cabecalhos": cab,
        "linhas": amostra,
        "total_linhas": max(0, len(linhas) - idx - 1),
        "mapeamento": mapa,
        "mapeamento_salvo": bool(mapeamento_salvo_para(cab, cfg)),
        "canal": detectar_canal(cab),
        "campos": CAMPOS,
    }


def _coluna_parece_quantidade(valores) -> bool:
    """Tem pelo menos um valor e todos os valores preenchidos são números inteiros pequenos (1 a 10.000)."""
    cheios = [str(v).strip() for v in valores if str(v).strip()]
    if not cheios:
        return False
    for v in cheios:
        if not re.fullmatch(r"[x×]?\s*\d+(?:[.,]0+)?\s*(?:un\.?|unid\.?|kits?)?", v.lower()):
            return False
        if not 1 <= _qtd(v) <= 10000:
            return False
    return True


def ajustar_por_conteudo(cab, amostra, mapa) -> dict:
    """Confere as colunas sugeridas olhando o conteúdo (não só o nome).

    Ex. do UpSeller: 'quantidade mapeada' vem vazia; a quantidade comprada está em outra coluna."""
    mapa = dict(mapa)

    def valores(col):
        i = cab.index(col)
        return [l[i] if i < len(l) else "" for l in amostra]

    col = mapa.get("quantidade")
    if amostra and not (col in cab and _coluna_parece_quantidade(valores(col))):
        excl = _EXCLUIR["quantidade"]
        candidatos = []
        for c in cab:
            n = normalizar_texto(c)
            if any(x in n for x in excl) or c in mapa.values():
                continue
            if any(k in n for k in ("quantidade", "qtd", "qty", "quant", "unidades", "itens")):
                candidatos.append(c)
        for c in candidatos:
            if _coluna_parece_quantidade(valores(c)):
                mapa["quantidade"] = c
                break
    return mapa


def _qtd(txt) -> int:
    """Lê a quantidade mesmo em formatos como '1', '1,0', 'x1', '× 2', '2 un.', '1.000'."""
    t = str(txt or "").strip()
    m = re.search(r"\d+(?:[.,]\d+)*", t)
    if not m:
        return 0
    n = m.group(0)
    if re.fullmatch(r"\d{1,3}(?:\.\d{3})+", n):      # 1.000 -> mil
        n = n.replace(".", "")
    elif "," in n:                                      # 1,0 -> 1.0
        n = n.replace(".", "").replace(",", ".")
    try:
        return int(round(float(n)))
    except ValueError:
        return 0


# Pedidos que não são para produzir (planilha exportada com "Todos" os pedidos): cancelados e não pagos.
_STATUS_COLUNAS = ("status do pedido", "status", "estado do pedido", "order status", "situacao do pedido")
_STATUS_PULAR = ("cancel", "nao pago", "aguardando pagamento", "unpaid", "devolvid", "reembolsad")


def status_para_pular(texto) -> bool:
    t = normalizar_texto(texto)
    return any(x in t for x in _STATUS_PULAR)


def extrair_itens(caminho, mapeamento: dict, linha_cabecalho=None, guardar_bruto=False, pulados=None) -> list:
    """Converte as linhas do arquivo em itens (uma linha = um item; um pedido pode ter várias).

    Linhas de pedido cancelado ou não pago ficam de fora (e vão para a lista "pulados", se for passada)."""
    faltando = [c for c in OBRIGATORIOS if not mapeamento.get(c)]
    if faltando:
        raise ValueError("Mapeie as colunas obrigatórias: " + ", ".join(CAMPOS[c] for c in faltando))
    linhas = ler_linhas(caminho)
    idx = detectar_cabecalho(linhas) if linha_cabecalho is None else max(0, int(linha_cabecalho) - 1)
    cab = [c or f"Coluna {i + 1}" for i, c in enumerate(linhas[idx])]
    pos = {campo: cab.index(col) for campo, col in mapeamento.items() if col in cab}
    # planilha do UpSeller: a coluna "Plataformas" diz de qual canal veio cada pedido (Shopee, TikTok...)
    col_plat = next((i for i, c in enumerate(cab) if normalizar_texto(c) in ("plataformas", "plataforma", "canal",
                                                                              "marketplace", "loja")), None)
    col_status = next((i for i, c in enumerate(cab) if normalizar_texto(c) in _STATUS_COLUNAS), None)
    itens, ultimo_pedido = [], ""

    def val(l, campo):
        i = pos.get(campo)
        return (l[i] if i is not None and i < len(l) else "").strip()

    for num, l in enumerate(linhas[idx + 1:], start=idx + 2):
        if not any(l):
            continue
        pedido, sku = val(l, "pedido"), val(l, "sku")
        # linhas que não são pedido: descrição dos campos (TikTok), totais, rodapés -> sem número na quantidade
        if not re.search(r"\d", val(l, "quantidade")):
            continue
        if not pedido:
            if sku and ultimo_pedido:  # linha de continuação do mesmo pedido
                pedido = ultimo_pedido
            else:
                continue
        ultimo_pedido = pedido
        if col_status is not None and col_status < len(l) and status_para_pular(l[col_status]):
            if pulados is not None and pedido not in [x[0] for x in pulados]:
                pulados.append((pedido, str(l[col_status]).strip()))
            continue
        itens.append({
            "id": uuid.uuid4().hex[:12],
            "linha": num,
            "pedido": pedido,
            "sku": sku,
            "variacao": val(l, "variacao"),
            "ident": val(l, "ident"),
            **{c: val(l, c) for c in CAMPOS_CONFERENCIA},
            "kits": _qtd(val(l, "quantidade")),
        })
        if col_plat is not None and col_plat < len(l) and str(l[col_plat]).strip():
            itens[-1]["plataforma"] = str(l[col_plat]).strip()
        if guardar_bruto:
            itens[-1]["quantidade_texto"] = val(l, "quantidade")
    return itens


def interpretar_previa(caminho, mapeamento: dict, linha_cabecalho=None, limite=30) -> dict:
    """Mostra, antes de importar, como cada linha será lida (pedido, kits, tamanho, formato, unidades)."""
    from . import skus
    faltando = [CAMPOS[c] for c in OBRIGATORIOS if not mapeamento.get(c)]
    if faltando:
        return {"itens": [], "faltando": faltando, "total": 0}
    pulados = []
    itens = extrair_itens(caminho, mapeamento, linha_cabecalho, guardar_bruto=True, pulados=pulados)
    regras, cat = skus.listar(), skus.catalogo()
    out = []
    for it in itens[:limite]:
        skus.resolver_item(it, regras, cat)
        out.append({k: it.get(k) for k in ("linha", "pedido", "sku", "variacao", "kits", "tamanho_mm", "formato",
                                            "unidades_kit", "unidades", "regra_status", "quantidade_texto",
                                            "data_pedido", "cliente", "valor", "plataforma")})
    return {"itens": out, "faltando": [], "total": len(itens),
            "pulados": [{"pedido": a, "status": b} for a, b in pulados]}
