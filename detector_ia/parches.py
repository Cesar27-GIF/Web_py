"""Detector por parches a resolución nativa (v3): dataset, modelo, inferencia por teselas."""

from __future__ import annotations

import io
import random
from pathlib import Path

import numpy as np
import torch
from PIL import Image, ImageFilter
from torch import nn
from torch.utils.data import Dataset
from torchvision import models, transforms

PARCHE = 224
LADO_MAX = 1280
MEDIA, STD = [0.485, 0.456, 0.406], [0.229, 0.224, 0.225]
CLASES = ["real", "ia"]
_norm = transforms.Compose([transforms.ToTensor(), transforms.Normalize(MEDIA, STD)])


def jpeg(img: Image.Image, calidad: int) -> Image.Image:
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=calidad)
    buf.seek(0)
    return Image.open(buf).convert("RGB")


def limitar(img: Image.Image) -> Image.Image:
    """Solo reduce si el lado largo supera LADO_MAX; nunca reescala hacia arriba."""
    if max(img.size) > LADO_MAX:
        e = LADO_MAX / max(img.size)
        img = img.resize((round(img.width * e), round(img.height * e)), Image.LANCZOS)
    return img


def asegurar_tam(img: Image.Image) -> Image.Image:
    if min(img.size) < PARCHE:
        e = PARCHE / min(img.size)
        img = img.resize(
            (max(PARCHE, round(img.width * e)), max(PARCHE, round(img.height * e))), Image.BICUBIC
        )
    return img


class Parches(Dataset):
    """Recorte 224x224 a píxeles nativos: aleatorio (entrenamiento) o central (validación)."""

    def __init__(self, items: list[tuple[Path, int]], entrenar: bool, raiz_semilla: int = 0):
        self.items, self.entrenar, self.sem = items, entrenar, raiz_semilla

    def __len__(self) -> int:
        return len(self.items)

    def __getitem__(self, i: int):
        ruta, y = self.items[i]
        rng = random if self.entrenar else random.Random(self.sem + i)
        img = asegurar_tam(limitar(Image.open(ruta).convert("RGB")))
        if self.entrenar:
            if rng.random() < 0.3:  # remuestreo aleatorio, igual para ambas clases
                e = rng.uniform(0.5, 0.95)
                img = img.resize(
                    (max(PARCHE, round(img.width * e)), max(PARCHE, round(img.height * e))),
                    Image.BICUBIC,
                )
            if rng.random() < 0.1:
                img = img.filter(ImageFilter.GaussianBlur(rng.uniform(0.3, 1.2)))
        x0 = rng.randint(0, img.width - PARCHE) if self.entrenar else (img.width - PARCHE) // 2
        y0 = rng.randint(0, img.height - PARCHE) if self.entrenar else (img.height - PARCHE) // 2
        p = img.crop((x0, y0, x0 + PARCHE, y0 + PARCHE))
        if self.entrenar and rng.random() < 0.5:
            p = p.transpose(Image.FLIP_LEFT_RIGHT)
        p = jpeg(
            p, rng.randint(70, 95) if self.entrenar else 90
        )  # mismo formato para todas las clases
        return _norm(p), y


def construir(arq: str = "resnet18", preentrenado: bool = True) -> nn.Module:
    if arq == "resnet18":
        m = models.resnet18(weights=models.ResNet18_Weights.DEFAULT if preentrenado else None)
    elif arq == "resnet34":
        m = models.resnet34(weights=models.ResNet34_Weights.DEFAULT if preentrenado else None)
    elif arq == "resnet50":
        m = models.resnet50(weights=models.ResNet50_Weights.DEFAULT if preentrenado else None)
    else:
        raise ValueError(arq)
    m.fc = nn.Sequential(nn.Dropout(0.3), nn.Linear(m.fc.in_features, 2))
    return m


def guardar(ruta: Path, modelo: nn.Module, arq: str, extra: dict | None = None) -> None:
    torch.save(
        {
            "tipo": "parches",
            "arquitectura": arq,
            "clases": CLASES,
            "estado": modelo.state_dict(),
            **(extra or {}),
        },
        ruta,
    )


def cargar(ruta: Path) -> tuple[nn.Module, dict]:
    ck = torch.load(ruta, map_location="cpu", weights_only=False)
    m = construir(ck["arquitectura"], preentrenado=False)
    m.load_state_dict(ck["estado"])
    return m.eval(), ck


def teselas(
    img: Image.Image, max_teselas: int = 24
) -> tuple[list[Image.Image], list[tuple[int, int]]]:
    """Cuadrícula de parches 224 sin solape sobre la imagen a resolución (casi) nativa."""
    img = asegurar_tam(limitar(img.convert("RGB")))
    w, h = img.size
    nx, ny = max(1, w // PARCHE), max(1, h // PARCHE)
    while nx * ny > max_teselas:  # rejilla dispersa si la imagen es grande
        if nx >= ny:
            nx -= 1
        else:
            ny -= 1
    xs = np.linspace(0, w - PARCHE, nx).round().astype(int)
    ys = np.linspace(0, h - PARCHE, ny).round().astype(int)
    out, pos = [], []
    for y in ys:
        for x in xs:
            out.append(jpeg(img.crop((int(x), int(y), int(x) + PARCHE, int(y) + PARCHE)), 90))
            pos.append((int(x), int(y)))
    return out, pos


@torch.no_grad()
def predecir_imagen(
    modelo: nn.Module, img: Image.Image, max_teselas: int = 24, temperatura: float = 1.0
) -> dict:
    """Probabilidad de IA = media de los logits de todas las teselas."""
    ts, pos = teselas(img, max_teselas)
    logits = modelo(torch.stack([_norm(t) for t in ts])) / temperatura
    por_tesela = torch.softmax(logits, 1)[:, 1]
    medio = logits.mean(0)
    p = torch.softmax(medio, 0)
    return {
        "real": float(p[0]),
        "ia": float(p[1]),
        "teselas": [(x, y, float(v)) for (x, y), v in zip(pos, por_tesela, strict=False)],
        "n": len(ts),
    }


def mapa_teselas(img: Image.Image, teselas: list[tuple[int, int, float]]) -> Image.Image:
    """Superpone sobre la imagen cada tesela coloreada por su probabilidad de IA (verde→rojo)."""
    base = asegurar_tam(limitar(img.convert("RGB")))
    capa = Image.new("RGBA", base.size, (0, 0, 0, 0))
    from PIL import ImageDraw

    d = ImageDraw.Draw(capa)
    for x, y, p in teselas:
        d.rectangle(
            (x, y, x + PARCHE, y + PARCHE),
            fill=(int(255 * p), int(200 * (1 - p)), 60, 110),
            outline=(255, 255, 255, 160),
        )
    out = Image.alpha_composite(base.convert("RGBA"), capa).convert("RGB")
    out.thumbnail((900, 900))
    return out
