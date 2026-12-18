"""Próximos passos: lembretes do que falta fazer (aparecem na tela inicial, com caixinha para marcar)."""
import datetime as _dt
import uuid

from . import config, store

PADRAO = [
    "⭐ IMPORTANTE: folha compartilhada para quantidades menores (45, 50, 70, 90…), dividindo a folha SRA3 entre pedidos do mesmo tamanho, como o concorrente. Conversar com o Claude e levar para o Grafizza",
    "Molde 3×3 Quadrado (SRA3): Corel + PLT + subir no Grafizza + teste de impressão e corte",
    "Molde 4×4 Redondo (70 com 2 mm)",
    "Molde 4×4 Quadrado",
    "Molde 5×5 Redondo (48 com 2 mm)",
    "Molde 5×5 Quadrado",
    "Molde 6×6 Redondo (30 com 2 mm)",
    "Molde 6×6 Quadrado",
    "Molde 7×7 Redondo (20 com 2 ou 3 mm)",
    "Molde 7×7 Quadrado",
    "Molde 8×8 Redondo (15 com 3 mm)",
    "Molde 8×8 Quadrado",
    "Marcar o molde 3×3 Redondo como validado (Moldes → Status)",
    "Plotter 2 (Hybrid Dual Head): validar corte total, vinco e gabaritos de tags com pontes",
    "Rosa claro saindo mais escuro na Konica (DTP): ajustar depois",
]


def _arquivo():
    return config.pasta_dados() / "proximos_passos.json"


def carregar() -> list:
    d = store.ler_json(_arquivo())
    if d is None:
        d = [{"id": uuid.uuid4().hex[:8], "texto": t, "feito": False} for t in PADRAO]
        store.gravar_json(_arquivo(), d)
    return d


def salvar(itens) -> list:
    out = []
    for i in itens or []:
        t = str(i.get("texto") or "").strip()
        if t:
            out.append({"id": str(i.get("id") or uuid.uuid4().hex[:8]), "texto": t, "feito": bool(i.get("feito")),
                        "feito_em": i.get("feito_em") or (_dt.datetime.now().isoformat(timespec="seconds") if i.get("feito") else None)})
    store.gravar_json(_arquivo(), out)
    return out
