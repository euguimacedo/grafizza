"""Melhorar a qualidade da arte do cliente.

1. Nitidez automática: arte abaixo de 600 dpi no tamanho impresso é ampliada até 600 dpi (o máximo que a
   Konica usa) com Lanczos e um leve reforço de nitidez. Rápido, sem instalar nada. Só no PDF/prévia: o
   arquivo do cliente não muda.
2. Melhorar arte (IA): o modelo Real-ESRGAN (gratuito, roda no computador) amplia 4x reconstruindo letras
   e linhas e limpando a compressão do chat. Opcional, arte por arte, com comparação antes/depois.
   Na primeira vez instala o ONNX Runtime (gratuito) no ambiente do programa.
"""
import hashlib
import importlib
import math
import os
import subprocess
import sys
import threading
import uuid
from pathlib import Path

from PIL import Image, ImageFilter, ImageOps

from . import config, store

DPI_ALVO = 600
MODELO = Path(__file__).resolve().parent / "modelos" / "realesr-general-x4v3.onnx"
DPI_BASTA_IA = 550         # arte com isso ou mais no tamanho impresso não precisa da IA (a impressão usa 600 dpi)
LADO_MAX_IA = 1600          # acima disso a arte já é grande: a IA só deixaria o arquivo enorme
TAREFAS: dict = {}


def nitidez_ligada() -> bool:
    return bool(store.carregar_config().get("nitidez_auto", True))


def _chave(*partes) -> str:
    return hashlib.sha1("|".join(str(p) for p in partes).encode()).hexdigest()[:16]


# --------------------------------------------------------------------------- 1. versão de impressão
DPI_MAX = 700        # acima disso a Konica não aproveita: reduz para 600 (PDF leve, impressão rápida)


def _tem_transparencia(im) -> bool:
    if im.mode in ("RGBA", "LA"):
        return im.getchannel("A").getextrema()[0] < 255
    return im.mode == "P" and "transparency" in im.info


def para_impressao(caminho, dpi_atual: float, cor_fundo="#ffffff"):
    """Versão da arte que vai para o PDF, ou None para usar o arquivo do cliente como está.

    - abaixo de 600 dpi (nitidez ligada): amplia até 600 dpi com reforço de nitidez;
    - acima de 700 dpi (ex.: arte melhorada pela IA): reduz para 600 dpi. Mais pixels não aparecem na
      impressão e deixam a impressão muito lenta (cada folha repete a arte 117 vezes);
    - com transparência: "achata" sobre a cor do fundo. Transparência faz o driver PostScript da
      Konica levar minutos para processar a folha.
    A saída é JPEG de alta qualidade (sem subamostragem de cor), leve para a impressora."""
    try:
        if not dpi_atual:
            return None
        st = os.stat(caminho)
        with Image.open(caminho) as im:
            if im.mode == "CMYK":             # não mexe em arte CMYK (cores de gráfica)
                return None
            alfa = _tem_transparencia(im)
            if dpi_atual < DPI_ALVO * 0.92 and nitidez_ligada():
                fator = min(DPI_ALVO / dpi_atual, 4.0)
            elif dpi_atual > DPI_MAX:
                fator = DPI_ALVO / dpi_atual
            else:
                fator = 1.0
            if fator == 1.0 and not alfa:
                return None
            destino = config.sub("cache") / f"impressao_{_chave(caminho, st.st_mtime, st.st_size, round(fator, 4), cor_fundo)}.jpg"
            if destino.exists():
                return str(destino)
            im.load()
            # sem girar: a orientação EXIF é aplicada no PDF
            if alfa:
                rgba = im.convert("RGBA")
                fundo = Image.new("RGB", rgba.size, cor_fundo or "#ffffff")
                fundo.paste(rgba, mask=rgba.getchannel("A"))
                rgb = fundo
            else:
                rgb = im.convert("RGB")
        if fator != 1.0:
            w, h = rgb.size
            rgb = rgb.resize((max(1, round(w * fator)), max(1, round(h * fator))), Image.LANCZOS)
            if fator > 1:
                rgb = rgb.filter(ImageFilter.UnsharpMask(radius=max(0.6, fator * 0.45), percent=70, threshold=2))
        tmp = destino.with_suffix(".tmp.jpg")
        rgb.save(tmp, "JPEG", quality=95, subsampling=0, optimize=True)
        os.replace(tmp, destino)
        return str(destino)
    except Exception:  # noqa: BLE001
        return None


def com_nitidez(caminho, dpi_atual: float):
    """Compatibilidade: versão ampliada com nitidez (só quando a arte está abaixo de 600 dpi)."""
    if not dpi_atual or dpi_atual >= DPI_ALVO * 0.92 or not nitidez_ligada():
        return None
    return para_impressao(caminho, dpi_atual)


# --------------------------------------------------------------------------- 2. IA (Real-ESRGAN)
def ia_instalada() -> bool:
    try:
        importlib.import_module("numpy")
        importlib.import_module("onnxruntime")
        return True
    except Exception:  # noqa: BLE001
        return False


def _python_console() -> str:
    exe = Path(sys.executable)
    if exe.name.lower() == "pythonw.exe" and (exe.parent / "python.exe").exists():
        return str(exe.parent / "python.exe")
    return str(exe)


