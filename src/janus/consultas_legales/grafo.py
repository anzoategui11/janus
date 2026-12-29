"""Recorrido fijo de una consulta: preparar, buscar, redactar y guardar."""

import asyncio
from typing import TypedDict

from langgraph.config import get_stream_writer
from langgraph.graph import END, START, StateGraph

from .dominio import (
    Articulo,
    Etiqueta,
    Filtro,
    RevisorDeCitas,
    Turno,
    con_terminos_legales,
    consultas_de_busqueda,
    etiquetas_posibles,
    historial,
    intercalar,
    pregunta_pendiente,
    separar_etiqueta,
)
from .puertos import Buscador, Conversaciones, Redactor

FUENTES_CERCANAS = 3
SIN_DATOS_SUFICIENTES = (
    "Con los datos que hay no puedo dar una respuesta firme. "
    "Abajo están los artículos más cercanos para que los revises."
)


class Estado(TypedDict, total=False):
    # Entrada
    conversacion: str
    pregunta: str
    filtro: Filtro
    # Lo completa cada paso
    historial: list[tuple[str, str]]
    pregunta_completa: str
    consultas: list[str]
    ya_repregunto: bool
    articulos: list[Articulo]
    turno: Turno


def no_cubierta(filtro: Filtro) -> str:
    if filtro:
        return f"No encontré una respuesta dentro del filtro activo ({filtro}). Probá quitarlo o cambiarlo."
    return "No encontré en el Código Civil y Comercial artículos que respondan esta consulta."


def armar_grafo(buscador: Buscador, redactor: Redactor, conversaciones: Conversaciones):
    async def preparar(estado: Estado) -> Estado:
        pregunta = estado["pregunta"]
        turnos = await conversaciones.turnos(estado["conversacion"])
        previo = historial(turnos)
        pendiente = pregunta_pendiente(turnos)
        if pendiente:
            # Es la respuesta a una repregunta: sola no dice nada, así que se une a la pregunta original.
            return {
                "historial": previo,
                "consultas": [f"{pendiente} {pregunta}"],
                "pregunta_completa": f"{pendiente}\nDato que agregó la persona: {pregunta}",
                "ya_repregunto": True,
            }
        return {
            "historial": previo,
            "consultas": consultas_de_busqueda(turnos, pregunta),
            "pregunta_completa": pregunta,
            "ya_repregunto": False,
        }

    async def buscar(estado: Estado) -> Estado:
        encontrados = await asyncio.gather(
            *(buscador.buscar(con_terminos_legales(c), estado["filtro"]) for c in estado["consultas"])
        )
        return {"articulos": intercalar(encontrados)}

    async def redactar(estado: Estado) -> Estado:
        emitir = get_stream_writer()
        articulos = estado["articulos"]
        posibles = etiquetas_posibles(estado["ya_repregunto"])
        revisor = RevisorDeCitas({a.numero for a in articulos})
        etiqueta, texto = None, ""

        def etiquetar(nueva: Etiqueta) -> None:
            nonlocal etiqueta
            etiqueta = nueva
            emitir({"tipo": "etiqueta", "etiqueta": etiqueta})

        def agregar(extra: str) -> None:
            nonlocal texto
            if extra:
                texto += extra
                emitir({"tipo": "texto", "texto": extra})

        # Si el modelo elige una etiqueta que no corresponde, tiene un segundo intento.
        for _ in range(2 if articulos else 0):
            inicio = ""
            async for parte in redactor.redactar(
                estado["historial"], estado["pregunta_completa"], articulos, posibles
            ):
                if etiqueta is None:
                    inicio += parte
                    separado = separar_etiqueta(inicio)
                    if separado is None:
                        continue
                    if separado[0] not in posibles:
                        break
                    etiquetar(separado[0])
                    parte = separado[1]
                if etiqueta is Etiqueta.NO_CUBIERTA:
                    break  # El texto es fijo: así el modelo no puede agregar una suposición.
                agregar(revisor.recibir(parte))
            if etiqueta is None and (final := separar_etiqueta(inicio, completo=True)[0]) in posibles:
                etiquetar(final)  # Mandó solo la etiqueta.
            if etiqueta:
                break
        agregar(revisor.terminar())

        if etiqueta is Etiqueta.NO_CUBIERTA or not articulos:
            if etiqueta is None:
                etiquetar(Etiqueta.NO_CUBIERTA)
            agregar(no_cubierta(estado["filtro"]))
        elif not texto.strip():
            if etiqueta is not Etiqueta.LEY_ABIERTA:
                etiquetar(Etiqueta.LEY_ABIERTA)
            agregar(SIN_DATOS_SUFICIENTES)
        if revisor.quitadas:
            agregar("\n\nAviso: quité una cita que no estaba entre los artículos encontrados.")
        if etiqueta is Etiqueta.RESPUESTA and not revisor.citados:
            agregar("\n\nAviso: esta respuesta no cita ningún artículo. Revisala antes de usarla.")

        fuentes = [a for a in articulos if a.numero in revisor.citados]
        if not fuentes and etiqueta is not Etiqueta.FALTA_DATO:
            fuentes = articulos[:FUENTES_CERCANAS]
        emitir({"tipo": "fuentes", "citadas": bool(revisor.citados), "articulos": fuentes})

        return {
            "turno": Turno(
                pregunta=estado["pregunta"],
                filtro=estado["filtro"],
                etiqueta=etiqueta,
                respuesta=texto,
                citadas=bool(revisor.citados),
                articulos=tuple(fuentes),
            )
        }

    async def guardar(estado: Estado) -> None:
        await conversaciones.agregar(estado["conversacion"], estado["turno"])

    grafo = StateGraph(Estado)
    grafo.add_node("preparar", preparar)
    grafo.add_node("buscar", buscar)
    grafo.add_node("redactar", redactar)
    grafo.add_node("guardar", guardar)
    grafo.add_edge(START, "preparar")
    grafo.add_edge("preparar", "buscar")
    grafo.add_edge("buscar", "redactar")
    grafo.add_edge("redactar", "guardar")
    grafo.add_edge("guardar", END)
    return grafo.compile()
