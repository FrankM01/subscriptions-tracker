"""Clock-dependent validation, separate from storage and transport."""

from calendar import monthrange
from datetime import date


def validate_received_date(value: date, today: date) -> date:
    if value < date(1900, 1, 1) or value > today:
        raise ValueError("La fecha debe ser entre 1900 y hoy en Lima.")
    return value


def comparison_periods(year: int, month: int, today: date) -> tuple[date, date, date | None, date | None]:
    """Current month compares equal elapsed days; closed months compare in full."""
    start = date(year, month, 1)
    if year < 1900 or start > today:
        raise ValueError("Selecciona un mes entre enero de 1900 y el mes actual.")
    current = (year, month) == (today.year, today.month)
    end = today if current else date(year, month, monthrange(year, month)[1])
    if (year, month) == (1900, 1):
        return start, end, None, None
    py, pm = (year, month - 1) if month > 1 else (year - 1, 12)
    last = monthrange(py, pm)[1]
    previous_end = date(py, pm, min(today.day, last) if current else last)
    return start, end, date(py, pm, 1), previous_end
