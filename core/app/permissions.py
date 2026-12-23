"""Catalogue des permissions et matrice par défaut des rôles système.

Le catalogue (codes) est dans le code (les routes y font référence) ; la matrice rôle → permissions
est en base (`role_permissions`) et modifiable par l'administrateur. Les valeurs ci-dessous
ne servent qu'à amorcer les rôles système d'une organisation.
"""

from dataclasses import dataclass

from app.models.org import Role


@dataclass(frozen=True)
class Permission:
    code: str
    label: str
    # Action réservée à un humain : jamais attribuable à un compte de service (IA).
    human_only: bool = False


_CATALOG = [
    Permission("organization.manage", "Modifier l'organisation et son profil"),
    Permission("users.manage", "Gérer les utilisateurs et leurs rôles additionnels"),
    Permission("roles.manage", "Gérer les rôles et la matrice de permissions"),
    Permission("scopes.manage", "Gérer les périmètres autorisés"),
    Permission("inventory.write", "Créer / modifier actifs, services, zones, dépendances, flux"),
    Permission("collection.run", "Lancer des scans et importer des rapports"),
    Permission("scans.approve", "Approuver l'exécution d'un scan par un agent", human_only=True),
    Permission("agents.manage", "Enregistrer, révoquer les agents scanners", human_only=True),
    Permission("observations.review", "Confirmer ou rejeter les rattachements d'observations"),
    Permission("auditlog.read", "Consulter le journal d'audit"),
    Permission("access.read", "Consulter l'analyse et les revues d'accès"),
    Permission("access.review", "Mener les revues d'accès et traiter les anomalies d'accès"),
    Permission("audit.write", "Conduire les audits : missions, tests, constats"),
    Permission("risk.write", "Créer et modifier les risques"),
    Permission("compliance.write", "Gérer contrôles, correspondances et évaluations"),
    Permission("quantum.manage", "Modifier les hypothèses quantiques (CDF, seuil, graine)"),
    Permission("evidence.read", "Consulter et télécharger les preuves"),
    Permission("evidence.write", "Déposer des preuves et les rattacher"),
    Permission("events.manage", "Superviser et relancer les événements de domaine"),
    # Réservées aux phases 3D / 3E : déjà au catalogue pour que la matrice et la séparation
    # des tâches s'appuient sur des codes stables.
    Permission("remediation.assign", "Affecter une action corrective", human_only=True),
    Permission("remediation.submit", "Soumettre une correction et ses preuves"),
    Permission("remediation.verify", "Vérifier indépendamment une correction", human_only=True),
    Permission("remediation.close", "Clôturer ou rouvrir une action", human_only=True),
    Permission("risk.accept", "Accepter un risque", human_only=True),
    Permission("plan.approve", "Approuver un plan de traitement ou de migration", human_only=True),
    Permission("ledger.seal", "Sceller le registre de preuves", human_only=True),
    Permission("ledger.verify", "Vérifier l'intégrité du registre"),
    Permission("ai.use", "Interroger l'assistant IA et consulter ses brouillons"),
    Permission("knowledge.read", "Consulter et interroger la base de connaissances"),
    Permission("knowledge.read.confidential", "Lire les documents classés confidentiels"),
    Permission("knowledge.write", "Importer des documents dans la base de connaissances"),
    Permission("knowledge.manage", "Charger les référentiels, archiver, réindexer la base"),
    Permission("ai.context.read", "Lire le contexte autorisé (service IA)"),
    Permission("ai.draft.write", "Déposer des brouillons d'analyse (service IA)"),
]

CATALOG: dict[str, Permission] = {p.code: p for p in _CATALOG}
HUMAN_ONLY: frozenset[str] = frozenset(p.code for p in _CATALOG if p.human_only)

