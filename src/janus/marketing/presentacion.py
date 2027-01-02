"""Cómo se escriben los números del reporte."""

from decimal import Decimal


def entero(n: int | Decimal) -> str:
    return f"{n:,.0f}".replace(",", ".")


def porcentaje(n: float | None) -> str:
    return "sin dato" if n is None else f"{n:.1f} %".replace(".", ",")


def pesos(n: Decimal | None) -> str:
    return "sin dato" if n is None else f"$ {entero(n)}"
