"""Genera el informe técnico (Word) con los resultados reales de resultados/ y modelos/.

Uso (desde la raíz del proyecto):
  python informe/figuras.py
  python informe/generar_informe.py
Salida: informe/Informe_Detector_Imagenes_IA.docx

Si existen resultados/base_test y resultados/base_ood (CNN base), añade la comparación.
"""

from __future__ import annotations

import json
from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt

RAIZ = Path(__file__).resolve().parent.parent
FIG = RAIZ / "informe" / "figuras"
RES = RAIZ / "resultados"
SALIDA = RAIZ / "informe" / "Informe_v1_rostros.docx"
NOMBRE = {"real": "Real", "gan": "GAN", "difusion": "Difusión"}
ORDEN = ["real", "gan", "difusion"]
PERT = {
    "ninguna": "Sin cambio",
    "jpeg_q50": "JPEG calidad 50",
    "jpeg_q20": "JPEG calidad 20",
    "desenfoque": "Desenfoque gaussiano (radio 2)",
    "baja_resolucion": "Reducción a 64×64 y reescalado",
}


def cargar(ruta: Path) -> dict | None:
    return json.loads(ruta.read_text(encoding="utf-8")) if ruta.exists() else None


# ---------------------------------------------------------------- utilidades de documento
class Informe:
    def __init__(self) -> None:
        self.doc = Document()
        estilo = self.doc.styles["Normal"]
        estilo.font.name = "Calibri"
        estilo.font.size = Pt(11)
        for s in self.doc.sections:
            s.left_margin = s.right_margin = Inches(1)
        self._pie()
        self.n_fig = 0
        self.n_tab = 0

    def _pie(self) -> None:
        p = self.doc.sections[0].footer.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.add_run("Informe técnico · Detector de imágenes IA | Página ")
        run = p.add_run()
        for tipo, texto in (("begin", None), (None, "PAGE"), ("end", None)):
            if tipo:
                el = OxmlElement("w:fldChar")
                el.set(qn("w:fldCharType"), tipo)
            else:
                el = OxmlElement("w:instrText")
                el.set(qn("xml:space"), "preserve")
                el.text = texto
            run._r.append(el)

    def titulo(self, texto: str, nivel: int = 1) -> None:
        self.doc.add_heading(texto, level=nivel)

    def parrafo(self, texto: str, negrita_inicio: str | None = None) -> None:
        p = self.doc.add_paragraph()
        if negrita_inicio:
            p.add_run(negrita_inicio).bold = True
        p.add_run(texto)
        p.paragraph_format.space_after = Pt(6)

    def lista(self, items: list[str], numerada: bool = False) -> None:
        for n, it in enumerate(items, 1):
            if numerada:  # numeración manual: cada lista reinicia en 1
                p = self.doc.add_paragraph()
                p.paragraph_format.left_indent = Inches(0.35)
                p.paragraph_format.first_line_indent = Inches(-0.25)
                p.add_run(f"{n}. ")
            else:
                p = self.doc.add_paragraph(style="List Bullet")
            if "||" in it:
                a, b = it.split("||", 1)
                p.add_run(a).bold = True
                p.add_run(b)
            else:
                p.add_run(it)

    def figura(self, ruta: Path, pie: str, ancho: float = 6.0) -> None:
        self.n_fig += 1
        self.doc.add_picture(str(ruta), width=Inches(ancho))
        self.doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
        c = self.doc.add_paragraph()
        c.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = c.add_run(f"Figura {self.n_fig}. {pie}")
        r.italic = True
        r.font.size = Pt(9)

    def tabla(self, titulo: str, cabecera: list[str], filas: list[list[str]]) -> None:
        self.n_tab += 1
        c = self.doc.add_paragraph()
        r = c.add_run(f"Tabla {self.n_tab}. {titulo}")
        r.italic = True
        r.font.size = Pt(9)
        t = self.doc.add_table(rows=1, cols=len(cabecera))
        t.style = "Light Grid Accent 1"
        t.alignment = WD_TABLE_ALIGNMENT.CENTER
        for i, h in enumerate(cabecera):
            t.rows[0].cells[i].text = h
            for run in t.rows[0].cells[i].paragraphs[0].runs:
                run.bold = True
        for fila in filas:
            celdas = t.add_row().cells
            for i, v in enumerate(fila):
                celdas[i].text = v
        for fila in t.rows:
            for celda in fila.cells:
                for p in celda.paragraphs:
                    for run in p.runs:
                        run.font.size = Pt(9.5)
        self.doc.add_paragraph()

    def portada(self) -> None:
        d = self.doc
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
            (
                "Clasificación multigenerador (real / GAN / difusión) con redes neuronales convolucionales",
                12,
                False,
            ),
            ("Implementación con PyTorch, Grad-CAM y una aplicación web en Python", 11, False),
            ("", 11, False),
            ("ELABORADO POR", 11, True),
            ("Cesar Hessiel Arevalo Sanchez", 13, False),
            ("Séptimo «C»", 11, False),
            ("3 de diciembre de 2026", 11, False),
        ):
            p = d.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            r = p.add_run(texto)
            r.bold = neg
            r.font.size = Pt(tam)
            p.paragraph_format.space_after = Pt(10)
        d.add_page_break()


