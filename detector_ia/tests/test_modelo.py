import numpy as np
import torch
from PIL import Image

from gradcam import calcular_gradcam, superponer
from modelo import (
    CLASES,
    TAM_IMG,
    cargar_checkpoint,
    construir_modelo,
    guardar_checkpoint,
    predecir,
)


def test_salida_tiene_una_logit_por_clase():
    for arq in ("base", "mobilenet"):
        m = construir_modelo(arq, len(CLASES), preentrenado=False).eval()
        assert m(torch.zeros(1, 3, TAM_IMG, TAM_IMG)).shape == (1, len(CLASES))


def test_predecir_devuelve_distribucion(modelo_pequeno):
    probs = predecir(modelo_pequeno, CLASES, Image.new("RGB", (80, 60), "blue"))
    assert set(probs) == set(CLASES)
    assert abs(sum(probs.values()) - 1) < 1e-5


def test_gradcam_normalizado_y_superposicion(modelo_pequeno):
    img = Image.new("RGB", (100, 100), "green")
    cam = calcular_gradcam(modelo_pequeno, img)
    assert cam.ndim == 2
    assert 0.0 <= cam.min() and cam.max() <= 1.0
    assert superponer(img, cam).size == (TAM_IMG, TAM_IMG)


def test_gradcam_con_mobilenet():
    m = construir_modelo("mobilenet", len(CLASES), preentrenado=False).eval()
    cam = calcular_gradcam(m, Image.fromarray(np.random.randint(0, 255, (96, 96, 3), "uint8")))
    assert cam.ndim == 2


def test_checkpoint_ida_y_vuelta(tmp_path, modelo_pequeno):
    ruta = tmp_path / "m.pt"
    guardar_checkpoint(ruta, modelo_pequeno, "base", CLASES)
    cargado, clases = cargar_checkpoint(ruta)
    assert clases == CLASES
    x = torch.rand(1, 3, TAM_IMG, TAM_IMG)
    assert torch.allclose(modelo_pequeno(x), cargado(x), atol=1e-6)


def test_modo_recorte_conserva_proporcion_y_se_guarda_en_checkpoint(tmp_path):
    from modelo import modo_de, vista_modelo

    ancha = Image.new("RGB", (600, 200), "red")
    assert vista_modelo(ancha, "recorte").size == (TAM_IMG, TAM_IMG)
    modelo = construir_modelo("base", 2, preentrenado=False)
    guardar_checkpoint(tmp_path / "m.pt", modelo, "base", ["ia", "real"], "recorte")
    cargado, clases = cargar_checkpoint(tmp_path / "m.pt")
    assert modo_de(cargado) == "recorte" and clases == ["ia", "real"]
    assert abs(sum(predecir(cargado, clases, ancha).values()) - 1) < 1e-5


def test_checkpoint_v1_sin_preproceso_usa_cuadrado(tmp_path):
    from modelo import modo_de

    modelo = construir_modelo("base", 3, preentrenado=False)
    torch.save(
        {"arquitectura": "base", "clases": CLASES, "estado": modelo.state_dict()},
        tmp_path / "v1.pt",
    )
    cargado, _ = cargar_checkpoint(tmp_path / "v1.pt")
    assert modo_de(cargado) == "cuadrado"
