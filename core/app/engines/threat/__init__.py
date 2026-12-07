"""Q-THREAT : applicabilité d'une CVE à un logiciel versionné, et priorisation (fonctions pures)."""

from app.engines.threat.applicability import Verdict, evaluate, parse_version
from app.engines.threat.priority import Priority, prioritize

__all__ = ["Priority", "Verdict", "evaluate", "parse_version", "prioritize"]
