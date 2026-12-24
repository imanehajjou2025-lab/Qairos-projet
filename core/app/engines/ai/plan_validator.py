"""Validateur déterministe des plans de migration proposés par l'IA.

Il s'applique **même si le service IA est remplacé ou bogué**. Règles par étape :
1. actif connu du contexte et vulnérable au quantique ;
2. algorithme cible = standard post-quantique (FIPS 203/204/205) ou hybride ;
   dont la famille couvre un usage vulnérable de l'actif (signer : ML-DSA/SLH-DSA ; échanger
   une clé ou chiffrer : ML-KEM ou hybride) ;
3. force suffisante pour le niveau DGSSI de l'actif (niveau ≥ 3 → catégorie NIST ≥ 3) ;
4. dates cohérentes et fin ≤ date limite Q-CLOCK (actif déjà en retard : avertissement) ;
5. dépendances existantes, sans cycle, et début ≥ fin des dépendances.
"""

from dataclasses import dataclass, field
from datetime import date

from app.engines.ai.algorithms import classify_algorithm, security_category


@dataclass(frozen=True)
class AssetFacts:
    dgssi_level: int
    deadline: date | None  # None = pas de date limite (actif en retard) ou non évalué
    late: bool
    vulnerable: bool
    usages: frozenset[str] = frozenset()  # usages de la cryptographie vulnérable


@dataclass(frozen=True)
class PlanStep:
    order: int
    asset_id: str
    target_algorithm: str
    planned_start: date | None
    planned_end: date | None
    depends_on: tuple[int, ...] = ()


@dataclass
class StepVerdict:
    order: int
    ok: bool = True
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def fail(self, message: str) -> None:
        self.ok = False
        self.errors.append(message)


def _cycles(deps: dict[int, tuple[int, ...]]) -> set[int]:
    """Étapes appartenant à un cycle de dépendances."""
    bad: set[int] = set()
    for start in deps:
        stack, seen = list(deps[start]), set()
        while stack:
            cur = stack.pop()
            if cur == start:
                bad.add(start)
                break
            if cur in seen or cur not in deps:
                continue
            seen.add(cur)
            stack.extend(deps[cur])
    return bad


def _covered_usages(algorithm: str) -> frozenset[str]:
    name = algorithm.upper().replace("-", "").replace("_", "")
    if "MLKEM" in name:  # échange hybride compris
        return frozenset({"key_exchange", "encryption"})
    return frozenset({"signature"})


def validate_plan(steps: list[PlanStep], facts: dict[str, AssetFacts]) -> list[StepVerdict]:
    verdicts = {s.order: StepVerdict(s.order) for s in steps}
    by_order = {s.order: s for s in steps}
    if len(by_order) != len(steps):
        for s in steps:
            verdicts[s.order].fail("numéro d'étape en double")
    for s in steps:
        v = verdicts[s.order]
        asset = facts.get(s.asset_id)
        if asset is None:
            v.fail("actif inconnu ou hors du contexte fourni")
        elif not asset.vulnerable:
            v.fail(
                "l'actif n'a aucune cryptographie vulnérable au quantique : migration sans objet"
            )
        kind = classify_algorithm(s.target_algorithm)
        if kind is None:
            v.fail(
                f"algorithme cible « {s.target_algorithm} » non conforme : attendu un standard "
                "FIPS 203/204/205 ou un échange hybride (ex. X25519MLKEM768)"
            )
        elif asset is not None:
            needed = asset.usages & {"key_exchange", "encryption", "signature"}
            if needed and not needed & _covered_usages(s.target_algorithm):
                v.fail(
                    f"« {s.target_algorithm} » ne remplace aucun usage vulnérable de l'actif : "
                    + ("signature → ML-DSA ou SLH-DSA" if "signature" in needed
                       else "échange de clés → ML-KEM ou hybride")
                )  # fmt: skip
            category = security_category(s.target_algorithm) or 0
            if asset.dgssi_level >= 3 and category < 3:
                v.fail(
                    f"force insuffisante (catégorie NIST {category}) pour un actif de niveau "
                    f"DGSSI {asset.dgssi_level} : catégorie ≥ 3 requise"
                )
        if s.planned_start and s.planned_end and s.planned_start > s.planned_end:
            v.fail("la date de début est postérieure à la date de fin")
        if asset is not None:
            if asset.late:
                v.warnings.append("actif déjà en retard : planifier au plus tôt")
            if s.planned_end is None:
                v.warnings.append("aucune date de fin : échéance non vérifiable")
            elif asset.deadline is not None and s.planned_end > asset.deadline:
                v.fail(
                    f"fin prévue ({s.planned_end}) postérieure à la date limite "
                    f"Q-CLOCK ({asset.deadline})"
                )
        for dep in s.depends_on:
            d = by_order.get(dep)
            if d is None:
                v.fail(f"dépendance inconnue : étape {dep}")
            elif dep == s.order:
                v.fail("une étape ne peut pas dépendre d'elle-même")
            elif s.planned_start and d.planned_end and s.planned_start < d.planned_end:
                v.fail(f"début avant la fin de l'étape dépendante {dep}")
    for order in _cycles({s.order: s.depends_on for s in steps}):
        verdicts[order].fail("dépendances circulaires")
    # Une étape dépendant d'une étape rejetée ne peut pas être approuvée seule.
    changed = True
    while changed:
        changed = False
        for s in steps:
            v = verdicts[s.order]
            if v.ok and any(dep in verdicts and not verdicts[dep].ok for dep in s.depends_on):
                v.fail("dépend d'une étape rejetée par le validateur")
                changed = True
    return [verdicts[s.order] for s in steps]
