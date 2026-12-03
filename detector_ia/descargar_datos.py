"""Descarga datasets públicos de Hugging Face (sin cuenta) y los extrae a data/raw/<clase>/.

Fuentes por defecto (un fragmento "shard" parquet de cada una, ~0.5 GB):
  real + gan : TheKernel01/140k-Real-and-Fake-Faces   (real = FFHQ, fake = StyleGAN)
  difusion   : bitmind/ffhq-256___stable-diffusion-xl-base-1.0_training_faces (SDXL)
Con --ood añade un conjunto de prueba con datos NO vistos en data/ood/ (difusión: FLUX.1-dev,
real: CelebA-HQ), para medir la generalización.

Uso:  python descargar_datos.py --max-por-clase 3000
"""

from __future__ import annotations

import argparse
import urllib.request
from collections.abc import Callable
from pathlib import Path

import pyarrow.parquet as pq

HF = "https://huggingface.co/datasets"
FUENTES = [
    {
        "nombre": "kernel_train0",
        "url": f"{HF}/TheKernel01/140k-Real-and-Fake-Faces/resolve/main/data/train-00000-of-00006.parquet",  # noqa: E501
        "clase": lambda fila: {0: "real", 1: "gan"}[fila["label"]],
        "columnas": ["image", "label"],
        "n_clases": 2,
    },
    {
        "nombre": "sdxl_train0",
        "url": (
            f"{HF}/bitmind/ffhq-256___stable-diffusion-xl-base-1.0_training_faces"
            "/resolve/main/base_transforms/train-00000-of-00008.parquet"
        ),
        "clase": lambda fila: "difusion",
        "columnas": ["image"],
        "n_clases": 1,
    },
]

# Conjunto OOD (fuera de distribución): generador y fuente de reales NO vistos en el entrenamiento.
FUENTES_OOD = [
    {
        "nombre": "flux_ood",
        "url": f"{HF}/bitmind/ffhq-256___FLUX.1-dev_training_faces/resolve/main/data/train-00000-of-00010.parquet",  # noqa: E501
        "clase": lambda fila: "difusion",
        "columnas": ["image"],
        "n_clases": 1,
    },
    {
        "nombre": "celebahq_ood",
        "url": (
            f"{HF}/bitmind/celeb-a-hq_training_faces"
            "/resolve/main/base_transforms/train-00000-of-00005.parquet"
        ),
        "clase": lambda fila: "real",
        "columnas": ["image"],
        "n_clases": 1,
    },
]


def descargar(url: str, destino: Path) -> Path:
    """Descarga `url` a `destino` si no existe ya completo (compara el tamaño remoto)."""
    destino.parent.mkdir(parents=True, exist_ok=True)
    pedido = urllib.request.Request(url, method="HEAD")
    with urllib.request.urlopen(pedido, timeout=60) as r:
        tam_remoto = int(r.headers.get("Content-Length", -1))
    if destino.exists() and destino.stat().st_size == tam_remoto:
        print(f"Ya descargado: {destino.name}")
        return destino
    print(f"Descargando {destino.name} ({tam_remoto / 1e6:.0f} MB)...")
    urllib.request.urlretrieve(url, destino)
    return destino


def _extension(datos: bytes) -> str:
    return ".png" if datos[:8] == b"\x89PNG\r\n\x1a\n" else ".jpg"


def extraer(
    parquet: Path,
    clase_de: Callable[[dict], str],
    columnas: list[str],
    destino: Path,
    max_por_clase: int,
    prefijo: str,
    n_clases: int = 1,
) -> dict[str, int]:
    """Escribe las imágenes del parquet en destino/<clase>/ hasta `max_por_clase` por clase."""
    conteo: dict[str, int] = {}
    archivo = pq.ParquetFile(parquet)
    for grupo in range(archivo.num_row_groups):
        tabla = archivo.read_row_group(grupo, columns=columnas)
        for fila in tabla.to_pylist():
            clase = clase_de(fila)
            if conteo.get(clase, 0) >= max_por_clase:
                continue
            carpeta = destino / clase
            carpeta.mkdir(parents=True, exist_ok=True)
            datos = fila["image"]["bytes"]
            n = conteo.get(clase, 0)
            (carpeta / f"{prefijo}_{n:06d}{_extension(datos)}").write_bytes(datos)
            conteo[clase] = n + 1
        if len(conteo) == n_clases and all(v >= max_por_clase for v in conteo.values()):
            break
    return conteo


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--max-por-clase", type=int, default=3000)
    ap.add_argument("--cache", type=Path, default=Path("data/_descargas"))
    ap.add_argument("--destino", type=Path, default=Path("data/raw"))
    ap.add_argument("--ood", action="store_true", help="descarga el conjunto OOD a data/ood")
    ap.add_argument("--max-ood", type=int, default=400)
    a = ap.parse_args()
    trabajos = [(f, a.destino, a.max_por_clase) for f in FUENTES]
    if a.ood:
        trabajos += [(f, Path("data/ood"), a.max_ood) for f in FUENTES_OOD]
    for fuente, destino, maximo in trabajos:
        ruta = descargar(fuente["url"], a.cache / f"{fuente['nombre']}.parquet")
        conteo = extraer(
            ruta,
            fuente["clase"],
            fuente["columnas"],
            destino,
            maximo,
            fuente["nombre"],
            fuente["n_clases"],
        )
        print(f"{fuente['nombre']}: {conteo}")


if __name__ == "__main__":
    main()
