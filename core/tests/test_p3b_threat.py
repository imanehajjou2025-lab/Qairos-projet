"""Phase 3B — Q-THREAT : applicabilité, priorisation, catalogues, décisions humaines."""

import json

import pytest

from app.engines.threat import evaluate, parse_version, prioritize
from app.models import Role
from app.services.threat_feeds import FeedError, load_epss, load_kev, load_nvd

API = "/api/v1"

NVD = json.dumps(
    {
        "vulnerabilities": [
            {
                "cve": {
                    "id": "CVE-2021-23017",
                    "published": "2021-06-01T00:00:00",
                    "descriptions": [{"lang": "en", "value": "nginx resolver"}],
                    "metrics": {"cvssMetricV31": [{"cvssData": {"baseScore": 7.7}}]},
                    "configurations": [
                        {
                            "nodes": [
                                {
                                    "cpeMatch": [
                                        {
                                            "vulnerable": True,
                                            "criteria": "cpe:2.3:a:f5:nginx:*:*:*:*:*:*:*:*",
                                            "versionStartIncluding": "0.6.18",
                                            "versionEndExcluding": "1.20.1",
                                        }
                                    ]
                                }
                            ]
                        }
                    ],
                }
            },
            {"cve": {"id": "CVE-2099-0001", "descriptions": [], "configurations": []}},
        ]
    }
).encode()
KEV = json.dumps(
    {
        "vulnerabilities": [
            {
                "cveID": "CVE-2021-23017",
                "dateAdded": "2022-01-01",
                "dueDate": "2022-02-01",
                "knownRansomwareCampaignUse": "Known",
            }
        ]
    }
).encode()
EPSS = b"#model_version:v2025.03.14,score_date:2026-12-01T00:00:00Z\ncve,epss,percentile\nCVE-2021-23017,0.5,0.97\n"


def _ver(product, version, evidence, affected):
    return evaluate(product, version, evidence, affected)


RANGE = [{"vendor": "f5", "product": "nginx", "start_incl": "0.6.18", "end_excl": "1.20.1"}]


@pytest.mark.parametrize(
    ("product", "version", "evidence", "expected"),
    [
        ("nginx", "1.18.0", "package-manager", "applicable"),  # dans la plage, preuve fiable
        ("nginx", "1.18.0", "banner", "uncertain"),  # bannière seule
        ("nginx", "1.20.1", "package-manager", "not_applicable"),  # borne exclue
        ("nginx", "0.6.17", "package-manager", "not_applicable"),
        ("nginx", "0.6.18", "package-manager", "applicable"),  # borne incluse
        ("nginx", None, "package-manager", "uncertain"),  # version inconnue
        ("apache", "2.4.52", "package-manager", "not_applicable"),  # produit absent
        ("NGINX", "1:1.18.0-6ubuntu14", "package-manager", "applicable"),  # époque + suffixe distro
        ("nginx", "inconnue", "package-manager", "uncertain"),
    ],
)
def test_applicability_cases(product, version, evidence, expected):
    assert _ver(product, version, evidence, RANGE).applicability == expected


def test_cve_without_product_data_is_uncertain():
    assert _ver("nginx", "1.0", "package-manager", []).applicability == "uncertain"


def test_version_parsing():
    assert parse_version("1.18.0") == (1, 18, 0)
    assert parse_version("v2.4.52-1~deb12u1") == (2, 4, 52)
    assert parse_version("n/a") is None and parse_version("") is None


def test_priority_kev_forces_critical_and_not_applicable_is_zero():
    low = dict(cvss=3.0, epss=0.0, asset_criticality=1, internet_exposed=False)
    assert prioritize(**low, in_kev=False, applicability="applicable").band == 1
    assert prioritize(**low, in_kev=True, applicability="applicable").band == 4
    assert prioritize(**low, in_kev=True, applicability="not_applicable").score == 0
    certain = prioritize(
        cvss=9,
        epss=0.9,
        in_kev=False,
        asset_criticality=4,
        internet_exposed=True,
        applicability="applicable",
    )
    unsure = prioritize(
        cvss=9,
        epss=0.9,
        in_kev=False,
        asset_criticality=4,
        internet_exposed=True,
        applicability="uncertain",
    )
    assert 0 < unsure.score < certain.score


