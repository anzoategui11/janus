"""Casos de uso de los presupuestos."""

import logging

from .dominio import ModeloDeParecido, NoSePuedeComparar, Parecidas, buscar_parecidas
from .puertos import Etiquetas, Operaciones

log = logging.getLogger(__name__)


class Presupuestos:
    def __init__(self, operaciones: Operaciones, modelo: ModeloDeParecido, etiquetas: Etiquetas):
        self._operaciones, self._modelo, self._etiquetas = operaciones, modelo, etiquetas

    def parecidas(self, numero: str) -> Parecidas:
        buscada = self._operaciones.cotizacion(numero.strip().upper())
        return buscar_parecidas(buscada, self._operaciones.confirmadas(buscada.tipo), self._modelo)

    def responder_etiquetas(self) -> bool:
        """Responde todas las que falten. Devuelve si no quedó ninguna. No se puede correr dos veces a la vez."""
        completo = True
        for etiqueta in self._etiquetas.pendientes():
            try:
                try:
                    respuesta = self.parecidas(etiqueta.numero)
                except NoSePuedeComparar as error:
                    respuesta = str(error)
                self._etiquetas.responder(etiqueta, respuesta)
                log.info("Etiqueta respondida en %s", etiqueta.numero)
            except Exception:  # una que falla no frena a las demás; queda pendiente
                log.exception("No se pudo responder la etiqueta en %s", etiqueta.numero)
                completo = False
        return completo
