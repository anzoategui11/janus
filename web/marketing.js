import { $, crear, fecha, intentar, pedir } from "./gestion.js";

const API = "/api/principal/marketing";
const SERIES = [["convertidas", "Convertidas"], ["abiertas", "Abiertas"], ["perdidas", "Perdidas"]];
const entero = (n) => n.toLocaleString("es-AR", { maximumFractionDigits: 0 });
const tasa = (n) => n === null ? "sin dato" : `${n.toLocaleString("es-AR", { minimumFractionDigits: 1, maximumFractionDigits: 1 })} %`;
const pesos = (n) => n === null ? "sin dato" : `$ ${entero(n)}`;

function nombre(mes, largo = "long") {
  const texto = new Date(`${mes}-15T12:00:00Z`).toLocaleDateString("es-AR", { month: largo, year: "numeric", timeZone: "UTC" });
  return texto[0].toUpperCase() + texto.slice(1);
}

function cifra(titulo, valor, detalle) {
  const nodo = crear("div");
  nodo.append(crear("p", "nota", titulo), crear("p", "valor", valor), crear("p", "nota", detalle));
  return nodo;
}

function cifras(r) {
  const c = r.del_mes, nodo = crear("div", "cifras");
  nodo.append(
    cifra("Consultas", entero(c.consultas), `${entero(c.abiertas)} siguen abiertas`),
    cifra("Tasa de cotización", tasa(c.tasa_de_cotizacion), `${entero(c.cotizadas)} con cotización`),
    cifra("Tasa de conversión", tasa(c.tasa_de_conversion), `${entero(c.convertidas)} conversiones`),
    cifra("Conversiones atribuibles", tasa(c.tasa_atribuible), `${entero(c.atribuibles)} de ${entero(c.convertidas)} con campaña`),
    cifra("Cerradas en el mes", entero(r.cerradas_en_el_mes), "de cualquier fecha de llegada"),
  );
  return nodo;
}

function tabla(titulos, filas) {
  const nodo = crear("table"), cabeza = crear("tr"), cuerpo = crear("tbody"), caja = crear("div", "tabla");
  cabeza.append(...titulos.map((t) => Object.assign(crear("th", "", t), { scope: "col" })));
  for (const [primero, ...resto] of filas) {
    const fila = crear("tr");
    fila.append(Object.assign(crear("th", "", primero), { scope: "row" }), ...resto.map((v) => crear("td", "", v)));
    cuerpo.append(fila);
  }
  const arriba = crear("thead");
  arriba.append(cabeza);
  nodo.append(arriba, cuerpo);
  caja.append(nodo);
  return caja;
}

const cuenta = (c) => [entero(c.consultas), entero(c.cotizadas), entero(c.convertidas), tasa(c.tasa_de_conversion)];

function svg(etiqueta, atributos = {}, texto = "") {
  const nodo = document.createElementNS("http://www.w3.org/2000/svg", etiqueta);
  for (const [clave, valor] of Object.entries(atributos)) nodo.setAttribute(clave, valor);
  nodo.textContent = texto;
  return nodo;
}

// Barras apiladas por mes de llegada. Al pasar por un mes, el renglón de abajo dice sus cantidades.
function grafico(tendencia) {
  const ancho = 812, alto = 240, izquierda = 36, base = 206, arriba = 10;
  const maximo = Math.max(...tendencia.map((m) => m.consultas));
  const paso = [1, 2, 5, 10, 20, 25, 50, 100, 200, 500, 1000, 5000].find((p) => maximo <= 5 * p) ?? maximo;
  const techo = Math.ceil(maximo / paso) * paso;
  const y = (n) => base - (n / techo) * (base - arriba);
  const dibujo = svg("svg", { id: "grafico", viewBox: `0 0 ${ancho} ${alto}`, role: "group", "aria-label": "Consultas por mes de llegada, según su estado" });
  for (let n = 0; n <= techo; n += paso) {
    dibujo.append(svg("line", { class: "guia", x1: izquierda, x2: ancho, y1: y(n), y2: y(n) }), svg("text", { x: izquierda - 8, y: y(n) + 4, "text-anchor": "end" }, entero(n)));
  }
  const detalle = crear("p", "nota");
  detalle.id = "detalle";
  const lugar = (ancho - izquierda) / tendencia.length;
  tendencia.forEach((m, i) => {
    const x = izquierda + i * lugar, texto = `${nombre(m.mes)}: ${SERIES.map(([clave, titulo]) => `${entero(m[clave])} ${titulo.toLowerCase()}`).join(", ")}.`;
    const grupo = svg("g", { class: "mes", tabindex: 0, role: "img", "aria-label": texto });
    grupo.append(svg("rect", { class: "fondo", x, y: arriba, width: lugar, height: base - arriba }));
    let desde = 0;
    for (const [clave] of SERIES) {
      if (!m[clave]) continue;
      const alturaReal = y(desde) - y(desde + m[clave]);
      // Dos puntos de separación entre tramos, salvo que el tramo sea más chico que eso.
      const altura = Math.max(alturaReal - (desde ? 2 : 0), 1);
      grupo.append(svg("rect", { x: x + lugar / 2 - 12, y: y(desde + m[clave]), width: 24, height: altura, style: `fill: var(--${clave})` }));
      desde += m[clave];
    }
    const [mes, año] = nombre(m.mes, "short").replace(" de ", " ").split(" ");
    grupo.append(svg("text", { x: x + lugar / 2, y: base + 20, "text-anchor": "middle" }, `${mes.slice(0, 3)} ${año.slice(2)}`));
    for (const evento of ["pointerenter", "focus"]) grupo.addEventListener(evento, () => { detalle.textContent = texto; });
    dibujo.append(grupo);
  });
  const referencias = crear("ul", "referencias");
  referencias.append(...SERIES.map(([clave, titulo]) => {
    const item = crear("li", "", titulo);
    item.style.setProperty("--serie", `var(--${clave})`);
    return item;
  }));
  return [referencias, dibujo, detalle];
}

