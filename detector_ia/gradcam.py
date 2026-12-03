"""Grad-CAM: mapa de calor de las zonas que más influyen en la clase predicha."""

from __future__ import annotations

import base64
import io

import numpy as np
import torch
from PIL import Image
from torch import nn

from modelo import TAM_IMG, capa_objetivo, modo_de, transformacion_evaluacion


def calcular_gradcam(
    modelo: nn.Module, imagen: Image.Image, indice_clase: int | None = None
) -> np.ndarray:
    """Devuelve un mapa 2D normalizado en [0, 1] (resolución de la última capa conv)."""
    modelo.eval()
    guardado: dict[str, torch.Tensor] = {}

    def hook(_modulo, _entrada, salida):
        guardado["activ"] = salida
        salida.register_hook(lambda g: guardado.__setitem__("grad", g))

    manejador = capa_objetivo(modelo).register_forward_hook(hook)
    try:
        x = transformacion_evaluacion(modo_de(modelo))(imagen.convert("RGB")).unsqueeze(0)
        with torch.enable_grad():
            salida = modelo(x)
            idx = int(salida.argmax(1)) if indice_clase is None else indice_clase
            modelo.zero_grad()
            salida[0, idx].backward()
    finally:
        manejador.remove()

    pesos = guardado["grad"].mean(dim=(2, 3), keepdim=True)
    cam = torch.relu((pesos * guardado["activ"]).sum(dim=1))[0].detach()
    maximo = cam.max()
    if maximo > 0:
        cam = cam / maximo
    return cam.numpy()


def _jet(v: np.ndarray) -> np.ndarray:
    r = np.clip(1.5 - np.abs(4 * v - 3), 0, 1)
    g = np.clip(1.5 - np.abs(4 * v - 2), 0, 1)
    b = np.clip(1.5 - np.abs(4 * v - 1), 0, 1)
    return (np.stack([r, g, b], axis=-1) * 255).astype(np.uint8)


def superponer(imagen: Image.Image, cam: np.ndarray, alpha: float = 0.45) -> Image.Image:
    """Mezcla la imagen (redimensionada a TAM_IMG) con el mapa de calor."""
    base = imagen.convert("RGB").resize((TAM_IMG, TAM_IMG))
    cam_img = Image.fromarray((cam * 255).astype(np.uint8)).resize(base.size, Image.BILINEAR)
    calor = Image.fromarray(_jet(np.asarray(cam_img, dtype=np.float32) / 255.0))
    return Image.blend(base, calor, alpha)


def a_data_url(imagen: Image.Image, calidad: int = 85) -> str:
    buf = io.BytesIO()
    imagen.convert("RGB").save(buf, "JPEG", quality=calidad)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode("ascii")
