"""Prepara el dataset: normaliza formato/tamaño y divide en train/val/test.

Entrada:  data/raw/<clase>/*.jpg|png|webp   (clases: real, gan, difusion)
Salida:   data/{train,val,test}/<clase>/*.jpg

Todas las imágenes se redimensionan al mismo tamaño y se guardan como JPEG con la misma
calidad. Así el modelo no puede "hacer trampa" aprendiendo el formato o la resolución
(p. ej. reales en JPG y falsas en PNG). Además, las fuentes que no son JPEG se comprimen antes
con --calidad-previa (95 por defecto, la de los JPEG de real/GAN), para que todas las clases
lleven el mismo rastro de doble compresión.

Uso:  python preparar_datos.py --origen data/raw --destino data
"""

from __future__ import annotations

import argparse
import io
import random
from pathlib import Path

from PIL import Image

from modelo import TAM_IMG

EXTENSIONES = {".jpg", ".jpeg", ".png", ".webp"}


def _cuadrar(img: Image.Image, tam: int, recorte: bool) -> Image.Image:
    """recorte=False: reescala a tam x tam. recorte=True: lado corto a tam + recorte central."""
    if not recorte:
        return img.resize((tam, tam), Image.LANCZOS)
    w, h = img.size
    escala = tam / min(w, h)
    img = img.resize((max(tam, round(w * escala)), max(tam, round(h * escala))), Image.LANCZOS)
    w, h = img.size
    izq, arr = (w - tam) // 2, (h - tam) // 2
    return img.crop((izq, arr, izq + tam, arr + tam))


def _recomprimir_jpeg(img: Image.Image, calidad: int) -> Image.Image:
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=calidad)
    buf.seek(0)
    return Image.open(buf).convert("RGB")


def preparar(
    origen: Path,
    destino: Path,
    tam: int = TAM_IMG,
    calidad: int = 90,
    semilla: int = 42,
    proporciones: tuple[float, float, float] = (0.70, 0.15, 0.15),
    max_por_clase: int | None = None,
    calidad_previa: int | None = 95,
    recorte: bool = False,
) -> dict[str, dict[str, int]]:
    """Devuelve el conteo {clase: {particion: n}}."""
    if abs(sum(proporciones) - 1.0) > 1e-6:
        raise ValueError("Las proporciones deben sumar 1")
    clases = sorted(d.name for d in origen.iterdir() if d.is_dir())
    if not clases:
        raise FileNotFoundError(f"No hay carpetas de clase en {origen}")

    rng = random.Random(semilla)
    conteo: dict[str, dict[str, int]] = {}
    for clase in clases:
        archivos = sorted(p for p in (origen / clase).iterdir() if p.suffix.lower() in EXTENSIONES)
        rng.shuffle(archivos)
        if max_por_clase:
            archivos = archivos[:max_por_clase]
        n = len(archivos)
        cortes = {
            "train": (0, int(n * proporciones[0])),
            "val": (int(n * proporciones[0]), int(n * (proporciones[0] + proporciones[1]))),
            "test": (int(n * (proporciones[0] + proporciones[1])), n),
        }
        conteo[clase] = {}
        for particion, (a, b) in cortes.items():
            carpeta = destino / particion / clase
            carpeta.mkdir(parents=True, exist_ok=True)
            guardadas = 0
            for i, ruta in enumerate(archivos[a:b]):
                try:
                    with Image.open(ruta) as img:
                        rgb = img.convert("RGB")
                        if img.format != "JPEG" and calidad_previa:
                            rgb = _recomprimir_jpeg(rgb, calidad_previa)
                        _cuadrar(rgb, tam, recorte).save(
                            carpeta / f"{clase}_{a + i:06d}.jpg", "JPEG", quality=calidad
                        )
                    guardadas += 1
                except OSError:
                    print(f"  (omitida, no se pudo leer: {ruta.name})")
            conteo[clase][particion] = guardadas
    return conteo


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--origen", type=Path, default=Path("data/raw"))
    ap.add_argument("--destino", type=Path, default=Path("data"))
    ap.add_argument("--tam", type=int, default=TAM_IMG)
    ap.add_argument("--calidad", type=int, default=90)
    ap.add_argument("--semilla", type=int, default=42)
    ap.add_argument("--max-por-clase", type=int, default=None)
    ap.add_argument(
        "--calidad-previa",
        type=int,
        default=95,
        help="calidad JPEG con que se comprimen antes las fuentes NO-JPEG (0 = no hacerlo)",
    )
    ap.add_argument(
        "--solo-test", action="store_true", help="no divide: todo va a <destino>/test (para OOD)"
    )
    ap.add_argument(
        "--recorte",
        action="store_true",
        help="conserva la proporción (lado corto + recorte central)",
    )
    a = ap.parse_args()
    conteo = preparar(
        a.origen,
        a.destino,
        a.tam,
        a.calidad,
        a.semilla,
        (0.0, 0.0, 1.0) if a.solo_test else (0.70, 0.15, 0.15),
        a.max_por_clase,
        a.calidad_previa or None,
        a.recorte,
    )
    for clase, partes in conteo.items():
        print(f"{clase:10s} " + "  ".join(f"{k}={v}" for k, v in partes.items()))


if __name__ == "__main__":
    main()
