"""Persistência simples em JSON (gravação atômica)."""
import json
import os
import threading
import tempfile
from pathlib import Path

from . import config

_lock = threading.RLock()


def ler_json(caminho, padrao=None):
    caminho = Path(caminho)
    if not caminho.exists():
        return padrao
    with _lock, open(caminho, "r", encoding="utf-8") as f:
        return json.load(f)


def gravar_json(caminho, dados):
    caminho = Path(caminho)
    caminho.parent.mkdir(parents=True, exist_ok=True)
    with _lock:
        fd, tmp = tempfile.mkstemp(dir=str(caminho.parent), suffix=".tmp")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(dados, f, ensure_ascii=False, indent=2)
        os.replace(tmp, caminho)


def carregar_config() -> dict:
    return ler_json(config.pasta_dados() / "config.json", {}) or {}


def salvar_config(cfg: dict):
    gravar_json(config.pasta_dados() / "config.json", cfg)


def atualizar_config(**kw):
    with _lock:
        cfg = carregar_config()
        cfg.update(kw)
        salvar_config(cfg)
        return cfg