function mostrar(r) {
  const meses = r.tendencia.length, nodos = [cifras(r), crear("h2", "", "Campañas")];
  nodos.push(crear("p", "nota", "Cada una desde que empezó hasta el fin del mes elegido. El costo cuenta solo la pauta, en pesos de cada fecha y sin IVA: por la inflación, no conviene comparar años distintos."));
  nodos.push(r.campanas.length
    ? tabla(["Campaña", "Consultas", "Con cotización", "Conversiones", "Tasa de conversión", "Pauta", "Costo por consulta", "Costo por conversión"],
      r.campanas.map((c) => [c.nombre, ...cuenta(c), pesos(c.pauta), pesos(c.costo_por_consulta), pesos(c.costo_por_conversion)]))
    : crear("p", "", "Ninguna consulta del período tiene campaña."));
  nodos.push(crear("h2", "", "Orígenes"));
  nodos.push(tabla(["Origen", "Consultas del mes", "Conversiones del mes", `Consultas, ${meses} meses`, "Con cotización", "Conversiones", "Tasa de conversión"],
    r.origenes.map((o) => [o.nombre, entero(o.del_mes.consultas), entero(o.del_mes.convertidas), ...cuenta(o.de_la_ventana)])));
  const nombres = r.origenes.map((o) => o.nombre);
  if (nombres.includes("Portal web") && nombres.includes("Portal web 2")) {
    nodos.push(crear("p", "nota", "\"Portal web\" y \"Portal web 2\" están separados porque así figuran en Odoo. No se sabe a qué portal corresponde cada uno."));
  }
  nodos.push(crear("h2", "", `Consultas por mes de llegada, últimos ${meses} meses`), ...grafico(r.tendencia));
  nodos.push(tabla(["Mes", "Consultas", "Con cotización", "Conversiones", "Tasa de conversión", "Abiertas"],
    r.tendencia.map((m) => [nombre(m.mes), ...cuenta(m), entero(m.abiertas)])));
  nodos.push(crear("p", "nota", "Una conversión cuenta en el mes en que llegó la consulta. Los meses recientes pueden subir mientras haya consultas abiertas."));
  $("reporte").replaceChildren(...nodos);
}

let pedido = 0;
async function elegir(mes) {
  const este = ++pedido;
  let r;
  try {
    r = await pedir(`/marketing/reporte?mes=${mes}`);
  } catch (error) {
    if (este !== pedido) return;
    // Que no quede el reporte del mes anterior debajo del nuevo.
    $("reporte").replaceChildren();
    $("archivos").hidden = true;
    throw error;
  }
  if (este !== pedido) return; // ya eligieron otro
  mostrar(r);
  $("archivos").hidden = false;
  for (const enlace of document.querySelectorAll("[data-archivo]")) enlace.href = `${API}/${enlace.dataset.archivo}.csv?mes=${mes}`;
  history.replaceState(null, "", `?mes=${mes}`);
}

$("mes").addEventListener("change", () => {
  $("resumen").value = ""; // era de otro mes
  intentar(() => elegir($("mes").value));
});

$("proponer").addEventListener("click", () => {
  const mes = $("mes").value;
  $("proponer").textContent = "Escribiendo…";
  intentar(async () => {
    const { texto } = await pedir(`/marketing/resumen?mes=${mes}`);
    if (mes === $("mes").value) $("resumen").value = texto;
  }).finally(() => { $("proponer").textContent = "Proponer resumen"; });
});

$("pdf").addEventListener("click", () => intentar(async () => {
  const mes = $("mes").value;
  const respuesta = await fetch(`${API}/pdf`, {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ mes, resumen: $("resumen").value }),
  }).catch(() => { throw new Error("No hay conexión con Janus."); });
  if (respuesta.status === 422) throw new Error("El resumen tiene un signo que el PDF no puede mostrar, como un emoji. Sacalo y probá de nuevo.");
  if (!respuesta.ok) throw new Error("No se pudo armar el PDF. Probá de nuevo en un rato.");
  const url = URL.createObjectURL(await respuesta.blob());
  Object.assign(document.createElement("a"), { href: url, download: `inmoplus-marketing-${mes}.pdf` }).click();
  setTimeout(() => URL.revokeObjectURL(url), 10000);
}));

intentar(async () => {
  const { copiado, meses, avisos } = await pedir("/marketing/meses");
  $("mes").append(...meses.map((m) => Object.assign(crear("option", "", nombre(m)), { value: m })));
  const pedidoEnLaDireccion = new URLSearchParams(location.search).get("mes");
  // Si no, el último mes terminado: el que está en curso todavía dice poco.
  const enCurso = new Date().toLocaleDateString("sv-SE", { timeZone: "America/Argentina/Buenos_Aires" }).slice(0, 7);
  $("mes").value = meses.includes(pedidoEnLaDireccion) ? pedidoEnLaDireccion : meses.find((m) => m < enCurso) ?? meses[0];
  $("copiado").textContent = `Datos de Odoo del ${fecha(copiado)}.`;
  $("avisos").append(...avisos.map((a) => crear("li", "", a)));
  await elegir($("mes").value);
  $("contenido").hidden = false;
});
