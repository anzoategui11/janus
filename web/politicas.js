import { $, avisar, crear, elegirPersona, enlace, fecha, intentar, pedir } from "./gestion.js";

const OPERACIONES = {
  compraventa_residencial: "compraventa residencial",
  compraventa_comercial: "compraventa comercial",
  alquiler_residencial: "alquiler residencial",
  alquiler_comercial: "alquiler comercial",
  tasacion: "tasación",
};
const COMPARACIONES = { distinto_de: "no son", mayor_que: "son más de", menor_que: "son menos de" };
const numero = (n) => Number(n).toLocaleString("es-AR", { maximumFractionDigits: 4 });

let persona;

function importe(v) {
  if (v.pesos) return `$ ${numero(v.pesos)}`;
  if (v.de === "precio") return `el ${numero(v.porcentaje)}% del precio`;
  const meses = v.meses ?? 1;
  if (Number(v.porcentaje) === 100) return meses === 1 ? "un mes de alquiler" : `${meses} meses de alquiler`;
  return `el ${numero(v.porcentaje)}% de ${meses === 1 ? "un mes" : `${meses} meses`} de alquiler`;
}

// La regla exacta, dicha en una frase: es lo que se aprueba.
function frase({ alertar_si: { dato, ...comparacion } }) {
  const [[como, valor]] = Object.entries(comparacion);
  if (dato === "honorarios") return `Avisar si los honorarios ${COMPARACIONES[como]} ${importe(valor)}.`;
  if (dato === "meses_de_validez") {
    return como === "mayor_que"
      ? `Avisar si la oferta vence más de ${valor} meses después de enviada, o si no vence.`
      : `Avisar si la oferta vence antes de los ${valor} meses de enviada.`;
  }
  if (dato === "asesor_de_licencia") return `Avisar si el asesor ${valor ? "" : "no "}estaba de licencia el día del envío.`;
  return `Avisar si el asesor ${valor ? "" : "no "}es del equipo que corresponde a la operación.`;
}

function regla(r, casilla) {
  const fila = crear(casilla ? "label" : "div", "regla");
  const texto = crear("div");
  const para = r.para?.length ? `Para ${r.para.map((o) => OPERACIONES[o]).join(", ")}.` : "Para todas las operaciones.";
  texto.append(crear("p", "", frase(r)), crear("p", "dato", para), crear("blockquote", "", r.cita));
  fila.append(casilla ?? crear("span"), texto);
  return fila;
}

function propuesta(p) {
  const caja = crear("div");
  const { numero: version, reglas } = p.propuesta;
  const casillas = reglas.map(() => Object.assign(crear("input"), { type: "checkbox", checked: true }));
  caja.append(crear("h4", "", reglas.length ? "Para aprobar" : "Para aprobar: dejar esta política sin reglas"));
  caja.append(...reglas.map((r, i) => regla(r, casillas[i])));
  if (!persona?.aprueba_reglas) {
    caja.append(crear("p", "nota", "La puede aprobar un socio o un director."));
    return caja;
  }
  const decidir = (accion) => intentar(async () => {
    const elegidas = casillas.flatMap((c, i) => (c.checked ? [i] : []));
    try {
      await pedir(`/politicas/${encodeURIComponent(p.documento)}/${accion}`, { persona: persona.id, version, reglas: elegidas });
    } finally {
      await mostrar();
    }
  });
  const aprobar = crear("button", "principal", reglas.length > 1 ? "Aprobar las marcadas" : "Aprobar");
  const rechazar = crear("button", "", "Rechazar");
  aprobar.addEventListener("click", () => decidir("aprobar"));
  rechazar.addEventListener("click", () => decidir("rechazar"));
  const acciones = crear("div", "acciones");
  acciones.append(aprobar, rechazar);
  caja.append(acciones);
  return caja;
}

function politica(p) {
  const ficha = crear("article");
  const titulo = crear("h3");
  titulo.append(enlace(p.enlace, p.titulo));
  ficha.append(titulo);
  if (p.retirado) ficha.append(crear("p", "nota", "El documento ya no está en Drive."));
  if (p.propuesta) ficha.append(propuesta(p));
  if (p.vigente?.reglas.length) {
    ficha.append(crear("h4", "", "Vigente"), crear("p", "dato", `La aprobó ${p.vigente.decidida_por} el ${fecha(p.vigente.decidida)}.`));
    ficha.append(...p.vigente.reglas.map((r) => regla(r)));
  }
  if (p.no_automatizables.length) {
    const detalle = crear("details");
    const lista = crear("ul");
    lista.append(...p.no_automatizables.map((n) => {
      const renglon = crear("li");
      renglon.append(crear("blockquote", "", n.cita), crear("p", "dato", n.motivo));
      return renglon;
    }));
    detalle.append(crear("summary", "", `No automatizable (${p.no_automatizables.length})`), lista);
    ficha.append(detalle);
  }
  return ficha;
}

async function mostrar() {
  const politicas = await pedir("/politicas");
  $("politicas").replaceChildren(...politicas.map(politica));
  if (!politicas.length) $("politicas").append(crear("p", "nota", "Todavía no se leyó ningún documento."));
}

elegirPersona((elegida) => { persona = elegida; return mostrar(); }).catch((error) => avisar(error.message));
