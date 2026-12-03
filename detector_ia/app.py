"""Servidor web: GET / (interfaz) y POST /analizar (clasifica la imagen y devuelve Grad-CAM).

Uso:  python app.py   ->  http://localhost:8000
Variables: MODEL_PATH, HOST, PORT, MAX_UPLOAD_MB (ver .env.example).
"""

from __future__ import annotations

import io
import os
import time
from contextlib import asynccontextmanager
from pathlib import Path
from types import SimpleNamespace
from typing import Annotated

import torch
from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from PIL import Image, UnidentifiedImageError
from starlette.exceptions import HTTPException as StarletteHTTPException

import parches
from gradcam import a_data_url, calcular_gradcam, superponer
from modelo import cargar_checkpoint, modo_de, predecir, vista_modelo

BASE = Path(__file__).parent
_POR_DEFECTO = next(
    (BASE / "modelos" / n for n in ("parches.pt", "general.pt") if (BASE / "modelos" / n).exists()),
    BASE / "modelos" / "mobilenet.pt",
)
RUTA_MODELO = Path(os.getenv("MODEL_PATH", _POR_DEFECTO))
MAX_BYTES = int(float(os.getenv("MAX_UPLOAD_MB", "8")) * 1024 * 1024)
TIPOS_PERMITIDOS = {"image/jpeg", "image/png", "image/webp"}
Image.MAX_IMAGE_PIXELS = 50_000_000  # evita "bombas de descompresión"

# Modelo cargado en memoria (los tests lo sustituyen directamente).
estado = SimpleNamespace(modelo=None, clases=None)


@asynccontextmanager
async def ciclo_de_vida(_app: FastAPI):
    if RUTA_MODELO.exists():
        if torch.load(RUTA_MODELO, map_location="cpu", weights_only=False).get("tipo") == "parches":
            estado.modelo, _ = parches.cargar(RUTA_MODELO)
            estado.clases = parches.CLASES
        else:
            estado.modelo, estado.clases = cargar_checkpoint(RUTA_MODELO)
        print(f"Modelo cargado: {RUTA_MODELO} (clases: {estado.clases})")
    else:
        print(f"AVISO: no existe {RUTA_MODELO}. Ejecuta primero entrenar.py")
    yield


app = FastAPI(title="Detector de imágenes IA", lifespan=ciclo_de_vida)


@app.exception_handler(StarletteHTTPException)
async def _error_http(_req: Request, exc: StarletteHTTPException):
    return JSONResponse({"error": exc.detail}, status_code=exc.status_code)


@app.exception_handler(RequestValidationError)
async def _error_validacion(_req: Request, _exc: RequestValidationError):
    return JSONResponse({"error": "Solicitud inválida: falta el campo 'archivo'."}, status_code=400)


@app.get("/")
def interfaz():
    return FileResponse(BASE / "static" / "index.html")


@app.get("/salud")
def salud():
    return {"modelo_cargado": estado.modelo is not None, "clases": estado.clases}


@app.post("/analizar")
def analizar(archivo: Annotated[UploadFile, File()], mapa: bool = True):
    if archivo.content_type not in TIPOS_PERMITIDOS:
        raise HTTPException(400, "Formato no permitido. Usa JPG, PNG o WebP.")
    datos = archivo.file.read(MAX_BYTES + 1)
    if len(datos) > MAX_BYTES:
        raise HTTPException(413, f"La imagen supera {MAX_BYTES // (1024 * 1024)} MB.")
    try:
        imagen = Image.open(io.BytesIO(datos))
        imagen.load()
        imagen = imagen.convert("RGB")
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError):
        raise HTTPException(400, "El archivo no es una imagen válida.") from None

    if estado.modelo is None:
        raise HTTPException(503, "Modelo no cargado. Ejecuta entrenar.py y reinicia el servidor.")

    t0 = time.perf_counter()
    por_parches = isinstance(estado.modelo, torch.nn.Module) and hasattr(estado.modelo, "fc")
    if por_parches:
        r = parches.predecir_imagen(estado.modelo, imagen)
        probabilidades = {"real": r["real"], "ia": r["ia"]}
    else:
        probabilidades = predecir(estado.modelo, estado.clases, imagen)
    clase = max(probabilidades, key=probabilidades.get)
    respuesta = {
        "clase": clase,
        "confianza": probabilidades[clase],
        "probabilidades": probabilidades,
        "gradcam": None,
    }
    if mapa and por_parches:
        respuesta["gradcam"] = a_data_url(parches.mapa_teselas(imagen, r["teselas"]))
        respuesta["teselas"] = r["n"]
    elif mapa:
        cam = calcular_gradcam(estado.modelo, imagen, estado.clases.index(clase))
        respuesta["gradcam"] = a_data_url(
            superponer(vista_modelo(imagen, modo_de(estado.modelo)), cam)
        )
    respuesta["ms"] = round((time.perf_counter() - t0) * 1000)
    return respuesta


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app:app", host=os.getenv("HOST", "127.0.0.1"), port=int(os.getenv("PORT", "8000")))
