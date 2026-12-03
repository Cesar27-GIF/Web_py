"""Dataset v3 a resolución NATIVA (real vs IA), sin cuenta, desde Hugging Face.

A diferencia de la v2 no se reduce todo a 256 px: las imágenes se guardan sin reescalar (solo se
limita el lado largo a 1280 px) para conservar las huellas de píxel que usa el detector.

Entrenamiento (rol "train"):
  real: COCO (fotos cotidianas), LSDIR (fotos de alta calidad)
  IA:   colección GPT, Nano Banana (Gemini), Midjourney v6, FLUX.1-dev
Prueba con fuentes NO vistas (rol "ood"):
  real: LSDIR (otro fragmento)   IA: DALL·E 3, Nano Banana Pro (Gemini)

Salida: data_v3/imgs/<fuente>/*.png y data_v3/manifest.json
Uso:  python descargar_datos_v3.py
"""

from __future__ import annotations

import argparse
import io
import json
import random
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pyarrow.parquet as pq
from PIL import Image

from descargar_datos import descargar
from descargar_datos_v2 import GPT, _leer, candidatos_gpt

HF = "https://huggingface.co/datasets"
LADO_MAX = 1280


def _api(repo: str) -> list[dict]:
    with urllib.request.urlopen(
        f"https://huggingface.co/api/datasets/{repo}/tree/main?recursive=true"
    ) as r:
        return json.load(r)


def guardar(datos: bytes, destino: Path) -> bool:
    """PNG sin pérdida; solo se reduce si el lado largo supera LADO_MAX."""
    try:
        with Image.open(io.BytesIO(datos)) as im:
            im = im.convert("RGB")
            if max(im.size) > LADO_MAX:
                esc = LADO_MAX / max(im.size)
                im = im.resize((round(im.width * esc), round(im.height * esc)), Image.LANCZOS)
            im.save(destino, compress_level=1)
        return True
    except Exception as e:  # noqa: BLE001
        print(f"  (omitida {destino.name}: {e})")
        return False


def desde_parquet(
    nombre: str,
    repo: str,
    patron: str,
    shards: list[int],
    n: int,
    etiqueta: str,
    rol: str,
    raiz: Path,
    cache: Path,
) -> list[dict]:
    archivos = sorted(
        f["path"]
        for f in _api(repo)
        if f["type"] == "file" and patron in f["path"] and f["path"].endswith(".parquet")
    )
    salida = raiz / "imgs" / nombre
    salida.mkdir(parents=True, exist_ok=True)
    entradas: list[dict] = []
    for i in shards:
        ruta = descargar(
            f"{HF}/{repo}/resolve/main/{urllib.parse.quote(archivos[i])}",
            cache / f"{nombre}_{i}.parquet",
        )
        pf = pq.ParquetFile(ruta)
        with ThreadPoolExecutor(6) as pool:
            for lote in pf.iter_batches(batch_size=48, columns=["image"]):
                futuros = []
                for fila in lote.to_pylist():
                    if len(entradas) + len(futuros) >= n:
                        break
                    dest = salida / f"{nombre}_{len(entradas) + len(futuros):05d}.png"
                    futuros.append((dest, pool.submit(guardar, fila["image"]["bytes"], dest)))
                for dest, fut in futuros:
                    if fut.result():
                        entradas.append(
                            {
                                "ruta": str(dest.relative_to(raiz)),
                                "etiqueta": etiqueta,
                                "fuente": nombre,
                                "rol": rol,
                            }
                        )
                if len(entradas) >= n:
                    break
        print(f"{nombre}: {len(entradas)}/{n}")
        if len(entradas) >= n:
            break
    return entradas


def desde_urls(nombre: str, urls: list[str], etiqueta: str, rol: str, raiz: Path) -> list[dict]:
    salida = raiz / "imgs" / nombre
    salida.mkdir(parents=True, exist_ok=True)

    def bajar(par: tuple[int, str]) -> dict | None:
        i, url = par
        dest = salida / f"{nombre}_{i:05d}.png"
        if not dest.exists() and not guardar(_leer(url), dest):
            return None
        return {
            "ruta": str(dest.relative_to(raiz)),
            "etiqueta": etiqueta,
            "fuente": nombre,
            "rol": rol,
        }

    with ThreadPoolExecutor(8) as pool:
        res = [r for r in pool.map(bajar, enumerate(urls)) if r]
    print(f"{nombre}: {len(res)}/{len(urls)}")
    return res


