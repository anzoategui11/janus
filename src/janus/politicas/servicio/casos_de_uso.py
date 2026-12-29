"""Casos de uso de las políticas que juntan una fuente externa con el bus."""

import asyncio
import logging
from datetime import datetime

from ..dominio.mensajes import DocumentoCambiado, DocumentoRetirado, NotasPendientes, RevisarOferta
from ..dominio.politica import Cambio, DocumentoDePolitica, comparar
from ..dominio.reglas import Estado
from ..puertos import FuenteDePoliticas, RepositorioDeDocumentos, Ventas
from .bus import Bus

log = logging.getLogger(__name__)

LECTURAS_A_LA_VEZ = 5


class FuenteVacia(Exception):
    """La fuente no devolvió nada y Janus ya tenía documentos: parece un problema de acceso."""


async def importar(fuente: FuenteDePoliticas, repositorio: RepositorioDeDocumentos) -> list[Cambio]:
    """Pone al día la copia de Janus y devuelve lo que cambió."""
    leidos = fuente.leer()
    vigentes = await repositorio.vigentes()
    if vigentes and not leidos:
        raise FuenteVacia("La fuente no devolvió ningún documento. No se cambió nada: revisá los permisos.")
    cambios = comparar(leidos, vigentes)
    await repositorio.guardar(cambios)
    return cambios


async def interpretar(repositorio: RepositorioDeDocumentos, bus: Bus) -> list[str]:
    """Propone reglas para los documentos que Janus todavía no leyó. Devuelve los títulos que quedaron sin leer.

    Compara contra lo ya leído, no contra la última importación: así también reintenta lo que falló.
    """
    documentos = {d.id: d for d in await repositorio.vigentes()}
    politicas = await _politicas(bus)
    for id, politica in politicas.items():
        if id not in documentos and politica.texto_leido is not None:
            await bus.despachar(DocumentoRetirado(id))
    turnos = asyncio.Semaphore(LECTURAS_A_LA_VEZ)

    async def leer(documento: DocumentoDePolitica) -> None:
        async with turnos:
            await bus.despachar(DocumentoCambiado(documento))

    await asyncio.gather(
        *(leer(d) for d in documentos.values() if d.id not in politicas or not politicas[d.id].al_dia(d))
    )
    politicas = await _politicas(bus)
    return [d.titulo for d in documentos.values() if d.id not in politicas or not politicas[d.id].al_dia(d)]


async def revisar_ofertas(ventas: Ventas, bus: Bus, ahora: datetime) -> int:
    """Compara con las reglas aprobadas las ofertas nuevas, las que cambiaron y las que hay que seguir."""
    async with bus.unidad() as unidad:
        if not any(p.reglas_vigentes for p in await unidad.politicas.todas()):
            return 0  # sin reglas no hay nada que mirar
        guardadas = await unidad.ofertas.todas()
        desde = await unidad.ultima_revision()
    seguidas = {r.oferta.id for r in guardadas if r.hay_que_seguirla}
    envios = {r.oferta.id: r.oferta.enviada for r in guardadas if r.oferta.estado is not Estado.CANCELADA}
    ofertas = await asyncio.to_thread(ventas.ofertas, seguidas, envios, desde)
    fallaron = 0
    for oferta in ofertas:
        try:
            await bus.despachar(RevisarOferta(oferta, ahora))
        except Exception:
            fallaron += 1
            log.exception("No se pudo revisar %s", oferta.numero)
    for revisada in guardadas:
        if revisada.notas:  # las que Odoo no aceptó la vez anterior
            await bus.despachar(NotasPendientes(revisada.oferta.id))
    if not fallaron:  # si algo falló, la próxima vuelve a mirar desde la misma fecha
        async with bus.unidad() as unidad:
            await unidad.anotar_revision(ahora)
            await unidad.confirmar()
    return len(ofertas) - fallaron


async def _politicas(bus: Bus) -> dict:
    async with bus.unidad() as unidad:
        return {p.documento: p for p in await unidad.politicas.todas()}
