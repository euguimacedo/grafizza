"""Pastas de dados do Grafizza (tudo fica no computador, em JSON e arquivos)."""
import os
from pathlib import Path

RAIZ_PROJETO = Path(__file__).resolve().parent.parent


def pasta_dados() -> Path:
    p = Path(os.environ.get("GRAFIZZA_DADOS") or (RAIZ_PROJETO / "dados"))
    p.mkdir(parents=True, exist_ok=True)
    return p


def sub(nome: str) -> Path:
    p = pasta_dados() / nome
    p.mkdir(parents=True, exist_ok=True)
    return p


def pasta_saida() -> Path:
    from . import store
    cfg = store.carregar_config()
    p = Path(cfg.get("pasta_saida") or (pasta_dados() / "saida"))
    p.mkdir(parents=True, exist_ok=True)
    return p
