// Pantalla del chatbot legal. Muestra y reenvía: las reglas están en la API.
const API = "/api/legal";
const AVISOS = {
  FALTA_DATO: "Falta un dato",
  LEY_ABIERTA: "La ley no lo define",
  NO_CUBIERTA: "Sin respuesta en el Código",
};
const CAMPOS = { articulo: "Artículo", capitulo: "Capítulo", libro: "Libro" };

const $ = (id) => document.getElementById(id);
const bienvenida = $("bienvenida");

let conversacion = "";
let filtro = {};
let ocupada = false;

// Siempre con textContent: nada de lo que llega se interpreta como HTML.
function crear(etiqueta, clase = "", texto = "") {
  const nodo = document.createElement(etiqueta);
  if (clase) nodo.className = clase;
  nodo.textContent = texto;
  if (etiqueta === "button") nodo.type = "button";
  return nodo;
}

function describir(f) {
  return Object.keys(CAMPOS).filter((c) => f[c]).map((c) => `${CAMPOS[c]}: ${f[c]}`).join(" · ");
}

function ocupar(si) {
  ocupada = si;
  for (const boton of document.querySelectorAll("#enviar, #nueva, #lista button, #ejemplos button, .reintentar")) {
    boton.disabled = si;
  }
}

// --- Artículos ---

function mostrarArticulos({ articulos, citadas }, elegido = "") {
  $("titulo-articulos").textContent = citadas || !articulos.length ? "Artículos citados" : "Artículos más cercanos";
  $("sin-articulos").hidden = articulos.length > 0;
  $("articulos").replaceChildren(...articulos.map((a) => {
    const ficha = crear("article", a.numero === elegido ? "elegido" : "");
    ficha.append(
      crear("h3", "", `Art. ${a.numero}. ${a.titulo}`),
      crear("p", "norma", a.norma + (a.ultima_modificacion ? `. Última modificación: ${a.ultima_modificacion}` : "")),
      crear("p", "texto", a.texto),
    );
    if (a.url.startsWith("https://")) {
      const enlace = crear("a", "", "Ver en la fuente oficial");
      Object.assign(enlace, { href: a.url, target: "_blank", rel: "noopener" });
      ficha.append(enlace);
    }
    return ficha;
  }));
  $("articulos").querySelector(".elegido")?.scrollIntoView({ block: "nearest" });
}

// --- Turnos ---

function agregarTurno(pregunta, conFiltro) {
  const nodo = crear("section", "turno");
  const burbuja = crear("p", "pregunta", pregunta);
  if (describir(conFiltro)) burbuja.append(crear("small", "", describir(conFiltro)));
  const etiqueta = crear("p", "etiqueta");
  etiqueta.hidden = true;
  const respuesta = crear("p", "respuesta");
  nodo.append(burbuja, etiqueta, respuesta);
  bienvenida.hidden = true;
  $("turnos").append(nodo);
  return { nodo, etiqueta, respuesta };
}

function etiquetar(turno, etiqueta) {
  turno.etiqueta.textContent = AVISOS[etiqueta] ?? "";
  turno.etiqueta.hidden = !AVISOS[etiqueta];
}

// Convierte las citas en botones y los **destacados** en negrita.
function terminarTurno(turno, texto, fuentes) {
  const numeros = new Set(fuentes.articulos.map((a) => a.numero));
  turno.respuesta.replaceChildren(...texto.split(/(\[art\. [^\]]+\]|\*\*[^*]+\*\*)/).map((parte) => {
    if (parte.startsWith("**")) return crear("strong", "", parte.slice(2, -2));
    const numero = parte.match(/^\[art\. (.+)\]$/)?.[1];
    if (!numeros.has(numero)) return parte;
    const cita = crear("button", "cita", `art. ${numero}`);
    cita.addEventListener("click", () => mostrarArticulos(fuentes, numero));
    return cita;
  }));
  if (fuentes.articulos.length && !fuentes.citadas) {
    const ver = crear("button", "ver", "Ver los artículos más cercanos");
    ver.addEventListener("click", () => {
      mostrarArticulos(fuentes);
      $("titulo-articulos").scrollIntoView({ block: "nearest" });
    });
    turno.nodo.append(ver);
  }
}

