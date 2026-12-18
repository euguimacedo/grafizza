"""Abrir uma pasta (Windows Explorer) ou um PDF (Adobe Acrobat) já na frente.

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


# --------------------------------------------------------------------------- PDF no Adobe Acrobat
def caminho_acrobat():
    """Adobe Acrobat (Reader ou Pro) instalado no Windows, ou None."""
    if not sys.platform.startswith("win"):
        return None
    try:
        import winreg
        for raiz in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
            for exe in ("Acrobat.exe", "AcroRd32.exe"):
                try:
                    with winreg.OpenKey(raiz, rf"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\{exe}") as k:
                        v = winreg.QueryValue(k, None)
                        if v and Path(v.strip('"')).exists():
                            return v.strip('"')
                except OSError:
                    continue
    except Exception:  # noqa: BLE001
        pass
    for base in (os.environ.get("ProgramFiles", r"C:\Program Files"), os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")):
        for rel in (r"Adobe\Acrobat DC\Acrobat\Acrobat.exe", r"Adobe\Acrobat Reader DC\Reader\AcroRd32.exe",
                    r"Adobe\Acrobat Reader\Reader\AcroRd32.exe", r"Adobe\Acrobat\Acrobat\Acrobat.exe"):
            c = Path(base) / rel
            if c.exists():
                return str(c)
    return None


def abrir_pdf(caminho) -> str:
    """Abre o PDF no Acrobat (ou no programa padrão de PDF) e traz a janela para a frente.
    Devolve "acrobat", "padrao" ou "" (fora do Windows: a tela abre no navegador)."""
    p = os.path.normpath(str(caminho))
    if not sys.platform.startswith("win"):
        return ""
    exe = caminho_acrobat()
    if exe:
        subprocess.Popen([exe, p])
        usado = "acrobat"
    else:
        os.startfile(p)  # noqa: S606
        usado = "padrao"
    nome = Path(p).name.lower()
    threading.Thread(target=_trazer_janela, args=(lambda t: nome in t.lower() or Path(p).stem.lower() in t.lower(),),
                     daemon=True).start()
    return usado


def _todas_janelas():
    import ctypes
    from ctypes import wintypes
    user32 = ctypes.windll.user32
    out = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def cada(hwnd, _):
        if user32.IsWindowVisible(hwnd):
            n = user32.GetWindowTextLengthW(hwnd)
            if n:
                t = ctypes.create_unicode_buffer(n + 1)
                user32.GetWindowTextW(hwnd, t, n + 1)
                out.append((hwnd, t.value))
        return True

    try:
        user32.EnumWindows(cada, 0)
    except Exception:  # noqa: BLE001
        pass
    return out


def _trazer_janela(combina) -> None:
    try:
        import ctypes
        user32 = ctypes.windll.user32
        for _ in range(60):                       # o Acrobat pode demorar para abrir (até ~9 s)
            time.sleep(0.15)
            alvo = next((h for h, t in _todas_janelas() if combina(t)), None)
            if alvo:
                user32.keybd_event(0x12, 0, 0, 0)
                user32.keybd_event(0x12, 0, 0x0002, 0)
                if user32.IsIconic(alvo):
                    user32.ShowWindow(alvo, 9)
                user32.SetForegroundWindow(alvo)
                user32.BringWindowToTop(alvo)
                return
    except Exception:  # noqa: BLE001
        pass
