"""Entrena el clasificador de imágenes (real / GAN / difusión, o real / IA).

mobilenet: fase 1 (solo la cabeza, lr 1e-3) + fase 2 (ajuste fino de los últimos bloques, lr 1e-5).
base:      CNN propia entrenada de cero (línea base de comparación).

Uso:  python entrenar.py --datos data --modelo mobilenet
"""

from __future__ import annotations

import argparse
import copy
import json
import time
from collections import Counter
from pathlib import Path

import torch
from torch import nn
from torch.utils.data import DataLoader
from torchvision.datasets import ImageFolder

from modelo import (
    ARQUITECTURAS,
    MODOS,
    configurar_fase,
    construir_modelo,
    guardar_checkpoint,
    poner_modo,
    transformacion_entrenamiento,
    transformacion_evaluacion,
)


def _epoca(modelo, cargador, criterio, dispositivo, optimizador=None) -> tuple[float, float]:
    entrenando = optimizador is not None
    poner_modo(modelo, entrenando)
    perdida_total = aciertos = n = 0
    with torch.set_grad_enabled(entrenando):
        for x, y in cargador:
            x, y = x.to(dispositivo), y.to(dispositivo)
            salida = modelo(x)
            perdida = criterio(salida, y)
            if entrenando:
                optimizador.zero_grad()
                perdida.backward()
                optimizador.step()
            perdida_total += perdida.item() * len(y)
            aciertos += (salida.argmax(1) == y).sum().item()
            n += len(y)
    return perdida_total / n, aciertos / n


def entrenar(
    datos: Path,
    arquitectura: str = "mobilenet",
    epocas_congelado: int = 5,
    epocas_ajuste: int = 8,
    lote: int = 32,
    salida: Path = Path("modelos"),
    preentrenado: bool = True,
    paciencia: int = 3,
    workers: int = 0,
    preproceso: str = "cuadrado",
    bloques_ajuste: int = 4,
    nombre: str | None = None,
) -> dict:
    """Entrena, guarda `<salida>/<arquitectura>.pt` e `historial_<arquitectura>.json`."""
    dispositivo = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    ds_ent = ImageFolder(datos / "train", transformacion_entrenamiento(preproceso))
    ds_val = ImageFolder(datos / "val", transformacion_evaluacion(preproceso))
    clases = ds_ent.classes
    if ds_val.classes != clases:
        raise ValueError(f"Clases distintas en train {clases} y val {ds_val.classes}")

    cuentas = Counter(ds_ent.targets)
    pesos = torch.tensor(
        [len(ds_ent) / (len(clases) * cuentas[i]) for i in range(len(clases))], dtype=torch.float
    ).to(dispositivo)
    criterio = nn.CrossEntropyLoss(weight=pesos)

    cargador_ent = DataLoader(ds_ent, lote, shuffle=True, num_workers=workers)
    cargador_val = DataLoader(ds_val, lote, num_workers=workers)

    modelo = construir_modelo(arquitectura, len(clases), preentrenado).to(dispositivo)
    if arquitectura == "mobilenet":
        fases = [("congelado", epocas_congelado, 1e-3), ("ajuste", epocas_ajuste, 1e-5)]
    else:
        fases = [("completo", epocas_congelado + epocas_ajuste, 1e-3)]

    historial: list[dict] = []
    mejor_perdida = float("inf")
    mejor_estado = copy.deepcopy(modelo.state_dict())
    for fase, n_epocas, lr in fases:
        params = configurar_fase(modelo, arquitectura, fase, bloques_ajuste)
        optimizador = torch.optim.Adam(params, lr=lr)
        sin_mejora = 0
        for e in range(1, n_epocas + 1):
            t0 = time.perf_counter()
            p_ent, a_ent = _epoca(modelo, cargador_ent, criterio, dispositivo, optimizador)
            p_val, a_val = _epoca(modelo, cargador_val, criterio, dispositivo)
            historial.append(
                {
                    "fase": fase,
                    "epoca": e,
                    "perdida_ent": p_ent,
                    "acc_ent": a_ent,
                    "perdida_val": p_val,
                    "acc_val": a_val,
                    "segundos": round(time.perf_counter() - t0, 1),
                }
            )
            print(
                f"[{fase} {e}/{n_epocas}] ent {p_ent:.4f}/{a_ent:.3f}  "
                f"val {p_val:.4f}/{a_val:.3f}  ({historial[-1]['segundos']}s)"
            )
            if p_val < mejor_perdida:
                mejor_perdida, mejor_estado, sin_mejora = (
                    p_val,
                    copy.deepcopy(modelo.state_dict()),
                    0,
                )
            else:
                sin_mejora += 1
                if sin_mejora >= paciencia:
                    print(f"Early stopping en la fase '{fase}'")
                    break

    modelo.load_state_dict(mejor_estado)
    nombre = nombre or arquitectura
    ruta = salida / f"{nombre}.pt"
    guardar_checkpoint(ruta, modelo.cpu(), arquitectura, clases, preproceso)
    salida.mkdir(parents=True, exist_ok=True)
    (salida / f"historial_{nombre}.json").write_text(
        json.dumps({"clases": clases, "historial": historial}, indent=2), encoding="utf-8"
    )
    print(f"Modelo guardado en {ruta}")
    return {"ruta": str(ruta), "clases": clases, "mejor_perdida_val": mejor_perdida}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--datos", type=Path, default=Path("data"))
    ap.add_argument("--modelo", choices=ARQUITECTURAS, default="mobilenet")
    ap.add_argument("--epocas-congelado", type=int, default=5)
    ap.add_argument("--epocas-ajuste", type=int, default=8)
    ap.add_argument("--lote", type=int, default=32)
    ap.add_argument("--salida", type=Path, default=Path("modelos"))
    ap.add_argument("--sin-preentrenar", action="store_true")
    ap.add_argument("--paciencia", type=int, default=3)
    ap.add_argument("--workers", type=int, default=0)
    ap.add_argument("--preproceso", choices=MODOS, default="cuadrado")
    ap.add_argument("--bloques-ajuste", type=int, default=4)
    ap.add_argument(
        "--nombre", default=None, help="nombre del archivo (por defecto, la arquitectura)"
    )
    a = ap.parse_args()
    entrenar(
        a.datos,
        a.modelo,
        a.epocas_congelado,
        a.epocas_ajuste,
        a.lote,
        a.salida,
        not a.sin_preentrenar,
        a.paciencia,
        a.workers,
        a.preproceso,
        a.bloques_ajuste,
        a.nombre,
    )


if __name__ == "__main__":
    main()
