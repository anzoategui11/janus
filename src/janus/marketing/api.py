"""Entradas web del reporte de marketing."""

import asyncio
import logging
from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Query, Response
from pydantic import AfterValidator, BaseModel, Field

from .adaptadores.csv import ARCHIVOS
from .adaptadores.odoo import ARGENTINA
from .adaptadores.pdf import armar_pdf
from .dominio import Cuenta, Reporte, SinDatos, meses_con_datos
from .servicio import Marketing, ResumenNoDisponible

log = logging.getLogger(__name__)

Mes = Annotated[str, Query(pattern=r"^20\d\d-(0[1-9]|1[0-2])$")]


def _en_latin(texto: str) -> str:
    # Las letras del PDF son las de Europa occidental: lo demás saldría como un cuadrado.
    try:
        texto.encode("cp1252")
    except UnicodeEncodeError as error:
        raise ValueError(f"El PDF no puede mostrar este signo: {texto[error.start]}") from error
    return texto


class PedidoDePdf(BaseModel):
    mes: str = Field(pattern=r"^20\d\d-(0[1-9]|1[0-2])$")
    resumen: Annotated[str, AfterValidator(_en_latin)] = Field(default="", max_length=1500)


def rutas(marketing: Marketing) -> APIRouter:
    api = APIRouter(prefix="/marketing")

    async def buscar(mes: str) -> tuple:
        try:
            return await marketing.reporte(date.fromisoformat(f"{mes}-01"))
        except SinDatos as error:
            raise HTTPException(404, str(error)) from error

    @api.get("/meses")
    async def meses() -> dict:
        try:
            cuando, datos = await marketing.copia()
        except SinDatos as error:
            raise HTTPException(404, str(error)) from error
        return {"copiado": cuando, "meses": [f"{m:%Y-%m}" for m in meses_con_datos(datos)], "avisos": list(datos.avisos)}

    @api.get("/reporte")
    async def reporte(mes: Mes) -> dict:
        _, r = await buscar(mes)
        return _reporte(r)

    @api.get("/resumen")
    async def resumen(mes: Mes) -> dict:
        try:
            return {"texto": await marketing.resumen(date.fromisoformat(f"{mes}-01"))}
        except SinDatos as error:
            raise HTTPException(404, str(error)) from error
        except Exception as error:  # el PDF sale igual sin resumen
            if not isinstance(error, ResumenNoDisponible):
                log.exception("Falló el resumen de %s", mes)
            raise HTTPException(503, "No se pudo proponer un resumen. Podés escribirlo vos o dejarlo vacío.") from error

    @api.post("/pdf")
    async def pdf(pedido: PedidoDePdf) -> Response:
        cuando, r = await buscar(pedido.mes)
        contenido = await asyncio.to_thread(armar_pdf, r, cuando.astimezone(ARGENTINA), pedido.resumen)
        return _descarga(contenido, "application/pdf", f"inmoplus-marketing-{pedido.mes}.pdf")

    @api.get("/{archivo}.csv")
    async def csv(archivo: Literal["consultas", "campanas", "origenes"], mes: Mes) -> Response:
        _, r = await buscar(mes)
        return _descarga(ARCHIVOS[archivo](r), "text/csv; charset=utf-8", f"{archivo}-{mes}.csv")

    return api


def _descarga(contenido: bytes, tipo: str, nombre: str) -> Response:
    return Response(contenido, media_type=tipo, headers={"Content-Disposition": f'attachment; filename="{nombre}"'})


def _reporte(r: Reporte) -> dict:
    return {
        "del_mes": _cuenta(r.del_mes),
        "cerradas_en_el_mes": r.cerradas_en_el_mes,
        "de_la_ventana": _cuenta(r.de_la_ventana),
        "campanas": [
            {
                "nombre": c.nombre,
                "pauta": _numero(c.pauta),
                "costo_por_consulta": _numero(c.costo_por_consulta),
                "costo_por_conversion": _numero(c.costo_por_conversion),
                **_cuenta(c.cuenta),
            }
            for c in r.campañas
        ],
        "origenes": [{"nombre": o, "del_mes": _cuenta(m), "de_la_ventana": _cuenta(v)} for o, m, v in r.origenes],
        "tendencia": [{"mes": f"{m:%Y-%m}", **_cuenta(c)} for m, c in r.tendencia],
    }


def _cuenta(c: Cuenta) -> dict:
    return {
        "consultas": c.consultas,
        "cotizadas": c.cotizadas,
        "convertidas": c.convertidas,
        "abiertas": c.abiertas,
        "perdidas": c.perdidas,
        "atribuibles": c.atribuibles,
        "tasa_de_cotizacion": c.tasa_de_cotizacion,
        "tasa_de_conversion": c.tasa_de_conversion,
        "tasa_atribuible": c.tasa_atribuible,
    }


def _numero(n) -> float | None:
    return None if n is None else float(n)
