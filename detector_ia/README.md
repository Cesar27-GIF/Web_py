# Detector de imágenes IA multigenerador

Proyecto académico (UT Puebla). Una CNN clasifica un rostro como **real**, generado por **GAN** o generado por **difusión**, y muestra con **Grad-CAM** en qué zona se fijó. Incluye backend web (FastAPI) e interfaz HTML/JS que funciona también desde el celular.

> Es una herramienta de apoyo: devuelve probabilidades, no certezas. Los detectores generalizan mal a generadores nuevos (ver el escenario OOD en las pruebas).

## Estructura

| Archivo | Qué hace |
|---|---|
| `preparar_datos.py` | Normaliza formato/tamaño (JPEG, 224 px) y divide en train/val/test |
| `modelo.py` | CNN base, MobileNetV2, transformaciones, checkpoints e inferencia |
| `entrenar.py` | Entrenamiento (transfer learning en 2 fases o CNN base) |
| `evaluar.py` | Métricas, matriz de confusión, AUC y robustez (JPEG, desenfoque, baja resolución) |
| `gradcam.py` | Mapa de calor Grad-CAM |
| `app.py` + `static/index.html` | Servidor `POST /analizar` e interfaz |
| `tests/` | Pruebas (API, modelo, flujo completo con datos sintéticos) |

