"""Exporta modelos/parches.pt a ONNX (para correr el detector en el navegador). Uso: python exportar_onnx.py [salida.onnx]"""

import sys

import numpy as np
import onnxruntime as ort
import torch

from parches import cargar

salida = sys.argv[1] if len(sys.argv) > 1 else "modelos/parches.onnx"
m, _ = cargar("modelos/parches.pt")
m.eval()
x = torch.randn(3, 3, 224, 224)
torch.onnx.export(
    m,
    x,
    salida,
    input_names=["x"],
    output_names=["logits"],
    dynamic_axes={"x": {0: "n"}, "logits": {0: "n"}},
    opset_version=17,
    dynamo=False,
)
y = ort.InferenceSession(salida).run(None, {"x": x.numpy()})[0]
assert np.allclose(y, m(x).detach().numpy(), atol=1e-3), "ONNX no coincide con PyTorch"
print("OK", salida)
