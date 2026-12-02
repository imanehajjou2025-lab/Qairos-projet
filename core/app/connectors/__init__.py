"""Connecteurs de collecte (P5).

Règles (principe n° 4) : aucune commande arbitraire, liste fixe d'outils, `subprocess` sans shell,
arguments validés (hôte normalisé, port entier), délai maximal, cible vérifiée dans le périmètre
par l'appelant avant chaque appel.
"""

CONNECTOR_VERSION = "qairos-core/0.5.0"


class ScanError(Exception):
    """Échec d'un scan sur une cible (cible injoignable, outil absent…), message en français."""
