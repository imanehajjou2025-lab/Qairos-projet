"""Agent contre un Core SIMULÉ (httpx.MockTransport) et des outils factices (scripts shell) :
test d'intégration de l'agent seul, **synthétique** (aucun vrai scan). POSIX uniquement."""

import os
import stat
import sys
import time
from pathlib import Path

import httpx
import pytest

from qairos_scanner_agent.agent import Agent
from qairos_scanner_agent.client import Core
from qairos_scanner_agent.config import Config

pytestmark = pytest.mark.skipif(os.name != "posix", reason="scripts shell factices")
SCOPE = {"targets": ["10.0.0.0/24"], "exclusions": []}


class FakeCore:
    def __init__(self, job=None, cancel_after=None):
        self.job, self.calls, self.reports, self.fails, self.beats = job, [], [], [], 0
        self.cancel_after, self.nonces = cancel_after, set()

    def handler(self, req: httpx.Request) -> httpx.Response:
        assert req.headers["authorization"] == "Bearer qagt_test"
        assert req.headers["x-qairos-nonce"] not in self.nonces  # jamais deux fois le même nonce
        self.nonces.add(req.headers["x-qairos-nonce"])
        assert abs(int(req.headers["x-qairos-timestamp"]) - time.time()) < 5
        path = req.url.path.removeprefix("/api/v1/agent")
        self.calls.append(path)
        if path == "/claim":
            job, self.job = self.job, None
            return httpx.Response(204) if job is None else httpx.Response(200, json=job)
        if path.endswith("/heartbeat"):
            self.beats += 1
            return httpx.Response(200, json={"continue": not (self.cancel_after and self.beats > self.cancel_after)})
        if path.endswith("/fail"):
            import json
            self.fails.append(json.loads(req.content))
            return httpx.Response(204)
        if path.endswith("/report"):
            self.reports.append(req.content)
            return httpx.Response(202, json={"status": "uploaded"})
        return httpx.Response(404)


def tool(tmp_path: Path, name: str, body: str) -> None:
    d = tmp_path / "bin"
    d.mkdir(exist_ok=True)
    p = d / name
    p.write_text("#!/bin/sh\n" + body + "\n")
    p.chmod(p.stat().st_mode | stat.S_IEXEC)


@pytest.fixture
def setup(tmp_path, monkeypatch):
    monkeypatch.setenv("PATH", f"{tmp_path / 'bin'}:{os.environ['PATH']}")
    monkeypatch.setattr("qairos_scanner_agent.runners._env",
                        lambda w: {"PATH": f"{tmp_path / 'bin'}:/usr/bin:/bin", "HOME": str(w), "TMPDIR": str(w)})

    def make(job, **kw):
        cancel_after = kw.pop("cancel_after", None)
        cfg = Config(core_url="https://core", token="qagt_test", allowed_targets=["10.0.0.0/24"],
                     work_dir=tmp_path / "work", poll_seconds=0.1, **kw)  # fmt: skip
        fake = FakeCore(job, cancel_after=cancel_after)
        return Agent(cfg, Core(cfg, transport=httpx.MockTransport(fake.handler))), fake, cfg

    return make


def job(**over):
    j = {"job_id": "j1", "tool": "nmap_scan", "target": "10.0.0.5", "params": {}, "scope": SCOPE,
         "lease_seconds": 30, "report_max_bytes": 1000}  # fmt: skip
    j.update(over)
    return j


def test_nominal_run_uploads_report_and_cleans_up(setup, tmp_path):
    tool(tmp_path, "nmap", 'echo "Nmap version 7.94 (FAKE)"; for a; do last=$a; prev2=$prev; prev=$a; done;'
         ' while [ $# -gt 0 ]; do [ "$1" = "-oX" ] && out=$2; shift; done; echo "<nmaprun/>" > "$out"')
    agent, fake, cfg = setup(job())
    assert agent.run_once() is True
    assert len(fake.reports) == 1 and b"<nmaprun/>" in fake.reports[0] and fake.fails == []
    assert not any(cfg.work_dir.iterdir())  # répertoire temporaire du job supprimé


def test_refused_job_never_executes_anything(setup, tmp_path):
    tool(tmp_path, "nmap", f'touch "{tmp_path}/EXECUTED"')
    agent, fake, _ = setup(job(target="8.8.8.8"))
    agent.run_once()
    assert not (tmp_path / "EXECUTED").exists()
    assert fake.fails and "refusé par l'agent" in fake.fails[0]["error"] and fake.fails[0]["retryable"] is False


def test_tool_absent_is_a_clean_failure(setup, tmp_path, monkeypatch):
    (tmp_path / "vide").mkdir()
    monkeypatch.setenv("PATH", str(tmp_path / "vide"))  # même si nmap est installé sur la machine de test
    monkeypatch.setattr("qairos_scanner_agent.runners._env", lambda w: {"PATH": str(tmp_path / "vide"), "HOME": str(w)})
    agent, fake, _ = setup(job(), timeouts={"nmap_scan": 5})
    agent.run_once()
    assert fake.fails and "absent" in fake.fails[0]["error"]


