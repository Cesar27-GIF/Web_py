"""Evalúa un modelo: métricas por clase, matriz de confusión, ROC (AUC) y robustez.

Uso:
  python evaluar.py --modelo modelos/mobilenet.pt --datos data/test
  python evaluar.py --modelo modelos/mobilenet.pt --datos data/ood      # imágenes no vistas
  python evaluar.py --modelo modelos/mobilenet.pt --robustez     # JPEG, desenfoque, baja res.
"""

from __future__ import annotations

import argparse
import io
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import torch  # noqa: E402
from PIL import Image, ImageFilter  # noqa: E402
from sklearn.metrics import classification_report, confusion_matrix, roc_auc_score  # noqa: E402
from torch.utils.data import DataLoader  # noqa: E402
from torchvision import transforms  # noqa: E402
from torchvision.datasets import ImageFolder  # noqa: E402

from modelo import TAM_IMG, cargar_checkpoint, modo_de, transformacion_evaluacion  # noqa: E402


def _jpeg(calidad: int):
    def f(img: Image.Image) -> Image.Image:
        buf = io.BytesIO()
        img.convert("RGB").save(buf, "JPEG", quality=calidad)
        buf.seek(0)
        return Image.open(buf).convert("RGB")

    return f


def _desenfoque(img: Image.Image) -> Image.Image:
    return img.filter(ImageFilter.GaussianBlur(2))


def _baja_resolucion(img: Image.Image) -> Image.Image:
    return img.resize((64, 64), Image.BILINEAR).resize((TAM_IMG, TAM_IMG), Image.BILINEAR)


PERTURBACIONES = {
    "ninguna": lambda img: img,
    "jpeg_q50": _jpeg(50),
    "jpeg_q20": _jpeg(20),
    "desenfoque": _desenfoque,
    "baja_resolucion": _baja_resolucion,
}


def _cargador(
    datos: Path, perturbacion, lote: int, modo: str = "cuadrado"
) -> tuple[ImageFolder, DataLoader]:
    tf = transforms.Compose([transforms.Lambda(perturbacion), transformacion_evaluacion(modo)])
    ds = ImageFolder(datos, tf)
    return ds, DataLoader(ds, lote)


@torch.no_grad()
def _probabilidades(modelo, cargador) -> np.ndarray:
    modelo.eval()
    return np.concatenate([torch.softmax(modelo(x), 1).numpy() for x, _ in cargador])


def _auc(y_true: np.ndarray, probs: np.ndarray) -> float | None:
    """AUC entre las clases presentes en y_true (las probabilidades se renormalizan)."""
    presentes = sorted(set(y_true.tolist()))
    if len(presentes) < 2:
        return None
    sub = probs[:, presentes]
    sub = sub / sub.sum(axis=1, keepdims=True)
    y = np.array([presentes.index(c) for c in y_true])
    if len(presentes) == 2:
        return float(roc_auc_score(y, sub[:, 1]))
    return float(roc_auc_score(y, sub, multi_class="ovr", labels=list(range(len(presentes)))))


def evaluar(
    ruta_modelo: Path,
    datos: Path,
    salida: Path = Path("resultados"),
    robustez: bool = False,
    lote: int = 32,
) -> dict:
    modelo, clases = cargar_checkpoint(ruta_modelo)
    salida.mkdir(parents=True, exist_ok=True)

    perturbaciones = PERTURBACIONES if robustez else {"ninguna": PERTURBACIONES["ninguna"]}
    resultados: dict = {"clases": clases, "datos": str(datos), "escenarios": {}}
    for nombre, perturbacion in perturbaciones.items():
        ds, cargador = _cargador(datos, perturbacion, lote, modo_de(modelo))
        desconocidas = set(ds.classes) - set(clases)
        if desconocidas:
            raise ValueError(f"Clases del dataset que el modelo no conoce: {desconocidas}")
        y_true = np.array([clases.index(ds.classes[t]) for t in ds.targets])
        probs = _probabilidades(modelo, cargador)
        y_pred = probs.argmax(1)
        etiquetas = list(range(len(clases)))
        reporte = classification_report(
            y_true, y_pred, labels=etiquetas, target_names=clases, output_dict=True, zero_division=0
        )
        escenario = {"exactitud": reporte["accuracy"], "por_clase": {c: reporte[c] for c in clases}}
        escenario["auc_ovr"] = _auc(y_true, probs)
        escenario["matriz_confusion"] = confusion_matrix(y_true, y_pred, labels=etiquetas).tolist()
        resultados["escenarios"][nombre] = escenario
        print(f"[{nombre}] exactitud = {escenario['exactitud']:.3f}  AUC = {escenario['auc_ovr']}")

        if nombre == "ninguna":
            print(
                classification_report(
                    y_true, y_pred, labels=etiquetas, target_names=clases, zero_division=0
                )
            )
            _matriz_confusion(y_true, y_pred, clases, salida / "matriz_confusion.png")

    (salida / "metricas.json").write_text(json.dumps(resultados, indent=2), encoding="utf-8")
    print(f"Resultados en {salida}/ (metricas.json, matriz_confusion.png)")
    return resultados


def _matriz_confusion(y_true, y_pred, clases: list[str], ruta: Path) -> None:
    cm = confusion_matrix(y_true, y_pred, labels=list(range(len(clases))))
    fig, ax = plt.subplots(figsize=(5, 4))
    ax.imshow(cm, cmap="Blues")
    ax.set_xticks(range(len(clases)), clases)
    ax.set_yticks(range(len(clases)), clases)
    ax.set_xlabel("Predicción")
    ax.set_ylabel("Real")
    for i in range(len(clases)):
        for j in range(len(clases)):
            ax.text(
                j,
                i,
                cm[i, j],
                ha="center",
                va="center",
                color="white" if cm[i, j] > cm.max() / 2 else "black",
            )
    fig.tight_layout()
    fig.savefig(ruta, dpi=150)
    plt.close(fig)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--modelo", type=Path, default=Path("modelos/mobilenet.pt"))
    ap.add_argument("--datos", type=Path, default=Path("data/test"))
    ap.add_argument("--salida", type=Path, default=Path("resultados"))
    ap.add_argument("--robustez", action="store_true")
    a = ap.parse_args()
    evaluar(a.modelo, a.datos, a.salida, a.robustez)


if __name__ == "__main__":
    main()
