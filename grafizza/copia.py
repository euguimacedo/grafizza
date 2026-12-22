"""Cópia de segurança: um .zip com o programa e TODOS os dados (moldes, lotes, artes, clientes, ajustes, registro,
PDFs gerados), para levar o Grafizza para outro computador e continuar de onde parou.

- A cópia é gravada na pasta "Empresa Grafizza" (a pasta da empresa onde o Grafizza está), em
  "Cópias de segurança Grafizza". Se o Grafizza não estiver dentro dela, vai na pasta acima do programa.
- Não entram: o .venv (o INSTALAR.bat refaz no computador novo) e arquivos temporários.
- No computador novo, os caminhos antigos (ex.: C:\\Users\\nome-antigo\\...) são trocados sozinhos pelos novos
  na primeira vez que o Grafizza abre (ajustar_caminhos).
"""
import datetime as _dt
import json
import os
import unicodedata
import zipfile
from pathlib import Path

from . import config, store

FORA = {".venv", "__pycache__", ".git", ".pytest_cache", "node_modules"}
FORA_DADOS = {"cache"}
JA_COMPRIMIDOS = {".pdf", ".png", ".jpg", ".jpeg", ".zip", ".onnx", ".webp", ".gif"}
MARCA = "copia_origem.json"

LEIAME = """COMO RESTAURAR O GRAFIZZA NO COMPUTADOR NOVO
=============================================

1. Copie este arquivo .zip para o computador novo, dentro da pasta "Empresa Grafizza"
   (por exemplo: Área de Trabalho\\Empresa Grafizza).
2. Clique com o botão direito no .zip > "Extrair tudo...". Vai aparecer a pasta "Grafizza".
3. Dentro da pasta "Grafizza", dê dois cliques em INSTALAR.bat (instala o Python, se precisar,
   e cria o atalho Grafizza na Área de Trabalho).
4. Abra pelo atalho Grafizza. Tudo volta como estava: moldes, lotes, artes, clientes,
   Ajustes validados, Registro de produção e os PDFs já gerados.

Na primeira vez que abrir, o Grafizza ajusta sozinho os caminhos das pastas para o computador novo.
Cópia feita em: {data}
"""


def _sem_acento(t) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", str(t)) if unicodedata.category(c) != "Mn").lower()


def pasta_destino() -> Path:
    raiz = config.RAIZ_PROJETO
    base = next((p for p in [raiz, *raiz.parents] if _sem_acento(p.name) == "empresa grafizza"), raiz.parent)
    destino = base / "Cópias de segurança Grafizza"
    destino.mkdir(parents=True, exist_ok=True)
    return destino


def _arquivos(raiz: Path, dados: Path):
    """(arquivo no disco, nome dentro do zip) do programa e dos dados."""
    dados = dados.resolve()
    for pasta, subpastas, arquivos in os.walk(raiz):
        p = Path(pasta)
        subpastas[:] = [s for s in subpastas if s not in FORA and (p / s).resolve() != dados]
        for a in arquivos:
            if a.endswith((".pyc", ".tmp")):
                continue
            arq = p / a
            yield arq, Path("Grafizza") / arq.relative_to(raiz)
    for pasta, subpastas, arquivos in os.walk(dados):
        p = Path(pasta)
        if p == dados:
            subpastas[:] = [s for s in subpastas if s not in FORA_DADOS and s not in FORA]
        else:
            subpastas[:] = [s for s in subpastas if s not in FORA]
        for a in arquivos:
            if a == MARCA:
                continue
            arq = p / a
            yield arq, Path("Grafizza") / "dados" / arq.relative_to(dados)


def fazer() -> dict:
    agora = _dt.datetime.now()
    raiz, dados = config.RAIZ_PROJETO, config.pasta_dados()
    destino = pasta_destino() / f"Grafizza_copia_{agora:%Y-%m-%d_%H%M}.zip"
    tmp = destino.with_suffix(".zip.tmp")
    n, total = 0, 0
    saida = config.pasta_saida().resolve()
    saida_fora = not str(saida).startswith(str(dados.resolve()))
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for arq, nome in _arquivos(raiz, dados):
            try:
                if arq.resolve() == tmp.resolve() or arq.suffix == ".tmp":
                    continue
                tipo = zipfile.ZIP_STORED if arq.suffix.lower() in JA_COMPRIMIDOS else zipfile.ZIP_DEFLATED
                z.write(arq, nome.as_posix(), compress_type=tipo)
                n += 1
                total += arq.stat().st_size
            except OSError:
                continue        # arquivo aberto ou sumiu no meio: segue com o resto
        origem = {"raiz": str(raiz), "dados": str(dados), "saida": str(saida), "data": agora.isoformat(timespec="seconds")}
        z.writestr(f"Grafizza/dados/{MARCA}", json.dumps(origem, ensure_ascii=False, indent=1))
        z.writestr("COMO RESTAURAR.txt", LEIAME.format(data=agora.strftime("%d/%m/%Y %H:%M")))
    os.replace(tmp, destino)
    return {"arquivo": str(destino), "pasta": str(destino.parent), "arquivos": n,
            "tamanho_mb": round(destino.stat().st_size / 1024 / 1024, 1), "saida_fora": saida_fora and saida.exists()}


def _trocar(v, pares):
    if isinstance(v, str):
        for velho, novo in pares:
            if v == velho or v.startswith(velho + "\\") or v.startswith(velho + "/"):
                return novo + v[len(velho):]
        return v
    if isinstance(v, list):
        return [_trocar(x, pares) for x in v]
    if isinstance(v, dict):
        return {k: _trocar(x, pares) for k, x in v.items()}
    return v


def ajustar_caminhos() -> int:
    """Depois de restaurar uma cópia noutro computador (ou noutra pasta): troca os caminhos antigos pelos novos
    nos lotes, moldes e configuração. Roda ao abrir o Grafizza; sem cópia restaurada, não faz nada."""
    dados = config.pasta_dados()
    marca = dados / MARCA
    if not marca.exists():
        return 0
    try:
        origem = json.loads(marca.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return 0
    pares = []
    if origem.get("dados") and Path(origem["dados"]) != dados:
        pares.append((origem["dados"], str(dados)))
        if origem.get("saida", "").startswith(origem["dados"]):
            pass                                   # a pasta dos PDFs dentro de dados já é coberta acima
    if origem.get("raiz") and Path(origem["raiz"]) != config.RAIZ_PROJETO:
        pares.append((origem["raiz"], str(config.RAIZ_PROJETO)))
    mudados = 0
    if pares:
        arquivos = [dados / "config.json", *dados.glob("lotes/*.json"), *dados.glob("gabaritos/*/gabarito.json")]
        for arq in arquivos:
            d = store.ler_json(arq)
            if d is None:
                continue
            novo = _trocar(d, pares)
            if novo != d:
                store.gravar_json(arq, novo)
                mudados += 1
    marca.replace(dados / "copia_origem_aplicada.json")
    return mudados
