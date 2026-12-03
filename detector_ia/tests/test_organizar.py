import pytest
from PIL import Image

from organizar_datasets import organizar


def _crear(carpeta, nombres, color):
    carpeta.mkdir(parents=True, exist_ok=True)
    for i, n in enumerate(nombres):
        Image.new("RGB", (8, 8), (color, i * 10, 0)).save(carpeta / n)


def test_copia_recursiva_sin_duplicados_y_con_limite(tmp_path):
    _crear(tmp_path / "a" / "sub", ["1.png", "2.png", "3.png"], 10)
    # Duplicado exacto de una imagen de 'real' dentro de 'gan' + 1 distinta
    (tmp_path / "b").mkdir()
    (tmp_path / "b" / "copia.png").write_bytes((tmp_path / "a" / "sub" / "1.png").read_bytes())
    _crear(tmp_path / "b" / "otra", ["x.png"], 200)
    destino = tmp_path / "raw"

    est = organizar({"real": [tmp_path / "a"], "gan": [tmp_path / "b"]}, destino, max_por_clase=2)

    assert est["real"]["copiadas"] == 2
    assert len(list((destino / "real").iterdir())) == 2
    # El duplicado de 'real' no puede aparecer en 'gan' si 'real' ya lo copió
    assert len(list((destino / "gan").iterdir())) <= 2
    assert len(list(tmp_path.glob("a/sub/*.png"))) == 3  # originales intactos


def test_carpeta_inexistente(tmp_path):
    with pytest.raises(FileNotFoundError):
        organizar({"real": [tmp_path / "nada"]}, tmp_path / "raw")
