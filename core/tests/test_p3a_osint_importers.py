"""Importeurs Amass et SpiderFoot — ÉCHANTILLONS SYNTHÉTIQUES (formats documentés, pas de vraie sortie d'outil).

Vérifient surtout la frontière de sécurité : seul ce qui appartient à la cible déclarée est importé."""

import io
import json

import pytest

from app.models import Role
from tests.test_p3a_importers import API, _package

DOMAIN = "demo.test"


@pytest.fixture
def osint(client, org_a, login):
    admin, analyst = login(org_a.users[Role.ADMIN]), login(org_a.users[Role.ANALYST])
    scope = client.post(
        f"{API}/scopes",
        headers=admin,
        json={
            "name": "OSINT",
            "targets": ["192.168.1.0/24", DOMAIN, f"*.{DOMAIN}", "nmap.org", "*.nmap.org"],
        },
    ).json()
    return {"h": analyst, "scope": scope["id"]}


def _import(client, osint, tool, data, target):
    r = client.post(
        f"{API}/imports/packages",
        headers=osint["h"],
        data={"scope_id": osint["scope"]},
        files={
            "file": (
                "p.zip",
                io.BytesIO(_package(tool, f"reports/{tool}/x.json", data, target=target)),
                "application/zip",
            )
        },
    )
    assert r.status_code in (200, 202), r.text
    rep = client.get(f"{API}/imports/{r.json()['params']['import_id']}", headers=osint["h"]).json()
    obs = client.get(f"{API}/observations", headers=osint["h"], params={"limit": 200}).json()
    return rep, obs


def _lines(*docs) -> bytes:
    return "\n".join(json.dumps(d) for d in docs).encode()


AMASS = _lines(
    {
        "name": "www.demo.test",
        "domain": "demo.test",
        "addresses": [{"ip": "192.168.1.10", "cidr": "192.168.1.0/24", "asn": 1, "desc": "LAN"}],
        "tag": "cert",
        "sources": ["Crtsh"],
    },
    {
        "name": "Mail.Demo.Test.",
        "domain": "demo.test",
        "addresses": [],
        "tag": "dns",
        "sources": ["DNS"],
    },
    {
        "name": "www.demo.test",
        "domain": "demo.test",
        "addresses": [],
        "tag": "dns",
        "sources": ["Bing"],
    },
    {
        "name": "api.autre-societe.test",
        "domain": "autre-societe.test",
        "addresses": [],
        "tag": "ext",
        "sources": ["X"],
    },
    {
        "name": "evil-demo.test",
        "domain": "evil-demo.test",
        "addresses": [],
        "tag": "ext",
        "sources": ["X"],
    },
)


def test_amass_keeps_only_names_inside_the_declared_domain(client, osint):
    rep, obs = _import(client, osint, "amass", AMASS, DOMAIN)
    assert rep["status"] == "success", rep
    targets = sorted({o["target"] for o in obs if o["source_tool"] == "amass"})
    assert targets == [
        "mail.demo.test",
        "www.demo.test",
    ]  # normalisés ; hors domaine et faux ami ignorés
    assert all(o["type"] == "exposure" and o["confidence"] == "medium" for o in obs)


def test_amass_reimport_creates_no_duplicates(client, osint):
    _import(client, osint, "amass", AMASS, DOMAIN)
    _, again = _import(client, osint, "amass", AMASS, DOMAIN)
    assert len([o for o in again if o["source_tool"] == "amass"]) == 2


@pytest.mark.parametrize(
    "data", [b"", b"  \n", b"\x00\xff\xfe", b"pas du json", b'{"autre": 1}', b"[1, 2]"]
)
def test_amass_rejects_files_that_are_not_amass_output(client, osint, data):
    rep, obs = _import(client, osint, "amass", data, DOMAIN)
    assert rep["results"][0]["outcome"] in ("failed", "skipped", "rejected") and obs == []


def _events(*events) -> bytes:
    return json.dumps(list(events)).encode()


SPIDERFOOT_DOMAIN = _events(
    {
        "type": "INTERNET_NAME",
        "data": "portal.demo.test",
        "module": "sfp_dnsresolve",
        "source": "demo.test",
    },
    {
        "type": "Internet Name",
        "data": "intranet.demo.test",
        "module": "sfp_crt",
        "source": "demo.test",
    },
    {"event_type": "INTERNET_NAME", "data": "hors-sujet.test", "module": "sfp_crt", "source": "x"},
    {
        "type": "IP_ADDRESS",
        "data": "192.168.1.10",
        "module": "sfp_dnsresolve",
        "source": "portal.demo.test",
    },
    {
        "type": "TCP_PORT_OPEN",
        "data": "192.168.1.10:443",
        "module": "sfp_portscan_tcp",
        "source": "192.168.1.10",
    },
    {
        "type": "VULNERABILITY_CVE_HIGH",
        "data": "CVE-2021-41773\nApache path traversal",
        "module": "sfp_vuln",
        "source": "portal.demo.test",
    },
    {
        "type": "VULNERABILITY_CVE_HIGH",
        "data": "CVE-2020-0001\nAilleurs",
        "module": "sfp_vuln",
        "source": "ailleurs.test",
    },
)


