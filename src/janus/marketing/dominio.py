"""Las consultas que trae el marketing y qué pasó con ellas. No depende de Odoo ni de PostgreSQL."""

import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from enum import StrEnum

VENTANA = 12  # meses que abarca cada reporte, con el elegido
_ESTACIONES = {"Verano": 12, "Otoño": 3, "Invierno": 6, "Primavera": 9}  # mes en que empieza cada una
_CAMPAÑA = re.compile(rf"\b({'|'.join(_ESTACIONES)}) (\d{{4}})$")


class SinDatos(Exception):
    """Todavía no hay una copia, o el mes pedido está fuera de ella."""


class Estado(StrEnum):
    CONVERTIDA = "Convertida"  # su cotización está confirmada
    PERDIDA = "Perdida"
    ABIERTA = "Abierta"


@dataclass(frozen=True)
class Consulta:
    """Una persona o empresa que preguntó por una propiedad. No dice quién es."""

    id: str  # anónimo, y el mismo en todas las copias
    llego: date
    operacion: str
    origen: str
    campaña: str | None
    cotizada: bool  # recibió una cotización
    estado: Estado
    cerro: date | None  # solo las convertidas


@dataclass(frozen=True)
class Datos:
    consultas: tuple[Consulta, ...]
    pauta: dict[date, Decimal]  # pesos sin IVA gastados en cada mes, que se nombra por su día 1
    avisos: tuple[str, ...] = ()


@dataclass(frozen=True)
class Cuenta:
    consultas: int
    cotizadas: int
    convertidas: int
    abiertas: int
    atribuibles: int  # convertidas que tienen campaña

    @property
    def perdidas(self) -> int:
        return self.consultas - self.convertidas - self.abiertas

    @property
    def tasa_de_cotizacion(self) -> float | None:
        return _porcentaje(self.cotizadas, self.consultas)

    @property
    def tasa_de_conversion(self) -> float | None:
        return _porcentaje(self.convertidas, self.consultas)

    @property
    def tasa_atribuible(self) -> float | None:
        return _porcentaje(self.atribuibles, self.convertidas)


@dataclass(frozen=True)
class Campaña:
    """Desde que empezó hasta el fin del mes elegido."""

    nombre: str
    cuenta: Cuenta
    pauta: Decimal | None  # None si no se sabe: no es lo mismo que cero

    @property
    def costo_por_consulta(self) -> Decimal | None:
        return _dividir(self.pauta, self.cuenta.consultas)

    @property
    def costo_por_conversion(self) -> Decimal | None:
        return _dividir(self.pauta, self.cuenta.convertidas)


@dataclass(frozen=True)
class Reporte:
    mes: date
    del_mes: Cuenta
    cerradas_en_el_mes: int  # sin importar cuándo llegó la consulta
    de_la_ventana: Cuenta
    campañas: tuple[Campaña, ...]  # la más nueva primero
    origenes: tuple[tuple[str, Cuenta, Cuenta], ...]  # en el mes y en la ventana
    tendencia: tuple[tuple[date, Cuenta], ...]  # del mes más viejo al elegido
    origenes_por_mes: tuple[tuple[date, str, Cuenta], ...]
    consultas: tuple[Consulta, ...]  # las de la ventana


def armar_reporte(datos: Datos, mes: date) -> Reporte:
    """El de ese mes. Los estados son los de la copia, no los que había al terminar el mes."""
    if mes not in meses_con_datos(datos):
        raise SinDatos(f"No hay datos de {nombre_del_mes(mes)}.")
    hasta_el_mes = [c for c in datos.consultas if _mes(c.llego) <= mes]
    primero = max(sumar_meses(mes, 1 - VENTANA), min(_mes(c.llego) for c in hasta_el_mes))
    ventana = [c for c in hasta_el_mes if _mes(c.llego) >= primero]
    del_mes = [c for c in ventana if _mes(c.llego) == mes]
    meses = []
    while primero <= mes:
        meses.append(primero)
        primero = sumar_meses(primero, 1)
    origenes = sorted({c.origen for c in ventana}, key=lambda o: (-sum(c.origen == o for c in ventana), o))
    return Reporte(
        mes=mes,
        del_mes=contar(del_mes),
        cerradas_en_el_mes=sum(c.cerro is not None and _mes(c.cerro) == mes for c in datos.consultas),
        de_la_ventana=contar(ventana),
        campañas=_campañas(hasta_el_mes, {c.campaña for c in ventana if c.campaña}, datos.pauta, mes),
        origenes=tuple((o, contar(del_mes, lambda c, o=o: c.origen == o), contar(ventana, lambda c, o=o: c.origen == o)) for o in origenes),
        tendencia=tuple((m, contar(ventana, lambda c, m=m: _mes(c.llego) == m)) for m in meses),
        origenes_por_mes=tuple(
            (m, o, cuenta)
            for m in meses
            for o in origenes
            if (cuenta := contar(ventana, lambda c, m=m, o=o: c.origen == o and _mes(c.llego) == m)).consultas
        ),
        consultas=tuple(sorted(ventana, key=lambda c: (c.llego, c.id))),
    )


def _campañas(consultas: Sequence[Consulta], nombres: set[str], pauta: dict[date, Decimal], hasta: date) -> tuple[Campaña, ...]:
    campañas = []
    for nombre in nombres:
        suyas = [c for c in consultas if c.campaña == nombre]
        gasto = [pauta[m] for m in meses_de_campaña(nombre) if m in pauta and m <= hasta]
        campañas.append((max(c.llego for c in suyas), Campaña(nombre, contar(suyas), sum(gasto) if gasto else None)))
    return tuple(c for _, c in sorted(campañas, key=lambda x: (x[0], x[1].nombre), reverse=True))


def contar(consultas: Sequence[Consulta], cuales: Callable[[Consulta], bool] = lambda _: True) -> Cuenta:
    elegidas = [c for c in consultas if cuales(c)]
    convertidas = [c for c in elegidas if c.estado is Estado.CONVERTIDA]
    return Cuenta(
        consultas=len(elegidas),
        cotizadas=sum(c.cotizada for c in elegidas),
        convertidas=len(convertidas),
        abiertas=sum(c.estado is Estado.ABIERTA for c in elegidas),
        atribuibles=sum(c.campaña is not None for c in convertidas),
    )


def meses_de_campaña(nombre: str) -> tuple[date, ...]:
    """Los tres de su estación. "Verano 2027" va de diciembre de 2026 a febrero de 2027. Vacío si el nombre no la dice."""
    encontrado = _CAMPAÑA.search(nombre)
    if not encontrado:
        return ()
    empieza, año = _ESTACIONES[encontrado[1]], int(encontrado[2])
    primero = date(año - (empieza == 12), empieza, 1)
    return tuple(sumar_meses(primero, n) for n in range(3))


def meses_con_datos(datos: Datos) -> list[date]:
    """Los meses en los que llegó alguna consulta, del más nuevo al más viejo."""
    return sorted({_mes(c.llego) for c in datos.consultas}, reverse=True)


def sumar_meses(mes: date, cuantos: int) -> date:
    meses = mes.year * 12 + mes.month - 1 + cuantos
    return date(meses // 12, meses % 12 + 1, 1)


_MESES = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre")


def nombre_del_mes(mes: date) -> str:
    return f"{_MESES[mes.month - 1]} de {mes.year}"


def _mes(dia: date) -> date:
    return dia.replace(day=1)


def _porcentaje(parte: int, total: int) -> float | None:
    return 100 * parte / total if total else None


def _dividir(importe: Decimal | None, entre: int) -> Decimal | None:
    return importe / entre if importe is not None and entre else None
