"""Chat por línea de comandos. Es un cliente de la API, igual que lo será la página web."""

import json
import os
import sys
from collections.abc import Iterator

import httpx
from dotenv import load_dotenv

CAMPOS = {"articulo": "artículo", "capitulo": "capítulo", "libro": "libro"}
AYUDA = """\
/filtro articulo 1198      busca solo en ese artículo
/filtro capitulo locación  busca solo en ese capítulo
/filtro libro 3            busca solo en ese libro (0 es el Título Preliminar)
/filtro borrar             quita los filtros
/nueva                     empieza otra conversación
/salir"""


def cambiar_filtro(filtro: dict[str, str], pedido: str) -> str:
    """Modifica el filtro y devuelve qué mostrarle a la persona."""
    campo, _, valor = pedido.strip().partition(" ")
    campo = campo.lower().translate(str.maketrans("áéíóú", "aeiou"))
    if campo == "borrar":
        filtro.clear()
        return "Filtros quitados."
    if campo not in CAMPOS or not valor.strip():
        return AYUDA
    filtro[campo] = valor.strip()
    return f"Filtro activo: {describir(filtro)}. Queda puesto hasta que lo borres."


def describir(filtro: dict[str, str]) -> str:
    return ", ".join(f"{CAMPOS[c]} {v}" for c, v in filtro.items())


def eventos(lineas: Iterator[str]) -> Iterator[tuple[str, dict]]:
    tipo = ""
    for linea in lineas:
        if linea.startswith("event: "):
            tipo = linea[7:]
        elif linea.startswith("data: "):
            yield tipo, json.loads(linea[6:])


def preguntar(cliente: httpx.Client, pregunta: str, conversacion: str, filtro: dict) -> str:
    pedido = {"pregunta": pregunta, "conversacion": conversacion, "filtro": filtro}
    with cliente.stream("POST", "/consultas", json=pedido) as respuesta:
        respuesta.raise_for_status()
        for tipo, datos in eventos(respuesta.iter_lines()):
            if tipo == "inicio":
                conversacion = datos["conversacion"]
            elif tipo == "texto":
                print(datos["texto"], end="", flush=True)
            elif tipo == "fuentes" and datos["articulos"]:
                print("\n\nFuentes:" if datos["citadas"] else "\n\nArtículos más cercanos:")
                for a in datos["articulos"]:
                    print(f"\n  Art. {a['numero']}. {a['titulo']} ({a['norma']})")
                    if a["ultima_modificacion"]:
                        print(f"  Última modificación: {a['ultima_modificacion']}")
                    print("  " + a["texto"].replace("\n", "\n  "))
                    print(f"  {a['url']}")
            elif tipo == "error":
                print(f"\n{datos['mensaje']}")
            elif tipo == "fin":
                print(f"\n\n({datos['primera_palabra_ms']} ms hasta la primera palabra)")
    return conversacion


def main() -> None:
    load_dotenv()
    for flujo in (sys.stdin, sys.stdout):
        flujo.reconfigure(encoding="utf-8")
    conversacion, filtro = "", {}
    print("Janus, consultas legales. Escribí tu pregunta o /ayuda.")
    with httpx.Client(base_url=os.environ.get("JANUS_API_URL", "http://127.0.0.1:8100"), timeout=90) as cliente:
        while True:
            try:
                texto = input(f"\n[{describir(filtro)}] > " if filtro else "\n> ").strip()
            except (EOFError, KeyboardInterrupt):
                break
            if texto == "/salir":
                break
            if texto == "/nueva":
                conversacion = ""
                print("Conversación nueva.")
            elif texto.startswith("/filtro"):
                print(cambiar_filtro(filtro, texto.removeprefix("/filtro")))
            elif texto.startswith("/"):
                print(AYUDA)
            elif texto:
                try:
                    conversacion = preguntar(cliente, texto, conversacion, filtro)
                except httpx.HTTPError:
                    print("No pude hablar con Janus. ¿Está corriendo janus-api?")