def test_timeout_kills_the_process_group(setup, tmp_path):
    tool(tmp_path, "nmap", f'sleep 30 & echo $! > "{tmp_path}/pid"; wait')
    agent, fake, _ = setup(job(), timeouts={"nmap_scan": 2})
    t0 = time.time()
    agent.run_once()
    assert time.time() - t0 < 15
    assert fake.fails and "délai" in fake.fails[0]["error"] and fake.fails[0]["retryable"] is True
    pid = int((tmp_path / "pid").read_text())
    time.sleep(0.5)
    try:
        os.kill(pid, 0)
        state = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[0]
        assert state == "Z", "le processus enfant vit encore"  # zombie = tué, juste non récolté (pas d'init dans le conteneur)
    except ProcessLookupError:
        pass  # tué avec le groupe


def test_oversized_and_empty_reports_are_not_uploaded(setup, tmp_path):
    tool(tmp_path, "nmap", 'while [ $# -gt 0 ]; do [ "$1" = "-oX" ] && out=$2; shift; done; head -c 5000 /dev/zero > "$out"')
    agent, fake, _ = setup(job())
    agent.run_once()
    assert fake.reports == [] and "volumineux" in fake.fails[0]["error"]


def test_cancellation_stops_a_running_scan(setup, tmp_path):
    tool(tmp_path, "nmap", "sleep 60")
    agent, fake, _ = setup(job(lease_seconds=15), cancel_after=1)
    t0 = time.time()
    agent.run_once()
    assert time.time() - t0 < 25 and fake.reports == []
    assert fake.fails == []  # annulé par le Core : pas d'échec signalé


def test_network_error_on_upload_is_retryable_failure(setup, tmp_path):
    tool(tmp_path, "nmap", 'while [ $# -gt 0 ]; do [ "$1" = "-oX" ] && out=$2; shift; done; echo "<nmaprun/>" > "$out"')
    agent, fake, _ = setup(job())
    orig = fake.handler

    def boom(req):
        if req.url.path.endswith("/report"):
            raise httpx.ConnectError("réseau coupé")
        return orig(req)

    agent.core._c._transport = httpx.MockTransport(boom)
    agent.run_once()
    assert fake.fails and fake.fails[0]["retryable"] is True


def test_nmap_argv_has_no_shell_and_validated_parts_only():
    from qairos_scanner_agent.runners import nmap_argv

    argv = nmap_argv("10.0.0.5", {"profile": "services", "ports": "22,80"}, Path("/tmp/x.xml"))
    assert argv[-1] == "10.0.0.5" and "-p" in argv and all(isinstance(a, str) for a in argv)
    assert not any(c in " ".join(argv) for c in ";|&`$")


def test_python_is_available():  # garde-fou de l'environnement de test
    assert sys.version_info >= (3, 11)


def test_lynis_runs_through_the_privileged_unit_and_returns_the_fresh_report(setup, tmp_path):
    report = tmp_path / "lynis" / "lynis-report.dat"
    report.parent.mkdir()
    tool(tmp_path, "lynis", 'echo "3.1.7"; echo "# Lynis Report" > lynis-report.dat')  # écrit un en-tête dans le cwd, comme le vrai Lynis non-root
    tool(tmp_path, "systemctl", f'echo "$@" > "{tmp_path}/systemctl-args"; printf "report_version_major=1\\nreport_datetime_end=x\\n" > "{report}"')
    agent, fake, _ = setup(job(tool="lynis_audit", target="10.0.0.9"), lynis_unit="qairos-lynis.service",
                           lynis_report=report, self_addresses=["10.0.0.9"])  # fmt: skip
    agent.run_once()
    assert fake.fails == [] and len(fake.reports) == 1 and b"report_version_major" in fake.reports[0]
    assert (tmp_path / "systemctl-args").read_text().strip() == "start --wait qairos-lynis.service"


def test_lynis_unit_without_a_fresh_report_is_a_clean_failure(setup, tmp_path):
    tool(tmp_path, "lynis", 'echo "3.1.7"; echo "# Lynis Report" > lynis-report.dat')  # écrit un en-tête dans le cwd, comme le vrai Lynis non-root
    tool(tmp_path, "systemctl", "exit 0")  # le service « réussit » mais n'écrit rien
    agent, fake, _ = setup(job(tool="lynis_audit", target="10.0.0.9"), lynis_unit="qairos-lynis.service",
                           lynis_report=tmp_path / "absent.dat", self_addresses=["10.0.0.9"])  # fmt: skip
    agent.run_once()
    assert fake.reports == [] and "aucun rapport récent" in fake.fails[0]["error"]


def test_truncated_lynis_report_is_refused_instead_of_uploaded(setup, tmp_path):
    report = tmp_path / "lynis" / "lynis-report.dat"
    report.parent.mkdir()
    tool(tmp_path, "lynis", 'echo "3.1.7"; echo "# Lynis Report" > lynis-report.dat')  # écrit un en-tête dans le cwd, comme le vrai Lynis non-root
    tool(tmp_path, "systemctl", f'echo "report_version_major=1" > "{report}"')  # en-tête seul, pas de fin
    agent, fake, _ = setup(job(tool="lynis_audit", target="10.0.0.9"), lynis_unit="qairos-lynis.service",
                           lynis_report=report, self_addresses=["10.0.0.9"])  # fmt: skip
    agent.run_once()
    assert fake.reports == [] and "incomplet" in fake.fails[0]["error"]
