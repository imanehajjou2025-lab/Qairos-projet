"""Génère à partir du CODE : contracts/openapi-core.yaml et docs/PERMISSIONS_MATRIX.md (jamais écrits à la main).
Usage : python scripts/export_contracts.py   (venv du core)  — à relancer après toute modification d'API ou de permissions."""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "core"))
os.environ.setdefault("JWT_SECRET", "x" * 40)
os.environ.setdefault("ENVIRONMENT", "dev")
import yaml  # noqa: E402
from app.main import create_app  # noqa: E402
from app.permissions import _CATALOG, DEFAULT_ROLE_PERMISSIONS, HUMAN_ONLY  # noqa: E402

doc = create_app().openapi()
(ROOT / "contracts" / "openapi-core.yaml").write_text(yaml.safe_dump(doc, allow_unicode=True, sort_keys=False, width=120), encoding="utf-8")
roles = list(DEFAULT_ROLE_PERMISSIONS)
lines = ["# Matrice des permissions par défaut (générée)", "",
         "Source : `core/app/permissions.py` — régénérer avec `python scripts/export_contracts.py`. ",
         "`H` = permission réservée à un humain (jamais accordée au compte de service IA). Les rôles d'une organisation peuvent être ajustés en base.", "",
         "| Permission | Libellé | " + " | ".join(r.value for r in roles) + " |", "|---|---|" + "---|" * len(roles)]
for p in _CATALOG:
    mark = " **H**" if p.code in HUMAN_ONLY else ""
    lines.append(f"| `{p.code}`{mark} | {p.label} | " + " | ".join("✅" if p.code in DEFAULT_ROLE_PERMISSIONS[r] else "" for r in roles) + " |")
(ROOT / "docs" / "PERMISSIONS_MATRIX.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
print(f"openapi : {len(doc['paths'])} chemins ; permissions : {len(_CATALOG)} × {len(roles)} rôles")
