"""Dataset v2 (real vs IA, contenido diverso) desde Hugging Face, sin cuenta.

Fuentes:
  Tiny-GenImage (TheKernel01): real = ImageNet; IA = ADM, BigGAN, GLIDE, Midjourney, SD1.4, SD1.5,
      VQDM, Wukong. Midjourney se aparta como generador NO visto (data/ood_v2).
  GPT-Generated Image Collection (winrisef): imágenes de un generador moderno (solo prompts de
      estilo fotográfico). Descarga individual de los PNG elegidos.
  Rostros ya descargados por descargar_datos.py (data/raw): FFHQ, StyleGAN, SDXL.

Todo se guarda como PNG 256x256 (lado corto a 256 + recorte central) en data/raw_v2/{real,ia}.

Uso:  python descargar_datos_v2.py
"""

from __future__ import annotations

import argparse
import io
import json
import random
import re
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pyarrow.parquet as pq
from PIL import Image

from descargar_datos import descargar

HF = "https://huggingface.co/datasets"
TGI = f"{HF}/TheKernel01/Tiny-GenImage/resolve/main/data/train-{{i:05d}}-of-00014.parquet"
GPT = f"{HF}/winrisef/gpt-generated-image-collection/resolve/main"
GENERADORES = ["Real", "ADM", "BigGAN", "GLIDE", "Midjourney", "SD14", "SD15", "VQDM", "Wukong"]
TAM = 256
# Palabras (chino) para quedarnos con prompts de estilo fotográfico y descartar ilustración.
INCLUIR = re.compile("写实|摄影|照片|真实|自拍|纪实|胶片|人像|肖像|宠物|狗|猫|街拍|日常|生活")
EXCLUIR = re.compile(
    "动漫|插画|漫画|卡通|Q版|手绘|水彩|油画|3D|像素|线稿|涂色|二次元|动画|国风|赛博"
)


def cuadrado(img: Image.Image, tam: int = TAM) -> Image.Image:
    """Lado corto a `tam` y recorte central (conserva la proporción)."""
    img = img.convert("RGB")
    w, h = img.size
    escala = tam / min(w, h)
    img = img.resize((max(tam, round(w * escala)), max(tam, round(h * escala))), Image.LANCZOS)
    w, h = img.size
    izq, arr = (w - tam) // 2, (h - tam) // 2
    return img.crop((izq, arr, izq + tam, arr + tam))


def extraer_tgi(parquet: Path, destino: Path, ood: Path, indice: int) -> dict[str, int]:
    conteo: dict[str, int] = {}
    archivo = pq.ParquetFile(parquet)
    for g in range(archivo.num_row_groups):
        for fila in archivo.read_row_group(g, columns=["image", "label", "generator"]).to_pylist():
            gen = GENERADORES[fila["generator"]]
            if gen == "Real":
                carpeta, clase = destino / "real", "real"
            elif gen == "Midjourney":
                carpeta, clase = ood / "ia", "midjourney"  # generador apartado (no visto)
            else:
                carpeta, clase = destino / "ia", gen.lower()
            carpeta.mkdir(parents=True, exist_ok=True)
            n = conteo.get(clase, 0)
            with Image.open(io.BytesIO(fila["image"]["bytes"])) as im:
                cuadrado(im).save(carpeta / f"tgi{indice}_{clase}_{n:05d}.png")
            conteo[clase] = n + 1
    return conteo


def _leer(url: str) -> bytes:
    for intento in range(3):
        try:
            with urllib.request.urlopen(url, timeout=120) as r:
                return r.read()
        except Exception:
            if intento == 2:
                raise
    raise RuntimeError("inalcanzable")


def candidatos_gpt() -> list[dict]:
    def lote(n: int) -> list[dict]:
        try:
            texto = _leer(f"{GPT}/metadata/batch-{n:04d}.jsonl").decode("utf-8")
        except Exception:
            return []
        filas = [json.loads(linea) for linea in texto.splitlines() if linea.strip()]
        return [
            f
            for f in filas
            if f.get("prompt")
            and INCLUIR.search(f["prompt"])
            and not EXCLUIR.search(f["prompt"])
            and f["bytes"] < 6_000_000
        ]

    with ThreadPoolExecutor(8) as pool:
        return [f for lista in pool.map(lote, range(1, 103)) for f in lista]


