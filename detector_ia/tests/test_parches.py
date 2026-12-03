"""Detector por parches (v3): teselado, inferencia, checkpoint y endpoint (sin descargas)."""

import pytest
from fastapi.testclient import TestClient
from PIL import Image

import app as app_mod
import parches
from tests.conftest import imagen_bytes


@pytest.fixture(scope="module")
def modelo():
    return parches.construir("resnet18", preentrenado=False).eval()


def test_teselas_cubren_imagen_grande_sin_pasarse():
    ts, pos = parches.teselas(Image.new("RGB", (2000, 1500)), max_teselas=24)
    assert 1 < len(ts) <= 24
    assert all(t.size == (parches.PARCHE,) * 2 for t in ts)


def test_imagen_pequena_se_amplia_a_un_parche():
    ts, _ = parches.teselas(Image.new("RGB", (100, 80)))
    assert len(ts) == 1


def test_predecir_devuelve_probabilidades(modelo):
    r = parches.predecir_imagen(modelo, Image.new("RGB", (500, 400), "gray"))
    assert r["real"] + r["ia"] == pytest.approx(1.0)
    assert len(r["teselas"]) == r["n"]


def test_checkpoint_ida_y_vuelta(modelo, tmp_path):
    ruta = tmp_path / "p.pt"
    parches.guardar(ruta, modelo, "resnet18")
    m2, ck = parches.cargar(ruta)
    assert ck["tipo"] == "parches" and ck["clases"] == parches.CLASES
    img = Image.new("RGB", (300, 300), "blue")
    assert parches.predecir_imagen(m2, img)["ia"] == pytest.approx(
        parches.predecir_imagen(modelo, img)["ia"], abs=1e-5
    )


def test_mapa_teselas_mantiene_proporcion():
    img = Image.new("RGB", (1000, 500))
    assert parches.mapa_teselas(img, [(0, 0, 0.9)]).size == (900, 450)


def test_endpoint_usa_el_modelo_por_parches(modelo):
    app_mod.estado.modelo, app_mod.estado.clases = modelo, parches.CLASES
    with TestClient(app_mod.app) as c:  # el ciclo de vida puede recargar un modelo real
        app_mod.estado.modelo, app_mod.estado.clases = modelo, parches.CLASES
        r = c.post(
            "/analizar", files={"archivo": ("a.jpg", imagen_bytes(tam=(400, 300)), "image/jpeg")}
        )
    assert r.status_code == 200
    d = r.json()
    assert set(d["probabilidades"]) == {"real", "ia"} and d["gradcam"].startswith("data:image")
