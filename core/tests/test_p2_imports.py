"""Phase 2 — noyau d'import des paquets de laboratoire (ZIP sûr, empreintes, périmètre)."""

import hashlib
import io
import json
import zipfile

import pytest

from app.models import Role
from app.schemas.collect import ObservationIn
from app.services import package_import

API = "/api/v1"
SCOPE = {"name": "Lab", "targets": ["192.168.1.0/24"], "exclusions": ["192.168.1.250"]}


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _zip(
    files: dict[str, bytes], manifest: dict | None = None, raw_manifest: bytes | None = None
) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, data in files.items():
            z.writestr(name, data)
        if raw_manifest is not None:
            z.writestr("manifest.json", raw_manifest)
        elif manifest is not None:
            z.writestr("manifest.json", json.dumps(manifest))
    return buf.getvalue()


def _manifest(entries: list[dict]) -> dict:
    return {"schema_version": "0.1", "campaign": {"kind": "initial"}, "files": entries}


def _entry(path: str, data: bytes, target="192.168.1.103", tool="fake", sha=None) -> dict:
    return {"path": path, "tool": tool, "target": target, "sha256": sha or _sha(data)}


@pytest.fixture
def env(client, org_a, login):
    admin, analyst = login(org_a.users[Role.ADMIN]), login(org_a.users[Role.ANALYST])
    scope = client.post(f"{API}/scopes", headers=admin, json=SCOPE).json()
    return {"h": analyst, "admin": admin, "scope": scope["id"]}


@pytest.fixture
def fake_importer():
    def importer(ctx):
        return [
            ObservationIn(
                source_tool="fake",
                connector_version="1",
                type="configuration",
                target=ctx.spec.target,
                identifier="CFG-1",
                severity="low",
            )
        ]

    package_import.register_importer("fake", importer)
    yield
    package_import.unregister_importer("fake")


def _send(client, env, data: bytes, headers=None):
    return client.post(
        f"{API}/imports/packages",
        headers=headers or env["h"],
        data={"scope_id": env["scope"]},
        files={"file": ("paquet.zip", io.BytesIO(data), "application/zip")},
    )


def _report(client, env, task):
    return client.get(
        f"{API}/imports/{task.json()['params']['import_id']}", headers=env["h"]
    ).json()


def test_valid_package_is_imported_with_evidence(client, env, fake_importer):
    content = b"rapport brut"
    r = _send(
        client,
        env,
        _zip({"reports/fake/a.txt": content}, _manifest([_entry("reports/fake/a.txt", content)])),
    )
    assert r.status_code == 202, r.text
    rep = _report(client, env, r)
    assert rep["status"] == "success" and rep["files_ok"] == 1
    assert rep["results"][0]["created"] == 1
    obs = client.get(f"{API}/observations", headers=env["h"]).json()
    assert [o["type"] for o in obs] == ["configuration"]
    ev = client.get(f"{API}/evidence", headers=env["h"], params={"kind": "tool_report"}).json()
    assert ev[0]["sha256"] == _sha(content)
    assert (
        client.get(f"{API}/tasks/{r.json()['id']}", headers=env["h"]).json()["status"] == "success"
    )


def test_reimport_does_not_duplicate_observations(client, env, fake_importer):
    c = b"x"
    pkg = _zip({"reports/fake/a.txt": c}, _manifest([_entry("reports/fake/a.txt", c)]))
    _send(client, env, pkg)
    _send(client, env, pkg)
    assert len(client.get(f"{API}/observations", headers=env["h"]).json()) == 1


def test_wrong_hash_and_out_of_scope_rejected_others_imported(client, env, fake_importer):
    good, bad, far, excl = b"g", b"b", b"f", b"e"
    manifest = _manifest(
        [
            _entry("reports/fake/good.txt", good),
            _entry("reports/fake/bad.txt", bad, sha="0" * 64),
            _entry("reports/fake/far.txt", far, target="8.8.8.8"),
            _entry("reports/fake/excl.txt", excl, target="192.168.1.250"),
        ]
    )
    files = {
        "reports/fake/good.txt": good,
        "reports/fake/bad.txt": bad,
        "reports/fake/far.txt": far,
        "reports/fake/excl.txt": excl,
    }
    rep = _report(client, env, _send(client, env, _zip(files, manifest)))
    assert rep["status"] == "partial"
    by_path = {r["path"]: r for r in rep["results"]}
    assert by_path["reports/fake/good.txt"]["outcome"] == "imported"
    assert "SHA-256" in by_path["reports/fake/bad.txt"]["reason"]
    assert "hors périmètre" in by_path["reports/fake/far.txt"]["reason"]
    assert "hors périmètre" in by_path["reports/fake/excl.txt"]["reason"]
    # Les fichiers refusés ne laissent aucune preuve ni observation.
    assert (
        len(client.get(f"{API}/evidence", headers=env["h"], params={"kind": "tool_report"}).json())
        == 1
    )


