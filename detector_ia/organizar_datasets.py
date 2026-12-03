"""Reúne imágenes de carpetas descargadas en data/raw/<clase>/ (listo para preparar_datos.py).

- Busca imágenes de forma recursiva en cada carpeta de origen.
- Elimina duplicados exactos (mismo contenido), que causarían fuga de datos entre train y test.
- Equilibra: toma como máximo --max-por-clase imágenes por clase (muestreo con semilla fija).
- Copia con nombres únicos, sin tocar los originales.

Ejemplo:
  python organizar_datasets.py --real D:/ffhq D:/mis_selfies --gan D:/stylegan --difusion D:/sd \\
      --max-por-clase 4000
"""

from __future__ import annotations

import argparse
import hashlib
import random
import shutil
from pathlib import Path

from modelo import CLASES

EXTENSIONES = {".jpg", ".jpeg", ".png", ".webp"}


def _huella(ruta: Path) -> str:
    h = hashlib.sha1()
    with ruta.open("rb") as f:
        for bloque in iter(lambda: f.read(1 << 20), b""):
            h.update(bloque)
    return h.hexdigest()


def listar_imagenes(carpetas: list[Path]) -> list[Path]:
    encontradas: list[Path] = []
    for carpeta in carpetas:
        if not carpeta.is_dir():
            raise FileNotFoundError(f"No existe la carpeta: {carpeta}")
        encontradas += [p for p in carpeta.rglob("*") if p.suffix.lower() in EXTENSIONES]
    return sorted(encontradas)


def organizar(
    fuentes: dict[str, list[Path]],
    destino: Path = Path("data/raw"),
    max_por_clase: int | None = 4000,
    semilla: int = 42,
) -> dict[str, dict[str, int]]:
    """Copia las imágenes de `fuentes[clase]` a `destino/clase/`. Devuelve estadísticas."""
    rng = random.Random(semilla)
    vistas: dict[str, str] = {}  # huella -> clase donde apareció primero
    estadisticas: dict[str, dict[str, int]] = {}
    for clase, carpetas in fuentes.items():
        if not carpetas:
            continue
        candidatas = listar_imagenes(carpetas)
        rng.shuffle(candidatas)
        salida = destino / clase
        salida.mkdir(parents=True, exist_ok=True)
        copiadas = duplicadas = 0
        for ruta in candidatas:
            if max_por_clase and copiadas >= max_por_clase:
                break
            huella = _huella(ruta)
            if huella in vistas:
                duplicadas += 1
                continue
            vistas[huella] = clase
            shutil.copy2(ruta, salida / f"{huella[:16]}{ruta.suffix.lower()}")
            copiadas += 1
        estadisticas[clase] = {
            "encontradas": len(candidatas),
            "copiadas": copiadas,
            "duplicadas": duplicadas,
        }
    return estadisticas


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    for clase in CLASES:
        ap.add_argument(
            f"--{clase}", type=Path, nargs="+", default=[], help=f"carpetas de '{clase}'"
        )
    ap.add_argument("--destino", type=Path, default=Path("data/raw"))
    ap.add_argument("--max-por-clase", type=int, default=4000)
    ap.add_argument("--semilla", type=int, default=42)
    a = ap.parse_args()
    fuentes = {clase: getattr(a, clase) for clase in CLASES}
    if not any(fuentes.values()):
        ap.error("Indica al menos una de --real, --gan, --difusion")
    for clase, est in organizar(fuentes, a.destino, a.max_por_clase, a.semilla).items():
        print(f"{clase:10s} " + "  ".join(f"{k}={v}" for k, v in est.items()))


if __name__ == "__main__":
    main()