def lista_archivos(
    repo: str, prefijo: str, sufijos: tuple[str, ...], excluir: str = "_thumb"
) -> list[str]:
    rutas = sorted(
        f["path"]
        for f in _api(repo)
        if f["type"] == "file"
        and f["path"].startswith(prefijo)
        and f["path"].lower().endswith(sufijos)
        and excluir not in f["path"]
    )
    return [f"{HF}/{repo}/resolve/main/{urllib.parse.quote(r)}" for r in rutas]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--raiz", type=Path, default=Path("data_v3"))
    ap.add_argument("--cache", type=Path, default=Path("data/_descargas"))
    ap.add_argument("--semilla", type=int, default=42)
    a = ap.parse_args()
    raiz, cache = a.raiz, a.cache
    raiz.mkdir(exist_ok=True)
    manifiesto: list[dict] = []

    def guardar_manifiesto() -> None:
        (raiz / "manifest.json").write_text(json.dumps(manifiesto, indent=1), encoding="utf-8")

    # ---- reales
    manifiesto += desde_parquet(
        "coco", "detection-datasets/coco", "data/train", [0, 1], 3500, "real", "train", raiz, cache
    )
    guardar_manifiesto()
    manifiesto += desde_parquet(
        "lsdir",
        "danjacobellis/LSDIR",
        "data/train",
        [0, 1, 2, 3],
        1500,
        "real",
        "train",
        raiz,
        cache,
    )
    guardar_manifiesto()
    manifiesto += desde_parquet(
        "lsdir_ood", "danjacobellis/LSDIR", "data/train", [100], 250, "real", "ood", raiz, cache
    )
    guardar_manifiesto()
    # ---- IA (entrenamiento)
    manifiesto += desde_parquet(
        "nanobanana",
        "bitmind/nano-banana",
        "data/train",
        [0, 1, 2],
        1500,
        "ia",
        "train",
        raiz,
        cache,
    )
    guardar_manifiesto()
    manifiesto += desde_parquet(
        "midjourney_v6",
        "Photoroom/midjourney-v6-recap",
        "train_",
        [0],
        1000,
        "ia",
        "train",
        raiz,
        cache,
    )
    guardar_manifiesto()
    try:
        manifiesto += desde_parquet(
            "flux_dev",
            "LukasT9/Flux-1-Dev-Images-1k",
            "",
            list(range(0, 3)),
            1000,
            "ia",
            "train",
            raiz,
            cache,
        )
    except Exception as e:  # noqa: BLE001
        print("FLUX omitido:", e)
    guardar_manifiesto()
    # GPT nativo (solo estilo fotográfico)
    gpt = candidatos_gpt()
    random.Random(a.semilla).shuffle(gpt)
    urls = [f"{GPT}/{urllib.parse.quote(f['image'])}" for f in gpt[:1500]]
    manifiesto += desde_urls("gpt", urls, "ia", "train", raiz)
    guardar_manifiesto()
    # ---- IA (fuentes no vistas)
    manifiesto += desde_urls(
        "dalle3",
        lista_archivos("ehristoforu/dalle-3-images", "images/", (".jpg", ".png")),
        "ia",
        "ood",
        raiz,
    )
    guardar_manifiesto()
    manifiesto += desde_urls(
        "nanobanana_pro",
        lista_archivos("ash12321/nano-banana-pro-generated-1k", "", (".png",)),
        "ia",
        "ood",
        raiz,
    )
    guardar_manifiesto()

    resumen: dict[str, int] = {}
    for e in manifiesto:
        clave = f"{e['rol']}/{e['etiqueta']}/{e['fuente']}"
        resumen[clave] = resumen.get(clave, 0) + 1
    print(json.dumps(resumen, indent=1))


if __name__ == "__main__":
    main()
