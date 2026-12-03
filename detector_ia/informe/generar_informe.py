"""Genera el informe técnico (Word) del modelo general (real vs IA) con los resultados reales.

Uso (desde la raíz del proyecto):
  python informe/figuras.py        # figuras de la etapa 1 (rostros)
  python informe/figuras_v2.py     # figuras y métricas por fuente de la etapa 2 (modelo general)
  python informe/generar_informe.py
Salida: informe/Informe_Detector_Imagenes_IA.docx
El informe de la etapa 1 (solo rostros) sigue disponible con informe/generar_informe_v1.py.
"""

from __future__ import annotations

import sys
from pathlib import Path

from docx.shared import Pt

sys.path.insert(0, str(Path(__file__).resolve().parent))
from generar_informe_v1 import FIG, RAIZ, RES, Informe, cargar, pct  # noqa: E402

SALIDA = RAIZ / "informe" / "Informe_Detector_Imagenes_IA.docx"
PERT = {
    "ninguna": "Sin cambio",
    "jpeg_q50": "JPEG calidad 50",
    "jpeg_q20": "JPEG calidad 20",
    "desenfoque": "Desenfoque gaussiano (radio 2)",
    "baja_resolucion": "Reducción a 64×64 y reescalado",
}
NOMBRE = {"ia": "IA", "real": "Real"}


def portada(inf: Informe) -> None:
    from docx.enum.text import WD_ALIGN_PARAGRAPH

    for texto, tam, neg in (
        ("UNIVERSIDAD TECNOLÓGICA DE PUEBLA", 16, True),
        (
            "Licenciatura en Ingeniería en Tecnologías de la Información e Innovación Digital",
            11,
            False,
        ),
        ("", 11, False),
        ("INFORME TÉCNICO", 22, True),
        ("Detector de imágenes generadas por IA", 18, True),
        ("Clasificación real / IA con redes neuronales convolucionales (MobileNetV2)", 12, False),
        ("Implementación con PyTorch, Grad-CAM y una aplicación web en Python", 11, False),
        ("", 11, False),
        ("ELABORADO POR", 11, True),
        ("Cesar Hessiel Arevalo Sanchez", 13, False),
        ("Séptimo «C»", 11, False),
        ("3 de diciembre de 2026", 11, False),
    ):
        p = inf.doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = p.add_run(texto)
        r.bold = neg
        r.font.size = Pt(tam)
        p.paragraph_format.space_after = Pt(10)
    inf.doc.add_page_break()


