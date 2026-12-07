"""Phase 3A — importeurs Nmap, Trivy, Lynis, OpenVAS (échantillons conformes aux formats d'outils).

Les échantillons suivent la structure documentée de chaque outil ; ils seront complétés par les
rapports réels de MAROCOMMERCE dès leur réception.
"""

import hashlib
import io
import json
import zipfile

import pytest

import app.connectors.importers  # noqa: F401
from app.models import Role

API = "/api/v1"

NMAP = b"""<?xml version="1.0"?>
<nmaprun scanner="nmap" version="7.94">
 <host><status state="up"/><address addr="192.168.1.103" addrtype="ipv4"/>
  <hostnames><hostname name="web01.marocommerce.local"/></hostnames>
  <ports>
   <port protocol="tcp" portid="443"><state state="open"/>
     <service name="https" product="nginx" version="1.18.0" method="probed"><cpe>cpe:/a:nginx:nginx:1.18.0</cpe></service></port>
   <port protocol="tcp" portid="22"><state state="open"/><service name="ssh"/></port>
   <port protocol="tcp" portid="23"><state state="closed"/></port>
  </ports></host>
 <host><status state="down"/><address addr="192.168.1.77" addrtype="ipv4"/></host>
</nmaprun>"""

TRIVY = json.dumps(
    {
        "SchemaVersion": 2,
        "Results": [
            {
                "Target": "web01 (ubuntu 22.04)",
                "Class": "os-pkgs",
                "Packages": [{"Name": "openssl", "Version": "3.0.2"}],
                "Vulnerabilities": [
                    {
                        "VulnerabilityID": "CVE-2024-0001",
                        "PkgName": "openssl",
                        "InstalledVersion": "3.0.2",
                        "FixedVersion": "3.0.13",
                        "Severity": "HIGH",
                        "Title": "Exemple",
                    },
                    {"PkgName": "sans-id"},
                ],
            }
        ],
    }
).encode()

LYNIS = b"""# Lynis Report
report_version=1.0
lynis_version=3.1.1
warning[]=SSH-7412|Mauvaise configuration SSH|PermitRootLogin|
suggestion[]=AUTH-9286|Configurer l'expiration des mots de passe|-|
os=Linux
"""

OPENVAS = b"""<report id="r1"><results>
 <result><host>192.168.1.103</host><port>443/tcp</port>
  <nvt oid="1.3.6.1.4.1.25623.1.0.1"><name>TLS obsolete</name>
   <refs><ref type="cve" id="CVE-2011-3389"/></refs></nvt>
  <severity>5.0</severity><qod><value>80</value></qod></result>
 <result><host>192.168.1.103</host><port>general/tcp</port>
  <nvt oid="1.3.6.1.4.1.25623.1.0.2"><name>Critique</name></nvt><severity>9.8</severity></result>
</results></report>"""


def _sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def _package(tool: str, path: str, data: bytes, target="192.168.1.103") -> bytes:
    manifest = {"schema_version": "0.1", "campaign": {"kind": "initial"},
                "files": [{"path": path, "tool": tool, "target": target, "sha256": _sha(data)}]}  # fmt: skip
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr(path, data)
        z.writestr("manifest.json", json.dumps(manifest))
    return buf.getvalue()


@pytest.fixture
def env(client, org_a, login):
    admin, analyst = login(org_a.users[Role.ADMIN]), login(org_a.users[Role.ANALYST])
    scope = client.post(
        f"{API}/scopes", headers=admin, json={"name": "Lab", "targets": ["192.168.1.0/24"]}
    ).json()
    return {"h": analyst, "scope": scope["id"]}


def _run(client, env, tool, path, data):
    r = client.post(
        f"{API}/imports/packages",
        headers=env["h"],
        data={"scope_id": env["scope"]},
        files={"file": ("p.zip", io.BytesIO(_package(tool, path, data)), "application/zip")},
    )
    rep = client.get(f"{API}/imports/{r.json()['params']['import_id']}", headers=env["h"]).json()
    obs = client.get(f"{API}/observations", headers=env["h"], params={"limit": 200}).json()
    return rep, obs


def test_nmap_exposures_and_software(client, env):
    rep, obs = _run(client, env, "nmap", "reports/nmap/scan.xml", NMAP)
    assert rep["status"] == "success", rep
    kinds = sorted((o["type"], o["port"]) for o in obs)
    assert kinds == [
        ("exposure", 22),
        ("exposure", 443),
        ("software", 443),
    ]  # 23 fermé, hôte down ignoré
    sw = next(o for o in obs if o["type"] == "software")
    assert sw["normalized"]["version"] == "1.18.0" and sw["confidence"] == "medium"


def test_trivy_packages_and_vulnerabilities(client, env):
    rep, obs = _run(client, env, "trivy", "reports/trivy/t.json", TRIVY)
    assert rep["status"] == "success"
    assert sorted(o["type"] for o in obs) == ["software", "vulnerability"]
    vuln = next(o for o in obs if o["type"] == "vulnerability")
    assert vuln["severity"] == "high" and vuln["normalized"]["fixed_version"] == "3.0.13"


def test_lynis_warnings_and_suggestions(client, env):
    rep, obs = _run(client, env, "lynis", "reports/lynis/lynis-report.dat", LYNIS)
    assert rep["status"] == "success"
    assert {(o["identifier"], o["severity"]) for o in obs} == {
        ("SSH-7412", "medium"),
        ("AUTH-9286", "low"),
    }


def test_openvas_results(client, env):
    rep, obs = _run(client, env, "openvas", "reports/openvas/r.xml", OPENVAS)
    assert rep["status"] == "success"
    assert sorted(o["severity"] for o in obs) == ["critical", "medium"]
    assert any(o["port"] == 443 for o in obs)


@pytest.mark.parametrize(
    ("tool", "path", "data"),
    [
        ("nmap", "reports/nmap/x.xml", b"<pas du xml"),
        ("nmap", "reports/nmap/x.xml", b"<autre/>"),
        ("nmap", "reports/nmap/x.xml", b'<!DOCTYPE x [<!ENTITY a "b">]><nmaprun>&a;</nmaprun>'),
        ("trivy", "reports/trivy/x.json", b"{pas du json"),
        ("trivy", "reports/trivy/x.json", b'{"autre": 1}'),
        ("lynis", "reports/lynis/x.dat", b"n'importe quoi"),
        ("openvas", "reports/openvas/x.xml", b"<html/>"),
    ],
)
def test_malformed_reports_fail_without_observations(client, env, tool, path, data):
    rep, obs = _run(client, env, tool, path, data)
    assert rep["status"] == "failed" and rep["results"][0]["outcome"] == "failed"
    assert obs == []


def test_reimport_is_idempotent(client, env):
    _run(client, env, "nmap", "reports/nmap/scan.xml", NMAP)
    _, obs = _run(client, env, "nmap", "reports/nmap/scan.xml", NMAP)
    assert len(obs) == 3


def test_host_outside_scope_in_report_is_refused(client, env):
    foreign = NMAP.replace(b"192.168.1.103", b"8.8.8.8")
    rep, obs = _run(client, env, "nmap", "reports/nmap/scan.xml", foreign)
    assert rep["results"][0]["outcome"] == "failed" and obs == []
