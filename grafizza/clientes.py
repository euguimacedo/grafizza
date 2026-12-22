"""Clientes que voltam a comprar.

O mesmo cliente é reconhecido pelo NOME DE USUÁRIO do comprador + a PLATAFORMA (Shopee, TikTok Shop, Mercado Livre):
o número do pedido muda a cada compra, mas o usuário da plataforma é único e não muda.
(Shopee pelo UpSeller conta como Shopee.) Um cliente em plataformas diferentes tem um usuário em cada uma e conta
como cliente novo em cada plataforma.

O histórico fica em dados/clientes.json, separado dos lotes: excluir ou concluir um lote não apaga a contagem.
Na primeira vez ele é montado com todos os lotes que já existem. Fica só neste computador (nunca vai para o GitHub).
"""
import re
import threading

from . import config, store

_lock = threading.Lock()


def _arquivo():
    return config.pasta_dados() / "clientes.json"


NOMES = (("shopee", "Shopee"), ("tiktok", "TikTok Shop"), ("mercado", "Mercado Livre"), ("meli", "Mercado Livre"))


def plataforma(canal) -> str:
    """'Shopee (UpSeller)' -> 'Shopee', 'Mercadolivre (UpSeller)' -> 'Mercado Livre', 'TikTok (UpSeller)' -> 'TikTok Shop':
    a mesma plataforma vinda pelo UpSeller ou pela planilha da própria plataforma é o mesmo cliente."""
    p = re.sub(r"\s*\(.*?\)\s*$", "", str(canal or "")).strip()
    baixo = p.lower().replace(" ", "")
    return next((nome for chave, nome in NOMES if chave in baixo), p)


def _norm(txt) -> str:
    return " ".join(str(txt or "").strip().lower().split())


def chave(canal, usuario):
    p, u = plataforma(canal), _norm(usuario)
    return f"{p.lower()}|{u}" if p and u else None


def _juntar(db, lote):
    mudou = False
    for it in lote.get("itens", []):
        k = chave(it.get("canal"), it.get("cliente"))
        if not k or not it.get("pedido"):
            continue
        c = db.setdefault(k, {"usuario": str(it["cliente"]).strip(), "plataforma": plataforma(it.get("canal")), "pedidos": {}})
        ped = str(it["pedido"]).strip()
        if ped not in c["pedidos"]:
            c["pedidos"][ped] = {"importado": lote.get("criado", ""), "data": it.get("data_pedido", ""),
                                 "lote": lote.get("nome", ""), "lote_id": lote.get("id", "")}
            mudou = True
    return mudou


def _carregar() -> dict:
    db = store.ler_json(_arquivo())
    if isinstance(db, dict) and "clientes" in db:
        return db["clientes"]
    # primeira vez: monta com todos os lotes que já foram importados
    db = {}
    for p in sorted(config.sub("lotes").glob("*.json")):
        lote = store.ler_json(p)
        if lote:
            _juntar(db, lote)
    store.gravar_json(_arquivo(), {"versao": 1, "clientes": db})
    return db


def registrar_lote(lote):
    """Guarda os compradores do lote no histórico (chamado ao criar o lote)."""
    with _lock:
        db = _carregar()
        if _juntar(db, lote):
            store.gravar_json(_arquivo(), {"versao": 1, "clientes": db})


def _ordem(pedidos):
    return sorted(pedidos.items(), key=lambda kv: (kv[1].get("importado") or "", kv[0]))


def _info(db, canal, usuario, pedido):
    k = chave(canal, usuario)
    c = db.get(k) if k else None
    if not c:
        return None
    ordem = _ordem(c["pedidos"])
    nomes = [p for p, _ in ordem]
    ped = str(pedido or "").strip()
    vez = nomes.index(ped) + 1 if ped in nomes else len(nomes) + 1      # ainda não importado: seria a próxima
    if vez < 2:
        return None
    anteriores = [{"pedido": p, "data": d.get("data") or "", "importado": d.get("importado") or "", "lote": d.get("lote") or ""}
                  for p, d in ordem[:vez - 1]]
    return {"vez": vez, "plataforma": c["plataforma"], "usuario": c["usuario"], "anteriores": anteriores,
            "contato": c.get("contato") or None, "chave": k}


def anotar(itens, canal=None):
    """Põe em cada item 'recompra' = {vez, plataforma, anteriores} quando o cliente já comprou antes."""
    with _lock:
        db = _carregar()
    for it in itens:
        it["recompra"] = _info(db, canal if canal is not None else it.get("canal"), it.get("cliente"), it.get("pedido"))
    return itens


# ---------------------------------------------------------------- contatos que o PRÓPRIO cliente passou
CAMPOS_CONTATO = ("whatsapp", "instagram", "email", "obs")


def listar() -> list:
    """Todos os compradores: quem voltou a comprar primeiro, depois os mais recentes."""
    with _lock:
        db = _carregar()
    out = []
    for k, c in db.items():
        ordem = _ordem(c["pedidos"])
        ult = ordem[-1][1] if ordem else {}
        out.append({"chave": k, "usuario": c["usuario"], "plataforma": c["plataforma"], "compras": len(ordem),
                    "ultima": ult.get("importado") or "", "ultima_data": ult.get("data") or "",
                    "pedidos": [{"pedido": p, "data": d.get("data") or "", "importado": d.get("importado") or "",
                                 "lote": d.get("lote") or ""} for p, d in reversed(ordem)],
                    "contato": c.get("contato") or None})
    out.sort(key=lambda x: (x["compras"] < 2, -_tempo(x["ultima"]), x["usuario"].lower()))
    return out


def _tempo(iso) -> float:
    import datetime as _dt
    try:
        return _dt.datetime.fromisoformat(str(iso)).timestamp()
    except ValueError:
        return 0.0


def salvar_contato(k, dados) -> dict:
    """Guarda o contato que o cliente passou por vontade própria (WhatsApp, Instagram, e-mail, observação)."""
    import datetime as _dt
    with _lock:
        db = _carregar()
        if k not in db:
            raise KeyError(k)
        contato = {c: str((dados or {}).get(c) or "").strip()[:500] for c in CAMPOS_CONTATO}
        if any(contato.values()):
            contato["atualizado"] = _dt.datetime.now().isoformat(timespec="seconds")
            db[k]["contato"] = contato
        else:
            db[k].pop("contato", None)
        store.gravar_json(_arquivo(), {"versao": 1, "clientes": db})
        return db[k].get("contato") or {}