def instalar_ia() -> None:
    """Instala o ONNX Runtime (e o numpy) no ambiente do Grafizza. Só na primeira vez."""
    args = [_python_console(), "-m", "pip", "install", "--disable-pip-version-check", "--progress-bar", "off",
            "onnxruntime", "numpy"]
    flags = 0x08000000 if os.name == "nt" else 0       # CREATE_NO_WINDOW: sem janela preta no Windows
    r = subprocess.run(args, capture_output=True, text=True, timeout=900, creationflags=flags,
                       env={**os.environ, "PYTHONUTF8": "1"})
    importlib.invalidate_caches()
    if r.returncode != 0 or not ia_instalada():
        fim = (r.stderr or r.stdout or "").strip().splitlines()[-3:]
        raise RuntimeError("Não consegui instalar a IA (precisa de internet na primeira vez). " + " ".join(fim))


_sessao = None


def _sessao_ia():
    global _sessao
    if _sessao is None:
        import onnxruntime as ort
        op = ort.SessionOptions()
        op.intra_op_num_threads = max(1, (os.cpu_count() or 2) - 1)
        _sessao = ort.InferenceSession(str(MODELO), op, providers=["CPUExecutionProvider"])
    return _sessao


def _ampliar_rgb(im: Image.Image, progresso=None) -> Image.Image:
    """Amplia 4x com a IA, em blocos (pouca memória), com sobreposição para não marcar as emendas."""
    import numpy as np
    s = _sessao_ia()
    arr = np.asarray(im, dtype=np.float32) / 255.0
    h, w, _ = arr.shape
    bloco, borda, k = 192, 12, 4
    out = np.zeros((h * k, w * k, 3), dtype=np.float32)
    ys = list(range(0, h, bloco))
    xs = list(range(0, w, bloco))
    total, feito = len(ys) * len(xs), 0
    for y0 in ys:
        for x0 in xs:
            y1, x1 = min(y0 + bloco, h), min(x0 + bloco, w)
            py0, px0 = max(0, y0 - borda), max(0, x0 - borda)
            py1, px1 = min(h, y1 + borda), min(w, x1 + borda)
            t = arr[py0:py1, px0:px1].transpose(2, 0, 1)[None]
            r = s.run(None, {"entrada": np.ascontiguousarray(t)})[0][0].transpose(1, 2, 0)
            oy, ox = (y0 - py0) * k, (x0 - px0) * k
            out[y0 * k:y1 * k, x0 * k:x1 * k] = r[oy:oy + (y1 - y0) * k, ox:ox + (x1 - x0) * k]
            feito += 1
            if progresso:
                progresso(feito, total)
    return Image.fromarray((np.clip(out, 0, 1) * 255 + 0.5).astype(np.uint8))


def melhorar_ia(caminho, progresso=None) -> str:
    """Gera a versão melhorada (PNG, 4x) e devolve o caminho. Fica guardada: a mesma arte não é refeita."""
    caminho = str(caminho)
    st = os.stat(caminho)
    destino = config.sub("artes_melhoradas") / f"{Path(caminho).stem[:40]}_IA_{_chave(caminho, st.st_mtime, st.st_size)}.png"
    if destino.exists():
        return str(destino)
    with Image.open(caminho) as im:
        im = ImageOps.exif_transpose(im)
        if max(im.size) > LADO_MAX_IA:
            raise ValueError(f"Esta arte já é grande ({im.size[0]}×{im.size[1]} px): não precisa da IA.")
        alfa = None
        if im.mode in ("RGBA", "LA") or (im.mode == "P" and "transparency" in im.info):
            im = im.convert("RGBA")
            alfa = im.split()[3]
            fundo = Image.new("RGB", im.size, (255, 255, 255))
            fundo.paste(im, mask=alfa)
            rgb = fundo
        else:
            rgb = im.convert("RGB")
    out = _ampliar_rgb(rgb, progresso)
    if alfa is not None and alfa.getextrema() != (255, 255):
        out.putalpha(alfa.resize(out.size, Image.LANCZOS))
    tmp = destino.with_suffix(".tmp.png")
    out.save(tmp, "PNG", compress_level=6)
    os.replace(tmp, destino)
    return str(destino)


def iniciar(caminho) -> str:
    """Roda em segundo plano (instala a IA se preciso e melhora a arte). Devolve o id da tarefa."""
    tid = uuid.uuid4().hex[:10]
    TAREFAS[tid] = {"status": "rodando", "msg": "Preparando…", "pct": 0, "resultado": None}

    def rodar():
        try:
            if not ia_instalada():
                TAREFAS[tid].update(msg="Instalando a IA (só na primeira vez, pode levar alguns minutos)…")
                instalar_ia()
            TAREFAS[tid].update(msg="Melhorando a arte…")

            def prog(f, t):
                TAREFAS[tid]["pct"] = math.floor(100 * f / t)
            r = melhorar_ia(caminho, prog)
            with Image.open(r) as im:
                tam = im.size
            TAREFAS[tid].update(status="ok", msg="Pronto", pct=100, resultado={"caminho": r, "largura_px": tam[0],
                                                                                  "altura_px": tam[1]})
        except Exception as e:  # noqa: BLE001
            TAREFAS[tid].update(status="erro", msg=str(e))

    threading.Thread(target=rodar, daemon=True).start()
    return tid
