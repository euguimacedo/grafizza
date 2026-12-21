"""Atualização automática pelo GitHub.

Ao abrir o Grafizza (atalho), o programa consulta o repositório configurado em
`atualizacao.json`. Se houver versão nova, baixa o pacote, substitui os arquivos do
programa (nunca a pasta `dados` nem o ambiente `.venv`), instala componentes novos
se `requirements.txt` mudou e abre já atualizado. Sem internet ou com qualquer erro,
abre a versão atual normalmente.

Só usa a biblioteca padrão do Python, para funcionar mesmo antes de instalar componentes.
"""
import io
import html
import json
import re
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
import zipfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
ARQ_CONFIG = RAIZ / "atualizacao.json"          # vem junto com o programa (repositório e ramo)
ARQ_VERSAO = RAIZ / "VERSAO_INSTALADA.txt"      # identificador da versão instalada
PRESERVAR = {"dados", ".venv", ".git", "atualizacao_local.json", "VERSAO_INSTALADA.txt"}
API = "https://api.github.com"


def _log(msg):
    try:
        pasta = Path(os.environ.get("GRAFIZZA_DADOS") or (RAIZ / "dados"))
        pasta.mkdir(parents=True, exist_ok=True)
        with open(pasta / "atualizacao.log", "a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + msg + "\n")
    except Exception:  # noqa: BLE001
        pass


def configuracao() -> dict:
    cfg = {"repositorio": "", "ramo": "main", "ativo": True}
    for arq in (ARQ_CONFIG, RAIZ / "atualizacao_local.json"):  # o local (com token, se privado) tem prioridade
        if arq.exists():
            try:
                cfg.update(json.loads(arq.read_text(encoding="utf-8")))
            except Exception as e:  # noqa: BLE001
                _log(f"configuração inválida em {arq.name}: {e}")
    return cfg


def versao_instalada() -> str:
    if not ARQ_VERSAO.exists():
        return ""
    linhas = ARQ_VERSAO.read_text(encoding="utf-8").strip().splitlines()
    return linhas[0].strip() if linhas else ""


def _req(url, cfg, timeout=5):
    h = {"User-Agent": "Grafizza-atualizador", "Accept": "application/vnd.github+json",
         "Cache-Control": "no-cache", "Pragma": "no-cache"}
    if cfg.get("token"):
        h["Authorization"] = f"Bearer {cfg['token']}"
    return urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=timeout)


def _baixar(url, timeout=10) -> bytes:
    h = {"User-Agent": "Grafizza-atualizador", "Cache-Control": "no-cache", "Pragma": "no-cache"}
    with urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=timeout) as r:
        return r.read()


def _ultima_pelo_git(cfg) -> dict:
    """Versão mais nova pelo endereço do git (o mesmo que o "git clone" usa): não tem o limite de 60 consultas
    por hora da API do GitHub. A mensagem e a data vêm do feed de commits (se ele falhar, fica sem elas)."""
    repo, ramo = cfg["repositorio"], cfg["ramo"]
    refs = _baixar(f"https://github.com/{repo}.git/info/refs?service=git-upload-pack&_={time.time_ns()}").decode("latin-1")
    m = re.search(r"([0-9a-f]{40}) refs/heads/" + re.escape(ramo) + r"(?![\w/.-])", refs)
    if not m:
        raise ValueError(f"ramo {ramo} não encontrado")
    sha, data, msg = m.group(1), "", ""
    try:
        feed = _baixar(f"https://github.com/{repo}/commits/{ramo}.atom?_={time.time_ns()}").decode("utf-8", "ignore")
        for ent in re.findall(r"<entry>(.*?)</entry>", feed, re.S):
            if sha in ent:
                t = re.search(r"<title>(.*?)</title>", ent, re.S)
                u = re.search(r"<updated>(.*?)</updated>", ent)
                msg = html.unescape(t.group(1).strip()) if t else ""
                data = u.group(1) if u else ""
                break
    except Exception as e:  # noqa: BLE001
        _log(f"feed de commits indisponível ({e})")
    return {"id": sha, "data": data, "mensagem": msg.splitlines()[0] if msg else ""}


