"""Importeurs de rapports d'outils (un module par outil), enregistrés au chargement."""

from app.connectors.importers import (
    checkov,
    gitleaks,
    lynis,
    nmap,
    openscap,
    openvas,
    osint,
    sarif_generic,
    sonarcloud,
    trivy,
    zap,
)
from app.services.package_import import register_importer

for _name, _module in (
    ("nmap", nmap),
    ("trivy", trivy),
    ("lynis", lynis),
    ("openvas", openvas),
    ("openscap", openscap),
    ("zap", zap),
    ("gitleaks", gitleaks),
    ("checkov", checkov),
    ("sarif", sarif_generic),
    ("sonarcloud", sonarcloud),
):
    register_importer(_name, _module.parse)

register_importer("amass", osint.parse_amass)
register_importer("spiderfoot", osint.parse_spiderfoot)
