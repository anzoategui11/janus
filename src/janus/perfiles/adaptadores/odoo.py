"""Los comentarios que los vendedores dejan en las cotizaciones de Odoo."""

from datetime import UTC, datetime

from janus.fuentes.odoo import Odoo, sin_html

from ..dominio import Interaccion


class ComentariosEnOdoo:
    def __init__(self, odoo: Odoo):
        self._odoo = odoo

    def leer(self) -> list[Interaccion]:
        # "comment" es lo que escribe una persona; los avisos automáticos de Odoo tienen otro tipo.
        comentarios = self._odoo.buscar(
            "mail.message",
            [["model", "=", "sale.order"], ["message_type", "=", "comment"]],
            ["res_id", "date", "author_id", "body"],
        )
        ids = sorted({c["res_id"] for c in comentarios})
        cotizaciones = {
            c["id"]: c for c in self._odoo.buscar("sale.order", [["id", "in", ids]], ["name", "partner_id"])
        }
        return [
            Interaccion(
                id=c["id"],
                cliente=cotizaciones[c["res_id"]]["partner_id"][0],
                cotizacion=cotizaciones[c["res_id"]]["name"],
                fecha=datetime.fromisoformat(c["date"]).replace(tzinfo=UTC),  # Odoo guarda en UTC y no lo aclara
                autor=c["author_id"][1] if c["author_id"] else "",
                texto=texto,
            )
            for c in comentarios
            if (texto := sin_html(c["body"]))  # vacío si solo adjuntaron un archivo
        ]