def test_spiderfoot_domain_target_imports_names_and_cves_but_not_ips(client, osint):
    rep, obs = _import(client, osint, "spiderfoot", SPIDERFOOT_DOMAIN, DOMAIN)
    assert rep["status"] == "success", rep
    sf = [o for o in obs if o["source_tool"] == "spiderfoot"]
    assert sorted(o["target"] for o in sf if o["type"] == "exposure") == [
        "intranet.demo.test",
        "portal.demo.test",
    ]
    cves = [o for o in sf if o["type"] == "vulnerability"]
    assert [(o["identifier"], o["severity"], o["target"]) for o in cves] == [
        ("CVE-2021-41773", "high", "portal.demo.test")
    ]
    assert not any(o["port"] for o in sf)  # un port ne se rattache pas à un domaine sans résolution


def test_spiderfoot_network_target_imports_open_ports_inside_the_network_only(client, osint):
    data = _events(
        {
            "type": "TCP_PORT_OPEN",
            "data": "192.168.1.103:443",
            "module": "m",
            "source": "192.168.1.103",
        },
        {
            "type": "Open TCP Port",
            "data": "192.168.1.103:8080",
            "module": "m",
            "source": "192.168.1.103",
        },
        {
            "type": "UDP_PORT_OPEN",
            "data": "192.168.1.103:53",
            "module": "m",
            "source": "192.168.1.103",
        },
        {"type": "TCP_PORT_OPEN", "data": "10.9.9.9:22", "module": "m", "source": "10.9.9.9"},
        {"type": "TCP_PORT_OPEN", "data": "192.168.1.103:99999", "module": "m", "source": "x"},
        {"type": "INTERNET_NAME", "data": "portal.demo.test", "module": "m", "source": "x"},
    )
    rep, obs = _import(client, osint, "spiderfoot", data, "192.168.1.103")
    assert rep["status"] == "success", rep
    ports = sorted((o["port"], o["identifier"]) for o in obs if o["source_tool"] == "spiderfoot")
    assert ports == [(53, "udp/53"), (443, "tcp/443"), (8080, "tcp/8080")]


@pytest.mark.parametrize(
    "data", [b"", b"[]", b"{}", b"\x00\xff", b"pas du json", b'[{"inconnu": 1}]']
)
def test_spiderfoot_rejects_empty_or_unrecognised_exports(client, osint, data):
    rep, obs = _import(client, osint, "spiderfoot", data, DOMAIN)
    assert rep["results"][0]["outcome"] in ("failed", "skipped", "rejected") and obs == []


# SORTIE RÉELLE : `amass subs -d nmap.org -show -ip -nocolor -o …` (Amass 5.1.1, Kali, 23/12/2026, mode passif).
AMASS5_REAL = (
    "chat.nmap.org 2600:3c01::f03c:91ff:fe18:bb2f\n"
    "nmap.org 2a00:1450:400c:c09::1a\n"
    "scanme.nmap.org 2600:3c01::f03c:91ff:fe18:bb2f\n"
    "\n"
    "OWASP Amass Project v5.1.1                  https://github.com/owasp-amass/amass\n"
    + "-" * 80 + "\n"
    "3 names discovered\n"
    + "-" * 80 + "\n"
    "ASN: 63949 - AS63949 - AKAMAI-LINODE-AP\n"
    "        2600:3c01::/32          2    Subdomain Name(s)\n"
    "ASN: 15169 - AS15169 - GOOGLE\n"
    "        2a00:1450:400c::/48     1    Subdomain Name(s)\n"
).encode()  # fmt: skip


def test_amass5_real_text_output_is_imported_and_summary_ignored(client, osint):
    rep, obs = _import(client, osint, "amass", AMASS5_REAL, "nmap.org")
    assert rep["status"] == "success", rep
    amass = [o for o in obs if o["source_tool"] == "amass"]
    assert sorted(o["target"] for o in amass) == ["chat.nmap.org", "nmap.org", "scanme.nmap.org"]
    assert all(o["connector_version"] == "amass-5-subs-text 1.0" for o in amass)


def test_amass5_text_keeps_only_names_inside_the_declared_target(client, osint):
    data = AMASS5_REAL + b"intrus.autre-societe.test 192.0.2.1\n"
    _, obs = _import(client, osint, "amass", data, "nmap.org")
    assert "intrus.autre-societe.test" not in {o["target"] for o in obs}


def test_amass5_text_reimport_creates_no_duplicates(client, osint):
    _import(client, osint, "amass", AMASS5_REAL, "nmap.org")
    _, again = _import(client, osint, "amass", AMASS5_REAL, "nmap.org")
    assert len([o for o in again if o["source_tool"] == "amass"]) == 3
