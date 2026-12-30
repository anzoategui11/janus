"""Casos de uso de los presupuestos."""

import logging
from threading import Lock

from .dominio import ModeloDeParecido, NoSePuedeComparar, Parecidas, buscar_parecidas
from .puertos import Etiquetas, Operaciones

log = logging.getLogger(__name__)


class Presupuestos:
    def __init__(self, operaciones: Operaciones, modelo: ModeloDeParecido, etiquetas: Etiquetas):
        self._operaciones, self._modelo, self._etiquetas = operaciones, modelo, etiquetas
        self._respondiendo = Lock()

    def parecidas(self, numero: str) -> Parecidas:
        buscada = self._operaciones.cotizacion(numero.strip().upper())
        return buscar_parecidas(buscada, self._operaciones.confirmadas(buscada.tipo), self._modelo)

    def responder_etiquetas(self, mensaje: int | None = None) -> int:
        """Responde la de ese mensaje, o todas las que falten. Devuelve cuántas respondió."""
        respondidas = 0
        # De a una vez: dos avisos seguidos no pueden responder lo mismo.
        with self._respondiendo:
            for etiqueta in self._etiquetas.pendientes(mensaje):
                try:
                    try:
                        respuesta = self.parecidas(etiqueta.numero)
                    except NoSePuedeComparar as error:
                        respuesta = str(error)
                    self._etiquetas.responder(etiqueta, respuesta)
                    respondidas += 1
                except Exception:  # una que falla no frena a las demás; queda pendiente
                    log.exception("No se pudo responder la etiqueta en %s", etiqueta.numero)
        return respondidas
