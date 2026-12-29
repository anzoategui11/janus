"""Horario de InmoPlus, siempre en hora argentina aunque el servidor use otra. Los feriados cuentan como hábiles."""

from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

ARGENTINA = ZoneInfo("America/Argentina/Buenos_Aires")
_ABRE, _CIERRA = 9, 18  # del Reglamento interno


def proxima_revision(ahora: datetime) -> datetime:
    """La hora en punto siguiente, de lunes a viernes de 9 a 18."""
    hora = ahora.astimezone(ARGENTINA).replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)
    while hora.weekday() > 4 or not _ABRE <= hora.hour <= _CIERRA:
        hora += timedelta(hours=1)
    return hora


def sumar_dias_habiles(desde: datetime, dias: int) -> datetime:
    """La misma hora, tantos días hábiles después."""
    momento = desde.astimezone(ARGENTINA)
    if momento.weekday() > 4:  # el plazo empieza a correr el lunes
        momento = datetime.combine(momento, time(_ABRE), ARGENTINA)
        while momento.weekday() > 4:
            momento += timedelta(days=1)
    while dias:
        momento += timedelta(days=1)
        dias -= momento.weekday() < 5
    return momento
