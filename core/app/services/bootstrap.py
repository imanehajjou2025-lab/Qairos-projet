"""Création d'une organisation et de son premier administrateur."""

import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Organization, Role, User
from app.security import PASSWORD_MIN_LENGTH, hash_password
from app.services import audit

SLUG_RE = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,62}[a-z0-9])?$")


class BootstrapError(ValueError):
    pass


def create_organization_with_admin(
    db: Session,
    *,
    name: str,
    slug: str,
    admin_email: str,
    admin_full_name: str,
    admin_password: str,
) -> tuple[Organization, User]:
    slug = slug.strip().lower()
    email = admin_email.strip().lower()
    if not SLUG_RE.match(slug):
        raise BootstrapError("Identifiant (slug) invalide : minuscules, chiffres et tirets")
    if len(admin_password) < PASSWORD_MIN_LENGTH:
        raise BootstrapError(
            f"Le mot de passe doit contenir au moins {PASSWORD_MIN_LENGTH} caractères"
        )
    if db.scalar(select(Organization.id).where(Organization.slug == slug)) is not None:
        raise BootstrapError(f"L'organisation « {slug} » existe déjà")
    if db.scalar(select(User.id).where(User.email == email)) is not None:
        raise BootstrapError(f"Un compte existe déjà avec l'email {email}")

    org = Organization(name=name.strip(), slug=slug)
    db.add(org)
    db.flush()
    admin = User(
        org_id=org.id,
        email=email,
        full_name=admin_full_name.strip(),
        role=Role.ADMIN,
        password_hash=hash_password(admin_password),
        is_active=True,
    )
    db.add(admin)
    db.flush()
    audit.record(
        db,
        org_id=org.id,
        action="organization.bootstrap",
        entity_type="organization",
        entity_id=org.id,
        payload={"slug": slug, "admin_email": email},
    )
    db.commit()
    return org, admin
