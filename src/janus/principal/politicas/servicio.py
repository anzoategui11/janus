"""Casos de uso de las políticas."""

from .dominio import Cambio, comparar
from .puertos import FuenteDePoliticas, RepositorioDeDocumentos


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
