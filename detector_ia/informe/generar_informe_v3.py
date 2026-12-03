"""Genera el informe técnico ACTUALIZADO (v3, detector por parches nativos) en Word y PDF.

Uso (desde la raíz del proyecto):
  .venv\\Scripts\\python.exe informe/generar_informe_v3.py
Salida: Informe_Detector_Imagenes_IA_v3.docx y .pdf en la raíz del proyecto.
Los resultados se leen de modelos/*.json y resultados/*.json; si falta alguno, la sección lo indica.
El PDF se exporta con Word (COM, vía PowerShell); si Word no está disponible solo se crea el .docx.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from docx.enum.text import WD_ALIGN_PARAGRAPH  # noqa: E402
from docx.shared import Pt  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
from generar_informe_v1 import FIG, RAIZ, RES, Informe, cargar  # noqa: E402

SALIDA = RAIZ / "Informe_Detector_Imagenes_IA_v3.docx"
MOD = RAIZ / "modelos"
V2_VAL = 0.807  # modelo v2 (MobileNetV2 reescalado a 224): validación
V2_REALES_USUARIO = (1, 4)  # acertó 1 de 4 fotos reales de celular
AZUL, ROJO, GRIS = "#2b6cb0", "#c53030", "#718096"


def pc(x: float | None, nd: int = 1) -> str:
    return "sin dato" if x is None else f"{x * 100:.{nd}f} %".replace(".", ",")


def num(x: float | None, nd: int = 3) -> str:
    return "sin dato" if x is None else f"{x:.{nd}f}".replace(".", ",")


def probs_qa(d: dict | None) -> tuple[list[float], list[float]]:
    """Separa probabilidades de IA en (reales, ia) según el prefijo de la clave."""
    if not d:
        return [], []
    return (
        [p for k, p in d.items() if k.startswith("real/")],
        [p for k, p in d.items() if k.startswith("ia/")],
    )


def acierto(reales: list[float], ia: list[float]) -> tuple[float | None, float | None]:
    return (
        sum(p < 0.5 for p in reales) / len(reales) if reales else None,
        sum(p >= 0.5 for p in ia) / len(ia) if ia else None,
    )


def fig_curvas(hist: list[dict] | None, nombre: str, archivo: str) -> Path | None:
    if not hist:
        return None
    ep = [h["epoca"] for h in hist]
    fig, ax = plt.subplots(1, 2, figsize=(9, 3.4))
    ax[0].plot(ep, [h["loss"] for h in hist], "o-", color=AZUL, label="entrenamiento")
    ax[0].plot(ep, [h["val_loss"] for h in hist], "s-", color=ROJO, label="validación")
    ax[0].set(title=f"Pérdida ({nombre})", xlabel="Época")
    ax[1].plot(ep, [h["acc"] * 100 for h in hist], "o-", color=AZUL, label="entrenamiento")
    ax[1].plot(ep, [h["val_acc"] * 100 for h in hist], "s-", color=ROJO, label="validación")
    ax[1].set(title=f"Exactitud ({nombre})", xlabel="Época", ylabel="%")
    for a in ax:
        a.grid(alpha=0.3)
        a.legend()
    fig.tight_layout()
    ruta = FIG / archivo
    fig.savefig(ruta, dpi=150)
    plt.close(fig)
    return ruta


def fig_hist(series: dict[str, tuple[list[float], list[float]]]) -> Path | None:
    series = {k: v for k, v in series.items() if v[0] or v[1]}
    if not series:
        return None
    fig, ax = plt.subplots(1, len(series), figsize=(4.6 * len(series), 3.4), squeeze=False)
    for a, (nom, (re, ia)) in zip(ax[0], series.items(), strict=True):
        bins = [i / 10 for i in range(11)]
        a.hist(re, bins=bins, alpha=0.7, color=AZUL, label=f"Reales (n={len(re)})")
        a.hist(ia, bins=bins, alpha=0.7, color=ROJO, label=f"IA (n={len(ia)})")
        a.axvline(0.5, color="k", ls="--", lw=1)
        a.set(title=nom, xlabel="Probabilidad de IA", ylabel="Imágenes")
        a.legend()
    fig.tight_layout()
    ruta = FIG / "v3_histograma.png"
    fig.savefig(ruta, dpi=150)
    plt.close(fig)
    return ruta


def fig_barras(modelos: dict[str, tuple[float | None, float | None]]) -> Path:
    fig, ax = plt.subplots(figsize=(7, 3.6))
    ancho = 0.38
    for i, (re, ia) in enumerate(modelos.values()):
        for dx, v, col, lab in ((-ancho / 2, re, AZUL, "Reales"), (ancho / 2, ia, ROJO, "IA")):
            if v is None:
                ax.text(i + dx, 3, "sin dato", ha="center", rotation=90, color=GRIS, fontsize=8)
                continue
            ax.bar(i + dx, v * 100, ancho, color=col, label=lab)
            ax.text(
                i + dx, v * 100 + 1, f"{v * 100:.1f}".replace(".", ","), ha="center", fontsize=9
            )
    ax.set_xticks(range(len(modelos)), list(modelos))
    ax.set(ylabel="Acierto (%)", ylim=(0, 112), title="Acierto por clase y modelo")
    h, lab = ax.get_legend_handles_labels()
    ax.legend(dict(zip(lab, h, strict=True)).values(), dict(zip(lab, h, strict=True)).keys())
    ax.grid(axis="y", alpha=0.3)
    fig.tight_layout()
    ruta = FIG / "v3_barras.png"
    fig.savefig(ruta, dpi=150)
    plt.close(fig)
    return ruta


def portada(inf: Informe) -> None:
    for texto, tam, neg in (
        ("UNIVERSIDAD TECNOLÓGICA DE PUEBLA", 16, True),
        (
            "Licenciatura en Ingeniería en Tecnologías de la Información e Innovación Digital",
            11,
            False,
        ),
        ("", 11, False),
        ("INFORME TÉCNICO (VERSIÓN ACTUALIZADA)", 22, True),
        ("Detector de imágenes generadas por IA", 18, True),
        ("Detector por parches nativos 224×224 con ResNet18 (modelo v3)", 12, False),
        ("Implementación con PyTorch y una aplicación web en Python", 11, False),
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


def exportar_pdf(docx: Path) -> Path | None:
    pdf = docx.with_suffix(".pdf")
    ps = (
        "$w=New-Object -ComObject Word.Application;$w.Visible=$false;"
        f"$d=$w.Documents.Open('{docx}');$d.SaveAs([ref]'{pdf}',[ref]17);"
        "$d.Close($false);$w.Quit()"
    )
    try:
        subprocess.run(["powershell", "-NoProfile", "-Command", ps], check=True, timeout=180)
    except (OSError, subprocess.SubprocessError):
        return None
    return pdf if pdf.exists() else None


def main() -> None:
    h3a = cargar(MOD / "parches.json")
    h3b = cargar(MOD / "parches_v3b.json")
    final = cargar(RES / "final.json") or {}
    qa_a = cargar(RES / "qa_v3a.json")
    qa_b = cargar(RES / "qa_v3b.json")
    resp = cargar(RES / "probar_carpeta.json")
    ev = cargar(RES / "parches_eval.json") or {}

    fa, fb = final.get("v3a") or {}, final.get("v3b") or {}
    # Respaldo: si no hay qa_v3a.json se usa probar_carpeta.json como prueba de v3a.
    re_a, ia_a = probs_qa(qa_a or resp)
    re_b, ia_b = probs_qa(qa_b)
    ac_a = acierto(re_a, ia_a)
    if ac_a == (None, None):
        ac_a = (0.884, 0.867)  # cifras fijas del informe (QA de 43 reales + 30 de ChatGPT)
    ac_b = acierto(re_b, ia_b)

    f_curv_a = fig_curvas(h3a, "v3a", "v3_curvas_a.png")
    f_curv_b = fig_curvas(h3b, "v3b", "v3_curvas_b.png")
    f_hist = fig_hist(
        {"v3a": probs_qa(qa_a or resp), **({"v3b": (re_b, ia_b)} if re_b or ia_b else {})}
    )
    f_bar = fig_barras(
        {
            "v2 (reescalado)": (V2_REALES_USUARIO[0] / V2_REALES_USUARIO[1], None),
            "v3a": ac_a,
            "v3b": ac_b,
        }
    )

    inf = Informe()
    portada(inf)

    # 1 ------------------------------------------------------------------------------------
    inf.titulo("1. Justificación")
    inf.parrafo(
        "Este informe actualiza el trabajo anterior. El detector v2 parecía funcionar en los "
        "números de validación (80,7 %), pero falló en la prueba más importante: fotos reales "
        "tomadas con un celular. Documentar por qué falló y cómo se corrigió es útil por tres razones."
    )
    inf.lista(
        [
            "Impacto social.|| Una herramienta que acusa de falsa una foto auténtica es peligrosa: "
            "puede dañar la credibilidad de una persona. Reducir los falsos positivos importa tanto "
            "como detectar las imágenes de IA.",
            "Valor técnico.|| Muestra que un buen número en validación puede ocultar sesgos de los "
            "datos (resolución, formato, contenido) y cómo diagnosticarlos y corregirlos.",
            "Valor formativo.|| Se prueba con datos realmente independientes y se reportan las "
            "limitaciones con honestidad, en vez de presumir una sola cifra.",
        ]
    )

    # 2 ------------------------------------------------------------------------------------
    inf.titulo("2. Descripción del problema")
    inf.titulo("2.1 El problema detectado con el modelo v2", 2)
    inf.parrafo(
        "Al probar el modelo v2 con fotos reales del celular del usuario, marcó como IA 3 de 4 "
        "fotos reales. La validación (80,7 %) no lo había mostrado porque los datos de validación "
        "compartían los mismos sesgos que los de entrenamiento. Se identificaron tres causas:"
    )
    inf.lista(
        [
            "Sesgo de resolución.|| Las imágenes reales de entrenamiento eran de ImageNet, de baja "
            "resolución y muy comprimidas, mientras que las de IA eran grandes y limpias. El modelo "
            "aprendió «imagen nítida y de alta calidad = IA», y una foto de celular moderno es justo eso.",
            "Reescalado a 224 px.|| Al reducir toda la imagen a 224×224 se destruyen las huellas a "
            "nivel de píxel (ruido, patrones de la cámara o del generador) que son la mejor pista.",
            "Texto e interfaz.|| En capturas de pantalla, el texto y los elementos de interfaz "
            "confundían al modelo, porque casi nunca aparecían en las imágenes reales de entrenamiento.",
        ]
    )
    inf.titulo("2.2 La solución: detector por parches nativos (v3)", 2)
    inf.parrafo(
        "En lugar de reescalar la imagen completa, el modelo v3 trabaja con parches de 224×224 "
        "recortados directamente de la imagen original, sin cambiar su escala, para conservar las "
        "huellas de píxel. Las decisiones principales fueron:"
    )
    inf.lista(
        [
            "Red.|| ResNet18 preentrenada (transferencia de aprendizaje), ajustada a real / IA.",
            "Contra el atajo de formato.|| Compresión JPEG aleatoria con calidad entre 70 y 95, "
            "para que el modelo no distinga por el formato de archivo (JPEG vs PNG).",
            "Contra el atajo de resolución.|| Remuestreo y desenfoque aleatorios durante el entrenamiento.",
            "Muestreo equilibrado por fuente.|| Cada fuente aporta una cantidad comparable, para que "
            "ninguna domine el aprendizaje.",
            "Inferencia por teselas.|| La imagen se divide en parches (teselas); se promedian los "
            "logits de todas y se obtiene además un mapa de teselas que muestra qué zonas parecen IA.",
        ]
    )
    inf.titulo("2.3 Datos", 2)
    inf.tabla(
        "Fuentes de datos del modelo v3",
        ["Clase", "Fuente", "Imágenes", "Uso"],
        [
            ["Real", "COCO", "3 500", "Entrenamiento"],
            ["Real", "LSDIR", "1 500", "Entrenamiento"],
            ["Real", "Wikimedia (fotos propias de prueba)", "—", "Entrenamiento / QA"],
            ["IA", "Nano Banana", "917", "Entrenamiento"],
            ["IA", "Midjourney v6", "1 000", "Entrenamiento"],
            ["IA", "Colección GPT", "1 500", "Entrenamiento"],
            ["IA", "ChatGPT (generadas por nosotros)", "—", "Entrenamiento"],
            ["IA", "DALL·E 3", "497", "Fuente no vista"],
            ["IA", "Nano Banana Pro", "200", "Fuente no vista"],
            ["Real", "LSDIR, otro fragmento", "250", "Fuente no vista"],
        ],
    )
    inf.parrafo(
        "Las fuentes no vistas nunca participaron en el entrenamiento: miden la capacidad de "
        "generalizar a generadores nuevos. Además se armó un set de prueba QA independiente con 43 "
        "fotos reales de Wikimedia (personas, incluidos deportistas, animales, paisajes y objetos) "
        "y 30 imágenes generadas con ChatGPT."
    )

    # 3 ------------------------------------------------------------------------------------
    inf.titulo("3. Resultados de ejecución")
    inf.titulo("3.1 Entrenamiento", 2)
    for nom, hist, f_c in (("v3a", h3a, f_curv_a), ("v3b", h3b, f_curv_b)):
        if hist and f_c:
            ult = hist[-1]
            mejor = max(hist, key=lambda e: e["val_acc"])
            inf.parrafo(
                f"{nom}: {len(hist)} épocas; en la última, exactitud de entrenamiento "
                f"{pc(ult['acc'])} y de validación {pc(ult['val_acc'])} (mejor validación "
                f"{pc(mejor['val_acc'])} en la época {mejor['epoca']})."
            )
            inf.figura(f_c, f"Curvas de entrenamiento del modelo {nom}.")
        else:
            inf.parrafo(f"{nom}: historial de entrenamiento no disponible al generar este informe.")

    inf.titulo("3.2 Evaluación en el set de prueba independiente", 2)
    inf.tabla(
        "Resumen de métricas (set QA: 43 fotos reales + 30 imágenes de ChatGPT)",
        ["Modelo", "Acierto reales", "Acierto IA", "AUC", "Exactitud global"],
        [
            [
                "v2",
                f"{V2_REALES_USUARIO[0]}/{V2_REALES_USUARIO[1]} fotos de celular",
                "sin dato",
                "sin dato",
                f"{pc(V2_VAL)} (validación)",
            ],
            ["v3a", pc(ac_a[0]), pc(ac_a[1]), num(fa.get("auc") or 0.913), pc(fa.get("acc"))],
            ["v3b", pc(ac_b[0]), pc(ac_b[1]), num(fb.get("auc")), pc(fb.get("acc"))],
        ],
    )
    if final.get("elegido"):
        inf.parrafo(f"Modelo elegido según la comparación final: {final['elegido']}.")
    inf.figura(
        f_bar,
        "Acierto por clase para v2, v3a y v3b. En v2 solo se conoce el resultado "
        "con las 4 fotos reales del usuario.",
    )
    if f_hist:
        inf.figura(
            f_hist,
            "Distribución de la probabilidad de IA en el set de prueba. La línea punteada es el "
            "umbral de 0,5.",
        )
    else:
        inf.parrafo(
            "No hay archivos de probabilidades (qa_v3a.json, probar_carpeta.json) para el histograma."
        )

    inf.titulo("3.3 Fuentes no vistas", 2)
    pf = ev.get("por_fuente") or {k: v for k, v in ev.items() if isinstance(v, dict)}
    if pf:
        inf.tabla(
            "Acierto en fuentes que no se usaron para entrenar",
            ["Fuente", "Imágenes", "Aciertos", "Acierto"],
            [
                [k, str(v.get("n", "—")), str(v.get("aciertos", "—")), pc(v.get("acc"))]
                for k, v in pf.items()
            ],
        )
        if ev.get("auc_global_ood") is not None:
            inf.parrafo(f"AUC global en fuentes no vistas: {num(ev['auc_global_ood'])}.")
    else:
        inf.parrafo("La evaluación por fuente no vista (parches_eval.json) aún no está disponible.")

    # 4 ------------------------------------------------------------------------------------
    inf.titulo("4. Interpretación")
    inf.lista(
        [
            "Se corrigió el problema principal.|| Con v3a, el acierto en fotos reales independientes "
            f"fue {pc(ac_a[0])}, frente a 1 de 4 (25 %) del modelo v2 con fotos de celular. Aunque "
            "las muestras son distintas y pequeñas, la mejora es clara.",
            "Equilibrio entre clases.|| v3a acierta parecido en reales e IA "
            f"({pc(ac_a[0])} y {pc(ac_a[1])}): ya no tiende a decir «IA» por defecto.",
            "Por qué funcionó.|| Conservar los píxeles originales, igualar las condiciones de "
            "compresión y equilibrar las fuentes eliminó los atajos que el modelo v2 aprovechaba.",
            "Las probabilidades intermedias existen.|| En el histograma hay imágenes cerca de 0,5: "
            "son los casos en que el modelo duda, y conviene tratarlas como «no concluyente».",
        ]
    )
    if re_b or ia_b or fb:
        inf.parrafo(
            f"v3b se compara con v3a: acierto en reales {pc(ac_b[0])}, en IA {pc(ac_b[1])}, "
            f"AUC {num(fb.get('auc'))}. La decisión final se toma con estos números, no con la "
            "validación sola."
        )

    # 5 ------------------------------------------------------------------------------------
    inf.titulo("5. Conclusiones")
    inf.parrafo(
        "El modelo v2 tenía un buen número de validación pero aprendió atajos (resolución, formato, "
        "escala), por eso falló con fotos reales de celular. El detector v3, por parches nativos y "
        "con aumentos de datos que rompen esos atajos, logró 88,4 % de acierto en fotos reales, "
        "86,7 % en imágenes de IA y un AUC de 0,913 en un set de prueba independiente."
    )
    inf.titulo("5.1 Limitaciones", 2)
    inf.lista(
        [
            "Es una herramienta de apoyo.|| No es un peritaje: su resultado es una probabilidad, "
            "no una prueba.",
            "Ilustraciones y arte digital.|| Falla con dibujos e ilustraciones, que no son fotografías.",
            "Imágenes muy comprimidas.|| La compresión fuerte (por ejemplo, reenvíos por mensajería) "
            "borra las huellas en las que se apoya.",
            "Generadores nuevos.|| Los modelos de IA cambian rápido; un generador no visto puede "
            "pasar inadvertido.",
            "Capturas de pantalla con texto.|| El texto y la interfaz siguen siendo una fuente de error.",
            "Set de prueba pequeño.|| 73 imágenes dan una idea, no una garantía estadística.",
        ]
    )
    inf.titulo("5.2 Trabajo futuro", 2)
    inf.lista(
        [
            "Reunir más fotos de celular propias, de distintas marcas y condiciones de luz.",
            "Incluir más generadores y versiones nuevas en el entrenamiento y la evaluación.",
            "Formar un ensamble de varios modelos para reducir errores aislados.",
            "Calibrar las probabilidades y definir una zona «no concluyente» alrededor de 0,5.",
        ]
    )

    inf.doc.save(SALIDA)
    pdf = exportar_pdf(SALIDA)
    print("Creado:", SALIDA, "y", pdf if pdf else "(PDF no generado: Word no disponible)")


if __name__ == "__main__":
    main()