def _ultima_pela_api(cfg) -> dict:
    url = f"{cfg.get('api') or API}/repos/{cfg['repositorio']}/commits/{cfg['ramo']}?_={time.time_ns()}"
    with _req(url, cfg, timeout=10) as r:
        d = json.loads(r.read().decode())
    return {"id": d["sha"], "data": d["commit"]["committer"]["date"],
            "mensagem": d["commit"]["message"].splitlines()[0]}


def ultima_versao(cfg) -> dict:
    """Pergunta ao GitHub qual é a versão mais nova.

    Repositório público: pelo endereço do git (sem limite de consultas e sem cache). Se falhar, tenta a API.
    Repositório privado (com token): pela API. A primeira conexão do dia às vezes demora: tenta de novo.
    """
    jeitos = [_ultima_pela_api] if cfg.get("token") or cfg.get("api") else [_ultima_pelo_git, _ultima_pela_api]
    erro = None
    for jeito in jeitos:
        for tentativa in range(2):
            try:
                return jeito(cfg)
            except Exception as e:  # noqa: BLE001
                erro = e
                _log(f"{jeito.__name__}: tentativa {tentativa + 1} falhou ({e})")
                if "403" in str(e) or "429" in str(e):
                    break                      # limite de consultas: tentar de novo agora não adianta
                time.sleep(1)
    if erro is not None and ("403" in str(erro) or "rate limit" in str(erro).lower()):
        raise RuntimeError("o GitHub limitou as consultas por alguns minutos; tente de novo daqui a pouco") from erro
    raise erro


def baixar_pacote(cfg, versao_id) -> bytes:
    if not cfg.get("token") and not cfg.get("api"):
        try:   # download direto do arquivo .zip (também sem o limite da API)
            return _baixar(f"https://codeload.github.com/{cfg['repositorio']}/zip/{versao_id}", timeout=120)
        except Exception as e:  # noqa: BLE001
            _log(f"download direto falhou ({e}); tentando pela API")
    with _req(f"{cfg.get('api') or API}/repos/{cfg['repositorio']}/zipball/{versao_id}", cfg, timeout=120) as r:
        return r.read()


def aplicar_pacote(dados_zip: bytes, raiz: Path = None) -> dict:
    """Extrai o zip (formato do GitHub: uma pasta raiz) por cima do programa, preservando dados e .venv."""
    raiz = Path(raiz or RAIZ)
    with tempfile.TemporaryDirectory() as tmp:
        with zipfile.ZipFile(io.BytesIO(dados_zip)) as z:
            z.extractall(tmp)
        topo = [p for p in Path(tmp).iterdir()]
        origem = topo[0] if len(topo) == 1 and topo[0].is_dir() else Path(tmp)
        if not (origem / "grafizza" / "__init__.py").exists():
            raise ValueError("pacote não parece ser o Grafizza")
        req_antes = (raiz / "requirements.txt").read_bytes() if (raiz / "requirements.txt").exists() else b""
        # remove arquivos do programa que não existem mais na versão nova (só dentro de grafizza/ e tests/)
        for sub in ("grafizza", "tests"):
            if (raiz / sub).exists():
                novos = {p.relative_to(origem) for p in (origem / sub).rglob("*")} if (origem / sub).exists() else set()
                for p in sorted((raiz / sub).rglob("*"), reverse=True):
                    rel = p.relative_to(raiz)
                    if "__pycache__" in rel.parts or rel in novos:
                        continue
                    if p.is_file():
                        p.unlink()
                    elif p.is_dir() and not any(p.iterdir()):
                        p.rmdir()
        copiados = 0
        for p in origem.rglob("*"):
            rel = p.relative_to(origem)
            if rel.parts[0] in PRESERVAR:
                continue
            destino = raiz / rel
            if p.is_dir():
                destino.mkdir(parents=True, exist_ok=True)
            else:
                destino.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(p, destino)
                copiados += 1
        req_depois = (raiz / "requirements.txt").read_bytes() if (raiz / "requirements.txt").exists() else b""
    return {"arquivos": copiados, "requirements_mudou": req_antes != req_depois}


