# ruff: noqa: E501
"""Mise en page des rapports (HTML autonome, converti en PDF par WeasyPrint) aux couleurs de QAIROS.

Toutes les valeurs venant de la base sont échappées. Aucune ressource externe (police, image, script) :
le logo est embarqué, le document se lit hors ligne et ne contacte personne."""

import base64
from datetime import date, datetime
from html import escape
from pathlib import Path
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
    "open": "Ouverts", "to_decide": "À décider",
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
    "low": "Faible",
    "medium": "Moyen",
    "high": "Élevé",
    "critical": "Critique",
    "treated": "Traité",
    "reopened": "Rouverte",
    "hybrid": "Hybride",
    "pqc": "Post-quantique",
    "vulnerable": "Vulnérable",
    "not_applicable": "Non concerné",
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
.cover {{ background: {ROYAL}; background: linear-gradient(115deg, #0e2547 0%, {ROYAL} 50%, {TURQUOISE} 130%);
  color: #fff; border-radius: 16px; padding: 22px 26px; margin-bottom: 18px; }}
.cover table {{ margin: 0; font-size: inherit; }}
.cover td {{ border: 0; padding: 0; background: transparent; vertical-align: middle; color: #fff; }}
.logo {{ width: 86px; height: 86px; background: #f5f1e8; border-radius: 50%; text-align: center; }}
.logo img {{ width: 70px; margin-top: 8px; }}
.brand {{ font-size: 9pt; letter-spacing: 3px; font-weight: 700; color: #8ff0e6; }}
h1 {{ font-size: 21pt; margin: 6px 0 4px; }}
.meta {{ font-size: 9pt; opacity: .88; }}
.gauges {{ text-align: center; margin: 4px 0 10px; }}
.gauge {{ display: inline-block; vertical-align: top; width: 31%; text-align: center; }}
.gauge span {{ display: block; font-size: 8.5pt; color: {SLATE}; font-weight: 600; }}
.gauge small {{ display: block; font-size: 7.5pt; color: {GREY}; }}
.actions td:first-child {{ width: 26px; font-weight: 700; color: {TURQUOISE}; }}
.pill {{ display: inline-block; border-radius: 9px; padding: 1px 8px; font-size: 8.5pt; font-weight: 700;
  background: #e9edf3; color: {SLATE}; white-space: nowrap; }}
.pill.red {{ background: #fbe3e4; color: #a8262c; }}
.pill.amber {{ background: #fbefd9; color: #8a5a08; }}
.pill.green {{ background: #dff2e8; color: #1c6042; }}
.proof {{ border: 1.5px solid {GREEN}; border-radius: 10px; padding: 10px 14px; background: #f1faf5; }}
.proof.ko {{ border-color: {RED}; background: #fdf1f1; }}
.hash {{ font-family: "DejaVu Sans Mono", Consolas, monospace; font-size: 7.5pt; word-break: break-all; }}
.sub {{ font-size: 8.5pt; color: {GREY}; margin: -4px 0 8px; }}
h2 {{ font-size: 13pt; color: {ROYAL}; border-bottom: 2px solid {TURQUOISE}; padding-bottom: 4px;
  margin: 20px 0 10px; page-break-after: avoid; }}
section {{ page-break-inside: auto; }}
tr {{ page-break-inside: avoid; }}
.keep, .cards, .proof {{ page-break-inside: avoid; }}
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
        if isinstance(v, dict | list) or key == "top_priority":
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


def _pill(text: str, color: str = "") -> str:
    return f"<span class='pill {color}'>{escape(text)}</span>"


def _band(band: Any) -> str:
    key = str(band).lower()
    color = "red" if key in ("critical", "high", "critique", "élevé", "4", "3") else "amber" if key in ("medium", "moyen", "2") else ""
    return _pill(label(key), color)


def _table(headers: list[str], rows: list[list[str]], empty: str, numeric: tuple[int, ...] = ()) -> str:
    if not rows:
        return f"<p class='sub'>{escape(empty)}</p>"
    cls = [" class='num'" if i in numeric else "" for i in range(len(headers))]
    head = "".join(f"<th{c}>{escape(h)}</th>" for h, c in zip(headers, cls, strict=True))
    body = "".join(
        "<tr>" + "".join(f"<td{c}>{v}</td>" for v, c in zip(row, cls, strict=True)) + "</tr>" for row in rows
    )
    return f"<table><tr>{head}</tr>{body}</table>"


def _block(key: str, title: str, subtitle: str, body: str) -> str:
    sub = f"<p class='sub'>{escape(subtitle)}</p>" if subtitle else ""
    return f"<section id='{key}'><h2>{escape(title)}</h2>{sub}{body}</section>"


def _day(value: date | None) -> str:
    return value.strftime("%d/%m/%Y") if value else "—"


def _donut(value: float | None, name: str, hint: str) -> str:
    share = 0 if value is None else max(0.0, min(1.0, value))
    length = 2 * 3.14159 * 40
    arc = (
        f"<circle cx='50' cy='50' r='40' fill='none' stroke='{TURQUOISE}' stroke-width='11' "
        f"stroke-dasharray='{length * share:.1f} {length:.1f}' transform='rotate(-90 50 50)'/>"
        if share
        else ""
    )
    text = "—" if value is None else f"{round(share * 100)} %"
    return (
        "<div class='gauge'><svg width='92' height='92' viewBox='0 0 100 100'>"
        f"<circle cx='50' cy='50' r='40' fill='none' stroke='#e4ded0' stroke-width='11'/>{arc}"
        f"<text x='50' y='56' text-anchor='middle' font-size='18' font-weight='700' fill='{ROYAL}'>{text}</text>"
        f"</svg><span>{escape(name)}</span><small>{escape(hint)}</small></div>"
    )


def _mean(values: list[float | None]) -> float | None:
    known = [v for v in values if v is not None]
    return sum(known) / len(known) if known else None


def _executive(sections: dict[str, Any]) -> str:
    quantum = sections.get("quantum", {})
    frameworks = sections.get("compliance", {}).get("frameworks", [])
    findings = sections.get("findings", {})
    risks = sections.get("risks", {})
    assessed = quantum.get("assessed_assets", 0)
    coverage = _mean([f.get("coverage_rate") for f in frameworks])
    gauges = (
        _donut((assessed - quantum.get("vulnerable_assets", 0)) / assessed if assessed else None,
               "Actifs évalués hors menace quantique", f"{assessed} actif(s) évalué(s)")
        + _donut(_mean([f.get("compliance_rate") for f in frameworks]), "Conformité moyenne",
                 f"{len(frameworks)} référentiel(s)")
        + _donut(coverage, "Couverture des évaluations", "part des exigences évaluées")
    )  # fmt: skip
    todo = [
        (quantum.get("late_assets", 0), "Lancer la migration post-quantique de {n} actif(s) en retard."),
        (findings.get("open_kev", 0), "Corriger en priorité {n} faille(s) exploitée(s) activement."),
        (sections.get("remediations", {}).get("overdue", 0), "Relancer {n} correction(s) en retard."),
        (risks.get("to_decide", 0), "Décider du traitement de {n} risque(s) ouvert(s)."),
        (findings.get("open", 0), "Planifier la correction de {n} vulnérabilité(s) ouverte(s)."),
        (sections.get("audits", {}).get("open_findings", 0), "Traiter {n} constat(s) d’audit."),
        (1 if coverage is not None and coverage < 0.5 else 0, "Évaluer davantage de contrôles : la couverture moyenne est faible."),
        (sections.get("ledger", {}).get("pending_entries", 0), "Sceller {n} preuve(s) en attente."),
    ]  # fmt: skip
    rows = [
        [str(i), escape(text.format(n=n))]
        for i, (n, text) in enumerate([t for t in todo if t[0]][:5], start=1)
    ]
    actions = (
        "<table class='actions'>" + "".join(f"<tr><td>{a}</td><td>{b}</td></tr>" for a, b in rows) + "</table>"
        if rows
        else "<p class='sub'>Aucune action urgente.</p>"
    )
    return _block("executive", "Synthèse pour la direction", "Calculée à partir des données actuelles.",
                  f"<div class='gauges keep'>{gauges}</div><div class='keep'><h3>Actions conseillées, par ordre d’urgence</h3>{actions}</div>")  # fmt: skip


def _details(d: dict[str, Any]) -> str:
    out = _block(
        "top-risks", "Principaux risques suivis", "Ouverts ou traités, non clos. Niveau = probabilité × impact (sur 25).",
        _table(["Risque", "Niveau", "Gravité", "Statut", "Résiduel"],
               [[escape(r["title"]), str(r["level"]), _band(r["band"]), escape({"open": "Ouvert", "treated": "Traité"}.get(r["status"], r["status"])),
                 _value(r["residual"])] for r in d["risks"]],
               "Aucun risque ouvert.", (1, 4)),
    )  # fmt: skip
    out += _block(
        "exposure", "Échéances post-quantiques par actif",
        "Probabilité qu’une donnée captée aujourd’hui soit déchiffrée pendant sa durée de confidentialité.",
        _table(["Actif", "Confidentialité", "Exposition", "Date limite", "Situation"],
               [[escape(q["asset"]), f"{q['x']:g} ans", _percent(q["p"]), _day(q["deadline"]),
                 _pill("En retard", "red") if q["late"] else _pill("À planifier", "amber") if q["vulnerable"]
                 else _pill("Non vulnérable", "green")] for q in d["quantum"]],
               "Aucune évaluation quantique.", (1,)),
    )  # fmt: skip
    colors = {"vulnerable": "red", "hybrid": "green", "pqc": "green"}
    out += _block(
        "crypto-inventory", "Inventaire cryptographique", "Algorithmes relevés par les scans et les fichiers de configuration.",
        _table(["Algorithme", "Protocole", "Statut", "Occurrences"],
               [[escape(c["algorithm"]), escape(c["protocol"].upper()),
                 _pill(label(c["status"]), colors.get(c["status"], "")), str(c["count"])] for c in d["crypto"]],
               "Aucun élément cryptographique inventorié.", (3,)),
    )  # fmt: skip
    out += _block(
        "top-findings", "Vulnérabilités prioritaires", "Les dix premières par score de priorité.",
        _table(["Identifiant", "Actif", "Produit", "Priorité", "CVSS", "KEV"],
               [[escape(f["cve"]), escape(f["asset"]), escape(f["product"] or "—"), _band(f["band"]),
                 _value(f["cvss"]), _pill("Oui", "red") if f["kev"] else "Non"] for f in d["findings"]],
               "Aucune vulnérabilité ouverte.", (4,)),
    )  # fmt: skip
    out += _block(
        "plan", "Actions correctives", "",
        _table(["Action", "Statut", "Échéance"],
               [[escape(r["title"]), _pill(label(r["status"]), "red" if r["status"] == "overdue" else ""),
                 _day(r["due"])] for r in d["remediations"]],
               "Aucune action corrective."),
    )  # fmt: skip
    proof = d.get("integrity")
    if proof:
        ok = proof["ok"]
        text = (
            f"<b>Intégrité confirmée</b> : {proof.get('blocks_checked', 0)} bloc(s) et "
            f"{proof.get('entries_checked', 0)} preuve(s) recalculés (empreintes, chaînage, signatures ML-DSA-65)."
            if ok
            else f"<b>Anomalie détectée</b> : {escape(str((proof.get('first_invalid') or {}).get('reason', '')))}"
        )
        head = f"<div class='hash'>Tête du registre : {escape(proof['head'])}</div>" if proof.get("head") else ""
        out += _block("integrity", "Preuve d’intégrité", "Vérification exécutée à la génération de ce rapport.",
                      f"<div class='proof{'' if ok else ' ko'}'>{text}{head}</div>")  # fmt: skip
    params = d.get("parameters")
    hypotheses = (
        "Paramètres par défaut de la plateforme."
        if not params
        else (
            "Probabilité cumulée d’un ordinateur quantique capable : "
            + ", ".join(f"{k} ans → {round(v * 100)} %" for k, v in sorted(params["z_cdf"].items(), key=lambda i: float(i[0])))
            + f". Seuil d’exposition {round(params['threshold'] * 100)} %, {params['runs']} tirages, graine {params['seed']} (version {params['version']})."
        )
    )  # fmt: skip
    out += _block("method", "Méthode et hypothèses", "",
                  "<p>Un actif est exposé si <b>(délai + durée de migration) + durée de confidentialité</b> dépasse "
                  "le temps restant avant un ordinateur quantique capable (inégalité de Mosca, simulation de Monte Carlo).</p>"
                  f"<p>{escape(hypotheses)}</p>")  # fmt: skip
    return out


def _cover(title: str, organization: str, generated: Any) -> str:
    logo = ""
    path = Path(__file__).resolve().parent.parent / "assets" / "report-logo.png"
    if path.is_file():
        data = base64.b64encode(path.read_bytes()).decode("ascii")
        logo = f"<td style='width:100px'><div class='logo'><img alt='' src='data:image/png;base64,{data}'></div></td>"
    who = f"{escape(organization)} · " if organization else ""
    return (
        "<header class='cover'><table><tr><td><div class='brand'>QAIROS · LE BON MOMENT POUR AGIR</div>"
        f"<h1>{escape(title)}</h1><div class='meta'>{who}Généré le {_value(str(generated))} (UTC)</div></td>"
        f"{logo}</tr></table></header>"
    )


def render_html(
    title: str,
    report: dict[str, Any],
    comparison: dict[str, Any] | None,
    organization: str = "",
    details: dict[str, Any] | None = None,
) -> str:
    sections = report["sections"]
    indicators = "<h2 style='page-break-before: always'>Annexe : tous les indicateurs</h2>" + "".join(
        _section(k, v) for k, v in sections.items()
    )
    return (
        "<!doctype html><html lang='fr'><head><meta charset='utf-8'>"
        "<meta name='viewport' content='width=device-width, initial-scale=1'>"
        f"<title>{escape(title)}</title><style>{CSS}</style></head><body><div class='page'>"
        f"{_cover(title, organization, report['generated_at'])}{_executive(sections)}"
        f"{_comparison(comparison) if comparison else ''}"
        f"{_details(details) if details else ''}{indicators}"
        "<p class='note'>Chiffres calculés par le noyau QAIROS à partir des données de l’organisation au "
        "moment de la génération. Les probabilités quantiques reposent sur des hypothèses paramétrables. "
        "Ce document ne remplace pas une décision humaine.</p></div></body></html>"
    )
