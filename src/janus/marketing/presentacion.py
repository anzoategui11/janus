"""Cómo se escriben los números del reporte, y el control del resumen que redacta el modelo."""

import re
from decimal import Decimal

from .dominio import Cuenta, Reporte, meses_de_campaña, nombre_del_mes

_CIFRA = re.compile(r"\d+(?:[.,]\d+)*")
# "Un" y "una" quedan afuera: casi siempre son artículos.
_CHICOS = dict(zip("dos tres cuatro cinco seis siete ocho nueve diez once doce".split(), map(str, range(2, 13)), strict=True))
# Las demás cantidades en palabras no se pueden comparar con los datos.
_EN_PALABRAS = re.compile(
    r"\b(trece|catorce|quince|dieci\w+|veint\w+|treinta|cuarenta"
    r"|cincuenta|sesenta|setenta|ochenta|noventa|cien|cientos?|\w+cientos|mil|mill[oó]n(es)?|mitad|tercios?|cuartos?"
    r"|dobles?|triples?|duplic\w+|triplic\w+)\b",
    re.IGNORECASE,
)


def entero(n: int | Decimal) -> str:
    return f"{n:,.0f}".replace(",", ".")


def porcentaje(n: float | None) -> str:
    return "sin dato" if n is None else f"{n:.1f} %".replace(".", ",")


def pesos(n: Decimal | None) -> str:
    return "sin dato" if n is None else f"$ {entero(n)}"


def totales(r: Reporte) -> str:
    """Lo único que recibe el modelo."""
    # Los extremos los busca el código: el modelo a veces elige mal, y con cifras correctas el control no lo nota.
    tasas = sorted((c.tasa_de_conversion, origen) for origen, _, c in r.origenes)
    (menor, peor), (mayor, mejor) = tasas[0], tasas[-1]
    en_curso = [c.nombre for c in r.campañas if r.mes in meses_de_campaña(c.nombre)]
    renglones = [
        f"Mes del reporte: {nombre_del_mes(r.mes)}",
        f"Campaña en curso ese mes: {', '.join(en_curso) or 'ninguna'}",
        f"Consultas que llegaron en el mes: {_cuenta(r.del_mes)}",
        "La conversión del mes todavía puede subir, porque quedan consultas abiertas."
        if r.del_mes.abiertas
        else "La conversión del mes ya es definitiva: no quedan consultas abiertas.",
        f"Conversiones del mes que se pueden atribuir a una campaña: {r.del_mes.atribuibles} ({porcentaje(r.del_mes.tasa_atribuible)})",
        f"Operaciones cerradas en el mes, sin importar cuándo llegó la consulta: {r.cerradas_en_el_mes}",
        f"Últimos {len(r.tendencia)} meses: {_cuenta(r.de_la_ventana)}",
        "",
        "Campañas, cada una desde que empezó:",
        *(
            f"- {c.nombre}: {_cuenta(c.cuenta)}; pauta {pesos(c.pauta)}; costo por conversión {pesos(c.costo_por_conversion)}"
            for c in r.campañas
        ),
        "",
        f"Orígenes, en los últimos {len(r.tendencia)} meses:",
        *(f"- {origen}: {_cuenta(ventana)}" for origen, _, ventana in r.origenes),
        *(
            [f"El que más convierte es {mejor} ({porcentaje(mayor)}) y el que menos, {peor} ({porcentaje(menor)})."]
            if mayor > menor
            else []
        ),
    ]
    return "\n".join(renglones)


def _cuenta(c: Cuenta) -> str:
    return (
        f"{entero(c.consultas)} consultas, {entero(c.cotizadas)} con cotización ({porcentaje(c.tasa_de_cotizacion)}), "
        f"{entero(c.convertidas)} convertidas ({porcentaje(c.tasa_de_conversion)}), {entero(c.abiertas)} todavía abiertas"
    )


def cifras_ajenas(texto: str, datos: str) -> list[str]:
    """Las cantidades del texto que no están en los datos, tal como están escritas ahí."""
    conocidas = set(_CIFRA.findall(datos))
    chicos = [p for p in re.findall(r"\w+", texto) if _CHICOS.get(p.lower()) not in (None, *conocidas)]
    return [c for c in _CIFRA.findall(texto) if c not in conocidas] + chicos + [m[0] for m in _EN_PALABRAS.finditer(texto)]
