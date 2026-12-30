import { $, avisar, crear, intentar, pedir } from "./gestion.js";

const numero = (n, decimales = 0) => n.toLocaleString("es-AR", { maximumFractionDigits: decimales });
const dia = (iso) => iso.split("-").reverse().join("/");

function detalle(o) {
  const m2 = o.m2 === null ? "superficie sin dato" : `${numero(o.m2, 1)} m²`;
  if (o.antiguedad === null) return `${m2}, antigüedad sin dato`;
  if (o.antiguedad === 0) return `${m2}, a estrenar`;
  return `${m2}, ${o.antiguedad} ${o.antiguedad === 1 ? "año" : "años"}`;
}

function orden(o) {
  return Object.assign(crear("a", "", o.numero), { href: o.enlace, target: "_blank", rel: "noopener" });
}

function parecida(o) {
  const ficha = crear("li");
  const precio = crear("p", "precio", `${o.es_alquiler ? "ARS" : "USD"} ${numero(o.precio)}`);
  if (o.es_alquiler) precio.append(crear("small", "", "por mes"));
  if (o.precio_publicado) precio.append(crear("small", "", "Precio publicado: la orden no dice el de cierre"));
  const datos = crear("div");
  const operacion = crear("p", "dato");
  operacion.append(orden(o), `, ${dia(o.fecha)}, ${o.cliente}`);
  datos.append(crear("p", "propiedad", o.propiedad), crear("p", "", detalle(o)), operacion);
  ficha.append(precio, datos);
  return ficha;
}

function mostrar({ buscada, parecidas, faltan }) {
  const titulo = crear("h2", "", buscada.propiedad);
  const datos = crear("p", "dato");
  datos.append(orden(buscada), `, ${buscada.tipo.toLowerCase()}, ${detalle(buscada)}`);
  const nodos = [titulo, datos];
  if (faltan.length) nodos.push(crear("p", "", `Falta en la ficha de la propiedad: ${faltan.join(", ")}. Eso no se comparó.`));
  if (parecidas.length) {
    const lista = crear("ol");
    lista.append(...parecidas.map(parecida));
    nodos.push(lista);
    const inflacion = buscada.es_alquiler ? " Los alquileres son los de cada fecha, sin ajustar por inflación." : "";
    nodos.push(crear("p", "nota", `De la más parecida a la menos parecida.${inflacion}`));
  } else {
    nodos.push(crear("p", "", "No hay operaciones confirmadas del mismo tipo para comparar."));
  }
  $("resultado").replaceChildren(...nodos);
  $("resultado").hidden = false;
}

function buscar(cual) {
  $("resultado").hidden = true;
  $("buscando").textContent = "Buscando…";
  return intentar(async () => mostrar(await pedir(`/presupuestos/${encodeURIComponent(cual)}`)))
    .finally(() => { $("buscando").textContent = ""; });
}

$("buscador").addEventListener("submit", (evento) => {
  evento.preventDefault();
  const cual = $("numero").value.trim();
  if (!cual) return avisar("Escribí el número de la cotización.");
  // La dirección queda con el número, para compartirla o volver a abrirla.
  history.replaceState(null, "", `?numero=${encodeURIComponent(cual)}`);
  buscar(cual);
});

const inicial = new URLSearchParams(location.search).get("numero");
if (inicial) {
  $("numero").value = inicial;
  buscar(inicial);
}
