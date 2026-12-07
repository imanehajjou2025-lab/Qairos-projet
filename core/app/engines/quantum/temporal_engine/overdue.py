"""Règle unique de retard, utilisée par tous les modules (remédiations, revues, plans, échéances).

Un élément est « en retard » (`overdue`) si son statut est encore actif et que son échéance est
dépassée. `overdue` est un statut *dérivé* : il n'est jamais stocké, donc jamais incohérent.
"""

from datetime import UTC, date, datetime

CLOSED_STATUSES = frozenset(
    {"done", "closed", "completed", "verified", "rejected", "cancelled", "accepted", "resolved"}
)


def _as_date(value: date | datetime) -> date:
    if isinstance(value, datetime):
        return (value if value.tzinfo else value.replace(tzinfo=UTC)).astimezone(UTC).date()
    return value


def is_overdue(
    due: date | datetime | None, status: str, today: date | datetime | None = None
) -> bool:
    """Vrai si l'échéance est strictement passée et le statut non terminal.

    Le jour même de l'échéance n'est pas un retard ; `today` est injectable (tests, rapports).
    """
    if due is None or status in CLOSED_STATUSES:
        return False
    now = _as_date(today) if today is not None else datetime.now(UTC).date()
    return _as_date(due) < now


def effective_status(
    due: date | datetime | None, status: str, today: date | datetime | None = None
) -> str:
    """Statut à afficher : `overdue` si l'élément est en retard, sinon le statut stocké."""
    return "overdue" if is_overdue(due, status, today) else status