def instalar_componentes():
    py = Path(sys.executable)
    r = subprocess.run([str(py), "-m", "pip", "install", "--progress-bar", "off", "--disable-pip-version-check",
                        "-r", str(RAIZ / "requirements.txt")], capture_output=True, text=True,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    _log("pip: " + (r.stdout[-500:] if r.returncode == 0 else r.stderr[-1500:]))
    return r.returncode == 0


def verificar_e_atualizar() -> dict:
    """Retorna {'atualizado': bool, 'versao': ..., 'motivo': ...}. Nunca lança exceção."""
    cfg = configuracao()
    if not cfg.get("repositorio") or not cfg.get("ativo", True):
        return {"atualizado": False, "motivo": "atualização automática não configurada"}
    if (RAIZ / ".git").exists():
        return {"atualizado": False, "motivo": "pasta de desenvolvimento (git): não atualiza sozinha"}
    try:
        ult = ultima_versao(cfg)
    except Exception as e:  # noqa: BLE001
        _log(f"sem acesso ao repositório ({e}); abrindo a versão atual")
        return {"atualizado": False, "motivo": f"sem acesso ao repositório: {e}"}
    if ult["id"] == versao_instalada():
        return {"atualizado": False, "versao": ult, "motivo": "já está na versão mais recente"}
    try:
        _log(f"baixando versão {ult['id'][:7]} — {ult['mensagem']}")
        res = aplicar_pacote(baixar_pacote(cfg, ult["id"]))
        if res["requirements_mudou"]:
            instalar_componentes()
        instalado_em = time.strftime("%Y-%m-%dT%H:%M:%S")      # hora local do computador
        ARQ_VERSAO.write_text(f"{ult['id']}\n{ult['data']}\n{ult['mensagem']}\n{instalado_em}\n", encoding="utf-8")
        _log(f"atualizado: {res['arquivos']} arquivos")
        return {"atualizado": True, "versao": ult, "motivo": "ok"}
    except Exception as e:  # noqa: BLE001
        _log(f"falha ao atualizar ({e}); abrindo a versão atual")
        return {"atualizado": False, "motivo": f"falha ao atualizar: {e}"}


def info_versao() -> dict:
    linhas = ARQ_VERSAO.read_text(encoding="utf-8").strip().splitlines() if ARQ_VERSAO.exists() else []
    instalado = linhas[3] if len(linhas) > 3 else ""
    if not instalado and ARQ_VERSAO.exists():            # versões antigas: usa a hora em que o arquivo foi gravado
        instalado = time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(ARQ_VERSAO.stat().st_mtime))
    return {"id": linhas[0][:7] if linhas else "", "data": linhas[1] if len(linhas) > 1 else "",
            "mensagem": linhas[2] if len(linhas) > 2 else "", "instalado_em": instalado,
            "automatica": bool(configuracao().get("repositorio"))}


def reiniciar(argumentos):
    """Abre um novo processo do Grafizza (já com o código novo) e encerra o atual."""
    exe = Path(sys.executable)
    subprocess.Popen([str(exe), "-m", "grafizza", *argumentos], cwd=str(RAIZ),
                     creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0) if exe.name.lower() == "pythonw.exe" else 0)


def atalho_desatualizado(raiz: Path = None) -> bool:
    """True se o ícone do programa mudou desde a última vez que os atalhos foram criados."""
    import hashlib
    raiz = Path(raiz or RAIZ)
    ico = raiz / "grafizza" / "static" / "grafizza.ico"
    if not ico.exists():
        return False
    atual = hashlib.sha1(ico.read_bytes()).hexdigest()[:8]
    marca = raiz / "dados" / "icone" / "atalho_versao.txt"
    feito = marca.read_text(encoding="ascii", errors="ignore").strip() if marca.exists() else ""
    return atual != feito


def atualizar_atalhos_se_preciso():
    """No Windows, recria os atalhos (sem janela) quando o ícone muda. Nunca impede o programa de abrir."""
    if not sys.platform.startswith("win"):
        return False
    try:
        script = RAIZ / "CRIAR_ATALHO.ps1"
        if not script.exists() or not atalho_desatualizado():
            return False
        subprocess.Popen(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-WindowStyle", "Hidden",
                          "-File", str(script), "-Silencioso"], cwd=str(RAIZ),
                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        _log("ícone mudou: atalhos sendo recriados")
        return True
    except Exception as e:  # noqa: BLE001
        _log(f"não consegui recriar os atalhos: {e}")
        return False
