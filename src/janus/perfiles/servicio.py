"""Casos de uso de los perfiles."""

from .puertos import FuenteDeInteracciones, RepositorioDeInteracciones


class FuenteVacia(Exception):
    """La fuente no devolvió nada y Janus ya tenía interacciones: parece un problema de acceso."""


async def importar(fuente: FuenteDeInteracciones, repositorio: RepositorioDeInteracciones) -> tuple[int, int]:
    """Pone al día la copia de Janus. Devuelve cuántas interacciones había y cuántas hay."""
    leidas, anteriores = fuente.leer(), await repositorio.todas()
    if anteriores and not leidas:
        raise FuenteVacia("La fuente no devolvió ningún comentario. No se cambió nada: revisá los permisos.")
    await repositorio.reemplazar(leidas)
    return len(anteriores), len(leidas)
