"""Inicia o Grafizza: servidor local + abre a tela no navegador padrão.

Se o Grafizza já estiver aberto, apenas abre a tela de novo no navegador
(clicar duas vezes no atalho não cria um segundo programa).
"""
import argparse
import json
import logging
import socket
import sys
import threading
import time
import urllib.request
import webbrowser

from . import NOME_APP, config

PORTA_PADRAO = 8765


def ja_aberto(porta: int) -> bool:
    """True se já existe um Grafizza respondendo nesta porta."""
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{porta}/api/ping", timeout=1.5) as r:
            return json.loads(r.read().decode()).get("app") == NOME_APP
    except Exception:  # noqa: BLE001
        return False


def porta_livre(preferida: int) -> int:
    for p in [preferida] + list(range(preferida + 1, preferida + 20)):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            if s.connect_ex(("127.0.0.1", p)) != 0:
                return p
    return preferida


def _sem_console():
    """Com pythonw (atalho sem janela preta) não há console: grava as mensagens em dados/grafizza.log."""
    if sys.stdout is None or sys.stderr is None:
        log = open(config.pasta_dados() / "grafizza.log", "a", encoding="utf-8", buffering=1)  # noqa: SIM115
        sys.stdout = sys.stdout or log
        sys.stderr = sys.stderr or log


def main():
    ap = argparse.ArgumentParser(description=NOME_APP)
    ap.add_argument("--porta", type=int, default=PORTA_PADRAO)
    ap.add_argument("--sem-navegador", action="store_true")
    ap.add_argument("--sem-atualizar", action="store_true", help="não procura versão nova ao abrir")
    ap.add_argument("--aguardar-porta", action="store_true", help="uso interno: reinício após atualização")
    a = ap.parse_args()
    _sem_console()

    if a.aguardar_porta:  # reinício: espera o processo anterior liberar a porta
        for _ in range(40):
            if not ja_aberto(a.porta):
                break
            time.sleep(0.25)
    elif ja_aberto(a.porta):
        if not a.sem_navegador:
            webbrowser.open(f"http://127.0.0.1:{a.porta}/")
        print("O Grafizza já está aberto; a tela foi aberta no navegador.")
        return

    if not a.sem_atualizar and not a.aguardar_porta:
        from . import atualizador
        r = atualizador.verificar_e_atualizar()
        print("Atualização:", r.get("motivo"))
        if r.get("atualizado"):  # abre de novo já com o código novo
            atualizador.reiniciar(list(sys.argv[1:]) + ["--sem-atualizar"])
            return

    from . import atualizador as _at
    _at.atualizar_atalhos_se_preciso()  # ícone novo -> atalhos novos, sem precisar rodar nada

    try:   # cópia de segurança restaurada noutro computador: troca os caminhos antigos pelos novos
        from . import copia
        n = copia.ajustar_caminhos()
        if n:
            print(f"Cópia de segurança restaurada: caminhos ajustados em {n} arquivo(s).")
    except Exception as e:  # noqa: BLE001
        print("Aviso: não consegui ajustar os caminhos da cópia restaurada:", e)

    from . import gabaritos as gab
    if not gab.listar():
        gab.criar_demo()
    from .web import app
    porta = porta_livre(a.porta)
    url = f"http://127.0.0.1:{porta}/"
    print("=" * 60)
    print(f" {NOME_APP}")
    print(f" Tela: {url}")
    print(f" Dados: {config.pasta_dados()}")
    print(" Para encerrar, use o botão 'Fechar programa' na tela.")
    print("=" * 60)
    logging.getLogger("werkzeug").setLevel(logging.WARNING)
    if not a.sem_navegador:
        threading.Timer(1.2, lambda: webbrowser.open(url)).start()
    app.run(host="127.0.0.1", port=porta, threaded=True, debug=False, use_reloader=False)


if __name__ == "__main__":
    main()
