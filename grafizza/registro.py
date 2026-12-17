"""Registro de produção: tudo o que foi gerado, reimpresso ou apagado, dia a dia.

Fica em dados/registro/producao.jsonl, uma linha por acontecimento. O programa só acrescenta linhas:
apagar uma geração não apaga o registro dela (o registro diz que foi apagada).
"""
import datetime as _dt
import json
import threading

from . import config

_lock = threading.Lock()


def _arquivo():
    return config.sub("registro") / "producao.jsonl"


def registrar(tipo, **dados) -> dict:
    ev = {"data": _dt.datetime.now().isoformat(timespec="seconds"), "tipo": tipo, **dados}
    with _lock, open(_arquivo(), "a", encoding="utf-8") as f:
        f.write(json.dumps(ev, ensure_ascii=False) + "\n")
    return ev


def existe() -> bool:
    return _arquivo().exists()


def gravar_inicial(evs):
    with _lock, open(_arquivo(), "a", encoding="utf-8") as f:
        for ev in evs:
            f.write(json.dumps(ev, ensure_ascii=False) + "\n")


def eventos() -> list:
    p = _arquivo()
    if not p.exists():
        return []
    out = []
    with _lock, open(p, encoding="utf-8") as f:
        for linha in f:
            linha = linha.strip()
            if linha:
                try:
                    out.append(json.loads(linha))
                except ValueError:
                    continue
    return out


def folhas_da_geracao(resultado) -> int:
    """Folhas SRA3 de uma geração (soma das folhas de cada PDF, uma vez por PDF)."""
    vistos, total = set(), 0
    for l in resultado.get("linhas", []):
        if l["pdf"] not in vistos:
            vistos.add(l["pdf"])
            total += int(l.get("folhas_total") or 0)
    return total


def adesivos_da_geracao(resultado) -> int:
    vistos, total = set(), 0
    for l in resultado.get("linhas", []):
        if l["pdf"] not in vistos:
            vistos.add(l["pdf"])
            total += int(l.get("qtd_impressa") or 0)
    return total


def resumo(de=None, ate=None) -> dict:
    """Eventos do período (datas AAAA-MM-DD, inclusive) e o total de cada dia."""
    evs = [e for e in eventos() if (not de or e["data"][:10] >= de) and (not ate or e["data"][:10] <= ate)]
    dias = {}
    for e in evs:
        d = dias.setdefault(e["data"][:10], {"dia": e["data"][:10], "geracoes": 0, "folhas_geradas": 0,
                                             "reimpressoes": 0, "folhas_reimpressas": 0, "apagadas": 0,
                                             "folhas_apagadas": 0, "adesivos": 0})
        f = int(e.get("folhas") or 0)
        if e["tipo"] == "geracao":
            d["geracoes"] += 1
            d["folhas_geradas"] += f
            d["adesivos"] += int(e.get("adesivos") or 0)
        elif e["tipo"] == "reposicao":
            d["reimpressoes"] += 1
            d["folhas_reimpressas"] += f
        elif e["tipo"] == "geracao_apagada":
            d["apagadas"] += 1
            d["folhas_apagadas"] += f
    for d in dias.values():
        d["folhas"] = d["folhas_geradas"] + d["folhas_reimpressas"]
    lista = sorted(dias.values(), key=lambda d: d["dia"], reverse=True)
    tot = {k: sum(d[k] for d in lista) for k in ("geracoes", "folhas_geradas", "reimpressoes", "folhas_reimpressas",
                                                  "apagadas", "folhas_apagadas", "adesivos", "folhas")}
    return {"dias": lista, "total": tot, "eventos": sorted(evs, key=lambda e: e["data"], reverse=True)}
