"""Métricas por fuente y figuras del modelo general (v2) para el informe.

Uso (desde la raíz del proyecto):  python informe/figuras_v2.py
Salida: informe/figuras/*_general.png y resultados/general_fuentes.json
"""

from __future__ import annotations

import io
import json
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / "informe"))

import matplotlib  # noqa: E402

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from figuras import SALIDA, curvas, robustez  # noqa: E402
from PIL import Image  # noqa: E402

from gradcam import calcular_gradcam, superponer  # noqa: E402
from modelo import cargar_checkpoint, modo_de, predecir, vista_modelo  # noqa: E402

OOD = RAIZ / "data" / "ood_v2"
USUARIO = RAIZ / "data" / "prueba_usuario" / "ia"


def _normalizar(img: Image.Image) -> Image.Image:
    """Misma cadena que preparar_datos.py para fuentes PNG: JPEG q95 y luego JPEG q90."""
    for calidad in (95, 90):
        buf = io.BytesIO()
        img.convert("RGB").save(buf, "JPEG", quality=calidad)
        buf.seek(0)
        img = Image.open(buf).convert("RGB")
    return img


def por_fuente(modelo, clases) -> dict:
    """Aciertos por fuente no vista: FLUX, Midjourney (ia) y CelebA-HQ (real)."""
    fuentes = {
        "FLUX.1-dev (IA)": (sorted((OOD / "ia").glob("flux_*.png")), "ia"),
        "Midjourney (IA)": (sorted((OOD / "ia").glob("tgi*_midjourney_*.png")), "ia"),
        "CelebA-HQ (real)": (sorted((OOD / "real").glob("celebahq_*.png")), "real"),
    }
    res = {}
    for nombre, (archivos, esperada) in fuentes.items():
        aciertos = 0
        for a in archivos:
            p = predecir(modelo, clases, _normalizar(Image.open(a)))
            aciertos += max(p, key=p.get) == esperada
        res[nombre] = {"n": len(archivos), "aciertos": aciertos, "recall": aciertos / len(archivos)}
        print(nombre, res[nombre])
    return res


def muestras_usuario(modelo, clases) -> dict:
    res = {}
    for a in sorted(USUARIO.glob("*.png")):
        p = predecir(modelo, clases, Image.open(a))
        res[a.name] = {k: round(v, 4) for k, v in p.items()}
    return res


def galeria(modelo, clases) -> Path:
    casos = [
        ("Real (test)", sorted((RAIZ / "data_v2" / "test" / "real").glob("*.jpg"))[3], False),
        ("IA (test)", sorted((RAIZ / "data_v2" / "test" / "ia").glob("*.jpg"))[3], False),
        ("FLUX (no visto)", sorted((OOD / "ia").glob("flux_*.png"))[2], True),
        ("Midjourney (no visto)", sorted((OOD / "ia").glob("tgi*_midjourney_*.png"))[2], True),
        ("ChatGPT (tu captura)", USUARIO / "chatgpt_persona.png", False),
        ("Gemini (tu captura)", USUARIO / "gemini_persona_perro.png", False),
    ]
    modo = modo_de(modelo)
    fig, ejes = plt.subplots(2, len(casos), figsize=(2.6 * len(casos), 5.6))
    for col, (titulo, ruta, normalizar) in enumerate(casos):
        img = Image.open(ruta).convert("RGB")
        if normalizar:
            img = _normalizar(img)
        probs = predecir(modelo, clases, img)
        pred = max(probs, key=probs.get)
        cam = calcular_gradcam(modelo, img, clases.index(pred))
        ejes[0, col].imshow(vista_modelo(img, modo))
        ejes[1, col].imshow(superponer(vista_modelo(img, modo), cam))
        ejes[0, col].set_title(titulo, fontsize=9)
        ejes[1, col].set_title(
            f"→ {'IA' if pred == 'ia' else 'Real'} {probs[pred] * 100:.0f} %", fontsize=9
        )
        for fila in (0, 1):
            ejes[fila, col].axis("off")
    fig.tight_layout()
    destino = SALIDA / "gradcam_general.png"
    fig.savefig(destino, dpi=160)
    plt.close(fig)
    return destino


def main() -> None:
    SALIDA.mkdir(parents=True, exist_ok=True)
    modelo, clases = cargar_checkpoint(RAIZ / "modelos" / "general.pt")
    datos = {"por_fuente": por_fuente(modelo, clases), "usuario": muestras_usuario(modelo, clases)}
    (RAIZ / "resultados" / "general_fuentes.json").write_text(
        json.dumps(datos, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(curvas("general"), robustez("general"), galeria(modelo, clases))


if __name__ == "__main__":
    main()
