"""P4 — tests unitaires : périmètre autorisé et rattachement (sans base de données)."""

import uuid

import pytest

from app.models import Asset, AssetType, MatchType
from app.services.matching import find_candidates
from app.services.scope import check_target, normalize_entry, normalize_host

TARGETS = ["10.0.0.0/16", "*.chu-atlas.ma", "196.200.1.10", "chu-atlas.ma"]
EXCLUSIONS = ["10.0.9.0/24", "admin.chu-atlas.ma"]


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("10.0.2.0/24", "10.0.2.0/24"),
        ("10.0.2.7/24", "10.0.2.0/24"),
        ("*.CHU-Atlas.ma.", "*.chu-atlas.ma"),
        (" VPN.chu-atlas.ma ", "vpn.chu-atlas.ma"),
        ("2001:DB8::1", "2001:db8::1"),
    ],
)
def test_normalize_entry(raw: str, expected: str) -> None:
    assert normalize_entry(raw) == expected


@pytest.mark.parametrize("raw", ["10.0.0.0/99", "*.ma", "http://x", "a b", "*"])
def test_invalid_entries_rejected(raw: str) -> None:
    with pytest.raises(ValueError):
        normalize_entry(raw)


@pytest.mark.parametrize(
    ("host", "allowed", "reason_start"),
    [
        ("10.0.2.20", True, "incluse"),
        ("10.0.9.4", False, "exclue"),
        ("196.200.1.10", True, "incluse"),
        ("196.200.1.11", False, "hors"),
        ("vpn.chu-atlas.ma", True, "incluse"),
        ("chu-atlas.ma", True, "incluse"),
        ("admin.chu-atlas.ma", False, "exclue"),
        ("chu-atlas.ma.evil.com", False, "hors"),
        ("evilchu-atlas.ma", False, "hors"),
        ("8.8.8.8", False, "hors"),
    ],
)
def test_check_target(host: str, allowed: bool, reason_start: str) -> None:
    decision = check_target(TARGETS, EXCLUSIONS, normalize_host(host))
    assert decision.allowed is allowed
    assert decision.reason.startswith(reason_start)


def test_normalize_host_rejects_urls() -> None:
    for bad in ("https://vpn.chu-atlas.ma", "vpn.chu-atlas.ma:443", ""):
        with pytest.raises(ValueError):
            normalize_host(bad)


def _asset(name: str, ip: str | None = None, hostname: str | None = None, fqdn: str | None = None):
    return Asset(id=uuid.uuid4(), name=name, type=AssetType.IT, ip=ip, hostname=hostname, fqdn=fqdn)


DPI = _asset("Serveur DPI", ip="10.0.2.20", hostname="dpi01", fqdn="dpi01.chu-atlas.ma")
VPN = _asset("VPN", ip="196.200.1.10", fqdn="vpn.chu-atlas.ma")
POSTE = _asset("Poste", ip="10.0.3.5")
ASSETS = [DPI, VPN, POSTE]


@pytest.mark.parametrize(
    ("target", "expected"),
    [
        ("10.0.2.20", [("Serveur DPI", MatchType.CONFIRMED)]),
        ("dpi01.chu-atlas.ma", [("Serveur DPI", MatchType.CONFIRMED)]),
        ("dpi01", [("Serveur DPI", MatchType.CONFIRMED)]),
        ("10.0.2.99", [("Serveur DPI", MatchType.UNCERTAIN)]),
        ("www.vpn.chu-atlas.ma", [("VPN", MatchType.UNCERTAIN)]),
        ("dpi01.autre.chu-atlas.ma", [("Serveur DPI", MatchType.UNCERTAIN)]),
        ("10.0.5.5", []),
        ("inconnu.example.org", []),
    ],
)
def test_find_candidates(target: str, expected: list[tuple[str, MatchType]]) -> None:
    names = {a.id: a.name for a in ASSETS}
    got = [(names[c.asset_id], c.match_type) for c in find_candidates(target, ASSETS)]
    assert got == expected


def test_exact_match_hides_partial_ones() -> None:
    twin = _asset("Voisin", ip="10.0.2.21")
    got = find_candidates("10.0.2.20", [DPI, twin])
    assert [(c.asset_id, c.match_type) for c in got] == [(DPI.id, MatchType.CONFIRMED)]
    partial = find_candidates("10.0.2.30", [DPI, twin])
    assert {c.match_type for c in partial} == {MatchType.UNCERTAIN} and len(partial) == 2
