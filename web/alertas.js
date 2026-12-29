import { $, avisar, crear, elegirPersona, enlace, fecha, intentar, pedir } from "./gestion.js";

const CIERRES = { corregida: "Se corrigió", cancelada: "Se canceló la oferta", sin_regla: "Se cerró porque la regla ya no rige," };

let persona;

function cierre(a) {
  const formulario = crear("form", "acciones");
  const motivo = Object.assign(crear("textarea"), {
    required: true, maxLength: 500, rows: 1, placeholder: "Motivo. Por ejemplo: excepción aprobada por Ernesto",
  });
  motivo.setAttribute("aria-label", "Motivo para cerrar la alerta");
  const boton = Object.assign(crear("button", "principal", "Cerrar con este motivo"), { type: "submit" });
  formulario.append(motivo, boton);
  formulario.addEventListener("submit", (evento) => {
    evento.preventDefault();
    intentar(async () => {
      await pedir(`/alertas/${a.oferta}/${a.id}/cerrar`, { persona: persona.id, motivo: motivo.value });
      await mostrar();
    });
  });
  return formulario;
}

function alerta(a) {
  const ficha = crear("article");
  const politica = crear("p", "dato", "No cumple: ");
  politica.append(enlace(a.enlace, a.politica));
  const valores = crear("dl");
  for (const [nombre, valor] of Object.entries(a.valores)) valores.append(crear("dt", "", nombre), crear("dd", "", valor));
  ficha.append(crear("h3", "", `Oferta ${a.numero} (${a.asesor})`), politica, crear("blockquote", "", a.cita), valores);
  ficha.append(crear("p", "dato", `Alerta del ${fecha(a.creada)}.`));
  if (a.se_puede_cerrar) ficha.append(cierre(a));
  if (a.cerrada) {
    const como = CIERRES[a.estado] ?? `La cerró ${a.cerrada_por}`;
    ficha.append(crear("p", "", `${como} el ${fecha(a.cerrada)}.${a.motivo ? ` Motivo: ${a.motivo}` : ""}`));
  }
  return ficha;
}

function lista(id, nodos) {
  $(id).hidden = !nodos.length;
  $(id).querySelector("div").replaceChildren(...nodos);
}

async function mostrar() {
  const { abiertas = [], cerradas = [], sin_comprobar = [] } = persona ? await pedir(`/alertas?persona=${persona.id}`) : {};
  lista("abiertas", persona && !abiertas.length ? [crear("p", "nota", "No hay ninguna.")] : abiertas.map(alerta));
  lista("cerradas", cerradas.map(alerta));
  lista("sin-comprobar", sin_comprobar.map((s) => crear("p", "", `Oferta ${s.oferta}, «${s.politica}»: ${s.motivo}`)));
}

elegirPersona(async (elegida) => {
  persona = elegida;
  avisar(persona ? "" : "Elegí arriba como quién querés mirar.");
  await intentarMostrar();
}).catch((error) => avisar(error.message));

async function intentarMostrar() {
  try {
    await mostrar();
  } catch (error) {
    avisar(error.message);
  }
}
