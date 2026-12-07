"""Q-CLOCK : deux moteurs indépendants (aucun import de l'un dans l'autre).

- `risk_engine`     : quel est le risque quantique de chaque actif (criticité, exposition, durée X).
- `temporal_engine` : quand agir (échéances, retards, calendrier).
Un service d'orchestration les combine ; ils ne se connaissent pas.
"""