## Instalación

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements-dev.txt
```

## Datos (camino automático, sin cuenta)

```powershell
python descargar_datos.py --ood            # ~1.9 GB en data/_descargas; extrae 3000 imágenes por clase a data/raw y 400+400 a data/ood
python preparar_datos.py                   # data/raw -> data/{train,val,test}
python preparar_datos.py --origen data/ood --destino data/ood_listo --solo-test
```

Fuentes (Hugging Face, públicas): real + GAN = *140k Real and Fake Faces* (FFHQ / StyleGAN); difusión = rostros SDXL (bitmind). El conjunto **OOD** usa generador y fuente de reales no vistos: difusión = FLUX.1-dev, real = CelebA-HQ (no incluye GAN). Revisa la licencia de cada dataset antes de redistribuirlos.

Real y GAN vienen en JPEG (calidad ~95) y difusión en PNG: `preparar_datos.py` comprime antes lo que no es JPEG para que ninguna clase se distinga por el formato.

## Datos (camino manual)

Coloca las imágenes en `data/raw/<clase>/` (3 000–5 000 por clase):

- `real/`: rostros reales (p. ej. parte real de *140k Real and Fake Faces* / FFHQ / CelebA).
- `gan/`: rostros StyleGAN (parte falsa del mismo dataset).
- `difusion/`: rostros de Stable Diffusion (datasets de Kaggle) + los que generes tú.

Si ya descargaste y descomprimiste los datasets en otras carpetas, `organizar_datasets.py` los reúne en `data/raw/` (búsqueda recursiva, sin duplicados exactos, máximo por clase, sin tocar los originales):

```powershell
python organizar_datasets.py --real D:\ffhq D:\mis_selfies --gan D:\stylegan --difusion D:\sd --max-por-clase 4000
```

Aparte, crea `data/ood/<clase>/` con imágenes de generadores **no vistos** y selfies reales de tu celular (ya en JPEG 224 px o déjalas como estén: `evaluar.py` las redimensiona).

```powershell
python preparar_datos.py --origen data/raw --destino data
```

**Evita atajos:** `preparar_datos.py` iguala tamaño, formato y calidad JPEG de todas las clases. Si no, la red puede aprender el formato en lugar del rostro.

## Modelo v3 (por parches nativos, recomendado)

La v2 reducía todo a 224 px y destruía las huellas de píxel; además nunca vio fotos modernas de celular, por lo que marcaba fotos reales como IA. La v3 mira la imagen **a resolución nativa**: se entrena con recortes de 224×224 sin reescalar (ResNet18 preentrenada, JPEG aleatorio para que el formato no delate la clase) y, al analizar, divide la imagen en teselas, las clasifica una a una y promedia los logits. La interfaz muestra un mapa de teselas (rojo = parece IA, verde = parece real).

```powershell
python descargar_datos_v3.py                      # data_v3/: COCO + LSDIR (reales); Nano Banana, Midjourney, GPT (IA); DALL·E 3 y Nano Banana Pro apartadas
python descargar_reales_entrenamiento.py          # ~600 fotos reales variadas de Wikimedia -> fotos_entrenamiento/real
python entrenar_parches.py --epocas 6             # v3 desde ResNet18; carpetas extra: --extra fotos_entrenamiento fotos_usuario
python entrenar_parches.py --init modelos/parches.pt --epocas 3 --pasos-por-epoca 350 --lr 1e-4 --salida modelos/parches_v3b.pt
python evaluar_parches.py                         # fuentes no vistas (por imagen completa)
python probar_carpeta.py                          # fotos_prueba/{real,ia}: acierto por imagen y fallos
```

Las carpetas `fotos_usuario/{real,ia}` y `fotos_entrenamiento/{real,ia}` son opcionales: lo que pongas ahí se suma al entrenamiento (tus fotos de celular y tus imágenes de ChatGPT/Gemini son lo que más ayuda). Mantén `fotos_prueba/` solo para evaluar. La app carga `modelos/parches.pt` si existe.

`avisar.py` manda una llamada/SMS por Twilio (`.env.twilio`, ver `.env.twilio.ejemplo`) para avisar de que terminó un entrenamiento largo.

## Modelo general v2 (real vs IA, cualquier imagen)

El modelo v1 (rostros real/GAN/difusión) falla con imágenes de ChatGPT o Gemini porque solo vio rostros alineados de StyleGAN y SDXL. El modelo v2 se entrena con contenido diverso (personas, animales, escenas) y generadores modernos y antiguos:

```powershell
python descargar_datos_v2.py                # ~6 GB: Tiny-GenImage (ImageNet + ADM, BigGAN, GLIDE, SD1.5, VQDM, Wukong), 1500 imágenes GPT y rostros
python preparar_datos.py --origen data/raw_v2 --destino data_v2 --tam 256 --recorte
python preparar_datos.py --origen data/ood_v2 --destino data/ood_v2_listo --tam 256 --recorte --solo-test
python entrenar.py --datos data_v2 --modelo mobilenet --preproceso recorte --bloques-ajuste 6 --epocas-congelado 3 --epocas-ajuste 8 --nombre general --workers 4
python evaluar.py --modelo modelos/general.pt --datos data_v2/test --salida resultados/general_test --robustez
python evaluar.py --modelo modelos/general.pt --datos data/ood_v2_listo/test --salida resultados/general_ood --robustez
```

Midjourney, FLUX.1-dev y CelebA-HQ se apartan como datos **no vistos**. La app carga `modelos/general.pt` si existe (si no, `mobilenet.pt`); se cambia con `MODEL_PATH`. Resultados con CPU (~55 min de entrenamiento): 78.4 % en prueba y 68.0 % con datos no vistos. Sigue siendo una herramienta de apoyo.

## Entrenar y evaluar (modelo v1, rostros)

```powershell
python entrenar.py --modelo base                 # línea base (CNN propia)
python entrenar.py --modelo mobilenet            # transfer learning (recomendado)
python evaluar.py --modelo modelos/mobilenet.pt --datos data/test
python evaluar.py --modelo modelos/mobilenet.pt --datos data/ood
python evaluar.py --modelo modelos/mobilenet.pt --datos data/test --robustez
```

Salidas: `modelos/*.pt`, `modelos/historial_*.json` (curvas), `resultados/metricas.json`, `resultados/matriz_confusion.png`.
Con GPU (Google Colab gratis) tarda minutos; en CPU usa `--epocas-congelado 3 --epocas-ajuste 3`.

## Ejecutar la app

```powershell
python app.py
```

Abre <http://localhost:8000>.

**Desde el celular** (misma red Wi-Fi):

```powershell
$env:HOST = "0.0.0.0"; python app.py
```

Abre `http://IP-DE-TU-PC:8000` (IP con `ipconfig`) y sube una foto desde la cámara o galería. Puede que Windows pida permitir Python en el firewall. Usa `HOST=0.0.0.0` solo en redes de confianza.

### API

`POST /analizar` (multipart, campo `archivo`; query `mapa=false` omite el Grad-CAM):

```json
{"clase": "gan", "confianza": 0.93,
 "probabilidades": {"difusion": 0.04, "gan": 0.93, "real": 0.03},
 "gradcam": "data:image/jpeg;base64,...", "ms": 120}
```

Errores: `400` (formato o imagen inválida), `413` (demasiado grande), `503` (modelo sin cargar); cuerpo `{"error": "..."}`.

## Pruebas

```powershell
pytest -q
ruff check .
ruff format --check .
```

Los tests no descargan nada (modelos sin preentrenar y datos sintéticos).

### Escenarios sugeridos para el informe

| # | Escenario | Qué demuestra |
|---|---|---|
| 1 | Selfies reales de tu celular | Falsos positivos con datos propios |
| 2 | GAN del dataset | Rendimiento base |
| 3 | Difusión de un generador no visto | **Generalización** |
| 4 | La misma imagen reenviada por WhatsApp | Robustez a recompresión |
| 5 | Recorte, desenfoque, baja resolución | Sensibilidad (`--robustez`) |
| 6 | Imagen que no es un rostro | Comportamiento fuera de dominio |

## Ética

Usa solo imágenes tuyas, de datasets públicos o de personas que den su consentimiento. No uses el detector para acusar a nadie: un resultado es una probabilidad.

## Licencia

Sin licencia (proyecto académico). Añade una si lo publicas.
