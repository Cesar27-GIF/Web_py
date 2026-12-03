"""Espera a v3b, la compara con v3a en fotos_prueba, deja la mejor como parches.pt y llama."""

import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

from sklearn.metrics import roc_auc_score

import avisar

while not Path("modelos/parches_v3b.json").exists():
    time.sleep(30)


def probar(modelo: str, salida: str) -> dict:
    subprocess.run(
        [
            sys.executable,
            "probar_carpeta.py",
            "--modelo",
            modelo,
            "--hilos",
            "8",
            "--salida",
            salida,
        ],
        capture_output=True,
    )
    r = json.loads(Path(salida).read_text(encoding="utf-8"))
    y = [k.startswith("ia/") for k in r]
    acc = [(v >= 0.5) == yy for v, yy in zip(r.values(), y, strict=False)]
    return {"auc": roc_auc_score(y, list(r.values())), "acc": sum(acc) / len(acc)}


a = probar("modelos/parches.pt", "resultados/qa_v3a.json")
b = probar("modelos/parches_v3b.pt", "resultados/qa_v3b.json")
mejor = "v3b" if (b["auc"], b["acc"]) >= (a["auc"], a["acc"]) else "v3a"
if mejor == "v3b":
    shutil.copy("modelos/parches.pt", "modelos/parches_v3a.pt")
    shutil.copy("modelos/parches_v3b.pt", "modelos/parches.pt")
Path("resultados/final.json").write_text(
    json.dumps({"v3a": a, "v3b": b, "elegido": mejor}, indent=1)
)
try:
    avisar.llamar_hasta_contestar("", intentos=40, espera=20)
    avisar.avisar("", False)
except Exception as e:  # noqa: BLE001
    Path("resultados/aviso_error.txt").write_text(str(e), encoding="utf-8")
