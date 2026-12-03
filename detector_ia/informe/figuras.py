"""Genera las figuras del informe en informe/figuras/ a partir de resultados/ y modelos/.

Uso (desde la raíz del proyecto):  python informe/figuras.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

import matplotlib  # noqa: E402

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from PIL import Image  # noqa: E402

from gradcam import calcular_gradcam, superponer  # noqa: E402
from modelo import cargar_checkpoint, predecir  # noqa: E402

SALIDA = RAIZ / "informe" / "figuras"
ETIQUETA = {"real": "Real", "gan": "GAN", "difusion": "Difusión"}


def curvas(arquitectura: str = "mobilenet") -> Path | None:
    ruta = RAIZ / "modelos" / f"historial_{arquitectura}.json"
    if not ruta.exists():
        return None
    h = json.loads(ruta.read_text(encoding="utf-8"))["historial"]
    x = list(range(1, len(h) + 1))
    fig, ejes = plt.subplots(1, 2, figsize=(9, 3.4))
    for eje, clave, titulo in (
        (ejes[0], "perdida", "Pérdida"),
        (ejes[1], "acc", "Exactitud"),
    ):
        eje.plot(x, [e[f"{clave}_ent"] for e in h], marker="o", label="Entrenamiento")
        eje.plot(x, [e[f"{clave}_val"] for e in h], marker="o", label="Validación")
        cambio = next((i for i, e in enumerate(h) if e["fase"] == "ajuste"), None)
        if cambio:
            eje.axvline(cambio + 0.5, color="gray", ls="--", lw=1)
        eje.set_title(titulo)
        eje.set_xlabel("Época")
        eje.grid(alpha=0.3)
    ejes[0].legend()
    fig.tight_layout()
    destino = SALIDA / f"curvas_{arquitectura}.png"
    fig.savefig(destino, dpi=160)
    plt.close(fig)
    return destino


def robustez(arquitectura: str = "mobilenet") -> Path | None:
    rutas = {
        "Test (mismo origen)": RAIZ / "resultados" / f"{arquitectura}_test" / "metricas.json",
        "Datos no vistos": RAIZ / "resultados" / f"{arquitectura}_ood" / "metricas.json",
    }
    if not all(r.exists() for r in rutas.values()):
        return None
    datos = {k: json.loads(r.read_text(encoding="utf-8"))["escenarios"] for k, r in rutas.items()}
    perturbaciones = list(next(iter(datos.values())))
    nombres = {
        "ninguna": "Sin cambio",
        "jpeg_q50": "JPEG q50",
        "jpeg_q20": "JPEG q20",
        "desenfoque": "Desenfoque",
        "baja_resolucion": "Baja resolución",
    }
    fig, eje = plt.subplots(figsize=(8, 3.6))
    ancho = 0.38
    for i, (etiqueta, esc) in enumerate(datos.items()):
        valores = [esc[p]["exactitud"] * 100 for p in perturbaciones]
        barras = eje.bar(
            [j + (i - 0.5) * ancho for j in range(len(perturbaciones))],
            valores,
            ancho,
            label=etiqueta,
        )
        eje.bar_label(barras, fmt="%.0f", fontsize=8)
    eje.set_xticks(range(len(perturbaciones)), [nombres.get(p, p) for p in perturbaciones])
    eje.set_ylabel("Exactitud (%)")
    eje.set_ylim(0, 100)
    n_clases = len(json.loads(rutas[next(iter(rutas))].read_text(encoding="utf-8"))["clases"])
    eje.axhline(100 / n_clases, color="gray", ls=":", lw=1)
    eje.legend(loc="upper right")
    fig.tight_layout()
    destino = SALIDA / f"robustez_{arquitectura}.png"
    fig.savefig(destino, dpi=160)
    plt.close(fig)
    return destino


def galeria_gradcam(arquitectura: str = "mobilenet") -> Path | None:
    ruta_modelo = RAIZ / "modelos" / f"{arquitectura}.pt"
    if not ruta_modelo.exists():
        return None
    modelo, clases = cargar_checkpoint(ruta_modelo)
    casos = [
        ("test", "real"),
        ("test", "gan"),
        ("test", "difusion"),
        ("ood", "real"),
        ("ood", "difusion"),
    ]
    fig, ejes = plt.subplots(2, len(casos), figsize=(2.6 * len(casos), 5.6))
    for col, (conjunto, clase) in enumerate(casos):
        carpeta = RAIZ / "data" / ("test" if conjunto == "test" else "ood_listo/test") / clase
        img = Image.open(sorted(carpeta.glob("*.jpg"))[1]).convert("RGB")
        probs = predecir(modelo, clases, img)
        pred = max(probs, key=probs.get)
        cam = calcular_gradcam(modelo, img, clases.index(pred))
        ejes[0, col].imshow(img.resize((224, 224)))
        ejes[1, col].imshow(superponer(img, cam))
        origen = "test" if conjunto == "test" else "no visto"
        ejes[0, col].set_title(f"{ETIQUETA[clase]} ({origen})", fontsize=9)
        ejes[1, col].set_title(f"→ {ETIQUETA[pred]} {probs[pred] * 100:.0f} %", fontsize=9)
        for fila in (0, 1):
            ejes[fila, col].axis("off")
    fig.tight_layout()
    destino = SALIDA / f"gradcam_{arquitectura}.png"
    fig.savefig(destino, dpi=160)
    plt.close(fig)
    return destino


def main() -> None:
    SALIDA.mkdir(parents=True, exist_ok=True)
    for arq in ("mobilenet", "base"):
        for fn in (curvas, robustez, galeria_gradcam):
            ruta = fn(arq)
            print(f"{fn.__name__}({arq}): {ruta if ruta else 'omitida (faltan datos)'}")


if __name__ == "__main__":
    main()
