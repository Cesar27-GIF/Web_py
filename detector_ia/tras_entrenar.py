"""Espera el fin del entrenamiento v3, evalúa y avisa al teléfono (llamada + SMS)."""

import subprocess
import sys
import time
from pathlib import Path

import avisar

while not Path("modelos/parches.json").exists():
    time.sleep(60)
r = subprocess.run([sys.executable, "-u", "evaluar_parches.py"], capture_output=True, text=True)
Path("resultados/evaluar_parches.log").write_text(r.stdout + r.stderr, encoding="utf-8")
try:
    avisar.llamar_hasta_contestar("", intentos=40, espera=60)
    avisar.avisar("", False)
except Exception as e:  # noqa: BLE001
    Path("resultados/aviso_error.txt").write_text(str(e), encoding="utf-8")
