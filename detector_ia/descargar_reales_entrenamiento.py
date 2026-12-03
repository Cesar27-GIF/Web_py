"""Descarga fotos REALES variadas de Wikimedia Commons (JPEG, ≥1000 px) para probar el detector.

Salida: fotos_prueba/real/<tema>_NN.jpg y fotos_prueba/real/fuentes.json (licencia/URL de cada una).
Uso: python descargar_pruebas_reales.py
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

API = "https://commons.wikimedia.org/w/api.php"
UA = {"User-Agent": "detector-ia-academico/1.0 (proyecto universitario)"}
TEMAS = {
    f"t{i:02d}": (q, 12)
    for i, q in enumerate(
        [
            "football player match",
            "soccer goal celebration",
            "Formula One race car",
            "basketball player",
            "tennis player",
            "athlete running",
            "cyclist road",
            "swimmer pool",
            "street portrait man",
            "street portrait woman",
            "children playing",
            "elderly person portrait",
            "family photograph",
            "crowd festival",
            "wedding photograph",
            "musician concert",
            "chef cooking",
            "farmer field",
            "market vendor",
            "dog breed",
            "cat domestic",
            "horse running",
            "bird flying",
            "wild animal safari",
            "insect macro",
            "flower garden",
            "forest trail",
            "mountain peak",
            "lake reflection",
            "beach waves",
            "desert dunes",
            "waterfall",
            "snow landscape",
            "sunset sky",
            "storm clouds",
            "city skyline",
            "old town street",
            "bridge architecture",
            "church interior",
            "modern building",
            "car classic",
            "motorcycle",
            "train station",
            "airplane airport",
            "restaurant food",
            "fruit vegetables",
            "coffee cup",
            "kitchen interior",
            "living room interior",
            "laptop desk",
        ]
    )
}


def get(url: str) -> bytes:
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
        return r.read()


def buscar(consulta: str, n: int) -> list[dict]:
    q = {
        "action": "query", "format": "json", "generator": "search", "gsrsearch": consulta + " filetype:bitmap",
        "gsrnamespace": 6, "gsrlimit": 40, "prop": "imageinfo", "iiprop": "url|mime|size|extmetadata", "iiurlwidth": 1280,
    }  # fmt: skip
    for intento in range(6):
        try:
            time.sleep(2)
            datos = json.loads(get(f"{API}?{urllib.parse.urlencode(q)}"))
            break
        except urllib.error.HTTPError as e:
            if e.code != 429:
                raise
            time.sleep(20 * (intento + 1))
    else:
        return []
    out = []
    for p in datos.get("query", {}).get("pages", {}).values():
        i = p["imageinfo"][0]
        if i["mime"] != "image/jpeg" or i["width"] < 1000 or i["height"] < 700:
            continue
        titulo = p["title"].lower()
        if any(
            x in titulo
            for x in ("logo", "map", "flag", "signature", "diagram", "stamp", "drawing", "painting")
        ):
            continue
        lic = i.get("extmetadata", {}).get("LicenseShortName", {}).get("value", "?")
        out.append({"url": i.get("thumburl") or i["url"], "titulo": p["title"], "licencia": lic})
        if len(out) >= n:
            break
    return out


def main() -> None:
    destino = Path("fotos_entrenamiento/real")
    prueba = json.loads(Path("fotos_prueba/real/fuentes.json").read_text(encoding="utf-8"))
    vetados = {v["titulo"] for v in prueba.values()}
    destino.mkdir(parents=True, exist_ok=True)
    fuentes = {}
    for tema, (consulta, n) in TEMAS.items():
        try:
            for k, f in enumerate(x for x in buscar(consulta, n + 6) if x["titulo"] not in vetados):
                if k >= n:
                    break
                ruta = destino / f"{tema}_{k:02d}.jpg"
                if not ruta.exists():
                    time.sleep(1)
                    ruta.write_bytes(get(f["url"]))
                fuentes[ruta.name] = f
            print(tema, sum(1 for x in fuentes if x.startswith(tema + "_")), flush=True)
        except Exception as e:  # noqa: BLE001
            print(tema, "error:", e, flush=True)
    (destino / "fuentes.json").write_text(
        json.dumps(fuentes, indent=1, ensure_ascii=False), encoding="utf-8"
    )
    print("total", len(fuentes))


if __name__ == "__main__":
    main()
