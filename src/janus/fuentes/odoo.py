"""Lee registros de Odoo y agrega notas internas por su API JSON-2. No sabe para qué se usan."""

from html.parser import HTMLParser

import requests
from requests.adapters import HTTPAdapter
from urllib3 import Retry

_POR_PAGINA = 1000
_ESPERA = (3, 60)  # segundos para conectar y para leer
# Desde Docker, algunas conexiones quedan colgadas. Solo se reintenta conectar: el pedido todavía no se mandó, así que
# no se puede repetir una nota.
_REINTENTOS = Retry(total=None, connect=3, read=0, redirect=0, status=0, other=0)


class ErrorDeOdoo(Exception):
    pass


class Odoo:
    def __init__(self, url: str, base: str, clave: str, sesion: requests.Session | None = None):
        self._url = url.rstrip("/")
        self._sesion = sesion or _sesion()
        self._sesion.headers.update({"Authorization": f"bearer {clave}", "X-Odoo-Database": base})

    def buscar(self, modelo: str, condiciones: list, campos: list[str]) -> list[dict]:
        """Todos los registros que cumplen las condiciones, por orden de creación."""
        registros = []
        while True:
            pagina = self._pedir(
                f"{modelo}/search_read",
                # Se sigue desde el último id: así no se saltea nada si se borra un registro entre dos páginas.
                domain=[*condiciones, ["id", ">", registros[-1]["id"] if registros else 0]],
                fields=campos,
                order="id",
                limit=_POR_PAGINA,
            )
            registros += pagina
            if len(pagina) < _POR_PAGINA:
                return registros

    def anotar(self, modelo: str, id: int, cuerpo: str, avisar_a: list[int], responde_a: int | None = None) -> None:
        """Agrega una nota interna: la ven solo los usuarios de Odoo, nunca el cliente. Avisa a esos contactos.

        `responde_a` es el mensaje al que contesta.
        """
        self._pedir(
            f"{modelo}/message_post",
            ids=[id],
            body=cuerpo,
            body_is_html=True,
            subtype_xmlid="mail.mt_note",
            partner_ids=avisar_a,
            **({"parent_id": responde_a} if responde_a else {}),
        )

    def _pedir(self, metodo: str, **datos):
        try:
            respuesta = self._sesion.post(f"{self._url}/json/2/{metodo}", json=datos, timeout=_ESPERA)
        except requests.RequestException as error:
            raise ErrorDeOdoo(f"Odoo no responde en {self._url}.") from error
        if respuesta.status_code == 401:
            raise ErrorDeOdoo("Odoo rechazó la clave: puede haber vencido.")
        if not respuesta.ok:
            raise ErrorDeOdoo(f"Odoo respondió {respuesta.status_code} al pedir {metodo}: {respuesta.text[:200]}")
        return respuesta.json()


def _sesion() -> requests.Session:
    sesion = requests.Session()
    for esquema in ("http://", "https://"):
        sesion.mount(esquema, HTTPAdapter(max_retries=_REINTENTOS))
    return sesion


class _Texto(HTMLParser):
    _CORTAN = {"p", "div", "br", "li", "tr"}

    def __init__(self):
        super().__init__()
        self.partes: list[str] = []

    def handle_starttag(self, tag, attrs):
        if tag in self._CORTAN:
            self.partes.append("\n")

    def handle_data(self, data):
        self.partes.append(data)


def sin_html(html: str) -> str:
    """El texto de un campo con formato, con un renglón por párrafo."""
    lector = _Texto()
    lector.feed(html)
    lector.close()
    renglones = (" ".join(r.split()) for r in "".join(lector.partes).split("\n"))
    return "\n".join(r for r in renglones if r)
