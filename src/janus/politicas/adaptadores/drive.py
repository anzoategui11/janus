"""Las políticas que InmoPlus comparte con Janus en Google Drive."""

from janus.fuentes.drive import Drive

from ..dominio.politica import DocumentoDePolitica


class PoliticasEnDrive:
    """Compartir un archivo con la cuenta de Janus es la forma de elegirlo."""

    def __init__(self, drive: Drive):
        self._drive = drive

    def leer(self) -> list[DocumentoDePolitica]:
        return [
            DocumentoDePolitica(a.id, a.nombre, self._drive.texto(a), a.modificado, a.enlace)
            for a in self._drive.archivos()
        ]
