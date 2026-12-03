import io

import pyarrow as pa
import pyarrow.parquet as pq
from PIL import Image

from descargar_datos import extraer


def _png() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (8, 8), "red").save(buf, "PNG")
    return buf.getvalue()


def test_extraer_separa_por_etiqueta_y_respeta_limite(tmp_path):
    filas = [{"image": {"bytes": _png(), "path": None}, "label": i % 2} for i in range(10)]
    tabla = pa.Table.from_pylist(filas)
    ruta = tmp_path / "x.parquet"
    pq.write_table(tabla, ruta, row_group_size=4)

    conteo = extraer(
        ruta,
        lambda f: {0: "real", 1: "gan"}[f["label"]],
        ["image", "label"],
        tmp_path / "raw",
        max_por_clase=3,
        prefijo="t",
        n_clases=2,
    )

    assert conteo == {"real": 3, "gan": 3}
    assert len(list((tmp_path / "raw" / "gan").glob("*.png"))) == 3