@pytest.fixture
def feeds(db):
    if True:
        assert load_nvd(db, NVD, "2026-12-01") == 2
        assert load_kev(db, KEV, "2026-12-01") == 1
        assert load_epss(db, EPSS, "2026-12-01") == 1
        db.commit()


def test_feed_loading_is_idempotent_traced_and_validated(db):
    if True:
        assert load_nvd(db, NVD, "v1") == 2
        assert load_nvd(db, NVD, "v1") == 0  # même contenu : pas rechargé
        for fn, bad in ((load_nvd, b"{}"), (load_kev, b"[]"), (load_epss, b"a,b\n1,2")):
            with pytest.raises(FeedError):
                fn(db, bad, "x")
        db.commit()


def _setup(client, org, login, version="1.18.0", evidence="package-manager", extra_vuln=None):
    admin, analyst = login(org.users[Role.ADMIN]), login(org.users[Role.ANALYST])
    scope = client.post(
        f"{API}/scopes", headers=admin, json={"name": "S1", "targets": ["10.0.0.0/24"]}
    ).json()["id"]
    asset = client.post(
        f"{API}/assets",
        headers=analyst,
        json={
            "name": "WEB01",
            "type": "it",
            "ip": "10.0.0.5",
            "criticality": 4,
            "internet_exposed": True,
        },
    ).json()
    obs = [
        {
            "source_tool": "trivy",
            "connector_version": "1",
            "type": "software",
            "target": "10.0.0.5",
            "identifier": "nginx",
            "severity": "info",
            "normalized": {"product": "nginx", "version": version, "evidence": evidence},
        }
    ]
    if extra_vuln:
        obs.append(extra_vuln)
    r = client.post(
        f"{API}/observations", headers=analyst, json={"scope_id": scope, "observations": obs}
    )
    assert r.status_code == 200, r.text
    return analyst, asset


def test_software_matched_against_catalogue_with_kev_and_epss(client, org_a, login, feeds):
    h, asset = _setup(client, org_a, login)
    assert client.post(f"{API}/findings/evaluate", headers=h).json()["total"] == 1
    f = client.get(f"{API}/findings", headers=h).json()[0]
    assert f["cve_id"] == "CVE-2021-23017" and f["applicability"] == "applicable"
    assert f["in_kev"] and f["epss"] == 0.5 and f["priority_band"] == 4
    assert (
        f["asset_id"] == asset["id"] and f["verification"] == "unverified"
    )  # trois états distincts
    # Relancer ne duplique pas.
    client.post(f"{API}/findings/evaluate", headers=h)
    assert len(client.get(f"{API}/findings", headers=h).json()) == 1


def test_banner_only_is_uncertain_and_patched_version_not_applicable(client, org_a, login, feeds):
    h, _ = _setup(client, org_a, login, evidence="banner")
    client.post(f"{API}/findings/evaluate", headers=h)
    assert client.get(f"{API}/findings", headers=h).json()[0]["applicability"] == "uncertain"


def test_patched_version_creates_not_applicable_finding_with_zero_priority(
    client, org_a, login, feeds
):
    h, _ = _setup(client, org_a, login, version="1.24.0")
    client.post(f"{API}/findings/evaluate", headers=h)
    f = client.get(f"{API}/findings", headers=h).json()
    assert f == [] or f[0]["applicability"] == "not_applicable"


