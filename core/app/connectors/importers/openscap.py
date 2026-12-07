"""Importeur OpenSCAP (résultats XCCDF ou ARF) : règles de configuration en échec.

Écrit d'après la structure XCCDF 1.2 (`TestResult/rule-result/result`) ; à valider sur de vrais
rapports `oscap xccdf eval --results` du laboratoire dès qu'ils seront disponibles. Les espaces de
noms sont ignorés (XCCDF autonome ou encapsulé dans un ARF).
"""

from defusedxml import ElementTree as ET

from app.schemas.collect import ObservationIn
from app.services.package_import import FileContext

VERSION = "openscap-xccdf 1.0"
SEVERITY = {"high": "high", "medium": "medium", "low": "low", "info": "info", "unknown": "info"}
PREFIXES = ("xccdf_org.ssgproject.content_rule_", "xccdf_")


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _short(rule_id: str) -> str:
    for prefix in PREFIXES:
        if rule_id.startswith(prefix):
            return rule_id[len(prefix) :]
    return rule_id


def parse(ctx: FileContext) -> list[ObservationIn]:
    try:
        root = ET.fromstring(ctx.content)
    except ET.ParseError as exc:
        raise ValueError(f"XML OpenSCAP invalide : {exc}") from exc
    results = [e for e in root.iter() if _local(e.tag) == "rule-result"]
    if not results and not any(_local(e.tag) in ("TestResult", "Benchmark") for e in root.iter()):
        raise ValueError("Ce fichier n'est pas un résultat XCCDF / ARF (TestResult attendu)")
    titles = {}
    for rule in (e for e in root.iter() if _local(e.tag) == "Rule"):
        title = next((t.text for t in rule if _local(t.tag) == "title" and t.text), None)
        if rule.get("id") and title:
            titles[rule.get("id")] = title.strip()
    out: list[ObservationIn] = []
    for res in results:
        rule_id = res.get("idref") or ""
        outcome = next((c.text.strip() for c in res if _local(c.tag) == "result" and c.text), "")
        if not rule_id or outcome != "fail":
            continue  # seules les règles en échec sont des observations ; pass/notapplicable non
        severity = SEVERITY.get((res.get("severity") or "unknown").lower(), "info")
        out.append(
            ObservationIn(
                source_tool="openscap", connector_version=VERSION, type="configuration",
                target=ctx.spec.target, identifier=_short(rule_id)[:200],
                title=(titles.get(rule_id) or _short(rule_id))[:300],
                severity=severity, confidence="high",
                normalized={"rule": rule_id, "result": outcome, "evidence": "compliance-scan"},
                raw_ref=ctx.spec.path, sha256=ctx.spec.sha256.lower(),
            )
        )  # fmt: skip
    return out
