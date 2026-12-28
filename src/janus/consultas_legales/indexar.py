"""Carga o actualiza las normas. Se corre a mano: janus-indexar"""

from .arranque import FUENTES, configurar, normas


def main() -> None:
    configurar()
    destino = normas()
    for fuente in FUENTES:
        total = destino.cargar(fuente, lambda hechos, total: print(f"\r{hechos}/{total}", end="", flush=True))
        print(f"\r{fuente.norma}: {total} artículos cargados.")
