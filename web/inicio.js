// Pregunta a cada servicio si está funcionando y lo muestra al pie.
async function responde(url) {
  try {
    return (await fetch(url, { signal: AbortSignal.timeout(5000) })).ok;
  } catch {
    return false;
  }
}

for (const servicio of document.querySelectorAll("[data-salud]")) {
  responde(servicio.dataset.salud).then((ok) => {
    servicio.dataset.estado = ok ? "bien" : "mal";
    servicio.querySelector("dd").textContent = ok ? "Funcionando" : "Sin conexión";
  });
}
