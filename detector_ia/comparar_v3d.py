"""Espera a v3d, la compara con v3b y v3c en fotos_prueba y deja la mejor como parches.pt."""

import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

from sklearn.metrics import roc_auc_score

while not Path("modelos/parches_v3d.json").exists():
    time.sleep(20)
res = {}
for n, m in (
    ("v3b", "modelos/parches_v3b_backup.pt"),
    ("v3c", "modelos/parches_v3c.pt"),
    ("v3d", "modelos/parches_v3d.pt"),
):
    s = f"resultados/qa_{n}_2.json"
    subprocess.run([sys.executable, "probar_carpeta.py", "--modelo", m, "--salida", s], check=True)
    r = json.loads(Path(s).read_text())
    y = [k.startswith("ia/") for k in r]
    ok = [(v >= 0.5) == t for v, t in zip(r.values(), y, strict=True)]
    res[n] = {"auc": roc_auc_score(y, list(r.values())), "acc": sum(ok) / len(ok)}
res["elegido"] = max(("v3b", "v3c", "v3d"), key=lambda k: (res[k]["auc"], res[k]["acc"]))
if res["elegido"] == "v3d":
    shutil.copy("modelos/parches_v3d.pt", "modelos/parches.pt")
Path("resultados/final_v3d.json").write_text(json.dumps(res, indent=1))
