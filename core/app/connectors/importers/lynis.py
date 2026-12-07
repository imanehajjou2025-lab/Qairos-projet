"""Importeur Lynis (`lynis-report.dat`, format clé=valeur) : avertissements et suggestions."""

from app.schemas.collect import ObservationIn
from app.services.package_import import FileContext

VERSION = "lynis-dat 1.0"


def parse(ctx: FileContext) -> list[ObservationIn]:
    try:
        text = ctx.content.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError("Fichier Lynis non lisible (UTF-8 attendu)") from exc
    pairs = [ln.split("=", 1) for ln in text.splitlines() if "=" in ln and not ln.startswith("#")]
    keys = {k for k, _ in pairs}
    if "report_version" not in keys and "lynis_version" not in keys:
        raise ValueError("Ce fichier n'est pas un rapport Lynis (report_version absent)")
    out: list[ObservationIn] = []
    for key, value in pairs:
        if key not in ("warning[]", "suggestion[]"):
            continue
        parts = value.split("|")
        test_id = parts[0].strip()
        if not test_id:
            continue
        message = parts[1].strip() if len(parts) > 1 else test_id
        out.append(
            ObservationIn(
                source_tool="lynis", connector_version=VERSION, type="configuration",
                target=ctx.spec.target, identifier=test_id, title=message[:300],
                severity="medium" if key == "warning[]" else "low", confidence="high",
                normalized={"kind": "warning" if key == "warning[]" else "suggestion",
                            "detail": parts[2].strip() if len(parts) > 2 else None},
                raw_ref=ctx.spec.path, sha256=ctx.spec.sha256.lower(),
            )
        )  # fmt: skip
    return out
