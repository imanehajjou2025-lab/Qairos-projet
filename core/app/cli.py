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

from sqlalchemy import select

from app.db import get_sessionmaker
from app.models import User
from app.services import audit, studies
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


def _load_reference(args: argparse.Namespace) -> int:
    from pathlib import Path

    from app.services.threat_feeds import LOADERS, FeedError

    content = Path(args.file).read_bytes()
    if content[:2] == bytes([0x1F, 0x8B]):  # flux officiels distribués compressés (EPSS : .csv.gz)
        import gzip

        content = gzip.decompress(content)
    with get_sessionmaker()() as db:
        try:
            count = LOADERS[args.kind](db, content, args.version, args.source_url)
        except FeedError as exc:
            print(f"Erreur : {exc}", file=sys.stderr)
            return 1
        db.commit()
    print(f"{count} enregistrement(s) chargé(s) ({args.kind}, version {args.version})")
    return 0


def _grant_platform_admin(args: argparse.Namespace) -> int:
    with get_sessionmaker()() as db:
        user = db.scalar(select(User).where(User.email == args.email.strip().lower()))
        if user is None:
            print("Compte introuvable", file=sys.stderr)
            return 1
        user.is_consultant = True
        user.is_platform_admin = True
        audit.record(
            db,
            org_id=user.org_id,
            action="user.platform_admin_granted",
            entity_type="user",
            entity_id=user.id,
        )
        db.commit()
    print(f"{args.email} est administrateur principal de la plateforme")
    return 0


def _adopt_study(args: argparse.Namespace) -> int:
    with get_sessionmaker()() as db:
        user = db.scalar(select(User).where(User.email == args.email.strip().lower()))
        if user is None or not user.is_consultant:
            print("Compte introuvable ou non autorisé à tenir des dossiers", file=sys.stderr)
            return 1
        if studies.is_member_account(db, user.id):
            print("Ce compte a déjà son dossier", file=sys.stderr)
            return 1
        studies.adopt(db, user, name=args.name, objective=args.objective)
        db.commit()
    print(f"Dossier « {args.name} » créé à partir des données existantes")
    return 0


def _load_framework(args: argparse.Namespace) -> int:
    from pathlib import Path

    from app.services.compliance import load_framework
    from app.services.threat_feeds import FeedError

    with get_sessionmaker()() as db:
        try:
            fw, count = load_framework(db, Path(args.file).read_bytes())
        except FeedError as exc:
            print(f"Erreur : {exc}", file=sys.stderr)
            return 1
        db.commit()
    print(f"Référentiel {fw.code} {fw.version} : {count} exigence(s)")
    return 0


def _key_backup(args: argparse.Namespace) -> int:
    import json
    import uuid as _uuid

    from app.services import ledger_keys

    passphrase = os.environ.get("QAIROS_KEY_PASSPHRASE") or getpass.getpass("Passphrase : ")
    doc = ledger_keys.backup(_uuid.UUID(args.org_id), args.key_id, passphrase)
    with open(args.out, "x", encoding="utf-8") as handle:  # refuse d'écraser un fichier
        json.dump(doc, handle, indent=2)
    print(f"Sauvegarde chiffrée écrite : {args.out}")
    return 0


def _key_restore(args: argparse.Namespace) -> int:
    import json

    from app.services import ledger_keys

    passphrase = os.environ.get("QAIROS_KEY_PASSPHRASE") or getpass.getpass("Passphrase : ")
    with open(args.file, encoding="utf-8") as handle:
        org_id, key_id = ledger_keys.restore(json.load(handle), passphrase)
    print(f"Clé {key_id[:16]} restaurée pour l'organisation {org_id}")
    return 0


def _key_protect(args: argparse.Namespace) -> int:
    """Chiffre au repos les graines en clair (passphrase : LEDGER_KEY_PASSPHRASE)."""
    from sqlalchemy import select

    from app.models import LedgerKey
    from app.services import ledger_signer as signer

    passphrase = os.environ.get("LEDGER_KEY_PASSPHRASE") or getpass.getpass("Passphrase : ")
    done = {"protected": 0, "already": 0, "missing": 0}
    with get_sessionmaker()() as db:
        for key in db.scalars(select(LedgerKey)):
            if not signer.key_file(key.org_id, key.key_id).exists():
                done["missing"] += 1
                continue
            done[signer.protect_file(key.org_id, key.key_id, passphrase)] += 1
    print(
        f"Clés : {done['protected']} chiffrée(s), {done['already']} déjà protégée(s), "
        f"{done['missing']} fichier(s) absent(s)"
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.cli", description="Administration QAIROS")
    sub = parser.add_subparsers(dest="command", required=True)

    gp = sub.add_parser("grant-platform-admin", help="Désigner l'administrateur principal")
    gp.add_argument("--email", required=True)
    gp.set_defaults(func=_grant_platform_admin)

    ad = sub.add_parser("adopt-study", help="Ranger les données d'un compte dans un dossier")
    ad.add_argument("--email", required=True)
    ad.add_argument("--name", required=True)
    ad.add_argument("--objective")
    ad.set_defaults(func=_adopt_study)

    create = sub.add_parser("create-org", help="Créer une organisation et son administrateur")
    create.add_argument("--name", required=True)
    create.add_argument("--slug", required=True)
    create.add_argument("--admin-email", required=True)
    create.add_argument("--admin-name", required=True)
    create.set_defaults(func=_create_org)

    ref = sub.add_parser(
        "load-reference", help="Charger un catalogue de référence (NVD, KEV, EPSS)"
    )
    ref.add_argument("--kind", required=True, choices=["nvd", "kev", "epss"])
    ref.add_argument("--file", required=True)
    ref.add_argument("--version", required=True, help="version ou date du catalogue")
    ref.add_argument("--source-url", default=None)
    ref.set_defaults(func=_load_reference)

    fw = sub.add_parser("load-framework", help="Charger un référentiel de conformité (JSON)")
    fw.add_argument("--file", required=True)
    fw.set_defaults(func=_load_framework)

    kp = sub.add_parser("ledger-key-protect", help="Chiffre au repos les graines du registre")
    kp.set_defaults(func=_key_protect)

    kb = sub.add_parser("ledger-key-backup", help="Sauvegarde chiffrée d'une clé du registre")
    kb.add_argument("--org-id", required=True)
    kb.add_argument("--key-id", required=True)
    kb.add_argument("--out", required=True)
    kb.set_defaults(func=_key_backup)

    kr = sub.add_parser("ledger-key-restore", help="Restaure une clé du registre sauvegardée")
    kr.add_argument("--file", required=True)
    kr.set_defaults(func=_key_restore)

    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
