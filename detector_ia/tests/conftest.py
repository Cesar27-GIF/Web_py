"""Utilidades compartidas por los tests (sin descargas: modelos sin preentrenar)."""

import io

import pytest
from PIL import Image

from modelo import CLASES, construir_modelo


@pytest.fixture
def modelo_pequeno():
    modelo = construir_modelo("base", len(CLASES), preentrenado=False)
    modelo.eval()
    return modelo


def imagen_bytes(formato: str = "JPEG", tam: tuple[int, int] = (64, 64), color="red") -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", tam, color).save(buf, formato)
    return buf.getvalue()
