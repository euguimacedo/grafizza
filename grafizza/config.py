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


def pasta_saida_padrao() -> Path:
    return pasta_dados() / "saida"


def raizes_saida() -> list:
    """Pastas onde já foram gravados PDFs (a atual e as usadas antes): só nelas o programa abre ou apaga arquivos."""
    from . import store
    cfg = store.carregar_config()
    out = []
    for c in [pasta_saida(), pasta_saida_padrao(), *cfg.get("pastas_saida_antigas", [])]:
        r = Path(c).resolve()
        if r not in out:
            out.append(r)
    return out


def dentro_da_saida(caminho) -> bool:
    alvo = Path(caminho).resolve()
    for r in raizes_saida():
        try:
            alvo.relative_to(r)
            return True
        except ValueError:
            continue
    return False


def area_de_trabalho() -> Path:
    """Área de Trabalho do Windows (também quando está dentro do OneDrive)."""
    if os.name == "nt":
        try:
            import ctypes
            buf = ctypes.create_unicode_buffer(260)
            if ctypes.windll.shell32.SHGetFolderPathW(None, 0x10, None, 0, buf) == 0 and buf.value:
                return Path(buf.value)
        except Exception:  # noqa: BLE001
            pass
    for c in (Path.home() / "Desktop", Path.home() / "OneDrive" / "Desktop", Path.home() / "Área de Trabalho"):
        if c.exists():
            return c
    return Path.home() / "Desktop"


def sugestao_pasta_saida() -> Path:
    return area_de_trabalho() / "Grafizza - Impressão"


def definir_pasta_saida(caminho):
    """Troca a pasta dos PDFs (None = volta ao padrão). A pasta antiga continua valendo para abrir e apagar."""
    from . import store
    atual = str(pasta_saida())
    if caminho:
        p = Path(caminho).expanduser()
        if not p.is_absolute():
            raise ValueError("Escolha uma pasta com o caminho completo (ex.: C:\\Users\\...\\Grafizza - Impressão).")
        try:
            p.mkdir(parents=True, exist_ok=True)
            teste = p / ".grafizza_teste"
            teste.write_text("ok", encoding="utf-8")
            teste.unlink()
        except OSError as e:
            raise ValueError(f"Não consigo gravar nessa pasta ({e}). Escolha outra.") from None
        novo = str(p)
    else:
        novo = None
    cfg = store.carregar_config()
    antigas = [a for a in cfg.get("pastas_saida_antigas", []) if a != atual] + [atual]
    store.atualizar_config(pasta_saida=novo, pastas_saida_antigas=antigas[-20:])
    return pasta_saida()
