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


# --- ZAP, Gitleaks, Checkov (Phase 3 bis) ---------------------------------------------------

ZAP = json.dumps(
    {
        "@version": "2.15.0",
        "site": [
            {
                "@name": "http://192.168.1.103:8080",
                "@host": "192.168.1.103",
                "@port": "8080",
                "alerts": [
                    {
                        "pluginid": "10038",
                        "alert": "Content Security Policy (CSP) Header Not Set",
                        "riskcode": "2",
                        "confidence": "3",
                        "cweid": "693",
                        "instances": [
                            {"uri": "http://192.168.1.103:8080/"},
                            {"uri": "http://192.168.1.103:8080/a"},
                        ],
                    },
                    {
                        "pluginid": "40012",
                        "alert": "XSS",
                        "riskcode": "3",
                        "confidence": "1",
                        "instances": [],
                    },
                    {"alert": "sans identifiant"},
                ],
            }
        ],
    }
).encode()

GITLEAKS = json.dumps(
    [
        {
            "RuleID": "aws-access-token",
            "Description": "AWS Access Key",
            "File": "config/prod.env",
            "StartLine": 12,
            "Secret": "AKIAIOSFODNN7EXAMPLE",
            "Match": "key=AKIAIOSFODNN7EXAMPLE",
            "Commit": "abc123",
        }
    ]
).encode()

CHECKOV = json.dumps(
    {
        "check_type": "terraform",
        "results": {
            "failed_checks": [
                {
                    "check_id": "CKV_AWS_20",
                    "check_name": "S3 Bucket has an ACL defined which allows public READ access",
                    "file_path": "/main.tf",
                    "file_line_range": [1, 9],
                    "resource": "aws_s3_bucket.data",
                    "severity": None,
                },
                {"check_id": "CKV_AWS_18", "resource": "aws_s3_bucket.logs", "severity": "HIGH"},
            ],
            "passed_checks": [{"check_id": "CKV_OK", "resource": "x"}],
        },
    }
).encode()

SARIF = json.dumps(
    {
        "version": "2.1.0",
        "runs": [
            {
                "results": [
                    {
                        "ruleId": "generic-api-key",
                        "level": "error",
                        "message": {"text": "Clé générique détectée"},
                        "locations": [
                            {
                                "physicalLocation": {
                                    "artifactLocation": {"uri": "src/app.py"},
                                    "region": {"startLine": 7},
                                }
                            }
                        ],
                    }
                ]
            }
        ],
    }
).encode()


def test_zap_alerts(client, env):
    rep, obs = _run(client, env, "zap", "reports/zap/z.json", ZAP)
    assert rep["status"] == "success", rep
    assert sorted((o["severity"], o["port"], o["confidence"]) for o in obs) == [
        ("high", 8080, "low"),
        ("medium", 8080, "high"),
    ]  # alerte sans identifiant ignorée
    csp = next(o for o in obs if o["identifier"] == "zap-10038")
    assert csp["type"] == "vulnerability" and csp["normalized"]["instances"] == 2


def test_gitleaks_never_stores_the_secret(client, env):
    rep, obs = _run(client, env, "gitleaks", "reports/gitleaks/g.json", GITLEAKS)
    assert rep["status"] == "success", rep
    assert len(obs) == 1 and obs[0]["type"] == "secret" and obs[0]["severity"] == "high"
    dump = json.dumps(obs) + json.dumps(rep)
    assert "AKIAIOSFODNN7EXAMPLE" not in dump
    assert obs[0]["normalized"]["secret_length"] == 20 and obs[0]["normalized"]["line"] == 12


def test_gitleaks_sarif(client, env):
    rep, obs = _run(client, env, "gitleaks", "reports/gitleaks/g.sarif", SARIF)
    assert rep["status"] == "success", rep
    assert obs[0]["normalized"]["file"] == "src/app.py" and obs[0]["type"] == "secret"


def test_checkov_failed_checks_and_sarif(client, env):
    rep, obs = _run(client, env, "checkov", "reports/checkov/c.json", CHECKOV)
    assert rep["status"] == "success", rep
    assert sorted((o["identifier"], o["severity"]) for o in obs) == [
        ("CKV_AWS_18:aws_s3_bucket.logs", "high"),
        ("CKV_AWS_20:aws_s3_bucket.data", "medium"),
    ]  # les contrôles réussis ne sont pas importés
    assert all(o["type"] == "configuration" for o in obs)
    rep2, obs2 = _run(client, env, "checkov", "reports/checkov/c.sarif", SARIF)
    assert (
        rep2["status"] == "success"
        and next(o for o in obs2 if o["identifier"].startswith("generic-api-key"))["severity"]
        == "high"
    )


@pytest.mark.parametrize(
    ("tool", "path", "data"),
    [
        ("zap", "reports/zap/x.json", b"{pas du json"),
        ("zap", "reports/zap/x.json", b'{"autre": 1}'),
        ("gitleaks", "reports/gitleaks/x.json", b'{"pas": "une liste"}'),
        ("gitleaks", "reports/gitleaks/x.json", b'[{"sans": "RuleID"}]'),
        ("checkov", "reports/checkov/x.json", b'{"sans": "check_type"}'),
        ("checkov", "reports/checkov/x.json", b"n'importe quoi"),
    ],
)
def test_new_importers_reject_malformed_reports(client, env, tool, path, data):
    rep, obs = _run(client, env, tool, path, data)
    assert rep["status"] == "failed" and obs == []


def test_zap_host_outside_scope_is_refused(client, env):
    rep, obs = _run(
        client, env, "zap", "reports/zap/z.json", ZAP.replace(b"192.168.1.103", b"8.8.8.8")
    )
    assert rep["results"][0]["outcome"] == "failed" and obs == []


OPENSCAP = b"""<?xml version="1.0"?>
<Benchmark xmlns="http://checklists.nist.gov/xccdf/1.2" id="xccdf_org.ssgproject.content_benchmark_UBUNTU">
 <Rule id="xccdf_org.ssgproject.content_rule_sshd_disable_root_login" severity="medium">
  <title>Disable SSH Root Login</title></Rule>
 <TestResult id="r1">
  <rule-result idref="xccdf_org.ssgproject.content_rule_sshd_disable_root_login" severity="medium">
   <result>fail</result></rule-result>
  <rule-result idref="xccdf_org.ssgproject.content_rule_accounts_password_minlen_login_defs" severity="high">
   <result>fail</result></rule-result>
  <rule-result idref="xccdf_org.ssgproject.content_rule_package_telnet_removed" severity="high">
   <result>pass</result></rule-result>
  <rule-result idref="xccdf_org.ssgproject.content_rule_x" severity="low">
   <result>notapplicable</result></rule-result>
 </TestResult>
</Benchmark>"""


def test_openscap_failed_rules_only(client, env):
    rep, obs = _run(client, env, "openscap", "reports/openscap/results.xml", OPENSCAP)
    assert rep["status"] == "success", rep
    assert {(o["identifier"], o["severity"]) for o in obs} == {
        ("sshd_disable_root_login", "medium"),
        ("accounts_password_minlen_login_defs", "high"),
    }  # pass / notapplicable ignorés
    assert next(o for o in obs if o["identifier"].startswith("sshd"))["title"] == (
        "Disable SSH Root Login"
    )


@pytest.mark.parametrize("data", [b"<pas du xml", b"<html/>"])
def test_openscap_rejects_malformed(client, env, data):
    rep, obs = _run(client, env, "openscap", "reports/openscap/x.xml", data)
    assert rep["status"] == "failed" and obs == []
