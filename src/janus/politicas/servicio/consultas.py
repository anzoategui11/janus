"""Lo que se lee sin cambiar nada. No pasa por el bus."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

from ..dominio.ofertas import Alerta, OfertaRevisada
from ..dominio.personas import Persona
from ..puertos import UnidadDeTrabajo


@dataclass(frozen=True)
class AlertaVisible:
    revisada: OfertaRevisada
    alerta: Alerta
    se_puede_cerrar: bool


@dataclass(frozen=True)
class AlertasDeUnaPersona:
    visibles: list[AlertaVisible]  # primero la más nueva
    sin_comprobar: list[OfertaRevisada]  # las ofertas a su cargo donde faltó algún dato


async def alertas_de(
    persona: Persona, todas: Sequence[Persona], unidad: UnidadDeTrabajo, ahora: datetime
) -> AlertasDeUnaPersona:
    """Las alertas que esa persona puede ver en este momento."""
    async with unidad:
        revisadas = await unidad.ofertas.todas()
    visibles = [
        AlertaVisible(r, a, r.puede_cerrar(a, persona, todas, ahora))
        for r in revisadas
        for a in r.alertas
        if r.la_ve(a, persona, todas, ahora)
    ]
    visibles.sort(key=lambda v: v.alerta.creada, reverse=True)
    return AlertasDeUnaPersona(
        visibles, [r for r in revisadas if r.sin_comprobar and r.es_responsable(persona, todas)]
    )