def main() -> None:
    g_test = cargar(RES / "general_test" / "metricas.json")
    g_ood = cargar(RES / "general_ood" / "metricas.json")
    g_hist = cargar(RAIZ / "modelos" / "historial_general.json")
    fuentes = cargar(RES / "general_fuentes.json")
    v1_test = cargar(RES / "mobilenet_test" / "metricas.json")
    v1_ood = cargar(RES / "mobilenet_ood" / "metricas.json")
    b_test = cargar(RES / "base_test" / "metricas.json")
    b_ood = cargar(RES / "base_ood" / "metricas.json")
    if not all((g_test, g_ood, g_hist, fuentes, v1_test, v1_ood)):
        raise SystemExit("Faltan resultados: ejecuta entrenar/evaluar y informe/figuras_v2.py.")

    gt = g_test["escenarios"]["ninguna"]
    go = g_ood["escenarios"]["ninguna"]
    h = g_hist["historial"]
    seg = sum(e["segundos"] for e in h)
    v1t = v1_test["escenarios"]["ninguna"]
    v1o = v1_ood["escenarios"]["ninguna"]
    cl = g_test["clases"]  # ['ia', 'real']
    i_ia, i_re = cl.index("ia"), cl.index("real")
    cm = gt["matriz_confusion"]
    pf = fuentes["por_fuente"]
    us = fuentes["usuario"]

    inf = Informe()
    portada(inf)

    # 1 ------------------------------------------------------------------------------------
    inf.titulo("1. Descripción del problema")
    inf.parrafo(
        "Los generadores de imágenes basados en redes generativas adversarias (GAN) y en modelos de "
        "difusión producen fotografías sintéticas que una persona común ya no distingue de una real. "
        "Se usan para suplantar identidades, crear perfiles falsos, facilitar estafas y apoyar "
        "campañas de desinformación. Quien recibe una imagen por una red social o un chat rara vez "
        "tiene una herramienta sencilla para estimar si es auténtica."
    )
    inf.parrafo(
        "El proyecto se desarrolló en dos etapas. En la etapa 1 se entrenó un clasificador de "
        "rostros en tres clases (real, GAN, difusión). Al probarlo con imágenes recién generadas con "
        "ChatGPT y Gemini (personas, un perro y escenas completas), el modelo las clasificó como "
        "reales: solo había visto rostros alineados de StyleGAN y de un generador de difusión. En la "
        "etapa 2 el problema se redefinió como una clasificación binaria, real o generada por IA, "
        "para cualquier fotografía, con datos más diversos y generadores de distintas épocas. El "
        "informe responde cinco preguntas:"
    )
    inf.lista(
        [
            "¿Puede una red neuronal convolucional distinguir fotografías reales de imágenes generadas por IA?",
            "¿Qué rendimiento mantiene con generadores y fuentes que no vio al entrenar?",
            "¿En qué zonas de la imagen se apoya para decidir (Grad-CAM)?",
            "¿Qué tan frágil es ante compresión, desenfoque y baja resolución?",
            "¿Qué ocurre al llevarlo a imágenes del mundo real, como las de ChatGPT y Gemini?",
        ],
        numerada=True,
    )
    inf.titulo("1.1 Justificación", 2)
    inf.lista(
        [
            "Impacto social.|| La desinformación y el fraude con imágenes sintéticas afectan a "
            "personas, comercios e instituciones; una herramienta de apoyo accesible reduce la "
            "dependencia de peritos o servicios de pago.",
            "Pertinencia técnica.|| Es un problema de visión por computadora de actualidad en el que "
            "el aprendizaje profundo es la técnica natural, y permite aplicar transferencia de "
            "aprendizaje, interpretabilidad (Grad-CAM) y evaluación de robustez y generalización.",
            "Viabilidad.|| Se resuelve solo con software, una PC sin GPU y datasets públicos; la "
            "interfaz web funciona también desde el celular, sin hardware adicional.",
            "Valor formativo.|| La primera etapa fracasó en el mundo real y la segunda corrige las "
            "causas: obliga a evaluar con datos nuevos y a reportar las limitaciones con honestidad.",
        ]
    )
    inf.parrafo(
        "Alcance: el sistema entrega una probabilidad como herramienta de apoyo; no es una prueba "
        "forense ni debe usarse para acusar a nadie."
    )

    # 2 ------------------------------------------------------------------------------------
    inf.titulo("2. Metodología")
    inf.titulo("2.1 Etapa 1: rostros en tres clases (resumen)", 2)
    inf.parrafo(
        "Datos: 3 000 rostros por clase de datasets públicos de Hugging Face (reales de FFHQ, GAN de "
        "StyleGAN, difusión de Stable Diffusion XL), divididos en 70/15/15 %. Modelo: MobileNetV2 "
        "preentrenada en ImageNet y, como línea base, una CNN propia de cuatro bloques entrenada desde "
        "cero. El conjunto de datos no vistos usó FLUX.1-dev (difusión) y CelebA-HQ (real). Los "
        "detalles están en el informe de la etapa 1."
    )
    inf.titulo("2.2 Etapa 2: datos para real vs IA", 2)
    inf.parrafo(
        "Se reunieron 8 571 imágenes de datasets públicos, con contenido diverso (personas, animales, "
        "escenas) y generadores de distintas épocas. Todas se llevaron a 256×256 (lado corto a 256 y "
        "recorte central, conservando la proporción)."
    )
    inf.tabla(
        "Composición del conjunto de entrenamiento, validación y prueba.",
        ["Clase", "Fuente", "Imágenes"],
        [
            ["Real", "ImageNet (Tiny-GenImage)", "3 000"],
            ["Real", "Rostros FFHQ", "1 000"],
            ["IA", "Colección de imágenes generadas con GPT (estilo fotográfico)", "1 500"],
            [
                "IA",
                "ADM, BigGAN, GLIDE, Stable Diffusion 1.5, VQDM, Wukong (Tiny-GenImage)",
                "2 571",
            ],
            ["IA", "Rostros StyleGAN y SDXL", "500"],
        ],
    )
    inf.parrafo(
        "División con semilla fija: real 2 800 / 600 / 600 e IA 3 199 / 686 / 686 imágenes para "
        "entrenamiento, validación y prueba. Aparte se apartaron tres fuentes que el modelo nunca ve "
        "al entrenar: Midjourney (429 imágenes IA), FLUX.1-dev (400 IA) y CelebA-HQ (400 reales)."
    )
    inf.parrafo(
        "Prevención de atajos. Los reales de ImageNet son JPEG y las imágenes generadas suelen ser PNG; "
        "un modelo podría aprender el formato en vez de la imagen. Por eso todas las imágenes se "
        "reescalan a 256×256, las que no son JPEG se comprimen antes con calidad 95 y todas se guardan "
        "como JPEG calidad 90. Durante el entrenamiento se añade recorte aleatorio, volteo, desenfoque "
        "y recompresión JPEG de calidad 40–95. El mismo tratamiento se aplicó a los datos no vistos."
    )
    inf.titulo("2.3 Modelo y entrenamiento", 2)
    inf.tabla(
        "Configuración del entrenamiento del modelo general.",
        ["Parámetro", "Valor"],
        [
            ["Modelo", "MobileNetV2 preentrenada en ImageNet, 2 salidas (IA y real)"],
            ["Entrada", "Lado corto a 224 + recorte central de 224×224 (conserva la proporción)"],
            ["Fase 1 (3 épocas)", "Base congelada, solo la cabeza; Adam, lr = 1e-3"],
            ["Fase 2 (8 épocas)", "Ajuste fino de los últimos 6 bloques; Adam, lr = 1e-5"],
            ["Pérdida", "Entropía cruzada con pesos de clase"],
            [
                "Aumento de datos",
                "Recorte aleatorio (50–100 %), volteo, desenfoque, JPEG calidad 40–95",
            ],
            ["Lote / selección", "32 / checkpoint con menor pérdida de validación"],
            ["Hardware", f"CPU de 12 núcleos, sin GPU; {seg / 60:.0f} minutos en total"],
        ],
    )
    inf.titulo("2.4 Software", 2)
    inf.lista(
        [
            "Backend.|| FastAPI con POST /analizar: valida el archivo y devuelve la clase, las "
            "probabilidades, el mapa Grad-CAM y el tiempo en ms (errores 400, 413 y 503).",
            "Interfaz.|| HTML, CSS y JavaScript sin dependencias externas: carga o arrastre de "
            "imagen (en el celular permite tomar la foto), barras de probabilidad, mapa de calor "
            "conmutable e historial.",
            "Evaluación.|| evaluar.py calcula métricas por clase, matriz de confusión, AUC y "
            "robustez ante perturbaciones.",
            "Calidad.|| 24 pruebas automáticas (API, modelo, Grad-CAM, descarga de datos y flujo "
            "completo con datos sintéticos) y lint con ruff.",
        ]
    )

    # 3 ------------------------------------------------------------------------------------
    inf.titulo("3. Resultados de ejecución")
    inf.titulo("3.1 Etapa 1 (rostros) y su fallo en el mundo real", 2)
    filas = [
        ["MobileNetV2 (3 clases)", pct(v1t["exactitud"]), pct(v1o["exactitud"])],
    ]
    if b_test and b_ood:
        filas.append(
            [
                "CNN base (3 clases)",
                pct(b_test["escenarios"]["ninguna"]["exactitud"]),
                pct(b_ood["escenarios"]["ninguna"]["exactitud"]),
            ]
        )
    inf.tabla(
        "Resultados de la etapa 1 (rostros en tres clases).",
        ["Modelo", "Exactitud en prueba", "Exactitud con datos no vistos"],
        filas,
    )
    inf.parrafo(
        "Con datos del mismo origen el modelo de la etapa 1 parecía bueno, pero cayó con datos no "
        "vistos y falló por completo con imágenes de ChatGPT y Gemini: las cuatro imágenes de la "
        "prueba del usuario (una persona, un perro y dos escenas con persona y perro) se clasificaron "
        "como reales, con confianzas de 42.9 %, 67.7 %, 58.9 % y 64.4 %."
    )
    inf.titulo("3.2 Entrenamiento del modelo general", 2)
    inf.parrafo(
        f"El modelo alcanzó {pct(h[-1]['acc_val'])} de exactitud en validación (pérdida "
        f"{h[-1]['perdida_val']:.3f}) tras {len(h)} épocas, sin parada anticipada y con la validación "
        "todavía en ascenso."
    )
    inf.figura(
        FIG / "curvas_general.png",
        "Pérdida y exactitud por época. La línea punteada separa la fase 1 de la fase 2.",
    )
    inf.titulo("3.3 Conjunto de prueba (mismo origen)", 2)
    filas = [
        [
            NOMBRE[c],
            f"{gt['por_clase'][c]['precision']:.3f}",
            f"{gt['por_clase'][c]['recall']:.3f}",
            f"{gt['por_clase'][c]['f1-score']:.3f}",
        ]
        for c in ("ia", "real")
    ]
    inf.tabla(
        f"Métricas por clase en prueba (exactitud global {pct(gt['exactitud'])}, AUC "
        f"{gt['auc_ovr']:.3f}).",
        ["Clase", "Precisión", "Recall", "F1"],
        filas,
    )
    inf.figura(
        RES / "general_test" / "matriz_confusion.png",
        "Matriz de confusión en el conjunto de prueba.",
        3.4,
    )
    inf.titulo("3.4 Fuentes no vistas", 2)
    filas = [[n, str(d["n"]), str(d["aciertos"]), pct(d["recall"])] for n, d in pf.items()]
    inf.tabla(
        f"Aciertos con fuentes que el modelo nunca vio (exactitud conjunta {pct(go['exactitud'])}, "
        f"AUC {go['auc_ovr']:.2f}).",
        ["Fuente", "Imágenes", "Aciertos", "Recall"],
        filas,
    )
    inf.titulo("3.5 Robustez", 2)
    filas = [
        [
            PERT[p],
            pct(g_test["escenarios"][p]["exactitud"]),
            pct(g_ood["escenarios"][p]["exactitud"]),
            f"{g_test['escenarios'][p]['auc_ovr']:.2f}",
            f"{g_ood['escenarios'][p]['auc_ovr']:.2f}",
        ]
        for p in PERT
    ]
    inf.tabla(
        "Exactitud y AUC bajo perturbaciones aplicadas solo al evaluar.",
        ["Perturbación", "Exactitud prueba", "Exactitud no vistos", "AUC prueba", "AUC no vistos"],
        filas,
    )
    inf.figura(
        FIG / "robustez_general.png",
        "Exactitud bajo perturbaciones (la línea punteada es el azar en el caso de dos clases: 50 %).",
    )
    inf.titulo("3.6 Mapas de calor (Grad-CAM)", 2)
    inf.figura(
        FIG / "gradcam_general.png",
        "Imagen (arriba) y Grad-CAM de la clase predicha (abajo). Rojo = mayor influencia. Las dos "
        "últimas son recortes de capturas de pantalla del usuario.",
        6.5,
    )
    inf.titulo("3.7 Prueba con imágenes de ChatGPT y Gemini", 2)
    inf.tabla(
        "Predicción sobre recortes de las capturas del usuario (ambas imágenes son generadas por IA).",
        ["Imagen", "Etapa 1 (rostros)", "Etapa 2 (modelo general)"],
        [
            [
                "ChatGPT, retrato de una mujer",
                "Real (42.9 %)",
                f"IA ({pct(us['chatgpt_persona.png']['ia'])})",
            ],
            [
                "Gemini, mujer con un perro",
                "Real (58.9 % y 64.4 %, dos versiones)",
                f"IA ({pct(us['gemini_persona_perro.png']['ia'])})",
            ],
        ],
    )
    inf.parrafo(
        "Las cifras de la etapa 1 son las de la captura de la aplicación del usuario, con la imagen "
        "original. Los recortes usados en la etapa 2 provienen de capturas de pantalla del teléfono "
        "(baja resolución, con compresión) a las que se les retiró la interfaz; la prueba con las "
        "imágenes originales y con la foto del perro quedó pendiente."
    )

    inf.titulo("3.8 Comparación entre etapas", 2)
    inf.tabla(
        "Etapa 1 (rostros, 3 clases) frente a etapa 2 (modelo general, 2 clases).",
        ["Medida", "Etapa 1", "Etapa 2"],
        [
            [
                "Exactitud en prueba (no comparable: problemas distintos)",
                pct(v1t["exactitud"]),
                pct(gt["exactitud"]),
            ],
            ["Exactitud con datos no vistos", pct(v1o["exactitud"]), pct(go["exactitud"])],
            [
                "Recall de FLUX.1-dev (IA)",
                pct(v1o["por_clase"]["difusion"]["recall"]),
                pct(pf["FLUX.1-dev (IA)"]["recall"]),
            ],
            [
                "Recall de CelebA-HQ (real)",
                pct(v1o["por_clase"]["real"]["recall"]),
                pct(pf["CelebA-HQ (real)"]["recall"]),
            ],
            [
                "Desenfoque, exactitud con datos no vistos",
                pct(v1_ood["escenarios"]["desenfoque"]["exactitud"]),
                pct(g_ood["escenarios"]["desenfoque"]["exactitud"]),
            ],
            ["Imágenes de ChatGPT y Gemini", "Real (error)", "IA (acierto, 2 de 2)"],
        ],
    )

    # 4 ------------------------------------------------------------------------------------
    inf.titulo("4. Interpretación de los resultados")
    inf.lista(
        [
            "El fallo de la etapa 1 fue de cobertura de datos, no de entrenamiento.|| El modelo "
            "rendía bien dentro de su dominio (rostros alineados de dos generadores) y nada más. "
            "Las imágenes de ChatGPT y Gemini quedan fuera de ese dominio: son escenas completas, "
            "con animales y generadores distintos.",
            "En prueba, el modelo general acierta menos que el de rostros "
            f"({pct(gt['exactitud'])}).|| No es un retroceso: el problema es más difícil (contenido "
            "y generadores diversos). Los errores se reparten entre ambas clases, con algo más de IA que pasa por real: "
            f"{cm[i_ia][i_re]} imágenes IA pasaron por reales y {cm[i_re][i_ia]} reales se marcaron como IA.",
            "Con fuentes no vistas generaliza mejor que el modelo anterior.|| "
            f"La exactitud pasa de {pct(v1o['exactitud'])} a {pct(go['exactitud'])}. El recall con "
            f"FLUX.1-dev sube de {pct(v1o['por_clase']['difusion']['recall'])} a "
            f"{pct(pf['FLUX.1-dev (IA)']['recall'])}. Aun así, casi la mitad de las imágenes FLUX "
            "sigue pasando por real: la generalización mejora, pero no está resuelta.",
            "Por generador, el rendimiento es desigual.|| "
            f"Midjourney se detecta mejor ({pct(pf['Midjourney (IA)']['recall'])}) que FLUX.1-dev "
            f"({pct(pf['FLUX.1-dev (IA)']['recall'])}). Es plausible que Midjourney se parezca más a "
            "los generadores de GenImage usados para entrenar y que FLUX, un modelo posterior, "
            "deje huellas distintas; con estos datos es una hipótesis.",
            "La compresión se tolera; el desenfoque y la baja resolución degradan.|| "
            f"JPEG calidad 50 no cambia la exactitud ({pct(g_test['escenarios']['jpeg_q50']['exactitud'])}) "
            "porque el entrenamiento incluyó recompresión JPEG. El desenfoque "
            f"({pct(g_test['escenarios']['desenfoque']['exactitud'])}) y la reducción a 64×64 "
            f"({pct(g_test['escenarios']['baja_resolucion']['exactitud'])}) destruyen detalle fino. "
            "Con datos no vistos la exactitud no empeora con el desenfoque; como la exactitud por "
            "sí sola no distingue si el modelo acierta más o si se inclina hacia una clase, ese "
            "resultado no debe interpretarse como mayor robustez.",
            "Grad-CAM no revela un patrón único.|| En los seis ejemplos el calor aparece unas veces "
            "sobre el rostro (retrato de ChatGPT), otras sobre manos o comida (FLUX) y otras en el "
            "borde de la imagen (cisne de Midjourney). Con tan pocos casos es una observación "
            "cualitativa; no permite afirmar en qué rasgos se apoya el modelo.",
            "El resultado con ChatGPT y Gemini es alentador, pero escaso.|| Ambas imágenes se "
            f"clasificaron como IA ({pct(us['chatgpt_persona.png']['ia'])} y "
            f"{pct(us['gemini_persona_perro.png']['ia'])}), pero son solo dos imágenes, de capturas de "
            "pantalla, y Gemini no estuvo en el entrenamiento. No es evidencia estadística.",
            "Riesgo de falsos positivos con fotos reales profesionales.|| Los reales de entrenamiento "
            "son fotos de ImageNet y rostros de FFHQ; una foto real muy cuidada (estudio, retoque) "
            "podría parecerse al estilo pulido de las imágenes generadas y marcarse como IA. No se "
            "evaluó con fotos tomadas con el celular de los usuarios.",
        ]
    )
    inf.parrafo(
        "Costo de cómputo: el análisis de una imagen en CPU, incluido el Grad-CAM, tomó entre 0.3 y "
        "0.5 segundos en las pruebas de la interfaz."
    )

    # 5 ------------------------------------------------------------------------------------
    inf.titulo("5. Conclusiones")
    inf.lista(
        [
            "Respuesta a la pregunta 1.|| Sí, con limitaciones: con datos del mismo origen la red "
            f"distingue real de IA con {pct(gt['exactitud'])} de exactitud y AUC {gt['auc_ovr']:.2f}.",
            "Respuesta a la pregunta 2.|| La generalización es parcial: con fuentes no vistas la "
            f"exactitud baja a {pct(go['exactitud'])}, mejor que el {pct(v1o['exactitud'])} de la "
            "etapa 1, y varía según el generador.",
            "Respuesta a la pregunta 3.|| Grad-CAM no muestra un patrón consistente en los ejemplos "
            "revisados; haría falta analizar muchas más imágenes.",
            "Respuesta a la pregunta 4.|| Tolera la compresión JPEG, pero el desenfoque y la baja "
            "resolución degradan el resultado en prueba.",
            "Respuesta a la pregunta 5.|| El modelo de rostros falló por completo con ChatGPT y "
            "Gemini. El modelo general acertó las dos imágenes probadas, un resultado prometedor "
            "pero con una muestra mínima.",
            "Aplicación.|| El sistema funciona de extremo a extremo (entrenamiento, evaluación, API "
            "e interfaz web usable desde PC y celular), pero por su rendimiento debe usarse solo "
            "como herramienta de apoyo, nunca como prueba definitiva.",
        ],
        numerada=True,
    )
    inf.parrafo(
        "Lección metodológica: un buen resultado en el conjunto de prueba no garantiza que el modelo "
        "funcione en el mundo real; hay que probar con datos de otras fuentes y generadores desde el "
        "principio.",
        "Conclusión principal. ",
    )
    inf.titulo("Limitaciones y mejoras posibles", 2)
    inf.lista(
        [
            "Prueba real mínima: solo dos recortes de capturas; falta evaluar con las imágenes "
            "originales, con la foto del perro y con decenas de imágenes de ChatGPT, Gemini y otras "
            "herramientas, además de fotos reales tomadas con celulares.",
            "Datos: 8 571 imágenes de un fragmento de cada fuente; los generadores más recientes "
            "(salvo la colección de GPT) no están en el entrenamiento. Más fuentes y generadores "
            "recientes mejorarían la generalización.",
            "Los reales proceden sobre todo de ImageNet y FFHQ; añadir fotos de celulares y de "
            "distintas cámaras reduciría el riesgo de falsos positivos.",
            "Entrenamiento: más épocas (la validación seguía mejorando) y varias semillas para dar "
            "intervalos de confianza; un solo entrenamiento por modelo.",
            "Calibración de probabilidades y un umbral de «no concluyente».",
            "No se evaluó el sesgo por tipo de contenido, edad, género o etnia; es imprescindible "
            "antes de cualquier uso real.",
            "Ética: se usaron solo datasets públicos; el resultado no debe usarse para acusar a personas.",
        ]
    )

    inf.titulo("Anexo. Cómo reproducir", 1)
    inf.parrafo("Comandos ejecutados desde la carpeta del proyecto (detalles en el README):")
    for cmd in (
        "python descargar_datos.py --ood            # rostros de la etapa 1 (también se usan en la etapa 2)",
        "python descargar_datos_v2.py",
        "python preparar_datos.py --origen data/raw_v2 --destino data_v2 --tam 256 --recorte",
        "python preparar_datos.py --origen data/ood_v2 --destino data/ood_v2_listo --tam 256 --recorte --solo-test",
        "python entrenar.py --datos data_v2 --modelo mobilenet --preproceso recorte --bloques-ajuste 6 --epocas-congelado 3 --epocas-ajuste 8 --nombre general --workers 4",
        "python evaluar.py --modelo modelos/general.pt --datos data_v2/test --salida resultados/general_test --robustez",
        "python evaluar.py --modelo modelos/general.pt --datos data/ood_v2_listo/test --salida resultados/general_ood --robustez",
        "python informe/figuras_v2.py",
        "python app.py",
    ):
        p = inf.doc.add_paragraph()
        r = p.add_run(cmd)
        r.font.name = "Consolas"
        r.font.size = Pt(9)

    inf.doc.save(SALIDA)
    print(f"Informe generado: {SALIDA}")


if __name__ == "__main__":
    main()
