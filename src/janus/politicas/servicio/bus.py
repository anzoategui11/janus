"""Bus de mensajes en memoria, como en "Architecture Patterns with Python"."""

import logging
from collections import deque
from collections.abc import Awaitable, Callable, Mapping, Sequence

from ..dominio.mensajes import Comando, Evento
from ..puertos import UnidadDeTrabajo

type Manejador = Callable[[Comando | Evento, UnidadDeTrabajo], Awaitable[None]]

log = logging.getLogger(__name__)


class Bus:
    def __init__(
        self,
        unidad: Callable[[], UnidadDeTrabajo],
        comandos: Mapping[type[Comando], Manejador],
        eventos: Mapping[type[Evento], Sequence[Manejador]],
    ):
        self.unidad, self._comandos, self._eventos = unidad, comandos, eventos

    async def despachar(self, mensaje: Comando | Evento) -> None:
        """Atiende el mensaje y los eventos que salgan de él. Si falla un evento, lo ya guardado queda."""
        cola = deque([mensaje])
        while cola:
            actual = cola.popleft()
            if isinstance(actual, Comando):
                cola += await self._atender(self._comandos[type(actual)], actual)
                continue
            for manejador in self._eventos.get(type(actual), ()):
                try:
                    cola += await self._atender(manejador, actual)
                except Exception:
                    log.exception("Falló el evento %s", type(actual).__name__)

    async def _atender(self, manejador: Manejador, mensaje: Comando | Evento) -> list[Evento]:
        unidad = self.unidad()
        await manejador(mensaje, unidad)
        return unidad.eventos
