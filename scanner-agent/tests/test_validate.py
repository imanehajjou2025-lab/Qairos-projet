"""Validation locale des jobs : l'agent refuse tout ce qui sort de sa liste blanche (tests unitaires purs)."""

import ipaddress

import pytest

from qairos_scanner_agent.validate import Refused, validate_job

NETS = [ipaddress.ip_network("10.0.0.0/24")]
SCOPE = {"targets": ["10.0.0.0/24"], "exclusions": ["10.0.0.99"]}
ENABLED = ["nmap_scan", "lynis_audit", "openscap_scan"]


def job(**over):
    j = {"tool": "nmap_scan", "target": "10.0.0.5", "params": {}, "scope": SCOPE}
    j.update(over)
    return j


def test_valid_jobs_are_normalised():
    assert validate_job(job(), ENABLED, NETS) == ("nmap_scan", "10.0.0.5", {})
    t = validate_job(job(target="10.0.0.0/28", params={"profile": "discovery", "ports": "22,80-90"}), ENABLED, NETS)
    assert t == ("nmap_scan", "10.0.0.0/28", {"profile": "discovery", "ports": "22,80-90"})


@pytest.mark.parametrize("over", [
    {"tool": "bash"}, {"tool": "openvas_scan"},  # hors liste / non activé
    {"target": "10.0.1.5"}, {"target": "8.8.8.8"}, {"target": "10.0.0.0/23"},  # hors verrou local
    {"target": "10.0.0.99"}, {"target": "10.0.0.64/26"},  # exclusion
    {"target": "-oX /etc/passwd"}, {"target": "10.0.0.5; id"}, {"target": "$(id)"}, {"target": "10.0.0.5 10.0.0.6"},
    {"target": "localhost"}, {"target": "web.lab.ma"},  # noms d'hôte refusés (résolution)
    {"target": "0.0.0.0/0"}, {"target": ""}, {"target": None},
    {"params": {"extra": "x"}}, {"params": {"profile": "exploit"}}, {"params": {"ports": "80;id"}},
    {"params": {"ports": "-p-"}}, {"params": {"profile": ["discovery"]}},
    {"scope": {"targets": ["192.168.1.0/24"], "exclusions": []}},  # périmètre du job ne couvre pas la cible
    {"scope": {}},
])
def test_dangerous_or_out_of_bounds_jobs_are_refused(over):
    with pytest.raises(Refused):
        validate_job(job(**over), ENABLED, NETS)


def test_openscap_needs_profile_and_plain_datastream_name():
    ok = {"profile": "xccdf_org.ssgproject.content_profile_standard", "datastream": "ssg-debian12-ds.xml"}
    assert validate_job(job(tool="openscap_scan", params=ok), ENABLED, NETS)
    for bad in ({}, {**ok, "datastream": "../../etc/passwd"}, {**ok, "datastream": "/etc/x.xml"}, {**ok, "profile": "a b"}):
        with pytest.raises(Refused):
            validate_job(job(tool="openscap_scan", params=bad), ENABLED, NETS)
