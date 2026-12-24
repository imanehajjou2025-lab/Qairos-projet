# ruff: noqa: E501
"""Mise en page des rapports (HTML autonome, converti en PDF par WeasyPrint) aux couleurs de QAIROS.

Toutes les valeurs venant de la base sont échappées. Aucune ressource externe (police, image, script) :
le document se lit hors ligne et ne contacte personne."""

from datetime import datetime
from html import escape
from typing import Any

ROYAL, BEIGE, TURQUOISE, SLATE = "#173b70", "#f5f1e8", "#159a91", "#26364b"
GREEN, AMBER, RED, GREY = "#27845b", "#d99a32", "#d94b50", "#717b8a"

SECTIONS = {
    "inventory": "Inventaire",
    "findings": "Vulnérabilités",
    "quantum": "Horloge quantique",
    "risks": "Risques",
    "compliance": "Conformité",
    "remediations": "Actions correctives",
    "audits": "Audits",
    "ledger": "Registre de preuves",
}

LABELS = {
    "assets": "Actifs",
    "internet_exposed": "Exposés à Internet",
    "critical_assets": "Actifs critiques",
    "open": "Ouverts",
    "open_kev": "Exploitées activement (KEV)",
    "remediated": "Corrigées",
    "assessed_assets": "Actifs évalués",
    "vulnerable_assets": "Actifs vulnérables",
    "late_assets": "Actifs en retard",
    "total": "Total",
    "accepted": "Acceptés",
    "max_level": "Niveau maximal",
    "overdue": "En retard",
    "awaiting_validation": "À vérifier",
    "open_findings": "Constats ouverts",
    "blocks": "Blocs scellés",
    "pending_entries": "Preuves en attente",
    "last_sealed_at": "Dernier scellement",
    "by_band": "Répartition par niveau",
    "by_status": "Répartition par statut",
    "states": "Répartition par état",
    "missions": "Missions",
    "draft": "À démarrer",
    "in_progress": "En cours",
    "completed": "Terminées",
    "closed": "Clôturées",
    "planned": "Planifiés",
    "late": "En retard",
    "applicable": "À traiter",
    "in_treatment": "En traitement",
    "verified": "Vérifiées",
    "1": "Faible",
    "2": "Moyen",
    "3": "Élevé",
    "4": "Critique",
}

BAD = {"open_kev", "late_assets", "overdue"}
WARN = {"vulnerable_assets", "open", "awaiting_validation", "pending_entries", "open_findings"}

CSS = f"""
@page {{ size: A4; margin: 16mm 14mm 18mm;
  @bottom-left {{ content: "QAIROS — document interne, à diffusion restreinte"; font-size: 8pt; color: {GREY}; }}
  @bottom-right {{ content: "Page " counter(page) " / " counter(pages); font-size: 8pt; color: {GREY}; }} }}
* {{ box-sizing: border-box; }}
body {{ font-family: "Segoe UI", "DejaVu Sans", Arial, sans-serif; color: {SLATE}; margin: 0;
  font-size: 10.5pt; background: #fff; }}
.page {{ max-width: 190mm; margin: 0 auto; }}
.cover {{ background: {ROYAL}; background: linear-gradient(115deg, {ROYAL} 0%, #1f4d91 55%, {TURQUOISE} 120%);
  color: #fff; border-radius: 14px; padding: 18px 22px; margin-bottom: 18px; }}
.brand {{ font-size: 9pt; letter-spacing: 3px; font-weight: 700; opacity: .85; }}
h1 {{ font-size: 20pt; margin: 6px 0 4px; }}
.meta {{ font-size: 9pt; opacity: .85; }}
h2 {{ font-size: 13pt; color: {ROYAL}; border-bottom: 2px solid {TURQUOISE}; padding-bottom: 4px;
  margin: 20px 0 10px; page-break-after: avoid; }}
section {{ page-break-inside: avoid; }}
.cards {{ margin: 0 -4px; }}
.card {{ display: inline-block; vertical-align: top; width: 31.5%; margin: 0 4px 8px; background: {BEIGE};
  border-left: 4px solid {TURQUOISE}; border-radius: 8px; padding: 8px 10px; }}
.card b {{ display: block; font-size: 18pt; color: {ROYAL}; line-height: 1.2; }}
.card span {{ font-size: 8.5pt; color: {GREY}; }}
.card.bad {{ border-color: {RED}; }} .card.bad b {{ color: {RED}; }}
.card.warn {{ border-color: {AMBER}; }}
table {{ width: 100%; border-collapse: collapse; margin: 4px 0 10px; font-size: 9.5pt; }}
th {{ background: {ROYAL}; color: #fff; text-align: left; padding: 5px 8px; font-weight: 600; }}
td {{ padding: 5px 8px; border-bottom: 1px solid #e4ded0; }}
tr:nth-child(even) td {{ background: #faf8f3; }}
.num {{ text-align: right; white-space: nowrap; }}
.track {{ display: inline-block; width: 90px; height: 7px; background: #e4ded0; border-radius: 4px;
  overflow: hidden; vertical-align: middle; margin-right: 6px; }}
.fill {{ display: block; height: 7px; background: {TURQUOISE}; }}
h3 {{ font-size: 10pt; margin: 8px 0 2px; }}
.note {{ font-size: 8.5pt; color: {GREY}; border-top: 1px solid #e4ded0; margin-top: 22px; padding-top: 8px; }}
"""


def label(key: str) -> str:
    return LABELS.get(key, key.replace("_", " ").capitalize())