// --- Consulta ---

async function* eventos(respuesta) {
  const lector = respuesta.body.pipeThrough(new TextDecoderStream()).getReader();
  let pendiente = "";
  for (;;) {
    const { done, value } = await lector.read();
    if (done) return;
    const bloques = (pendiente + value).split("\n\n");
    pendiente = bloques.pop();
    for (const bloque of bloques) {
      const [, tipo, datos] = bloque.match(/^event: (.+)\ndata: (.+)$/);
      yield [tipo, JSON.parse(datos)];
    }
  }
}

async function preguntar(pregunta, conFiltro) {
  const turno = agregarTurno(pregunta, conFiltro);
  const zona = $("turnos");
  const seguir = () => (zona.scrollTop = zona.scrollHeight);
  turno.respuesta.textContent = "Buscando artículos…";
  turno.respuesta.classList.add("espera");
  turno.nodo.setAttribute("aria-busy", "true");
  turno.nodo.setAttribute("aria-live", "polite");
  ocupar(true);
  turno.nodo.scrollIntoView({ block: "end" });

  let texto = "";
  let fuentes = { articulos: [], citadas: false };
  let falla = "No pude hablar con Janus. Fijate que el chatbot esté funcionando y probá de nuevo.";
  try {
    const respuesta = await fetch(`${API}/consultas`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ pregunta, conversacion, filtro: conFiltro }),
    });
    if (!respuesta.ok) throw new Error(respuesta.status);
    for await (const [tipo, datos] of eventos(respuesta)) {
      // Acompaña el texto solo si la persona no subió a leer otra cosa.
      const alFinal = zona.scrollHeight - zona.scrollTop - zona.clientHeight < 80;
      if (tipo === "inicio") conversacion = datos.conversacion;
      else if (tipo === "etiqueta") etiquetar(turno, datos.etiqueta);
      else if (tipo === "texto") {
        texto += datos.texto;
        turno.respuesta.classList.remove("espera");
        turno.respuesta.textContent = texto;
      } else if (tipo === "fuentes") fuentes = datos;
      else if (tipo === "error") falla = datos.mensaje;
      else if (tipo === "fin") falla = "";
      if (alFinal) seguir();
    }
  } catch (error) {
    console.error(error);
  }

  turno.nodo.removeAttribute("aria-busy");
  turno.respuesta.classList.remove("espera");
  if (falla) {
    if (!texto) turno.respuesta.textContent = "";
    const reintentar = crear("button", "reintentar", "Reintentar");
    reintentar.addEventListener("click", () => {
      turno.nodo.remove();
      preguntar(pregunta, conFiltro);
    });
    turno.nodo.append(crear("p", "falla", falla), reintentar);
  } else {
    terminarTurno(turno, texto, fuentes);
    mostrarArticulos(fuentes);
    history.replaceState(null, "", `#${conversacion}`);
    await listar();
  }
  ocupar(false);
  turno.nodo.scrollIntoView({ block: "end" });
}

// --- Conversaciones guardadas ---

async function listar() {
  try {
    const respuesta = await fetch(`${API}/conversaciones`);
    if (!respuesta.ok) throw new Error(respuesta.status);
    const guardadas = await respuesta.json();
    $("sin-conversaciones").hidden = guardadas.length > 0;
    $("lista").replaceChildren(...guardadas.map(({ id, titulo, fecha }) => {
      const boton = crear("button");
      const cuando = crear("time", "", new Date(fecha).toLocaleString("es-AR", { dateStyle: "short", timeStyle: "short" }));
      cuando.dateTime = fecha;
      boton.append(crear("span", "", titulo), cuando);
      boton.title = titulo;
      boton.dataset.id = id;
      boton.addEventListener("click", () => (location.hash = id));
      const item = crear("li");
      item.append(boton);
      return item;
    }));
  } catch (error) {
    console.error(error);
    $("sin-conversaciones").hidden = false;
    $("sin-conversaciones").textContent = "No pude traer las conversaciones guardadas.";
  }
  marcarActual();
}

