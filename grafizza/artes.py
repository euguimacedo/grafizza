"""Artes dos clientes: busca na pasta, associação por pedido/SKU/identificador, miniaturas e cor da borda.

As imagens originais nunca são alteradas. Imagens arrastadas para a tela são copiadas byte a byte
para dados/artes (a cópia é idêntica ao original).
"""
import hashlib
import os
import re
from pathlib import Path

from PIL import Image, ImageOps

from . import config

EXTENSOES = (".png", ".jpg", ".jpeg")
Image.MAX_IMAGE_PIXELS = 400_000_000


def listar_imagens(pasta, max_prof=4) -> list:
    pasta = Path(pasta)
    if not pasta.is_dir():
        raise ValueError(f"Pasta não encontrada: {pasta}")
    out = []
    base_prof = len(pasta.parts)
    for raiz, dirs, arqs in os.walk(pasta):
        if len(Path(raiz).parts) - base_prof >= max_prof:
            dirs[:] = []
        for a in arqs:
            if a.lower().endswith(EXTENSOES) and not a.startswith("."):
                out.append(str(Path(raiz) / a))
    return sorted(out)


def _tokens(caminho_rel: str) -> list:
    return [t for t in re.split(r"[^0-9A-Za-z]+", caminho_rel.lower()) if t]


def _contem_sequencia(tokens: list, chave: str) -> bool:
    """True se os tokens da chave aparecem em sequência no nome (ID/SKU exato, não prefixo)."""
    alvo = _tokens(chave)
    n = len(alvo)
    return bool(n) and any(tokens[i:i + n] == alvo for i in range(len(tokens) - n + 1))



def associar(itens: list, pasta) -> dict:
    """Sugere artes para os itens. Itens com arte confirmada manualmente não são alterados.

    - 1 item no pedido + 1 imagem com o ID exato do pedido -> confirmada automaticamente.
    - Pedido com vários itens, várias imagens ou associação incerta -> fica pendente
      ('sugerida' ou 'ambigua') até o operador confirmar.
    """
    imagens = listar_imagens(pasta)
    pasta = Path(pasta)
    info = []
    for img in imagens:
        rel = str(Path(img).relative_to(pasta))
        info.append((img, _tokens(rel)))
    por_pedido = {}
    for it in itens:
        por_pedido.setdefault(it["pedido"], []).append(it)
    resumo = {"imagens": len(imagens), "confirmadas": 0, "sugeridas": 0, "ambiguas": 0, "ausentes": 0,
              "mantidas": 0}
    for it in itens:
        arte = it.get("arte") or {}
        if arte.get("status") == "confirmada" and arte.get("origem") in ("manual", "arrastada", "aplicada"):
            resumo["mantidas"] += 1
            continue
        cands = [i for i in info if _contem_sequencia(i[1], it["pedido"])]
        varios_itens = len(por_pedido[it["pedido"]]) > 1
        filtrados = cands
        if len(cands) > 1 or varios_itens:
            chaves = [c for c in (it.get("ident"), it.get("sku")) if c]
            for ch in chaves:
                f = [i for i in cands if _contem_sequencia(i[1], ch)]
                if f:
                    filtrados = f
                    break
            else:
                if varios_itens:
                    filtrados = cands
        nomes = [i[0] for i in filtrados]
        if not cands:
            it["arte"] = {"status": "ausente", "caminho": None, "candidatos": [], "origem": None}
            resumo["ausentes"] += 1
        elif len(nomes) == 1 and len(cands) == 1 and not varios_itens:
            it["arte"] = {"status": "confirmada", "caminho": nomes[0], "candidatos": nomes, "origem": "pasta"}
            resumo["confirmadas"] += 1
        elif len(nomes) == 1:
            it["arte"] = {"status": "sugerida", "caminho": nomes[0], "candidatos": [i[0] for i in cands],
                          "origem": "pasta"}
            resumo["sugeridas"] += 1
        else:
            it["arte"] = {"status": "ambigua", "caminho": None, "candidatos": nomes, "origem": "pasta"}
            resumo["ambiguas"] += 1
    return resumo


def guardar_arrastada(nome: str, dados: bytes) -> str:
    """Guarda cópia exata de uma imagem arrastada para a tela e devolve o caminho."""
    if not nome.lower().endswith(EXTENSOES):
        raise ValueError("Use imagens PNG ou JPG/JPEG.")
    h = hashlib.sha256(dados).hexdigest()[:16]
    limpo = re.sub(r"[^\w.\- ]+", "_", Path(nome).name)
    destino = config.sub("artes") / f"{h}_{limpo}"
    if not destino.exists():
        destino.write_bytes(dados)
    abrir_info(destino)  # valida que é uma imagem legível
    return str(destino)


def orientacao_exif(img: Image.Image) -> int:
    try:
        return int(img.getexif().get(0x0112, 1) or 1)
    except Exception:  # noqa: BLE001
        return 1


def abrir_info(caminho) -> dict:
    with Image.open(caminho) as im:
        w, h = im.size
        ori = orientacao_exif(im)
        dpi = im.info.get("dpi")
        fmt = im.format
        modo = im.mode
    if ori in (5, 6, 7, 8):
        w, h = h, w
    return {"largura_px": w, "altura_px": h, "orientacao": ori, "formato": fmt, "modo": modo,
            "dpi_arquivo": dpi}


def miniatura(caminho, lado=256) -> Path:
    st = os.stat(caminho)
    chave = hashlib.sha1(f"{caminho}|{st.st_mtime}|{st.st_size}|{lado}".encode()).hexdigest()[:20]
    destino = config.sub("cache") / f"mini_{chave}.png"
    if not destino.exists():
        with Image.open(caminho) as im:
            im = ImageOps.exif_transpose(im)
            im.thumbnail((lado, lado))
            if im.mode not in ("RGB", "RGBA"):
                im = im.convert("RGBA")
            im.save(destino, "PNG")
    return destino


def cor_da_borda(caminho, faixa_px=3) -> str:
    """Cor predominante (mediana) na borda da imagem, em #rrggbb."""
    with Image.open(caminho) as im:
        im = ImageOps.exif_transpose(im)
        if im.mode == "RGBA":
            fundo = Image.new("RGB", im.size, (255, 255, 255))
            fundo.paste(im, mask=im.split()[3])
            im = fundo
        im = im.convert("RGB")
        im.thumbnail((600, 600))
        w, h = im.size
        px = im.load()
        f = max(1, faixa_px)
        cores = []
        for x in range(w):
            for y in list(range(f)) + list(range(h - f, h)):
                cores.append(px[x, y])
        for y in range(h):
            for x in list(range(f)) + list(range(w - f, w)):
                cores.append(px[x, y])
    med = []
    for c in range(3):
        vals = sorted(p[c] for p in cores)
        med.append(vals[len(vals) // 2])
    return "#%02x%02x%02x" % tuple(med)
