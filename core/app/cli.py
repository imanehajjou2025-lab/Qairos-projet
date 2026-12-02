"""Commandes d'administration de qairos-core.

Exemple (dans le conteneur) :
    python -m app.cli create-org --name "CHU Atlas" --slug chu-atlas \\
        --admin-email admin@chu-atlas.ma --admin-name "Admin CHU"
Le mot de passe est lu dans QAIROS_ADMIN_PASSWORD, sinon demandé au clavier.
"""

import argparse
import getpass
import os
import sys

from app.db import get_sessionmaker
from app.services.bootstrap import BootstrapError, create_organization_with_admin


def _create_org(args: argparse.Namespace) -> int:
    password = os.environ.get("QAIROS_ADMIN_PASSWORD") or getpass.getpass(
        "Mot de passe de l'administrateur : "
    )
    with get_sessionmaker()() as db:
        try:
            org, admin = create_organization_with_admin(
                db,
                name=args.name,
                slug=args.slug,
                admin_email=args.admin_email,
                admin_full_name=args.admin_name,
                admin_password=password,
            )
        except BootstrapError as exc:
            print(f"Erreur : {exc}", file=sys.stderr)
            return 1
    print(f"Organisation créée : {org.slug} ({org.id}) ; administrateur : {admin.email}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.cli", description="Administration QAIROS")
    sub = parser.add_subparsers(dest="command", required=True)

    create = sub.add_parser("create-org", help="Créer une organisation et son administrateur")
    create.add_argument("--name", required=True)
    create.add_argument("--slug", required=True)
    create.add_argument("--admin-email", required=True)
    create.add_argument("--admin-name", required=True)
    create.set_defaults(func=_create_org)

    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
