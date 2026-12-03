"""Prueba el detector v3 con fotos_prueba/{real,ia}: acierto por imagen y errores.

Uso: python probar_carpeta.py [--modelo modelos/parches.pt] [--umbral 0.5]
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import torch
from PIL import Image

from parches import cargar, predecir_imagen


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--modelo", type=Path, default=Path("modelos/parches.pt"))
    ap.add_argument("--carpeta", type=Path, default=Path("fotos_prueba"))
    ap.add_argument("--umbral", type=float, default=0.5)
    ap.add_argument("--hilos", type=int, default=4)
    ap.add_argument("--salida", type=Path, default=Path("resultados/probar_carpeta.json"))
    a = ap.parse_args()
    torch.set_num_threads(a.hilos)
    m, _ = cargar(a.modelo)
    res = {}
    for clase in ("real", "ia"):
        for f in sorted((a.carpeta / clase).glob("*")):
            if f.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"}:
                p = predecir_imagen(m, Image.open(f))["ia"]
                res[f"{clase}/{f.name}"] = round(p, 3)
    ok = {c: [v for k, v in res.items() if k.startswith(c + "/")] for c in ("real", "ia")}
    acc_real = sum(v < a.umbral for v in ok["real"]) / max(1, len(ok["real"]))
    acc_ia = sum(v >= a.umbral for v in ok["ia"]) / max(1, len(ok["ia"]))
    print(f"real: {acc_real:.1%} ({len(ok['real'])})  ia: {acc_ia:.1%} ({len(ok['ia'])})")
    for k, v in res.items():
        if (k.startswith("real/") and v >= a.umbral) or (k.startswith("ia/") and v < a.umbral):
            print("  FALLO", k, v)
    a.salida.write_text(json.dumps(res, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