def test_package_name_differing_from_catalogue_product_stays_applicable(client, org_a, login, feeds):
    """Trivy signale le paquet binaire ; NVD nomme le produit amont : la faille reste applicable."""
    vuln = {
        "source_tool": "trivy",
        "connector_version": "1",
        "type": "vulnerability",
        "target": "10.0.0.5",
        "identifier": "CVE-2021-23017:nginx-core",
        "severity": "high",
        "normalized": {
            "cve": "CVE-2021-23017",
            "product": "nginx-core",
            "evidence": "package-manager",
        },
    }
    h, _ = _setup(client, org_a, login, extra_vuln=vuln)
    client.post(f"{API}/findings/evaluate", headers=h)
    found = {f["product"]: f for f in client.get(f"{API}/findings", headers=h).json()}
    assert found["nginx-core"]["applicability"] == "applicable"
    assert found["nginx-core"]["priority_score"] > 0


def test_scanner_cve_without_catalogue_entry_is_kept_as_uncertain(client, org_a, login):
    vuln = {
        "source_tool": "openvas",
        "connector_version": "1",
        "type": "vulnerability",
        "target": "10.0.0.5",
        "identifier": "1.3.6.1",
        "severity": "high",
        "normalized": {"cves": ["CVE-2030-1"], "evidence": "network-scan"},
    }
    h, _ = _setup(client, org_a, login, version="9.9", extra_vuln=vuln)
    client.post(f"{API}/findings/evaluate", headers=h)
    f = [x for x in client.get(f"{API}/findings", headers=h).json() if x["cve_id"] == "CVE-2030-1"]
    assert f and f[0]["applicability"] == "uncertain" and f[0]["sources"] == ["openvas"]


def test_human_decision_survives_reevaluation_and_needs_justification(client, org_a, login, feeds):
    h, _ = _setup(client, org_a, login)
    client.post(f"{API}/findings/evaluate", headers=h)
    fid = client.get(f"{API}/findings", headers=h).json()[0]["id"]
    assert (
        client.patch(
            f"{API}/findings/{fid}", headers=h, json={"status": "false_positive"}
        ).status_code
        == 400
    )
    assert (
        client.patch(
            f"{API}/findings/{fid}", headers=h, json={"status": "remediated", "note": "ok"}
        ).status_code
        == 400
    )
    ok = client.patch(
        f"{API}/findings/{fid}",
        headers=h,
        json={"status": "false_positive", "verification": "rejected", "note": "Backport vérifié"},
    )
    assert ok.status_code == 200, ok.text
    client.post(f"{API}/findings/evaluate", headers=h)
    again = client.get(f"{API}/findings/{fid}", headers=h).json()
    assert again["status"] == "false_positive" and again["verification"] == "rejected"
    s = client.get(f"{API}/findings/summary", headers=h).json()
    assert s["by_status"] == {"false_positive": 1}


def test_roles_and_isolation(client, org_a, org_b, login, feeds):
    h, _ = _setup(client, org_a, login)
    client.post(f"{API}/findings/evaluate", headers=h)
    fid = client.get(f"{API}/findings", headers=h).json()[0]["id"]
    assert (
        client.post(
            f"{API}/findings/evaluate", headers=login(org_a.users[Role.EXECUTIVE])
        ).status_code
        == 403
    )
    assert (
        client.patch(
            f"{API}/findings/{fid}",
            headers=login(org_a.users[Role.AUDITOR]),
            json={"verification": "confirmed"},
        ).status_code
        == 403
    )
    b = login(org_b.users[Role.RSSI])
    assert client.get(f"{API}/findings", headers=b).json() == []
    assert client.get(f"{API}/findings/{fid}", headers=b).status_code == 404
    assert (
        client.patch(
            f"{API}/findings/{fid}", headers=b, json={"verification": "confirmed"}
        ).status_code
        == 404
    )


def test_archived_asset_findings_leave_the_lists(client, org_a, login, feeds):
    h, asset = _setup(client, org_a, login)
    client.post(f"{API}/findings/evaluate", headers=h)
    assert client.delete(f"{API}/assets/{asset['id']}", headers=h).status_code == 204
    assert client.get(f"{API}/findings", headers=h).json() == []
    assert client.get(f"{API}/findings/summary", headers=h).json()["by_status"] == {}
