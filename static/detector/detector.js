(function () {
"use strict";

const ETIQUETAS = { real: "Parece una foto real", ia: "Parece creada por IA", no_concluyente: "No estoy seguro" };
const COLORES = { real: "var(--real)", ia: "var(--ia)", no_concluyente: "var(--duda)" };
const $ = (id) => document.getElementById("det-" + id);
const TEMPERATURA = 1.0, MARGEN_INCIERTO = 0.10;
const PARCHE = 224, LADO_MAX = 1280, MAX_TESELAS = 24;
const MEDIA = [0.485, 0.456, 0.406], STD = [0.229, 0.224, 0.225];
const ORT_BASE = "static/detector/ort/", MODELO = "static/detector/modelo.onnx";
let sesion = null;
  function cargarOrt() {
    if (window.ort) return Promise.resolve();
    return new Promise((ok, mal) => {
      const s = document.createElement("script");
      s.src = ORT_BASE + "ort.min.js"; s.onload = ok; s.onerror = () => mal(new Error("No se pudo cargar onnxruntime-web (static/detector/ort)."));
      document.head.appendChild(s);
    });
  }

  async function obtenerSesion() {
    if (sesion) return sesion;
    progreso("Cargando el modelo…");
    await cargarOrt();
    window.ort.env.wasm.wasmPaths = new URL(ORT_BASE, document.baseURI).href; // import() exige URL absoluta
    window.ort.env.wasm.numThreads = 1;
    let r;
    try { r = await fetch(MODELO); } catch (e) {
      throw new Error("No se pudo cargar el modelo. Abre el portal con Iniciar_portal.bat e inténtalo de nuevo.");
    }
    if (!r.ok) throw new Error("no se encontró el modelo (" + r.status + ").");
    sesion = await window.ort.InferenceSession.create(new Uint8Array(await r.arrayBuffer()), { executionProviders: ["wasm"] });
    return sesion;
  }

  function lienzo(w, h) { const c = document.createElement("canvas"); c.width = w; c.height = h; return c; }

  // limitar() + asegurar_tam() de parches.py
  function preparar(bmp) {
    let w = bmp.width, h = bmp.height;
    if (Math.max(w, h) > LADO_MAX) { const e = LADO_MAX / Math.max(w, h); w = Math.round(w * e); h = Math.round(h * e); }
    if (Math.min(w, h) < PARCHE) { const e = PARCHE / Math.min(w, h); w = Math.max(PARCHE, Math.round(w * e)); h = Math.max(PARCHE, Math.round(h * e)); }
    const c = lienzo(w, h), x = c.getContext("2d");
    x.imageSmoothingQuality = "high"; x.drawImage(bmp, 0, 0, w, h);
    return c;
  }

  // teselas(): cuadrícula sin solape, <= MAX_TESELAS
  function posiciones(w, h) {
    let nx = Math.max(1, Math.floor(w / PARCHE)), ny = Math.max(1, Math.floor(h / PARCHE));
    while (nx * ny > MAX_TESELAS) { if (nx >= ny) nx--; else ny--; }
    const lin = (n, lim) => Array.from({ length: n }, (_, i) => (n === 1 ? 0 : Math.round((i * (lim - PARCHE)) / (n - 1))));
    const out = [];
    for (const y of lin(ny, h)) for (const x of lin(nx, w)) out.push([x, y]);
    return out;
  }

  async function tesela(base, x, y) {
    const c = lienzo(PARCHE, PARCHE);
    c.getContext("2d").drawImage(base, x, y, PARCHE, PARCHE, 0, 0, PARCHE, PARCHE);
    const blob = await new Promise((r) => c.toBlob(r, "image/jpeg", 0.9)); // mismo JPEG q90 del entrenamiento
    const bmp = await createImageBitmap(blob);
    const c2 = lienzo(PARCHE, PARCHE), x2 = c2.getContext("2d");
    x2.drawImage(bmp, 0, 0); bmp.close();
    return x2.getImageData(0, 0, PARCHE, PARCHE).data;
  }


  // ---- Escáner visual: la imagen se recorre zona por zona y cada zona se colorea al terminar ----
  const REDUCIDO = window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches;
  const esc = { fondo: null, pos: [], por: [], actual: -1, k: 1, raf: 0 };
  const pausa = (ms) => new Promise((r) => setTimeout(r, ms));
  function escDibujar(t) {
    const c = $("escanerLienzo"), x = c.getContext("2d"), k = esc.k, S = PARCHE * k;
    x.clearRect(0, 0, c.width, c.height); x.drawImage(esc.fondo, 0, 0, c.width, c.height);
    x.fillStyle = "rgba(6,6,8,.5)"; x.fillRect(0, 0, c.width, c.height);
    esc.pos.forEach(([px, py], i) => {
      const X = px * k, Y = py * k, p = esc.por[i];
      if (p !== undefined || i === esc.actual) { x.drawImage(esc.fondo, px, py, PARCHE, PARCHE, X, Y, S, S); }
      if (p !== undefined) {
        x.fillStyle = `rgba(${Math.round(255 * p)},${Math.round(200 * (1 - p))},60,.38)`; x.fillRect(X, Y, S, S);
        x.strokeStyle = "rgba(255,255,255,.55)"; x.lineWidth = 1; x.strokeRect(X + .5, Y + .5, S - 1, S - 1);
      } else if (i === esc.actual) {
        x.strokeStyle = "#fff"; x.lineWidth = 2; x.strokeRect(X + 1, Y + 1, S - 2, S - 2);
        if (!REDUCIDO) {
          const by = Y + ((t % 650) / 650) * S, g = x.createLinearGradient(0, by - 14, 0, by + 2);
          g.addColorStop(0, "rgba(255,255,255,0)"); g.addColorStop(1, "rgba(255,255,255,.85)");
          x.fillStyle = g; x.fillRect(X, by - 14, S, 16);
        }
      } else { x.strokeStyle = "rgba(255,255,255,.2)"; x.lineWidth = 1; x.strokeRect(X + .5, Y + .5, S - 1, S - 1); }
    });
  }
  function escBucle(t) { escDibujar(t); esc.raf = requestAnimationFrame(escBucle); }
  function escIniciar(base, pos) {
    const c = $("escanerLienzo"), w = Math.min(base.width, 900);
    c.width = w; c.height = Math.round(base.height * w / base.width); esc.k = w / base.width;
    Object.assign(esc, { fondo: base, pos, por: [], actual: -1 });
    $("resultado").classList.remove("visible"); $("escaner").hidden = false;
    try { $("escaner").scrollIntoView({ block: "center", behavior: REDUCIDO ? "auto" : "smooth" }); } catch (_) {}
    $("escanerBarra").style.width = "0%"; $("escanerTxt").textContent = "Preparando…";
    cancelAnimationFrame(esc.raf); esc.raf = requestAnimationFrame(escBucle);
  }
  function escZona(i, n) { esc.actual = i; $("escanerTxt").textContent = "Zona " + (i + 1) + " de " + n; $("escanerBarra").style.width = (i / n * 100) + "%"; }
  async function escCerrar(final) {
    if (final) { esc.actual = -1; $("escanerTxt").textContent = "Listo"; $("escanerBarra").style.width = "100%"; escDibujar(0); await pausa(REDUCIDO ? 0 : 700); }
    cancelAnimationFrame(esc.raf); $("escaner").hidden = true;
  }

  function softmax2(a, b) { const m = Math.max(a, b), ea = Math.exp(a - m), eb = Math.exp(b - m); return [ea / (ea + eb), eb / (ea + eb)]; }

  async function predecir(archivo) {
    const t0 = performance.now();
    const bmp = await createImageBitmap(archivo, { imageOrientation: "from-image" });
    const ancho = bmp.width, alto = bmp.height;
    const mini = lienzo(Math.max(1, Math.round(ancho * Math.min(1, 96 / Math.max(ancho, alto)))), Math.max(1, Math.round(alto * Math.min(1, 96 / Math.max(ancho, alto)))));
    mini.getContext("2d").drawImage(bmp, 0, 0, mini.width, mini.height);
    const miniatura = mini.toDataURL("image/jpeg", .7);
    const base = preparar(bmp); bmp.close();
    const pos = posiciones(base.width, base.height);
    const n = pos.length, plano = PARCHE * PARCHE;
    const s = await obtenerSesion(); // el modelo se carga antes de empezar el escáner
    escIniciar(base, pos);
    let m0 = 0, m1 = 0;
    const por = [], minZona = REDUCIDO ? 0 : Math.max(80, Math.round(1400 / n));
    try {
      for (let i = 0; i < n; i++) {
        const tz = performance.now();
        escZona(i, n);
        await pausa(0); // deja pintar el cuadro de la zona actual
        const px = await tesela(base, pos[i][0], pos[i][1]);
        const datos = new Float32Array(3 * plano);
        for (let k = 0; k < plano; k++) for (let c = 0; c < 3; c++) datos[c * plano + k] = (px[k * 4 + c] / 255 - MEDIA[c]) / STD[c];
        const salida = (await s.run({ x: new window.ort.Tensor("float32", datos, [1, 3, PARCHE, PARCHE]) })).logits.data;
        m0 += salida[0] / n; m1 += salida[1] / n;
        const pz = softmax2(salida[0] / TEMPERATURA, salida[1] / TEMPERATURA)[1];
        por.push(pz); esc.por[i] = pz;
        const resto = minZona - (performance.now() - tz); if (resto > 0) await pausa(resto);
      }
    } catch (e) { await escCerrar(false); throw e; }
    await escCerrar(true);
    const [real, ia] = softmax2(m0 / TEMPERATURA, m1 / TEMPERATURA);
    return { base, pos, por, real, ia, ancho, alto, miniatura, ms: Math.round(performance.now() - t0), n };
  }

  // Mapa de calor continuo: la probabilidad de cada zona se interpola por TODA la imagen (sin huecos entre zonas).
  function dibujarMapa(r) {
    const W = r.base.width, H = r.base.height, paso = 8, gw = Math.ceil(W / paso), gh = Math.ceil(H / paso);
    const calor = lienzo(gw, gh), cx = calor.getContext("2d"), datos = cx.createImageData(gw, gh);
    const centros = r.pos.map(([x, y], i) => [x + PARCHE / 2, y + PARCHE / 2, r.por[i]]), eps = (PARCHE / 4) ** 2;
    for (let gy = 0; gy < gh; gy++) for (let gx = 0; gx < gw; gx++) {
      const px = (gx + .5) * paso, py = (gy + .5) * paso;
      let sw = 0, sp = 0;
      for (const [zx, zy, p] of centros) { const w = 1 / Math.pow((px - zx) ** 2 + (py - zy) ** 2 + eps, 1.5); sw += w; sp += w * p; }
      const p = sp / sw, o = (gy * gw + gx) * 4;
      datos.data[o] = Math.round(255 * p); datos.data[o + 1] = Math.round(200 * (1 - p)); datos.data[o + 2] = 60; datos.data[o + 3] = 120;
    }
    cx.putImageData(datos, 0, 0);
    const c = lienzo(W, H), x = c.getContext("2d");
    x.drawImage(r.base, 0, 0);
    x.imageSmoothingEnabled = true; x.imageSmoothingQuality = "high";
    x.drawImage(calor, 0, 0, W, H); // al ampliar se suaviza: cobertura total de la imagen
    return c.toDataURL("image/jpeg", 0.85);
  }


const CLAVE = "detector_historial_v1";
let original = null, mapa = null, stream = null, historial = [], cola = [], procesando = false;
let total = 0, completadas = 0;
try { const guardado = JSON.parse(localStorage.getItem(CLAVE) || "[]"); if (Array.isArray(guardado)) historial = guardado.slice(0, 50); } catch (_) { historial = []; }
function mostrarError(msg) { const e = $("error"); e.textContent = msg; e.style.display = msg ? "block" : "none"; }
function pct(x) { return (Number(x) * 100).toFixed(1) + " %"; }
function cargando(on) { $("carga").classList.toggle("visible", on); $("estado").classList.toggle("visible", on); }
function progreso(mensaje = "Revisando…") { $("estado").textContent = mensaje + " " + completadas + "/" + total; $("carga").style.setProperty("--progreso", (total ? completadas / total * 100 : 0) + "%"); }
function guardar() { try { localStorage.setItem(CLAVE, JSON.stringify(historial)); } catch (_) { mostrarError("No se pudo guardar el historial en este dispositivo; sigue disponible durante esta sesión."); } }
function pintar(datos, item) {
  $("veredicto").textContent = "" + (ETIQUETAS[datos.clase] || datos.clase);
  $("tarjetaResultado").dataset.clase = datos.clase;
  $("veredicto").style.color = COLORES[datos.clase] || "inherit";
  const dudoso = datos.clase === "no_concluyente";
  $("cifra").replaceChildren(document.createTextNode(String(Math.round((dudoso ? datos.probabilidades.ia : datos.confianza) * 100))));
  const sup = document.createElement("sup"); sup.textContent = "%"; $("cifra").append(sup);
  $("unidad").textContent = dudoso ? "La imagen está en la zona de duda. No puedo distinguirla con seguridad." : `Estoy un ${Math.round(datos.confianza * 100)} % seguro de que ${datos.clase === "real" ? "es real" : "fue creada por IA"}.`;
  $("explicacion").textContent = dudoso ? "Las señales no son suficientemente claras para decidir. Busca otras pistas o una fuente de confianza." : datos.clase === "real" ? "La imagen tiene señales que se parecen a las de una foto real. Comprueba también de dónde viene." : "La imagen tiene señales que se parecen a las de una imagen creada por IA. Comprueba también de dónde viene.";
  const cont = $("barras"); cont.replaceChildren();
  Object.entries(datos.probabilidades).sort((a, b) => b[1] - a[1]).forEach(([c, p]) => {
    const barra = document.createElement("div"); barra.className = "barra";
    const fila = document.createElement("div"); fila.className = "fila";
    const n = document.createElement("span"); n.textContent = ETIQUETAS[c] || c;
    const v = document.createElement("span"); v.textContent = pct(p); fila.append(n, v);
    const pista = document.createElement("div"); pista.className = "pista";
    const rel = document.createElement("div"); rel.className = "relleno"; rel.style.background = COLORES[c] || "var(--texto)";
    pista.append(rel); barra.append(fila, pista); cont.append(barra); requestAnimationFrame(() => { rel.style.width = (p * 100) + "%"; });
  });
  const valor = Math.max(0, Math.min(100, Number(datos.probabilidades.ia) * 100));
  $("medidor").setAttribute("aria-valuenow", valor.toFixed(1)); $("medidor").setAttribute("aria-valuetext", pct(datos.probabilidades.ia)); $("marcador").style.left = valor + "%";
  $("meta").textContent = `Imagen: ${item.ancho} × ${item.alto} píxeles · ${(item.tamano / 1024).toFixed(1)} KB · ${item.formato} · ${datos.teselas} teselas · ${datos.ms} ms`;
  $("avisoCalidad").hidden = !item.calidad; $("avisoFoto").hidden = !item.foto;
}
function actualizarImagen() { $("imagen").src = ($("verMapa").checked && mapa) ? mapa : original; }
function seleccionar(item) { original = item.original || item.miniatura; mapa = item.mapa || null; $("resultado").classList.add("visible"); pintar(item.datos, item); actualizarImagen(); }
function renderHistorial() {
  const lista = $("historial"); lista.replaceChildren();
  const vacio = document.createElement("li"); vacio.id = "det-vacio"; vacio.className = "vacio"; vacio.style.border = "0"; vacio.textContent = "Aún no has revisado ninguna imagen."; vacio.hidden = historial.length > 0; lista.append(vacio);
  const cuentas = { ia: 0, real: 0, no_concluyente: 0 }, bins = Array(10).fill(0);
  historial.forEach(item => {
    const datos = item.datos; if (!datos || !datos.probabilidades) return;
    if (datos.clase in cuentas) cuentas[datos.clase]++;
    const indice = Math.max(0, Math.min(9, Math.floor(Number(datos.probabilidades.ia) * 10))); if (Number.isFinite(indice)) bins[indice]++;
    const li = document.createElement("li"), boton = document.createElement("button"); boton.type = "button"; boton.className = "hist-boton"; boton.setAttribute("aria-label", "Ver resultado de " + item.nombre);
    const img = document.createElement("img"); img.src = item.miniatura; img.alt = "";
    const nom = document.createElement("span"); nom.className = "nom"; nom.textContent = item.nombre;
    const res = document.createElement("span"); res.className = "res"; res.style.color = COLORES[datos.clase] || "inherit"; res.textContent = (ETIQUETAS[datos.clase] || datos.clase) + " · " + pct(datos.confianza);
    boton.append(img, nom, res); boton.addEventListener("click", () => seleccionar(item)); li.append(boton); lista.append(li);
  });
  $("bloqueResumen").hidden = !historial.length;
  const n = historial.length, q = (k, u, p) => `${k} ${k === 1 ? u : p}`;
  $("resumen").textContent = [`Has revisado ${q(n, "Imagen", "Imágenes")}`, q(cuentas.real, "Real", "Reales"), `${cuentas.ia} de IA`, q(cuentas.no_concluyente, "Dudosa", "Dudosas")].join("\n");
  const h = $("histograma"); h.replaceChildren(); const max = Math.max(1, ...bins);
  bins.forEach((cantidad, i) => { const b = document.createElement("span"); b.style.height = (cantidad / max * 100) + "%"; const f = i <= 4 ? (4 - i) / 4 : (i - 5) / 4; b.style.background = `color-mix(in srgb, var(${i <= 4 ? "--real" : "--ia"}) ${Math.round(f * 100)}%, #77777d)`; b.title = `${i * 10}–${(i + 1) * 10} %: ${cantidad}`; h.append(b); });
  h.setAttribute("aria-label", "Cantidad de imágenes en cada parte de la escala, de real a creada por IA: " + bins.join(", "));
}
async function analizar(archivo, foto = false) {
  try {
    if (archivo.size > 20 * 1024 * 1024) throw new Error("La imagen supera el límite de 20 MB.");
    if (location.protocol === "file:") throw new Error("Abre el portal con Iniciar_portal.bat para analizar imágenes.");
    const r = await predecir(archivo);
    const clase = Number(Math.abs(r.ia - 0.5).toFixed(9)) < MARGEN_INCIERTO ? "no_concluyente" : (r.ia >= 0.5 ? "ia" : "real");
    const datos = { clase, confianza: Math.max(r.real, r.ia), probabilidades: { real: r.real, ia: r.ia }, teselas: r.n, ms: r.ms };
    const item = { nombre: archivo.name || "imagen", datos, miniatura: r.miniatura, ancho: r.ancho, alto: r.alto, tamano: archivo.size, formato: archivo.type || "desconocido", calidad: Math.min(r.ancho, r.alto) < 448 || (archivo.size < 60 * 1024 && r.ancho * r.alto > 500000) || /whatsapp/i.test(archivo.name || ""), foto, original: URL.createObjectURL(archivo), mapa: dibujarMapa(r) };
    historial.unshift(item);
    if (historial.length > 50) { const anterior = historial.pop(); if (anterior.original) URL.revokeObjectURL(anterior.original); }
    seleccionar(item); renderHistorial();
    try { localStorage.setItem(CLAVE, JSON.stringify(historial.map(({ original, mapa, ...resto }) => resto))); } catch (_) { mostrarError("No se pudo guardar el historial en este dispositivo; sigue disponible durante esta sesión."); }
  } catch (e) { mostrarError((archivo.name || "Imagen") + ": " + (e.message || "No se pudo revisar la imagen. Prueba con otra imagen.")); }
}
async function encolar(archivos, foto = false) {
  const nuevos = Array.from(archivos).filter(f => f && (f.type.startsWith("image/") || /\.(jpe?g|png|webp|gif|bmp|avif)$/i.test(f.name || "")));
  if (!nuevos.length) { mostrarError("Ese archivo no es una imagen. Prueba con JPG, PNG o WebP."); return; }
  mostrarError(""); if (!procesando) { total = 0; completadas = 0; } total += nuevos.length; cola.push(...nuevos.map(archivo => ({ archivo, foto })));
  if (procesando) { progreso(); return; }
  procesando = true; cargando(true); progreso();
  while (cola.length) { const siguiente = cola.shift(); await analizar(siguiente.archivo, siguiente.foto); completadas++; progreso(); }
  procesando = false; cargando(false); $("estado").classList.add("visible"); $("estado").textContent = `Finalizado · ${completadas}/${total}`;
}
async function leerEntrada(entrada) {
  if (entrada.isFile) return new Promise(resolve => entrada.file(f => resolve([f]), () => resolve([])));
  if (!entrada.isDirectory) return [];
  const lector = entrada.createReader(), entradas = [];
  while (true) { const lote = await new Promise(resolve => lector.readEntries(resolve, () => resolve([]))); if (!lote.length) break; entradas.push(...lote); }
  return (await Promise.all(entradas.map(leerEntrada))).flat();
}
$("archivo").addEventListener("change", e => { encolar(e.target.files); e.target.value = ""; });
$("pegarImagen").addEventListener("click", async () => {
  try {
    if (!navigator.clipboard || !navigator.clipboard.read) throw new Error();
    const items = await navigator.clipboard.read(); const archivos = [];
    for (const item of items) { const tipo = item.types.find(t => t.startsWith("image/")); if (tipo) archivos.push(new File([await item.getType(tipo)], "imagen-pegada.png", { type: tipo })); }
    if (archivos.length) encolar(archivos); else mostrarError("No hay una imagen copiada. Copia una imagen y vuelve a intentarlo.");
  } catch (_) { mostrarError("Para pegar una imagen, cópiala y pulsa Ctrl+V en esta página."); }
});
$("verMapa").addEventListener("change", actualizarImagen);
const zona = $("zona");
zona.addEventListener("keydown", e => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); $("archivo").click(); } });
["dragenter", "dragover"].forEach(ev => zona.addEventListener(ev, e => { e.preventDefault(); zona.classList.add("sobre"); }));
["dragleave", "drop"].forEach(ev => zona.addEventListener(ev, e => { e.preventDefault(); zona.classList.remove("sobre"); }));
zona.addEventListener("drop", async e => { const items = Array.from(e.dataTransfer.items || []); const entradas = items.map(i => i.webkitGetAsEntry && i.webkitGetAsEntry()).filter(Boolean); const archivos = entradas.length ? (await Promise.all(entradas.map(leerEntrada))).flat() : Array.from(e.dataTransfer.files); encolar(archivos); });
document.addEventListener("paste", e => { if (document.getElementById("sec-detector").classList.contains("d-none")) return; const archivos = Array.from(e.clipboardData?.items || []).filter(i => i.type.startsWith("image/")).map(i => i.getAsFile()).filter(Boolean); if (archivos.length) { e.preventDefault(); encolar(archivos); } });
function descargar(contenido, tipo, nombre) { const url = URL.createObjectURL(new Blob([contenido], { type: tipo })); const a = document.createElement("a"); a.href = url; a.download = nombre; a.click(); setTimeout(() => URL.revokeObjectURL(url), 1000); }
$("borrarHistorial").addEventListener("click", () => { historial.forEach(i => { if (i.original) URL.revokeObjectURL(i.original); }); historial = []; guardar(); renderHistorial(); $("resultado").classList.remove("visible"); $("avisoCalidad").hidden = true; $("avisoFoto").hidden = true; });
$("exportarJSON").addEventListener("click", () => descargar(JSON.stringify(historial.map(({ original, mapa, ...resto }) => resto), null, 2), "application/json", "historial.json"));
$("exportarCSV").addEventListener("click", () => { const filas = [["nombre", "clase", "confianza", "probabilidad_ia", "probabilidad_real", "ancho", "alto", "bytes", "formato", "teselas", "ms"]]; historial.forEach(i => filas.push([i.nombre, i.datos.clase, i.datos.confianza, i.datos.probabilidades.ia, i.datos.probabilidades.real, i.ancho, i.alto, i.tamano, i.formato, Array.isArray(i.datos.teselas) ? i.datos.teselas.length : (i.datos.teselas ?? ""), i.datos.ms])); const csv = filas.map(f => f.map(v => '"' + String(v ?? "").replace(/"/g, '""') + '"').join(",")).join("\r\n"); descargar("\ufeff" + csv, "text/csv;charset=utf-8", "historial.csv"); });
function cerrarCamara() { if (stream) stream.getTracks().forEach(t => t.stop()); stream = null; $("vistaPrevia").srcObject = null; $("camara").hidden = true; }
$("tomarFoto").addEventListener("click", async () => { cerrarCamara(); mostrarError(""); if (!window.isSecureContext || !navigator.mediaDevices?.getUserMedia) { mostrarError("La cámara necesita una conexión HTTPS o localhost y un navegador compatible."); return; } try { stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: { ideal: "environment" } }, audio: false }); $("vistaPrevia").srcObject = stream; $("camara").hidden = false; } catch (e) { mostrarError(e.name === "NotAllowedError" ? "Permiso de cámara denegado. Actívalo en el navegador." : "No se pudo abrir la cámara: " + (e.message || e.name)); cerrarCamara(); } });
$("cancelarCamara").addEventListener("click", cerrarCamara);
$("capturar").addEventListener("click", () => { const video = $("vistaPrevia"); if (!video.videoWidth || !video.videoHeight) { mostrarError("La cámara aún no está lista."); return; } const canvas = document.createElement("canvas"); canvas.width = video.videoWidth; canvas.height = video.videoHeight; canvas.getContext("2d").drawImage(video, 0, 0); cerrarCamara(); $("avisoFoto").hidden = false; canvas.toBlob(blob => { if (blob) encolar([new File([blob], "foto.jpg", { type: "image/jpeg" })], true); else mostrarError("No se pudo capturar la foto."); }, "image/jpeg", .9); });
window.addEventListener("pagehide", cerrarCamara);
renderHistorial();

$("avisoArchivo").hidden = location.protocol !== "file:";

})();
