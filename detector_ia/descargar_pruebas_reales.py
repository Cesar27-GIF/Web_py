"""Descarga fotos REALES variadas de Wikimedia Commons (JPEG, ≥1000 px) para probar el detector.

Salida: fotos_prueba/real/<tema>_NN.jpg y fotos_prueba/real/fuentes.json (licencia/URL de cada una).
Uso: python descargar_pruebas_reales.py
"""

from __future__ import annotations

import json
import urllib.parse
import urllib.request
from pathlib import Path

API = "https://commons.wikimedia.org/w/api.php"
UA = {"User-Agent": "detector-ia-academico/1.0 (proyecto universitario)"}
TEMAS = {
    "ronaldo": ("Cristiano Ronaldo", 4),
    "messi": ("Lionel Messi", 4),
    "checo": ("Sergio Pérez Red Bull", 4),
    "verstappen": ("Max Verstappen", 4),
    "persona": ("portrait photograph man", 3),
    "mujer": ("portrait photograph woman", 3),
    "perro": ("dog photograph", 3),
    "gato": ("cat photograph", 3),
    "ave": ("bird wildlife photograph", 3),
    "paisaje": ("mountain landscape photograph", 3),
    "ciudad": ("city street photograph", 3),
    "comida": ("food dish photograph", 3),
    "objeto": ("product photograph object", 3),
    "coche": ("car photograph", 3),
}


def get(url: str) -> bytes:
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
        return r.read()


def buscar(consulta: str, n: int) -> list[dict]:
    q = {
        "action": "query", "format": "json", "generator": "search", "gsrsearch": consulta + " filetype:bitmap",
        "gsrnamespace": 6, "gsrlimit": 40, "prop": "imageinfo", "iiprop": "url|mime|size|extmetadata", "iiurlwidth": 1280,
    }  # fmt: skip
    datos = json.loads(get(f"{API}?{urllib.parse.urlencode(q)}"))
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
    destino = Path("fotos_prueba/real")
    destino.mkdir(parents=True, exist_ok=True)
    fuentes = {}
    for tema, (consulta, n) in TEMAS.items():
        try:
            for k, f in enumerate(buscar(consulta, n)):
                ruta = destino / f"{tema}_{k:02d}.jpg"
                if not ruta.exists():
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