# Matrice de la section 9 de le brief initial, étendue aux nouvelles permissions.
DEFAULT_ROLE_PERMISSIONS: dict[Role, frozenset[str]] = {
    Role.ADMIN: frozenset(
        {
            "organization.manage",
            "users.manage",
            "roles.manage",
            "scopes.manage",
            "inventory.write",
            "collection.run",
            "agents.manage",
            "scans.approve",
            "auditlog.read",
            "access.read",
            "access.review",
            "evidence.read",
            "evidence.write",
            "events.manage",
            "ledger.seal",
            "ledger.verify",
            "ai.use",
            "knowledge.read",
            "knowledge.read.confidential",
            "knowledge.write",
            "knowledge.manage",
        }
    ),
    Role.RSSI: frozenset(
        {
            "inventory.write",
            "quantum.manage",
            "risk.write",
            "compliance.write",
            "collection.run",
            "observations.review",
            "scans.approve",
            "auditlog.read",
            "access.read",
            "access.review",
            "evidence.read",
            "evidence.write",
            "remediation.assign",
            "remediation.verify",
            "remediation.close",
            "risk.accept",
            "plan.approve",
            "ledger.seal",
            "ledger.verify",
            "ai.use",
            "knowledge.read",
            "knowledge.read.confidential",
            "knowledge.write",
            "knowledge.manage",
        }
    ),
    Role.ANALYST: frozenset(
        {
            "inventory.write",
            "risk.write",
            "compliance.write",
            "collection.run",
            "observations.review",
            "evidence.read",
            "evidence.write",
            "remediation.submit",
            "ai.use",
            "knowledge.read",
            "knowledge.write",
        }
    ),
    Role.AUDITOR: frozenset(
        {
            "auditlog.read",
            "audit.write",
            "access.read",
            "evidence.read",
            "evidence.write",
            "remediation.verify",
            "remediation.close",
            "ledger.seal",
            "ledger.verify",
            "ai.use",
            "knowledge.read",
            "knowledge.read.confidential",
        }
    ),
    Role.EXECUTIVE: frozenset({"risk.accept", "plan.approve", "ai.use", "knowledge.read"}),
    Role.AI_SERVICE: frozenset({"ai.context.read", "ai.draft.write"}),
}

SYSTEM_ROLE_LABELS: dict[Role, tuple[str, str]] = {
    Role.ADMIN: ("Administrateur", "Gère l'organisation, les utilisateurs et la configuration"),
    Role.RSSI: ("RSSI", "Pilote la sécurité : risques, conformité, plans de traitement"),
    Role.ANALYST: ("Analyste", "Inventaire, collecte, vulnérabilités, cryptographie"),
    Role.AUDITOR: ("Auditeur", "Audits, constats, vérification indépendante des preuves"),
    Role.EXECUTIVE: ("Direction", "Décisions, acceptation des risques, rapports"),
    Role.AI_SERVICE: ("Service IA", "Compte technique du service IA (aucun droit de décision)"),
}

# Rôles qui ne doivent jamais perdre ces permissions (anti-verrouillage de l'organisation).
LOCKOUT_GUARD: dict[Role, frozenset[str]] = {
    Role.ADMIN: frozenset({"users.manage", "roles.manage"}),
}

# Règles de séparation des tâches amorcées pour chaque organisation.
# scope « static » : un même rôle / utilisateur ne doit pas cumuler les deux permissions ;
# scope « entity » : une même personne ne doit pas faire les deux actions sur le même objet
# (contrôle d'exécution appliqué par Q-CONTROL, phase 3E).
DEFAULT_SOD_RULES: list[dict[str, str]] = [
    {
        "code": "submit-verify",
        "description": "Qui soumet une correction ne doit pas pouvoir la vérifier.",
        "action_a": "remediation.submit",
        "action_b": "remediation.verify",
        "scope": "static",
        "severity": "high",
    },
    {
        "code": "submit-close",
        "description": "Qui soumet une correction ne doit pas pouvoir la clôturer.",
        "action_a": "remediation.submit",
        "action_b": "remediation.close",
        "scope": "static",
        "severity": "high",
    },
    {
        "code": "ai-approve",
        "description": "Un compte de service IA ne doit jamais pouvoir approuver.",
        "action_a": "ai.draft.write",
        "action_b": "plan.approve",
        "scope": "static",
        "severity": "critical",
    },
    {
        "code": "entity-submit-verify",
        "description": "Sur une même remédiation : le responsable ne vérifie pas sa correction.",
        "action_a": "remediation.submit",
        "action_b": "remediation.verify",
        "scope": "entity",
        "severity": "high",
    },
    {
        "code": "entity-submit-close",
        "description": "Sur une même remédiation : le responsable ne la clôture pas lui-même.",
        "action_a": "remediation.submit",
        "action_b": "remediation.close",
        "scope": "entity",
        "severity": "high",
    },
    {
        "code": "entity-assign-verify",
        "description": "Sur une même remédiation : qui affecte l'action ne la vérifie pas.",
        "action_a": "remediation.assign",
        "action_b": "remediation.verify",
        "scope": "entity",
        "severity": "medium",
    },
]
