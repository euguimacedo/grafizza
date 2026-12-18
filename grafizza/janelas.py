"""Abrir uma pasta no Windows Explorer já na frente.

O Windows não deixa um programa em segundo plano (o servidor do Grafizza) jogar uma janela para a frente:
ela só pisca na barra de tarefas. Aqui a pasta é aberta, a janela do Explorer é localizada pelo título e
trazida para a frente (com o "toque" da tecla Alt, que libera a troca de foco), no tamanho normal.
"""
import os
import subprocess
import sys
import threading
import time
from pathlib import Path


def abrir_pasta(caminho) -> None:
    p = str(caminho)
    if sys.platform.startswith("win"):
        _abrir_windows(p)
    elif sys.platform == "darwin":
        subprocess.Popen(["open", p])
    else:
        subprocess.Popen(["xdg-open", p])


def _abrir_windows(p: str) -> None:
    antes = set(_janelas_explorer())
    try:
        subprocess.Popen(["explorer.exe", os.path.normpath(p)])
    except OSError:
        os.startfile(p)  # noqa: S606
    threading.Thread(target=_trazer_para_frente, args=(p, antes), daemon=True).start()


def _janelas_explorer():
    """(hwnd, título) das janelas do Explorer abertas."""
    import ctypes
    from ctypes import wintypes
    user32 = ctypes.windll.user32
    out = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def cada(hwnd, _):
        classe = ctypes.create_unicode_buffer(64)
        user32.GetClassNameW(hwnd, classe, 64)
        if classe.value in ("CabinetWClass", "ExploreWClass") and user32.IsWindowVisible(hwnd):
            n = user32.GetWindowTextLengthW(hwnd)
            t = ctypes.create_unicode_buffer(n + 1)
            user32.GetWindowTextW(hwnd, t, n + 1)
            out.append((hwnd, t.value))
        return True

    try:
        user32.EnumWindows(cada, 0)
    except Exception:  # noqa: BLE001
        pass
    return out


def _trazer_para_frente(p: str, antes: set) -> None:
    try:
        import ctypes
        user32 = ctypes.windll.user32
        nome = Path(p).name.lower()
        completo = os.path.normpath(p).lower()
        alvo = None
        for _ in range(40):                       # espera a janela aparecer (até ~6 s)
            time.sleep(0.15)
            janelas = _janelas_explorer()
            novas = [j for j in janelas if j not in antes]
            for hwnd, titulo in novas + janelas:
                t = titulo.lower()
                if t == nome or t == completo or t.startswith(nome + " -") or t.endswith("\\" + nome):
                    alvo = hwnd
                    break
            if alvo is None and novas:
                alvo = novas[0][0]
            if alvo:
                break
        if not alvo:
            return
        SW_RESTORE, VK_MENU, KEYUP = 9, 0x12, 0x0002
        user32.keybd_event(VK_MENU, 0, 0, 0)         # o "toque" no Alt libera a troca de foco
        user32.keybd_event(VK_MENU, 0, KEYUP, 0)
        user32.ShowWindow(alvo, SW_RESTORE)        # tamanho normal de janela (sem maximizar)
        user32.SetForegroundWindow(alvo)
        user32.BringWindowToTop(alvo)
    except Exception:  # noqa: BLE001
        pass