function marcarActual() {
  for (const boton of document.querySelectorAll("#lista button")) {
    if (boton.dataset.id === conversacion) boton.setAttribute("aria-current", "true");
    else boton.removeAttribute("aria-current");
  }
}

function vaciar() {
  conversacion = "";
  for (const nodo of document.querySelectorAll(".turno, #turnos > .falla")) nodo.remove();
  bienvenida.hidden = false;
  mostrarArticulos({ articulos: [], citadas: false });
  marcarActual();
}

async function abrir(id) {
  vaciar();
  if (!id) return;
  bienvenida.hidden = true;
  ocupar(true);
  try {
    const respuesta = await fetch(`${API}/conversaciones/${encodeURIComponent(id)}`);
    if (!respuesta.ok) throw new Error(respuesta.status);
    conversacion = id;
    let ultima;
    for (const t of await respuesta.json()) {
      const turno = agregarTurno(t.pregunta, t.filtro);
      etiquetar(turno, t.etiqueta);
      terminarTurno(turno, t.respuesta, t);
      ultima = t;
    }
    mostrarArticulos(ultima);
    $("turnos").lastElementChild.scrollIntoView({ block: "end" });
  } catch (error) {
    console.error(error);
    vaciar();
    bienvenida.hidden = true;
    $("turnos").append(crear("p", "falla", "No pude abrir esa conversación."));
  }
  ocupar(false);
  marcarActual();
  verConversaciones(false);
}

function verConversaciones(si) {
  $("conversaciones").classList.toggle("abierta", si);
  $("ver-conversaciones").setAttribute("aria-expanded", si);
}

// --- Filtros: los pone y los quita siempre la persona ---

function mostrarFiltros() {
  $("filtros").replaceChildren(...Object.keys(CAMPOS).filter((c) => filtro[c]).map((c) => {
    const boton = crear("button", "", `${CAMPOS[c]}: ${filtro[c]} ×`);
    boton.setAttribute("aria-label", `Quitar filtro ${CAMPOS[c]}: ${filtro[c]}`);
    boton.addEventListener("click", () => {
      delete filtro[c];
      mostrarFiltros();
    });
    return boton;
  }));
}

function verNuevoFiltro(si) {
  $("nuevo-filtro").hidden = !si;
  $("agregar-filtro").setAttribute("aria-expanded", si);
  (si ? $("valor") : $("pregunta")).focus();
}

$("agregar-filtro").addEventListener("click", () => verNuevoFiltro($("nuevo-filtro").hidden));
$("campo").addEventListener("change", () => ($("valor").placeholder = $("campo").selectedOptions[0].dataset.ejemplo));
$("nuevo-filtro").addEventListener("submit", (e) => {
  e.preventDefault();
  const valor = $("valor").value.trim();
  if (!valor) return;
  filtro[$("campo").value] = valor;
  $("valor").value = "";
  mostrarFiltros();
  verNuevoFiltro(false);
});

// --- Entradas ---

$("consulta").addEventListener("submit", (e) => {
  e.preventDefault();
  const pregunta = $("pregunta").value.trim();
  if (!pregunta || ocupada) return;
  $("pregunta").value = "";
  preguntar(pregunta, { ...filtro });
});
$("pregunta").addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey && !e.isComposing) {
    e.preventDefault();
    $("consulta").requestSubmit();
  }
});
for (const ejemplo of document.querySelectorAll("#ejemplos button")) {
  ejemplo.addEventListener("click", () => preguntar(ejemplo.textContent, { ...filtro }));
}
$("nueva").addEventListener("click", () => {
  history.replaceState(null, "", location.pathname);
  vaciar();
  $("pregunta").focus();
});
$("ver-conversaciones").addEventListener("click", () => verConversaciones(!$("conversaciones").classList.contains("abierta")));
addEventListener("hashchange", () => {
  // Mientras responde no se cambia de conversación: la respuesta quedaría en otra.
  if (ocupada) history.replaceState(null, "", conversacion ? `#${conversacion}` : location.pathname);
  else abrir(location.hash.slice(1));
});

abrir(location.hash.slice(1));
listar();