def _value(v: Any) -> str:
    if v is None:
        return "—"
    if isinstance(v, datetime):
        return v.strftime("%d/%m/%Y %H:%M")
    if isinstance(v, str) and len(v) >= 19 and v[4:5] == "-" and v[10:11] in ("T", " "):
        try:
            return datetime.fromisoformat(v.replace("Z", "+00:00")).strftime("%d/%m/%Y %H:%M")
        except ValueError:
            return escape(v)
    return escape(str(v))


def _percent(v: Any) -> str:
    if v is None:
        return "—"
    pct = max(0, min(100, round(float(v) * 100)))
    return f"<span class='track'><span class='fill' style='width:{pct}%'></span></span>{pct} %"


def _cards(data: dict[str, Any]) -> str:
    out = []
    for key, v in data.items():
        if isinstance(v, dict | list):
            continue
        kind = " bad" if key in BAD and v else " warn" if key in WARN and v else ""
        out.append(f"<div class='card{kind}'><b>{_value(v)}</b><span>{escape(label(key))}</span></div>")
    return f"<div class='cards'>{''.join(out)}</div>"


def _breakdown(title: str, data: dict[str, Any]) -> str:
    if not data:
        return ""
    total = sum(v for v in data.values() if isinstance(v, int | float)) or 1
    rows = "".join(
        f"<tr><td>{escape(label(str(k)))}</td><td class='num'>{_value(v)}</td>"
        f"<td class='num'>{_percent(v / total) if isinstance(v, int | float) else '—'}</td></tr>"
        for k, v in data.items()
    )
    return (
        f"<h3>{escape(title)}</h3><table><tr><th>Catégorie</th><th class='num'>Nombre</th>"
        f"<th class='num'>Part</th></tr>{rows}</table>"
    )


def _compliance(data: dict[str, Any]) -> str:
    rows = "".join(
        f"<tr><td>{escape(str(f.get('name', f.get('code', ''))))}</td>"
        f"<td class='num'>{_value(f.get('applicable'))}</td>"
        f"<td class='num'>{_percent(f.get('compliance_rate'))}</td>"
        f"<td class='num'>{_percent(f.get('coverage_rate'))}</td></tr>"
        for f in data.get("frameworks", [])
    )
    if not rows:
        return "<p>Aucun référentiel importé.</p>"
    return (
        "<table><tr><th>Référentiel</th><th class='num'>Exigences</th><th class='num'>Conformité</th>"
        f"<th class='num'>Couverture</th></tr>{rows}</table>"
    )


def _section(key: str, data: Any) -> str:
    title = SECTIONS.get(key, label(key))
    if not isinstance(data, dict):
        body = f"<p>{_value(data)}</p>"
    elif key == "compliance":
        body = _compliance(data)
    else:
        body = _cards(data)
        for sub, v in data.items():
            # « top_priority » porte des identifiants techniques : laissé à l'application.
            if isinstance(v, dict) and sub != "top_priority":
                body += _breakdown(label(sub), v)
    return f"<section id='{escape(key)}'><h2>{escape(title)}</h2>{body}</section>"


def _indicator(path: str) -> str:
    parts = path.split(".")
    head = SECTIONS.get(parts[0], label(parts[0]))
    return " › ".join([head, *(label(p) for p in parts[1:])])


def _comparison(c: dict[str, Any]) -> str:
    def delta(d: Any) -> str:
        if d is None:
            return "—"
        return f"<b>{d:+g}</b>"

    def number(v: Any) -> str:
        return "—" if v is None else f"{v:g}"

    rows = "".join(
        f"<tr><td>{escape(_indicator(r['indicator']))}</td><td class='num'>{number(r['before'])}</td>"
        f"<td class='num'>{number(r['after'])}</td><td class='num'>{delta(r['delta'])}</td></tr>"
        for r in c["changed"]
    )
    table = (
        "<table><tr><th>Indicateur</th><th class='num'>Avant</th><th class='num'>Après</th>"
        f"<th class='num'>Écart</th></tr>{rows}</table>"
        if rows
        else "<p>Aucun indicateur n’a changé.</p>"
    )
    return (
        f"<section id='comparison'><h2>Comparaison « {escape(c['before']['label'])} » → "
        f"« {escape(c['after']['label'])} »</h2>{table}</section>"
    )


def render_html(
    title: str, report: dict[str, Any], comparison: dict[str, Any] | None, organization: str = ""
) -> str:
    sections = report["sections"]
    body = "".join(_section(k, v) for k, v in sections.items())
    who = f"{escape(organization)} · " if organization else ""
    return (
        "<!doctype html><html lang='fr'><head><meta charset='utf-8'>"
        "<meta name='viewport' content='width=device-width, initial-scale=1'>"
        f"<title>{escape(title)}</title><style>{CSS}</style></head><body><div class='page'>"
        "<header class='cover'><div class='brand'>QAIROS · LE BON MOMENT POUR AGIR</div>"
        f"<h1>{escape(title)}</h1><div class='meta'>{who}Généré le "
        f"{_value(str(report['generated_at']))} (UTC)</div></header>"
        f"{_comparison(comparison) if comparison else ''}{body}"
        "<p class='note'>Chiffres calculés par le noyau QAIROS à partir des données de l’organisation au "
        "moment de la génération. Les probabilités quantiques reposent sur des hypothèses paramétrables. "
        "Ce document ne remplace pas une décision humaine.</p></div></body></html>"
    )
