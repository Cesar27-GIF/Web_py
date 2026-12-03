"""Modelos, transformaciones e inferencia compartidos por entrenar, evaluar, gradcam y app."""

from __future__ import annotations

import io
import random
from pathlib import Path

import torch
from PIL import Image
from torch import nn
from torchvision import models, transforms

CLASES = ["real", "gan", "difusion"]
TAM_IMG = 224
MEDIA = [0.485, 0.456, 0.406]
STD = [0.229, 0.224, 0.225]
ARQUITECTURAS = ("mobilenet", "base")
# "cuadrado": reescala a 224x224 (v1, rostros alineados). "recorte": conserva la proporción
# (lado corto a 224 + recorte central), para fotos de cualquier forma (v2).
MODOS = ("cuadrado", "recorte")


class CompresionJPEG:
    """Recompresión JPEG aleatoria: simula WhatsApp, capturas y redes sociales."""

    def __init__(self, p: float = 0.5, calidad: tuple[int, int] = (50, 95)):
        self.p = p
        self.calidad = calidad

    def __call__(self, img: Image.Image) -> Image.Image:
        if random.random() > self.p:
            return img
        buf = io.BytesIO()
        img.convert("RGB").save(buf, "JPEG", quality=random.randint(*self.calidad))
        buf.seek(0)
        return Image.open(buf).convert("RGB")


def transformacion_entrenamiento(modo: str = "cuadrado") -> transforms.Compose:
    if modo == "recorte":
        return transforms.Compose(
            [
                transforms.RandomResizedCrop(TAM_IMG, scale=(0.5, 1.0), ratio=(0.8, 1.25)),
                transforms.RandomHorizontalFlip(),
                transforms.RandomApply([transforms.GaussianBlur(5, (0.1, 1.5))], p=0.3),
                CompresionJPEG(p=0.5, calidad=(40, 95)),
                transforms.ToTensor(),
                transforms.Normalize(MEDIA, STD),
            ]
        )
    return transforms.Compose(
        [
            transforms.Resize((TAM_IMG, TAM_IMG)),
            transforms.RandomHorizontalFlip(),
            transforms.RandomApply([transforms.GaussianBlur(5, (0.1, 1.5))], p=0.3),
            CompresionJPEG(),
            transforms.ToTensor(),
            transforms.Normalize(MEDIA, STD),
        ]
    )


def _tamano(modo: str) -> list:
    if modo == "recorte":
        return [transforms.Resize(TAM_IMG), transforms.CenterCrop(TAM_IMG)]
    return [transforms.Resize((TAM_IMG, TAM_IMG))]


def vista_modelo(imagen: Image.Image, modo: str = "cuadrado") -> Image.Image:
    """La imagen de 224x224 que realmente ve el modelo (útil para superponer Grad-CAM)."""
    return transforms.Compose(_tamano(modo))(imagen.convert("RGB"))


def modo_de(modelo: nn.Module) -> str:
    return getattr(modelo, "preproceso", "cuadrado")


def transformacion_evaluacion(modo: str = "cuadrado") -> transforms.Compose:
    return transforms.Compose(
        [
            *_tamano(modo),
            transforms.ToTensor(),
            transforms.Normalize(MEDIA, STD),
        ]
    )


class CNNBase(nn.Module):
    """CNN pequeña propia (línea base para comparar contra transfer learning)."""

    def __init__(self, n_clases: int):
        super().__init__()

        def bloque(i: int, o: int) -> nn.Sequential:
            return nn.Sequential(
                nn.Conv2d(i, o, 3, padding=1), nn.BatchNorm2d(o), nn.ReLU(), nn.MaxPool2d(2)
            )

        self.features = nn.Sequential(
            bloque(3, 32), bloque(32, 64), bloque(64, 128), bloque(128, 128)
        )
        self.clasificador = nn.Sequential(
            nn.AdaptiveAvgPool2d(1), nn.Flatten(), nn.Dropout(0.3), nn.Linear(128, n_clases)
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.clasificador(self.features(x))


def construir_modelo(arquitectura: str, n_clases: int, preentrenado: bool = True) -> nn.Module:
    if arquitectura == "base":
        return CNNBase(n_clases)
    if arquitectura == "mobilenet":
        pesos = models.MobileNet_V2_Weights.DEFAULT if preentrenado else None
        m = models.mobilenet_v2(weights=pesos)
        m.classifier[1] = nn.Linear(m.last_channel, n_clases)
        return m
    raise ValueError(f"Arquitectura desconocida: {arquitectura}")


def configurar_fase(
    modelo: nn.Module, arquitectura: str, fase: str, bloques_ajuste: int = 4
) -> list[nn.Parameter]:
    """Congela/descongela capas según la fase y devuelve los parámetros entrenables.

    mobilenet: 'congelado' (solo la cabeza) y 'ajuste' (últimos `bloques_ajuste` bloques + cabeza).
    base: siempre todo entrenable.
    """
    for p in modelo.parameters():
        p.requires_grad = True
    if arquitectura == "mobilenet":
        for p in modelo.features.parameters():
            p.requires_grad = False
        if fase == "ajuste":
            for p in modelo.features[-bloques_ajuste:].parameters():
                p.requires_grad = True
    return [p for p in modelo.parameters() if p.requires_grad]


def poner_modo(modelo: nn.Module, entrenando: bool) -> None:
    """train()/eval() dejando en eval las BatchNorm congeladas (no deriva su estadística)."""
    modelo.train(entrenando)
    if entrenando:
        for m in modelo.modules():
            if isinstance(m, nn.BatchNorm2d) and not any(p.requires_grad for p in m.parameters()):
                m.eval()


def capa_objetivo(modelo: nn.Module) -> nn.Module:
    """Última capa convolucional (para Grad-CAM)."""
    return modelo.features[-1]


def guardar_checkpoint(
    ruta: Path,
    modelo: nn.Module,
    arquitectura: str,
    clases: list[str],
    preproceso: str = "cuadrado",
) -> None:
    Path(ruta).parent.mkdir(parents=True, exist_ok=True)
    torch.save(
        {
            "arquitectura": arquitectura,
            "clases": clases,
            "preproceso": preproceso,
            "estado": modelo.state_dict(),
        },
        ruta,
    )


def cargar_checkpoint(ruta: Path | str) -> tuple[nn.Module, list[str]]:
    ck = torch.load(ruta, map_location="cpu", weights_only=True)
    modelo = construir_modelo(ck["arquitectura"], len(ck["clases"]), preentrenado=False)
    modelo.load_state_dict(ck["estado"])
    modelo.eval()
    modelo.preproceso = ck.get("preproceso", "cuadrado")  # checkpoints v1 no lo guardan
    return modelo, list(ck["clases"])


@torch.no_grad()
def predecir(modelo: nn.Module, clases: list[str], imagen: Image.Image) -> dict[str, float]:
    modelo.eval()
    x = transformacion_evaluacion(modo_de(modelo))(imagen.convert("RGB")).unsqueeze(0)
    probs = torch.softmax(modelo(x), dim=1)[0].tolist()
    return dict(zip(clases, probs, strict=True))
