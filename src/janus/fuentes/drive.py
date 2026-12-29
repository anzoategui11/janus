"""Lee archivos de Google Drive como texto. No sabe para qué se usan."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from io import BytesIO

from docx import Document
from docx.table import Table
from google.auth.transport.requests import AuthorizedSession
from google.oauth2.service_account import Credentials
from pypdf import PdfReader

_URL = "https://www.googleapis.com/drive/v3/files"
_PERMISO = "https://www.googleapis.com/auth/drive.readonly"
_CARPETA = "application/vnd.google-apps.folder"


class ArchivoIlegible(Exception):
    pass


@dataclass(frozen=True)
class Archivo:
    id: str
    nombre: str
    tipo: str
    modificado: datetime
    enlace: str


class Drive:
    def __init__(self, sesion: AuthorizedSession):
        self._sesion = sesion

    @classmethod
    def con_clave(cls, ruta: str) -> "Drive":
        """Entra con una cuenta de servicio, solo para leer."""
        return cls(AuthorizedSession(Credentials.from_service_account_file(ruta, scopes=[_PERMISO])))

    def archivos(self) -> list[Archivo]:
        """Todos los que la cuenta puede ver. Uno recién compartido puede tardar unos minutos en aparecer."""
        pedido = {
            "q": f"trashed = false and mimeType != '{_CARPETA}'",
            "fields": "nextPageToken,files(id,name,mimeType,modifiedTime,webViewLink)",
            "pageSize": 100,
        }
        archivos = []
        while True:
            pagina = self._pedir(_URL, pedido).json()
            archivos += [
                Archivo(f["id"], f["name"], f["mimeType"], datetime.fromisoformat(f["modifiedTime"]), f["webViewLink"])
                for f in pagina["files"]
            ]
            if not pagina.get("nextPageToken"):
                return archivos
            pedido["pageToken"] = pagina["nextPageToken"]

    def texto(self, archivo: Archivo) -> str:
        leer = _LECTORES.get(archivo.tipo)
        if not leer:
            raise ArchivoIlegible(f"No sé leer «{archivo.nombre}» ({archivo.tipo}).")
        contenido = self._pedir(f"{_URL}/{archivo.id}", {"alt": "media"}).content
        try:
            texto = leer(contenido).strip()
        except Exception as error:
            raise ArchivoIlegible(f"No pude abrir «{archivo.nombre}»: puede estar dañado.") from error
        if not texto:
            raise ArchivoIlegible(f"«{archivo.nombre}» no tiene texto: puede ser un escaneo.")
        return texto

    def _pedir(self, url: str, parametros: dict):
        respuesta = self._sesion.get(url, params=parametros, timeout=60)
        respuesta.raise_for_status()
        return respuesta


def _de_txt(contenido: bytes) -> str:
    try:
        return contenido.decode("utf-8-sig")
    except UnicodeDecodeError:
        return contenido.decode("cp1252")  # el Bloc de notas de antes


def _de_docx(contenido: bytes) -> str:
    lineas = []
    for bloque in Document(BytesIO(contenido)).iter_inner_content():
        if isinstance(bloque, Table):
            lineas += [" | ".join(celda.text for celda in fila.cells) for fila in bloque.rows]
        else:
            lineas.append(bloque.text)
    return "\n".join(lineas)


def _de_pdf(contenido: bytes) -> str:
    return "\n".join(pagina.extract_text() for pagina in PdfReader(BytesIO(contenido)).pages)


_LECTORES: dict[str, Callable[[bytes], str]] = {
    "text/plain": _de_txt,
    "application/pdf": _de_pdf,
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": _de_docx,
}
