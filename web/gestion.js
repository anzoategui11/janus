// Lo que comparten las pantallas de políticas y de alertas.
const API = "/api/principal";

export const $ = (id) => document.getElementById(id);

// Siempre con textContent: nada de lo que llega se interpreta como HTML.
export function crear(etiqueta, clase = "", texto = "") {
  const nodo = document.createElement(etiqueta);
  if (clase) nodo.className = clase;
  nodo.textContent = texto;
  if (etiqueta === "button") nodo.type = "button";
  return nodo;
}

export function enlace(url, texto) {
  if (!url.startsWith("https://")) return crear("span", "", texto);
  return Object.assign(crear("a", "", texto), { href: url, target: "_blank", rel: "noopener" });
}

export const fecha = (iso) =>
  new Date(iso).toLocaleString("es-AR", { dateStyle: "short", timeStyle: "short", hour12: false, timeZone: "America/Argentina/Buenos_Aires" });

export async function pedir(ruta, datos) {
  let respuesta;
  try {
    respuesta = await fetch(API + ruta, datos && {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(datos),
    });
  } catch {
    throw new Error("No hay conexión con Janus.");
  }
  if (respuesta.status === 204) return null;
  const cuerpo = await respuesta.json().catch(() => ({}));
  if (respuesta.ok) return cuerpo;
  throw new Error(typeof cuerpo.detail === "string" ? cuerpo.detail : "Janus no pudo responder. Probá de nuevo en un rato.");
}

export const avisar = (texto = "") => { $("aviso").textContent = texto; };

// Hace algo con los botones trabados y deja el error a la vista.
export async function intentar(accion) {
  const botones = [...document.querySelectorAll("main button")].filter((b) => !b.disabled);
  for (const b of botones) b.disabled = true;
  avisar();
  try {
    await accion();
  } catch (error) {
    avisar(error.message);
  } finally {
    for (const b of botones) b.disabled = false;
  }
}

// Hasta que haya usuarios (historia #9), cada uno elige como quién mira.
export async function elegirPersona(alCambiar) {
  const personas = await pedir("/personas");
  const selector = $("persona");
  selector.append(...personas.map((p) => Object.assign(crear("option", "", `${p.nombre}, ${p.puesto}`), { value: p.id })));
  selector.value = localStorage.getItem("persona") ?? "";
  const actual = () => personas.find((p) => p.id === Number(selector.value));
  selector.addEventListener("change", () => {
    localStorage.setItem("persona", selector.value);
    alCambiar(actual());
  });
  await alCambiar(actual());
}