def pct(x: float) -> str:
    return f"{x * 100:.1f} %"


# ---------------------------------------------------------------- contenido
def main() -> None:
    test = cargar(RES / "mobilenet_test" / "metricas.json")
    ood = cargar(RES / "mobilenet_ood" / "metricas.json")
    hist = cargar(RAIZ / "modelos" / "historial_mobilenet.json")
    if not (test and ood and hist):
        raise SystemExit("Faltan resultados/ o modelos/: ejecuta entrenar.py y evaluar.py primero.")
    base_test = cargar(RES / "base_test" / "metricas.json")
    base_ood = cargar(RES / "base_ood" / "metricas.json")
    base_hist = cargar(RAIZ / "modelos" / "historial_base.json")

    et = test["escenarios"]["ninguna"]
    eo = ood["escenarios"]["ninguna"]
    h = hist["historial"]
    seg = sum(e["segundos"] for e in h)
    cm_t = et["matriz_confusion"]
    cm_o = eo["matriz_confusion"]
    cl = test["clases"]  # difusion, gan, real
    i_d, i_g, i_r = cl.index("difusion"), cl.index("gan"), cl.index("real")

    inf = Informe()
    inf.portada()

    # 1 -------------------------------------------------------------------------------------
    inf.titulo("1. Descripción del problema")
    inf.parrafo(
        "Los generadores de imágenes basados en redes generativas adversarias (GAN) y en modelos "
        "de difusión producen rostros sintéticos que una persona común ya no distingue de una "
        "fotografía real. Esas imágenes se usan para suplantar identidades, crear perfiles falsos, "
        "facilitar estafas y apoyar campañas de desinformación. Quien recibe una imagen por una "
        "red social o un chat rara vez tiene una herramienta sencilla para estimar si es auténtica."
    )
    inf.parrafo(
        "El problema se planteó como una clasificación de tres clases: real, generada por GAN y "
        "generada por difusión. Distinguir el tipo de generador, y no solo «real o falsa», permite "
        "estudiar si las huellas de cada familia de modelos son distintas y qué tan bien se "
        "generaliza a generadores que el modelo nunca vio. El informe responde cuatro preguntas:"
    )
    inf.lista(
        [
            "¿Puede una red neuronal convolucional distinguir rostros reales, GAN y de difusión?",
            "¿Qué rendimiento mantiene con imágenes de fuentes y generadores que no vio al entrenar?",
            "¿En qué zonas de la imagen se apoya para decidir (Grad-CAM)?",
            "¿Qué tan frágil es ante compresión, desenfoque y baja resolución, como las que sufre una "
            "imagen reenviada por mensajería?",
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
            "aprendizaje, interpretabilidad (Grad-CAM) y evaluación de robustez.",
            "Viabilidad.|| Se resuelve solo con software, una PC sin GPU y datasets públicos; la "
            "interfaz web funciona también desde el celular, sin hardware adicional.",
            "Valor formativo.|| Obliga a evaluar con honestidad: separar datos de entrenamiento y "
            "prueba, medir con datos no vistos y reportar las limitaciones del modelo.",
        ]
    )
    inf.parrafo(
        "Alcance: el sistema entrega una probabilidad como herramienta de apoyo; no es una prueba "
        "forense ni debe usarse para acusar a nadie."
    )

    # 2 -------------------------------------------------------------------------------------
    inf.titulo("2. Metodología")
    inf.titulo("2.1 Datos", 2)
    inf.parrafo(
        "Se usaron datasets públicos de Hugging Face, descargados con el script "
        "descargar_datos.py. De cada fuente se tomó un fragmento y se extrajeron 3 000 imágenes por "
        "clase (256×256)."
    )
    inf.tabla(
        "Fuentes de datos.",
        ["Clase", "Fuente", "Origen de las imágenes"],
        [
            ["Real", "140k Real and Fake Faces (TheKernel01)", "Rostros reales de FFHQ"],
            ["GAN", "140k Real and Fake Faces (TheKernel01)", "Rostros sintéticos de StyleGAN"],
            ["Difusión", "bitmind / FFHQ-256 + SDXL", "Rostros generados con Stable Diffusion XL"],
            ["Real (no vistos)", "bitmind / CelebA-HQ", "Rostros reales de otra colección"],
            [
                "Difusión (no vistos)",
                "bitmind / FFHQ-256 + FLUX.1-dev",
                "Rostros generados con FLUX.1-dev",
            ],
        ],
    )
    inf.parrafo(
        "División estratificada con semilla fija: 2 100 imágenes de entrenamiento, 450 de validación "
        "y 450 de prueba por clase (6 300 / 1 350 / 1 350 en total). Aparte se construyó un conjunto "
        "de datos no vistos (OOD) con 400 imágenes reales de CelebA-HQ y 400 de difusión de FLUX.1-dev; "
        "no incluye imágenes GAN."
    )
    inf.parrafo(
        "Prevención de atajos. Las clases real y GAN venían en JPEG (calidad ≈ 95) y difusión en PNG. "
        "Si no se corregía, la red podía aprender «sin compresión previa = difusión» en lugar de "
        "buscar rasgos de la imagen. Por eso preparar_datos.py comprime con JPEG calidad 95 toda "
        "fuente que no sea JPEG, redimensiona todo a 224×224 y guarda todas las imágenes como JPEG "
        "calidad 90. El mismo tratamiento se aplicó al conjunto OOD."
    )
    inf.titulo("2.2 Modelo y entrenamiento", 2)
    inf.parrafo(
        "Modelo principal: MobileNetV2 preentrenada en ImageNet (transferencia de aprendizaje) con la "
        "capa final reemplazada por 3 salidas. Como línea base de comparación se programó una CNN "
        "propia de cuatro bloques convolucionales entrenada desde cero."
    )
    inf.tabla(
        "Configuración del entrenamiento de MobileNetV2.",
        ["Parámetro", "Valor"],
        [
            ["Entrada", "224×224 RGB, normalización de ImageNet"],
            ["Fase 1 (3 épocas)", "Base congelada, solo la cabeza; Adam, lr = 1e-3"],
            ["Fase 2 (4 épocas)", "Ajuste fino de los últimos 4 bloques; Adam, lr = 1e-5"],
            ["Pérdida", "Entropía cruzada con pesos de clase"],
            [
                "Aumento de datos",
                "Volteo horizontal, desenfoque (p = 0.3), recompresión JPEG q 50–95 (p = 0.5)",
            ],
            ["Lote / selección", "32 / checkpoint con menor pérdida de validación"],
            ["Hardware", f"CPU de 12 núcleos, sin GPU; {seg / 60:.0f} minutos en total"],
        ],
    )
    inf.titulo("2.3 Software", 2)
    inf.parrafo(
        "Arquitectura desacoplada, como en el informe previo de DFS: un motor en Python (PyTorch) y una "
        "interfaz web separada."
    )
    inf.lista(
        [
            "Backend.|| FastAPI con POST /analizar: recibe la imagen, valida tipo y tamaño y devuelve "
            "la clase, las probabilidades, el mapa Grad-CAM y el tiempo en ms. Errores 400, 413 y 503.",
            "Interfaz.|| HTML, CSS y JavaScript sin dependencias externas: carga o arrastre de imagen "
            "(en el celular permite tomar la foto), barras de probabilidad, mapa de calor conmutable e "
            "historial.",
            "Evaluación.|| evaluar.py calcula métricas por clase, matriz de confusión, AUC y robustez.",
            "Calidad.|| 22 pruebas automáticas (API, modelo, Grad-CAM, descarga de datos y flujo "
            "completo preparar → entrenar → evaluar con datos sintéticos) y lint con ruff.",
        ]
    )
    inf.figura(
        FIG / "interfaz.jpg",
        "Interfaz de la aplicación analizando una imagen no vista (FLUX.1-dev).",
        5.6,
    )

    # 3 -------------------------------------------------------------------------------------
    inf.titulo("3. Resultados de ejecución")
    inf.titulo("3.1 Entrenamiento", 2)
    inf.parrafo(
        f"MobileNetV2 alcanzó {pct(h[-1]['acc_val'])} de exactitud en validación (pérdida "
        f"{h[-1]['perdida_val']:.3f}) tras {len(h)} épocas, sin activar la parada anticipada. "
        "La exactitud seguía subiendo en la última época."
    )
    inf.figura(
        FIG / "curvas_mobilenet.png",
        "Pérdida y exactitud por época. La línea punteada separa la fase 1 de la fase 2.",
    )
    inf.titulo("3.2 Conjunto de prueba (mismo origen que el entrenamiento)", 2)
    filas = []
    for c in ORDEN:
        m = et["por_clase"][c]
        filas.append(
            [NOMBRE[c], f"{m['precision']:.3f}", f"{m['recall']:.3f}", f"{m['f1-score']:.3f}"]
        )
    inf.tabla(
        f"Métricas por clase en prueba (exactitud global {pct(et['exactitud'])}, AUC {et['auc_ovr']:.3f}).",
        ["Clase", "Precisión", "Recall", "F1"],
        filas,
    )
    inf.figura(
        RES / "mobilenet_test" / "matriz_confusion.png",
        "Matriz de confusión en el conjunto de prueba.",
        3.6,
    )
    inf.titulo("3.3 Datos no vistos (OOD)", 2)
    filas = [
        [
            NOMBRE[c],
            str(int(sum(cm_o[cl.index(c)]))),
            f"{cm_o[cl.index(c)][i_r]}",
            f"{cm_o[cl.index(c)][i_g]}",
            f"{cm_o[cl.index(c)][i_d]}",
            pct(eo["por_clase"][c]["recall"]),
        ]
        for c in ("real", "difusion")
    ]
    inf.tabla(
        f"Predicciones sobre datos no vistos (exactitud {pct(eo['exactitud'])}; AUC entre real y "
        f"difusión {eo['auc_ovr']:.2f}).",
        ["Clase verdadera", "Imágenes", "→ Real", "→ GAN", "→ Difusión", "Recall"],
        filas,
    )
    inf.figura(
        RES / "mobilenet_ood" / "matriz_confusion.png",
        "Matriz de confusión con datos no vistos (la fila GAN está vacía: no hay imágenes GAN en este conjunto).",
        3.6,
    )
    inf.titulo("3.4 Robustez", 2)
    filas = [
        [
            PERT[p],
            pct(test["escenarios"][p]["exactitud"]),
            pct(ood["escenarios"][p]["exactitud"]),
            f"{test['escenarios'][p]['auc_ovr']:.2f}",
            f"{ood['escenarios'][p]['auc_ovr']:.2f}",
        ]
        for p in PERT
    ]
    inf.tabla(
        "Exactitud y AUC bajo perturbaciones aplicadas solo al evaluar.",
        ["Perturbación", "Exactitud prueba", "Exactitud no vistos", "AUC prueba", "AUC no vistos"],
        filas,
    )
    inf.figura(
        FIG / "robustez_mobilenet.png",
        "Exactitud bajo perturbaciones (la línea punteada es el azar).",
    )
    inf.titulo("3.5 Mapas de calor (Grad-CAM)", 2)
    inf.figura(
        FIG / "gradcam_mobilenet.png",
        "Imágenes originales (arriba) y Grad-CAM de la clase predicha (abajo). Rojo = mayor influencia.",
        6.4,
    )

    comparar = bool(base_test and base_ood and base_hist)
    if comparar:
        eb = base_test["escenarios"]["ninguna"]
        ebo = base_ood["escenarios"]["ninguna"]

        def mejor_val(hist_json: dict) -> dict:
            return min(hist_json["historial"], key=lambda e: e["perdida_val"])

        inf.titulo("3.6 Comparación con la CNN base", 2)
        inf.tabla(
            "MobileNetV2 (transfer learning) frente a la CNN base entrenada desde cero.",
            [
                "Modelo",
                "Val. del checkpoint",
                "Exactitud prueba",
                "AUC prueba",
                "Exactitud no vistos",
                "AUC no vistos",
            ],
            [
                [
                    "MobileNetV2",
                    pct(mejor_val(hist)["acc_val"]),
                    pct(et["exactitud"]),
                    f"{et['auc_ovr']:.2f}",
                    pct(eo["exactitud"]),
                    f"{eo['auc_ovr']:.2f}",
                ],
                [
                    "CNN base",
                    pct(mejor_val(base_hist)["acc_val"]),
                    pct(eb["exactitud"]),
                    f"{eb['auc_ovr']:.2f}",
                    pct(ebo["exactitud"]),
                    f"{ebo['auc_ovr']:.2f}",
                ],
            ],
        )
        inf.tabla(
            "Recall por clase con datos no vistos y exactitud bajo perturbación (prueba).",
            [
                "Modelo",
                "Recall difusión (FLUX)",
                "Recall real (CelebA-HQ)",
                "JPEG q50",
                "Desenfoque",
                "Baja resolución",
            ],
            [
                [
                    nombre,
                    pct(o["por_clase"]["difusion"]["recall"]),
                    pct(o["por_clase"]["real"]["recall"]),
                    pct(t["escenarios"]["jpeg_q50"]["exactitud"]),
                    pct(t["escenarios"]["desenfoque"]["exactitud"]),
                    pct(t["escenarios"]["baja_resolucion"]["exactitud"]),
                ]
                for nombre, o, t in (
                    ("MobileNetV2", eo, test),
                    ("CNN base", ebo, base_test),
                )
            ],
        )
        inf.figura(FIG / "curvas_base.png", "Curvas de entrenamiento de la CNN base.")

    # 4 -------------------------------------------------------------------------------------
    inf.titulo("4. Interpretación de los resultados")
    inf.lista(
        [
            "La clase difusión es la más fácil en prueba.|| Precisión "
            f"{et['por_clase']['difusion']['precision']:.3f} y F1 {et['por_clase']['difusion']['f1-score']:.3f}; "
            "casi todas las imágenes de difusión se separan de las demás.",
            "Real y GAN se confunden entre sí.|| "
            f"{cm_t[i_g][i_r]} imágenes GAN se clasificaron como reales y {cm_t[i_r][i_g]} reales como "
            "GAN (F1 ≈ 0.79 en ambas). Es coherente con que StyleGAN se entrenó con FFHQ, la misma "
            "colección de los rostros reales: ambas clases comparten origen y, con ello, un estilo y un encuadre parecidos.",
            "El rendimiento cae con datos de otras fuentes.|| La exactitud pasa de "
            f"{pct(et['exactitud'])} a {pct(eo['exactitud'])} y el AUC de {et['auc_ovr']:.2f} a "
            f"{eo['auc_ovr']:.2f}. Solo {pct(eo['por_clase']['difusion']['recall'])} de las imágenes FLUX "
            f"se detectaron como difusión y {cm_o[i_d][i_r]} de 400 pasaron por reales: el error más "
            "peligroso para un detector. Además, "
            f"{cm_o[i_r][i_d] + cm_o[i_r][i_g]} de 400 reales de CelebA-HQ se marcaron como generadas.",
            "La excelente cifra de difusión en prueba probablemente no mide solo el generador.|| "
            "Como las imágenes de difusión provienen de una colección distinta de la de real y GAN, el "
            "modelo pudo aprender diferencias de la colección (estilo de las fotos, fondos, recorte) "
            "además de las huellas del generador. Es una hipótesis, no un hecho comprobado aquí; la "
            "caída con FLUX y CelebA-HQ va en esa dirección.",
            "La compresión moderada se tolera; el desenfoque y la baja resolución no.|| JPEG calidad 50 "
            f"apenas baja la exactitud ({pct(test['escenarios']['jpeg_q50']['exactitud'])}) porque el "
            "entrenamiento incluyó recompresión JPEG. En cambio, el desenfoque "
            f"({pct(test['escenarios']['desenfoque']['exactitud'])}) y la reducción a 64×64 "
            f"({pct(test['escenarios']['baja_resolucion']['exactitud'])}) destruyen detalle fino. Es "
            "compatible con que el modelo use rastros de alta frecuencia. En datos no vistos el AUC "
            f"con desenfoque ({ood['escenarios']['desenfoque']['auc_ovr']:.2f}) queda por debajo de 0.5: "
            "el ranking de las probabilidades se invierte.",
            "Grad-CAM sugiere uso de contexto.|| En varios de los cinco ejemplos de la Figura "
            f"{inf.n_fig} el calor cae fuera del rostro (fondo, ala del sombrero, borde de la imagen) "
            "y no sobre ojos o piel. Con solo cinco casos es una observación cualitativa, pero "
            "concuerda con la hipótesis anterior y con la caída en datos no vistos.",
            "Las probabilidades no son certezas.|| Varias predicciones correctas tienen confianza "
            f"cercana al 50–60 % (Figura {inf.n_fig}); el modelo no está calibrado y el umbral de "
            "decisión no se ajustó.",
        ]
    )
    if comparar:
        inf.parrafo(
            f"En prueba, MobileNetV2 supera a la CNN base ({pct(et['exactitud'])} frente a "
            f"{pct(eb['exactitud'])}), como se esperaba por la transferencia de aprendizaje. Con datos "
            f"no vistos ocurre lo contrario: la CNN base obtiene {pct(ebo['exactitud'])} y MobileNetV2 "
            f"{pct(eo['exactitud'])}. La CNN base detecta mucho más difusión de FLUX "
            f"({pct(ebo['por_clase']['difusion']['recall'])} frente a "
            f"{pct(eo['por_clase']['difusion']['recall'])}), pero acepta menos reales de CelebA-HQ "
            f"({pct(ebo['por_clase']['real']['recall'])} frente a {pct(eo['por_clase']['real']['recall'])}). "
            "Una explicación posible es que el modelo grande se ajusta más a rasgos propios de la "
            "colección de entrenamiento, pero con un solo entrenamiento por modelo, un conjunto OOD "
            "pequeño y estrecho y sin repeticiones con otras semillas, la diferencia no es concluyente. "
            "Ante desenfoque y baja resolución ambos modelos se degradan; la CNN base cae por debajo "
            "del 42 % en prueba.",
            "Comparación de modelos. ",
        )
    inf.parrafo(
        "Costo de cómputo: el análisis de una imagen en CPU, incluido el Grad-CAM, tomó entre 0.8 y 2 "
        "segundos en las pruebas de la interfaz, suficiente para uso interactivo."
    )

    # 5 -------------------------------------------------------------------------------------
    inf.titulo("5. Conclusiones")
    inf.lista(
        [
            "Respuesta a la pregunta 1.|| Sí, con limitaciones: sobre datos del mismo origen la red "
            f"distingue las tres clases con {pct(et['exactitud'])} de exactitud y AUC {et['auc_ovr']:.2f}; "
            "separar real de GAN es lo más difícil.",
            "Respuesta a la pregunta 2.|| La generalización es débil: con un generador y una fuente "
            f"de reales no vistos la exactitud baja a {pct(eo['exactitud'])}. Un buen resultado en "
            "prueba no basta; hay que medir con datos nuevos.",
            "Respuesta a la pregunta 3.|| Grad-CAM muestra regiones de contexto además del rostro, "
            "lo que apunta a atajos no deseados en el entrenamiento.",
            "Respuesta a la pregunta 4.|| Tolera la compresión JPEG moderada, pero el desenfoque y la "
            "baja resolución degradan mucho el resultado.",
            "Aplicación.|| El sistema funciona de extremo a extremo (entrenamiento, evaluación, API e "
            "interfaz web usable desde PC y celular) con 22 pruebas automáticas, pero por su "
            "rendimiento debe usarse solo como herramienta de apoyo, nunca como prueba definitiva.",
        ],
        numerada=True,
    )
    if comparar:
        inf.parrafo(
            "La transferencia de aprendizaje mejora el resultado con datos del mismo origen, pero no "
            "garantizó mejor generalización: con datos no vistos, el modelo más simple obtuvo mejor "
            "exactitud. La elección del modelo debe basarse en la evaluación con datos nuevos, no solo "
            "en el conjunto de prueba.",
            "Comparación de modelos. ",
        )
    inf.titulo("Limitaciones y mejoras posibles", 2)
    inf.lista(
        [
            "Datos limitados: 3 000 imágenes por clase de un solo fragmento por fuente; un único "
            "generador de difusión y uno de GAN en entrenamiento. Mezclar varios generadores y fuentes "
            "de reales mejoraría la generalización.",
            "Conjunto OOD estrecho: dos clases, sin GAN y con una sola fuente de reales; una sola "
            "ejecución de entrenamiento (sin varias semillas ni intervalos de confianza).",
            "Atajos posibles: igualar el recorte y el fondo entre clases, o enmascarar el fondo, y "
            "comprobarlo con Grad-CAM sobre muchas imágenes y no solo cinco.",
            "Entrenamiento: más épocas (la validación seguía mejorando), imágenes a mayor resolución y "
            "aumento de datos con desenfoque y reducción de resolución más fuertes.",
            "Calibración de probabilidades y un umbral de «no concluyente» para casos dudosos.",
            "No se evaluó el sesgo por edad, género o etnia; es imprescindible antes de cualquier uso real.",
            "Ética: se usaron solo datasets públicos; el resultado no debe usarse para acusar a personas.",
        ]
    )

    inf.titulo("Anexo. Cómo reproducir", 1)
    inf.parrafo("Comandos ejecutados desde la carpeta del proyecto (detalles en el README):")
    for cmd in (
        "python descargar_datos.py --ood",
        "python preparar_datos.py",
        "python preparar_datos.py --origen data/ood --destino data/ood_listo --solo-test",
        "python entrenar.py --modelo mobilenet --epocas-congelado 3 --epocas-ajuste 4",
        "python evaluar.py --modelo modelos/mobilenet.pt --datos data/test --salida resultados/mobilenet_test --robustez",
        "python evaluar.py --modelo modelos/mobilenet.pt --datos data/ood_listo/test --salida resultados/mobilenet_ood --robustez",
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
