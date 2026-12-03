"""Prueba de humo del flujo completo con datos sintéticos: preparar -> entrenar -> evaluar."""

import json

import numpy as np
import pytest
from PIL import Image

from entrenar import entrenar
from evaluar import evaluar
from modelo import CLASES
from preparar_datos import preparar


@pytest.fixture
def datos_crudos(tmp_path):
    rng = np.random.default_rng(0)
    base_color = {"real": 40, "gan": 128, "difusion": 220}
    for clase in CLASES:
        carpeta = tmp_path / "raw" / clase
        carpeta.mkdir(parents=True)
        for i in range(10):
            pix = np.clip(rng.normal(base_color[clase], 20, (48, 48, 3)), 0, 255).astype("uint8")
            Image.fromarray(pix).save(carpeta / f"{i}.png")
    return tmp_path / "raw"


def test_preparar_divide_y_normaliza(datos_crudos, tmp_path):
    destino = tmp_path / "data"
    conteo = preparar(datos_crudos, destino, tam=64)
    assert conteo["real"] == {"train": 7, "val": 1, "test": 2}
    archivo = next((destino / "train" / "real").iterdir())
    assert archivo.suffix == ".jpg"
    assert Image.open(archivo).size == (64, 64)


def test_preparar_rechaza_proporciones_invalidas(datos_crudos, tmp_path):
    with pytest.raises(ValueError):
        preparar(datos_crudos, tmp_path / "d", proporciones=(0.5, 0.5, 0.5))


@pytest.mark.parametrize("arquitectura", ["base", "mobilenet"])
def test_entrenar_y_evaluar(datos_crudos, tmp_path, arquitectura):
    datos = tmp_path / "data"
    preparar(datos_crudos, datos)
    res = entrenar(
        datos,
        arquitectura,
        epocas_congelado=1,
        epocas_ajuste=1,
        lote=8,
        salida=tmp_path / "modelos",
        preentrenado=False,
    )
    assert (tmp_path / "modelos" / f"{arquitectura}.pt").exists()
    assert (tmp_path / "modelos" / f"historial_{arquitectura}.json").exists()
    assert sorted(res["clases"]) == sorted(CLASES)

    metricas = evaluar(
        tmp_path / "modelos" / f"{arquitectura}.pt", datos / "test", tmp_path / "res", robustez=True
    )
    assert set(metricas["escenarios"]) >= {"ninguna", "jpeg_q50", "desenfoque"}
    assert (tmp_path / "res" / "matriz_confusion.png").exists()
    assert json.loads((tmp_path / "res" / "metricas.json").read_text())["clases"]