def descargar_gpt(destino: Path, cantidad: int, semilla: int) -> int:
    carpeta = destino / "ia"
    carpeta.mkdir(parents=True, exist_ok=True)
    candidatos = candidatos_gpt()
    print(f"GPT: {len(candidatos)} imágenes de estilo fotográfico disponibles")
    random.Random(semilla).shuffle(candidatos)
    elegidos = candidatos[:cantidad]

    def bajar(par: tuple[int, dict]) -> int:
        i, f = par
        salida = carpeta / f"gpt_{i:05d}.png"
        if salida.exists():
            return 1
        try:
            datos = _leer(f"{GPT}/{urllib.request.quote(f['image'])}")
            with Image.open(io.BytesIO(datos)) as im:
                cuadrado(im).save(salida)
            return 1
        except Exception as e:
            print(f"  (omitida {f['image']}: {e})")
            return 0

    with ThreadPoolExecutor(8) as pool:
        return sum(pool.map(bajar, enumerate(elegidos)))


def copiar_rostros(origen: Path, destino: Path, n: dict[str, int], semilla: int) -> dict[str, int]:
    """Rostros de v1: real -> real; gan/difusion -> ia."""
    rng = random.Random(semilla)
    hecho = {}
    for clase_v1, clase_v2 in (("real", "real"), ("gan", "ia"), ("difusion", "ia")):
        archivos = sorted((origen / clase_v1).glob("*"))
        archivos = [a for a in archivos if a.suffix.lower() in {".jpg", ".png"}]
        rng.shuffle(archivos)
        (destino / clase_v2).mkdir(parents=True, exist_ok=True)
        for i, a in enumerate(archivos[: n[clase_v1]]):
            with Image.open(a) as im:
                cuadrado(im).save(destino / clase_v2 / f"rostro_{clase_v1}_{i:05d}.png")
        hecho[clase_v1] = min(n[clase_v1], len(archivos))
    return hecho


def copiar_ood_v1(ood_v1: Path, ood: Path) -> dict[str, int]:
    """FLUX (ia) y CelebA-HQ (real), ya descargados por descargar_datos.py --ood."""
    hecho = {}
    for clase_v1, clase_v2, pref in (("difusion", "ia", "flux"), ("real", "real", "celebahq")):
        (ood / clase_v2).mkdir(parents=True, exist_ok=True)
        archivos = sorted((ood_v1 / clase_v1).glob("*"))
        for i, a in enumerate(archivos):
            with Image.open(a) as im:
                cuadrado(im).save(ood / clase_v2 / f"{pref}_{i:05d}.png")
        hecho[pref] = len(archivos)
    return hecho


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--destino", type=Path, default=Path("data/raw_v2"))
    ap.add_argument("--ood", type=Path, default=Path("data/ood_v2"))
    ap.add_argument("--cache", type=Path, default=Path("data/_descargas"))
    ap.add_argument(
        "--shards", type=int, default=3, help="fragmentos de Tiny-GenImage (~0.5 GB c/u)"
    )
    ap.add_argument("--gpt", type=int, default=1500, help="imágenes GPT (~2.7 MB c/u)")
    ap.add_argument("--rostros-real", type=int, default=1000)
    ap.add_argument("--rostros-gan", type=int, default=250)
    ap.add_argument("--rostros-sdxl", type=int, default=250)
    ap.add_argument("--semilla", type=int, default=42)
    a = ap.parse_args()

    for i in range(a.shards):
        ruta = descargar(TGI.format(i=i), a.cache / f"tgi_{i}.parquet")
        print(f"tgi_{i}:", extraer_tgi(ruta, a.destino, a.ood, i))
    print("GPT:", descargar_gpt(a.destino, a.gpt, a.semilla), "descargadas")
    print(
        "rostros:",
        copiar_rostros(
            Path("data/raw"),
            a.destino,
            {"real": a.rostros_real, "gan": a.rostros_gan, "difusion": a.rostros_sdxl},
            a.semilla,
        ),
    )
    print("ood (flux/celebahq):", copiar_ood_v1(Path("data/ood"), a.ood))


if __name__ == "__main__":
    main()
