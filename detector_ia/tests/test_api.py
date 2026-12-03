import pytest
from fastapi.testclient import TestClient

import app as servidor
from modelo import CLASES
from tests.conftest import imagen_bytes


@pytest.fixture
def cliente(modelo_pequeno, monkeypatch):
    monkeypatch.setattr(servidor.estado, "modelo", modelo_pequeno)
    monkeypatch.setattr(servidor.estado, "clases", list(CLASES))
    return TestClient(servidor.app)


@pytest.fixture
def cliente_sin_modelo(monkeypatch):
    monkeypatch.setattr(servidor.estado, "modelo", None)
    monkeypatch.setattr(servidor.estado, "clases", None)
    return TestClient(servidor.app)


def _subir(cliente, contenido, tipo="image/jpeg", **params):
    return cliente.post("/analizar", files={"archivo": ("foto", contenido, tipo)}, params=params)


def test_interfaz_se_sirve(cliente):
    r = cliente.get("/")
    assert r.status_code == 200
    assert "Detector de imágenes" in r.text


def test_salud(cliente):
    assert cliente.get("/salud").json() == {"modelo_cargado": True, "clases": CLASES}


def test_analizar_imagen_valida(cliente):
    r = _subir(cliente, imagen_bytes())
    assert r.status_code == 200
    datos = r.json()
    assert datos["clase"] in CLASES
    assert set(datos["probabilidades"]) == set(CLASES)
    assert sum(datos["probabilidades"].values()) == pytest.approx(1.0, abs=1e-5)
    assert datos["gradcam"].startswith("data:image/jpeg;base64,")


def test_analizar_sin_mapa(cliente):
    datos = _subir(cliente, imagen_bytes(), mapa="false").json()
    assert datos["gradcam"] is None


def test_acepta_png(cliente):
    assert _subir(cliente, imagen_bytes("PNG"), "image/png").status_code == 200


def test_rechaza_formato_no_permitido(cliente):
    r = _subir(cliente, b"hola", "text/plain")
    assert r.status_code == 400
    assert "error" in r.json()


def test_rechaza_archivo_corrupto(cliente):
    assert _subir(cliente, b"no soy una imagen").status_code == 400


def test_rechaza_archivo_demasiado_grande(cliente, monkeypatch):
    monkeypatch.setattr(servidor, "MAX_BYTES", 100)
    assert _subir(cliente, imagen_bytes(tam=(200, 200))).status_code == 413


def test_falta_el_archivo(cliente):
    assert cliente.post("/analizar").status_code == 400


def test_sin_modelo_responde_503(cliente_sin_modelo):
    assert _subir(cliente_sin_modelo, imagen_bytes()).status_code == 503
