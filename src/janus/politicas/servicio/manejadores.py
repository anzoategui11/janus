"""Un manejador por comando o evento. Las llamadas al LLM y a Odoo van fuera de la transacción."""

import asyncio

from ..dominio.mensajes import (
    AprobarPropuesta,
    CerrarAlerta,
    DocumentoCambiado,
    DocumentoRetirado,
    NotasPendientes,
    RechazarPropuesta,
    RevisarOferta,
)
from ..dominio.ofertas import OfertaRevisada, ReglaVigente
from ..dominio.politica import Politica
from ..puertos import InterpreteDePoliticas, Notas, UnidadDeTrabajo


class NoExiste(Exception):
    pass


async def aprobar_propuesta(comando: AprobarPropuesta, unidad: UnidadDeTrabajo) -> None:
    async with unidad:
        politica = await _politica(unidad, comando.documento)
        politica.aprobar(comando.version, comando.reglas, comando.persona, comando.ahora)
        await unidad.politicas.guardar(politica)
        await unidad.confirmar()


async def rechazar_propuesta(comando: RechazarPropuesta, unidad: UnidadDeTrabajo) -> None:
    async with unidad:
        politica = await _politica(unidad, comando.documento)
        politica.rechazar(comando.version, comando.persona)
        await unidad.politicas.guardar(politica)
        await unidad.confirmar()


async def revisar_oferta(comando: RevisarOferta, unidad: UnidadDeTrabajo) -> None:
    async with unidad:
        vigentes = [
            ReglaVigente(p.documento, p.titulo, p.enlace, r)
            for p in await unidad.politicas.todas()
            for r in p.reglas_vigentes
        ]
        revisada = await unidad.ofertas.obtener(comando.oferta.id) or OfertaRevisada(comando.oferta)
        revisada.revisar(comando.oferta, vigentes, comando.ahora)
        await unidad.ofertas.guardar(revisada)
        await unidad.confirmar()


async def cerrar_alerta(comando: CerrarAlerta, unidad: UnidadDeTrabajo) -> None:
    async with unidad:
        revisada = await unidad.ofertas.obtener(comando.oferta)
        if not revisada:
            raise NoExiste("No encuentro esa oferta.")
        revisada.cerrar_alerta(comando.alerta, comando.motivo, comando.persona, comando.personas, comando.ahora)
        await unidad.ofertas.guardar(revisada)
        await unidad.confirmar()


class ProponerReglas:
    def __init__(self, interprete: InterpreteDePoliticas):
        self._interprete = interprete

    async def __call__(self, evento: DocumentoCambiado, unidad: UnidadDeTrabajo) -> None:
        documento = evento.documento
        reglas, no_automatizables = await self._interprete.leer(documento)
        async with unidad:
            politica = await unidad.politicas.obtener(documento.id) or Politica(
                documento.id, documento.titulo, documento.enlace
            )
            politica.proponer(documento, reglas, no_automatizables)
            await unidad.politicas.guardar(politica)
            await unidad.confirmar()


async def retirar_politica(evento: DocumentoRetirado, unidad: UnidadDeTrabajo) -> None:
    async with unidad:
        politica = await _politica(unidad, evento.documento)
        politica.retirar()
        await unidad.politicas.guardar(politica)
        await unidad.confirmar()


class PublicarNotas:
    """Una nota sale de la lista recién cuando Odoo la aceptó. Si falla, se reintenta en la revisión siguiente."""

    def __init__(self, notas: Notas):
        self._notas = notas

    async def __call__(self, evento: NotasPendientes, unidad: UnidadDeTrabajo) -> None:
        async with unidad:
            revisada = await unidad.ofertas.obtener(evento.oferta)
            if not revisada or not revisada.notas:
                return
            # Excepción a no llamar afuera con la base abierta: el bloqueo evita publicar dos veces la misma nota.
            await asyncio.to_thread(self._notas.publicar, revisada.oferta, revisada.notas[0])
            revisada.notas.pop(0)
            if revisada.notas:
                revisada.eventos.append(evento)
            await unidad.ofertas.guardar(revisada)
            await unidad.confirmar()


async def _politica(unidad: UnidadDeTrabajo, documento: str) -> Politica:
    politica = await unidad.politicas.obtener(documento)
    if not politica:
        raise NoExiste("No encuentro esa política.")
    return politica
