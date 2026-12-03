/* Detector de imágenes IA (real vs generada) — corre 100 % en el navegador con onnxruntime-web.
   Mismo método que detector_ia/parches.py: teselas de 224x224 a resolución nativa (JPEG q90),
   media de logits de todas las teselas -> probabilidad de IA. */
(function () {
  "use strict";
  const PARCHE = 224, LADO_MAX = 1280, MAX_TESELAS = 24;
  const MEDIA = [0.485, 0.456, 0.406], STD = [0.229, 0.224, 0.225];
  const ORT_BASE = "static/detector/ort/"; // onnxruntime-web 1.20.1 autoalojado (sin depender de CDN)
  const MODELO = "static/detector/modelo.onnx";
  const ETIQUETAS = { real: "Real", ia: "Generada por IA" };
  const COLORES = { real: "var(--real)", ia: "var(--ia)" };
  const $ = (id) => document.getElementById(id);
  let sesion = null, original = null, mapa = null;

  const pct = (x) => (x * 100).toFixed(1) + " %";
  const error = (m) => { const e = $("det-error"); e.textContent = m; e.style.display = m ? "block" : "none"; };
  const estado = (m) => { $("det-carga").classList.toggle("visible", !!m); const s = $("det-estado"); s.textContent = m; s.classList.toggle("visible", !!m); };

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
    estado("Cargando el modelo (43 MB, solo la primera vez)…");
    await cargarOrt();
    window.ort.env.wasm.wasmPaths = new URL(ORT_BASE, document.baseURI).href; // import() exige URL absoluta
    window.ort.env.wasm.numThreads = 1;
    let r;
    try { r = await fetch(MODELO); } catch (e) {
      throw new Error("no se pudo descargar el modelo. Abre el portal con «python app.py» (http://127.0.0.1:5000), no con doble clic en index.html.");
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
    x2.drawImage(bmp, 0, 0);
    return x2.getImageData(0, 0, PARCHE, PARCHE).data;
  }

  function softmax2(a, b) { const m = Math.max(a, b), ea = Math.exp(a - m), eb = Math.exp(b - m); return [ea / (ea + eb), eb / (ea + eb)]; }

  async function predecir(archivo) {
    const t0 = performance.now();
    const bmp = await createImageBitmap(archivo);
    const base = preparar(bmp);
    const pos = posiciones(base.width, base.height);
    const n = pos.length, plano = PARCHE * PARCHE;
    const datos = new Float32Array(n * 3 * plano);
    for (let i = 0; i < n; i++) {
      const px = await tesela(base, pos[i][0], pos[i][1]);
      const o = i * 3 * plano;
      for (let k = 0; k < plano; k++) for (let c = 0; c < 3; c++) datos[o + c * plano + k] = (px[k * 4 + c] / 255 - MEDIA[c]) / STD[c];
    }
    const s = await obtenerSesion();
    estado("Analizando " + n + " teselas…");
    await new Promise((r) => setTimeout(r, 30));
    const salida = (await s.run({ x: new window.ort.Tensor("float32", datos, [n, 3, PARCHE, PARCHE]) })).logits.data;
    let m0 = 0, m1 = 0;
    const por = [];
    for (let i = 0; i < n; i++) { m0 += salida[i * 2] / n; m1 += salida[i * 2 + 1] / n; por.push(softmax2(salida[i * 2], salida[i * 2 + 1])[1]); }
    const [real, ia] = softmax2(m0, m1);
    return { base, pos, por, real, ia, ms: Math.round(performance.now() - t0), n };
  }

  function dibujarMapa(r) {
    const c = lienzo(r.base.width, r.base.height), x = c.getContext("2d");
    x.drawImage(r.base, 0, 0);
    r.pos.forEach(([px, py], i) => {
      const p = r.por[i];
      x.fillStyle = `rgba(${Math.round(255 * p)},${Math.round(200 * (1 - p))},60,0.38)`;
      x.fillRect(px, py, PARCHE, PARCHE);
      x.strokeStyle = "rgba(255,255,255,0.5)"; x.strokeRect(px + .5, py + .5, PARCHE - 1, PARCHE - 1);
    });
    return c.toDataURL("image/jpeg", 0.85);
  }

  function pintar(r) {
    const clase = r.ia >= 0.5 ? "ia" : "real", conf = Math.max(r.ia, r.real);
    $("det-veredicto").textContent = ETIQUETAS[clase];
    $("det-veredicto").style.color = COLORES[clase];
    $("det-cifra").innerHTML = Math.round(conf * 100) + "<sup>%</sup>";
    const cont = $("det-barras"); cont.replaceChildren();
    [["real", r.real], ["ia", r.ia]].sort((a, b) => b[1] - a[1]).forEach(([c, p]) => {
      const barra = document.createElement("div"); barra.className = "barra";
      const fila = document.createElement("div"); fila.className = "fila";
      const a = document.createElement("span"); a.textContent = ETIQUETAS[c];
      const b = document.createElement("span"); b.textContent = pct(p);
      fila.append(a, b);
      const pista = document.createElement("div"); pista.className = "pista";
      const rel = document.createElement("div"); rel.className = "relleno"; rel.style.background = COLORES[c];
      pista.append(rel); barra.append(fila, pista); cont.append(barra);
      requestAnimationFrame(() => { rel.style.width = p * 100 + "%"; });
    });
    $("det-meta").textContent = r.ms + " ms · " + r.n + " teselas a resolución nativa · en tu navegador";
    return { clase, conf };
  }

  function historial(nombre, v, mini) {
    $("det-vacio").style.display = "none";
    const li = document.createElement("li");
    const img = document.createElement("img"); img.src = mini; img.alt = "";
    const nom = document.createElement("span"); nom.className = "nom"; nom.textContent = nombre;
    const res = document.createElement("span"); res.className = "res"; res.style.color = COLORES[v.clase];
    res.textContent = ETIQUETAS[v.clase] + " · " + pct(v.conf);
    li.append(img, nom, res);
    $("det-historial").prepend(li);
  }

  function actualizarImagen() { $("det-imagen").src = $("det-verMapa").checked && mapa ? mapa : original; }

  async function analizar(archivo) {
    error("");
    if (!archivo.type.startsWith("image/")) { error("El archivo no es una imagen."); return; }
    if (archivo.size > 20 * 1024 * 1024) { error("La imagen supera 20 MB."); return; }
    try {
      estado("Preparando la imagen…");
      const r = await predecir(archivo);
      if (original) URL.revokeObjectURL(original);
      original = URL.createObjectURL(archivo);
      mapa = dibujarMapa(r);
      $("det-resultado").classList.add("visible");
      const v = pintar(r); actualizarImagen();
      historial(archivo.name || "imagen", v, original);
    } catch (e) {
      error("No se pudo analizar: " + (e && e.message ? e.message : e));
    } finally { estado(""); }
  }

  function iniciar() {
    const zona = $("det-zona"); if (!zona) return;
    $("det-archivo").addEventListener("change", (e) => { if (e.target.files[0]) analizar(e.target.files[0]); e.target.value = ""; });
    $("det-verMapa").addEventListener("change", actualizarImagen);
    ["dragenter", "dragover"].forEach((ev) => zona.addEventListener(ev, (e) => { e.preventDefault(); zona.classList.add("sobre"); }));
    ["dragleave", "drop"].forEach((ev) => zona.addEventListener(ev, (e) => { e.preventDefault(); zona.classList.remove("sobre"); }));
    zona.addEventListener("drop", (e) => { const f = e.dataTransfer.files[0]; if (f) analizar(f); });
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", iniciar); else iniciar();
})();
