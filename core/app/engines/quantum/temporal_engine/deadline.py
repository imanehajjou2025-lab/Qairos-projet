"""Moteur temporel : transforme un délai en échéance calendaire et en état d'urgence."""

from datetime import date, timedelta

DAYS_PER_YEAR = 365.25
URGENT_WITHIN_YEARS = 1.0


def deadline_date(today: date, d_star_years: float | None) -> date | None:
    """Date limite pour commencer la migration ; None si le délai est déjà dépassé."""
    if d_star_years is None:
        return None
    return today + timedelta(days=round(d_star_years * DAYS_PER_YEAR))


def clock_state(d_star_years: float | None, vulnerable: bool = True) -> str:
    """`not_applicable` · `late` (en retard) · `urgent` (moins d'un an) · `planned`."""
    if not vulnerable:
        return "not_applicable"
    if d_star_years is None:
        return "late"
    return "urgent" if d_star_years < URGENT_WITHIN_YEARS else "planned"
