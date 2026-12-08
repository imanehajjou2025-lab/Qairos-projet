"""Importeur SARIF 2.1.0 générique (tout outil d'analyse statique ou de configuration)."""

from app.connectors.importers import sarif
from app.schemas.collect import ObservationIn
from app.services.package_import import FileContext

VERSION = "sarif 2.1.0"
MAX_RESULTS = 20000


def parse(ctx: FileContext) -> list[ObservationIn]:
    doc = sarif.load(ctx.content)
    if doc is None:
        raise ValueError("Ce fichier n'est pas un document SARIF (« version » et « runs » attendus)")
    driver = ""
    for run in doc.get("runs", []):
        driver = str(((run.get("tool") or {}).get("driver") or {}).get("name") or driver)[:80]
    results = sarif.results(doc)
    if len(results) > MAX_RESULTS:
        raise ValueError(f"Trop de résultats SARIF ({len(results)} > {MAX_RESULTS})")
    return [
        ObservationIn(
            source_tool="sarif", connector_version=VERSION, type="configuration",
            target=ctx.spec.target, identifier=f"{r['rule']}:{r['file']}:{r['line']}"[:200],
            title=(r["message"] or r["rule"])[:300], severity=sarif.LEVEL.get(r["level"], "medium"),
            confidence="medium",
            normalized={"rule": r["rule"], "file": r["file"], "line": r["line"], "driver": driver},
            raw_ref=ctx.spec.path, sha256=ctx.spec.sha256.lower(),
        )
        for r in results
    ]  # fmt: skip