def test_missing_file_and_unknown_tool_reported(client, env):
    data = b"d"
    manifest = _manifest(
        [
            _entry("reports/nmap/x.xml", data, tool="nessus"),
            _entry("reports/nmap/absent.xml", b"?", tool="nessus"),
        ]
    )
    rep = _report(client, env, _send(client, env, _zip({"reports/nmap/x.xml": data}, manifest)))
    outcomes = {r["path"]: r["outcome"] for r in rep["results"]}
    assert outcomes == {"reports/nmap/x.xml": "skipped", "reports/nmap/absent.xml": "rejected"}
    assert rep["status"] == "partial"


def test_importer_failure_is_isolated(client, env):
    def boom(ctx):
        raise ValueError("format illisible")

    package_import.register_importer("boom", boom)
    try:
        a, b = b"a", b"b"
        manifest = _manifest(
            [_entry("reports/boom/a", a, tool="boom"), _entry("reports/nmap/b", b, tool="nessus")]
        )
        rep = _report(
            client,
            env,
            _send(client, env, _zip({"reports/boom/a": a, "reports/nmap/b": b}, manifest)),
        )
    finally:
        package_import.unregister_importer("boom")
    outcomes = {r["path"]: r["outcome"] for r in rep["results"]}
    assert outcomes["reports/boom/a"] == "failed" and outcomes["reports/nmap/b"] == "skipped"


@pytest.mark.parametrize(
    "build",
    [
        lambda: b"ceci n'est pas un zip",
        lambda: _zip({"a.txt": b"1"}),  # pas de manifeste
        lambda: _zip({}, raw_manifest=b"{pas du json"),
        lambda: _zip({}, {"schema_version": "9.9", "campaign": {"kind": "initial"}, "files": []}),
        lambda: _zip({"../evil.txt": b"x"}, _manifest([])),
        lambda: _zip({"/abs.txt": b"x"}, _manifest([])),
    ],
)
def test_unusable_packages_fail_cleanly(client, env, build):
    r = _send(client, env, build())
    assert r.status_code == 202
    rep = _report(client, env, r)
    assert rep["status"] == "failed" and rep["error"]
    assert (
        client.get(f"{API}/tasks/{r.json()['id']}", headers=env["h"]).json()["status"] == "failure"
    )


def test_declared_only_files_are_kept_but_flagged(client, env):
    env_json = b'{"schema_version":"0.1"}'
    rep = _report(
        client, env, _send(client, env, _zip({"environment.json": env_json}, _manifest([])))
    )
    assert rep["results"][0]["outcome"] == "skipped" and "3A" in rep["results"][0]["reason"]


def test_import_permissions_and_isolation(client, org_a, org_b, env, login):
    pkg = _zip({}, _manifest([]))
    assert _send(client, env, pkg, headers=login(org_a.users[Role.EXECUTIVE])).status_code == 403
    task = _send(client, env, pkg)
    import_id = task.json()["params"]["import_id"]
    b = login(org_b.users[Role.ADMIN])
    assert client.get(f"{API}/imports/{import_id}", headers=b).status_code == 404
    assert client.get(f"{API}/imports", headers=b).json() == []
    # Périmètre d'une autre organisation : 404.
    other = client.post(f"{API}/scopes", headers=b, json=SCOPE).json()["id"]
    r = client.post(
        f"{API}/imports/packages",
        headers=env["h"],
        data={"scope_id": other},
        files={"file": ("p.zip", io.BytesIO(pkg), "application/zip")},
    )
    assert r.status_code == 404


def test_symlink_and_encrypted_members_refused():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        info = zipfile.ZipInfo("link")
        info.external_attr = (0o120777) << 16
        z.writestr(info, "/etc/passwd")
    with pytest.raises(package_import.PackageError):
        package_import.open_archive(buf.getvalue())
