"""Evalúa el detector v3 por imagen completa (teselas) en fuentes NO vistas y fotos del usuario.

Uso: python evaluar_parches.py --modelo modelos/parches.pt [--max-por-fuente 150]
"""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path

import torch
from PIL import Image
from sklearn.metrics import roc_auc_score

from parches import cargar, predecir_imagen


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--modelo", type=Path, default=Path("modelos/parches.pt"))
    ap.add_argument("--raiz", type=Path, default=Path("data_v3"))
    ap.add_argument("--usuario", type=Path, default=Path("fotos_usuario"))
    ap.add_argument("--max-por-fuente", type=int, default=150)
    ap.add_argument("--salida", type=Path, default=Path("resultados/parches_eval.json"))
    a = ap.parse_args()
    torch.set_num_threads(8)
    m, _ = cargar(a.modelo)
    man = json.loads((a.raiz / "manifest.json").read_text(encoding="utf-8"))
    grupos: dict[str, list] = defaultdict(list)
    for e in man:
        if e["rol"] == "ood":
            grupos[e["fuente"]].append((a.raiz / e["ruta"], e["etiqueta"]))
    if a.usuario.exists():
        for clase in ("real", "ia"):
            for f in sorted((a.usuario / clase).glob("*")):
                if f.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"}:
                    grupos["usuario_" + clase].append((f, clase))
    res, y, p = {}, [], []
    for nombre, lista in grupos.items():
        lista = lista[: a.max_por_fuente]
        ok = 0
        for ruta, et in lista:
            pr = predecir_imagen(m, Image.open(ruta))["ia"]
            ok += (pr >= 0.5) == (et == "ia")
            if not nombre.startswith("usuario"):
                y.append(int(et == "ia"))
                p.append(pr)
        res[nombre] = {"n": len(lista), "aciertos": ok, "acc": ok / max(1, len(lista))}
        print(nombre, res[nombre], flush=True)
    if len(set(y)) == 2:
        res["auc_global_ood"] = roc_auc_score(y, p)
        print("AUC OOD:", res["auc_global_ood"])
    a.salida.write_text(json.dumps(res, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
