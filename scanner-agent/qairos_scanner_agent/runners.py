"""Exécution contrôlée des outils : listes d'arguments construites à partir de paramètres déjà validés,
jamais de shell, répertoire de travail isolé (0700), environnement minimal, délai, limites de ressources,
arrêt du groupe de processus. L'agent ne reçoit JAMAIS de ligne de commande du Core."""

import html
import ipaddress
import os
import shutil
import signal
import subprocess
import tempfile
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from qairos_scanner_agent.config import Config


class RunError(Exception):
    def __init__(self, message: str, retryable: bool = False):
        super().__init__(message)
        self.retryable = retryable


@dataclass
class Result:
    report: Path
    tool_version: str


def _env(work: Path) -> dict[str, str]:
    return {"PATH": "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin", "LANG": "C.UTF-8",
            "HOME": str(work), "TMPDIR": str(work)}  # fmt: skip


def _limits(max_file: int) -> Callable[[], None] | None:
    if os.name != "posix":
        return None

    def apply() -> None:
        import resource

        resource.setrlimit(resource.RLIMIT_FSIZE, (max_file, max_file))
        resource.setrlimit(resource.RLIMIT_NOFILE, (1024, 1024))
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))

    return apply


def run_process(argv: list[str], work: Path, timeout: int, should_stop: Callable[[], bool],
                max_file: int) -> subprocess.CompletedProcess:  # noqa: D417
    """Lance argv (liste) sans shell ; interrompt sur délai ou si `should_stop()` (annulation)."""
    kwargs: dict = {"cwd": work, "env": _env(work), "stdout": subprocess.PIPE, "stderr": subprocess.PIPE,
                    "stdin": subprocess.DEVNULL, "text": True}  # fmt: skip
    if os.name == "posix":
        kwargs["start_new_session"] = True
        kwargs["preexec_fn"] = _limits(max_file)  # noqa: PLW1509
    proc = subprocess.Popen(argv, **kwargs)  # noqa: S603 - argv construit localement, shell=False
    start = time.monotonic()
    try:
        while True:
            try:
                out, err = proc.communicate(timeout=1.0)
                return subprocess.CompletedProcess(argv, proc.returncode, out, err)
            except subprocess.TimeoutExpired:
                pass
            if should_stop():
                _kill(proc)
                raise RunError("scan interrompu (annulé par le Core)")
            if time.monotonic() - start > timeout:
                _kill(proc)
                raise RunError(f"délai dépassé ({timeout} s)", retryable=True)
    finally:
        if proc.poll() is None:
            _kill(proc)


def _kill(proc: subprocess.Popen) -> None:
    try:
        if os.name == "posix":
            os.killpg(proc.pid, signal.SIGKILL)
        else:
            proc.kill()
    except (ProcessLookupError, PermissionError):
        pass
    try:
        proc.communicate(timeout=5)
    except subprocess.TimeoutExpired:
        pass


def _version(cmd: list[str], work: Path) -> str:
    try:
        r = subprocess.run(cmd, cwd=work, env=_env(work), capture_output=True, text=True, timeout=20)  # noqa: S603
        return (r.stdout or r.stderr).strip().splitlines()[0][:100] if (r.stdout or r.stderr) else "inconnue"
    except (OSError, subprocess.TimeoutExpired):
        return "inconnue"


def _need(binary: str) -> str:
    path = shutil.which(binary)
    if path is None:
        raise RunError(f"outil absent de cet hôte : {binary}")
    return path


def nmap_argv(target: str, params: dict, out: Path) -> list[str]:
    profile = params.get("profile", "services")
    argv = ["nmap", "-oX", str(out), "--no-stylesheet", "-n"]
    if profile == "discovery":
        argv += ["-sn"]
    elif profile == "top-ports":
        argv += ["--top-ports", "100"]
    else:
        argv += ["-sV", "--top-ports", "1000"]
    if "ports" in params:
        argv += ["-p", params["ports"]]
    return [*argv, target]


def run_nmap(target, params, work, cfg, stop):
    out = work / "report.xml"
    exe = _need("nmap")
    argv = nmap_argv(target, params, out)
    argv[0] = exe
    r = run_process(argv, work, cfg.timeouts["nmap_scan"], stop, cfg.max_report_bytes * 2)
    if r.returncode != 0 or not out.exists():
        raise RunError(f"nmap a échoué (code {r.returncode}) : {r.stderr.strip()[:200]}")
    return Result(out, _version([exe, "--version"], work))


def run_lynis(target, params, work, cfg, stop):
    _check_self(target, cfg)
    exe = _need("lynis")
    out = work / "lynis.dat"  # nom distinct : `lynis` non-root écrit lui-même lynis-report.dat dans son HOME
    if cfg.lynis_unit:  # voie privilégiée : service root à commande figée, démarré via polkit (pas de sudo)
        return _lynis_via_unit(exe, out, work, cfg, stop)
    argv = [exe, "audit", "system", "--quick", "--no-colors", "--report-file", str(out),
            "--logfile", str(work / "lynis.log")]  # fmt: skip
    r = run_process(argv, work, cfg.timeouts["lynis_audit"], stop, cfg.max_report_bytes * 2)
    if not out.exists():
        raise RunError(f"lynis n'a produit aucun rapport (code {r.returncode}) : {r.stderr.strip()[:200]}")
    _require_complete_lynis(out)
    return Result(out, _lynis_version(exe, work))


def _lynis_version(exe: str, work: Path) -> str:
    """`lynis show version` sans root crée un lynis-report.dat d'en-tête dans son HOME : on l'isole dans un
    sous-dossier pour qu'il n'écrase jamais le vrai rapport (défaut constaté en réel : rapport de 610 octets)."""
    scratch = work / "version"
    scratch.mkdir(exist_ok=True)
    return _version([exe, "show", "version"], scratch)


def _require_complete_lynis(report: Path) -> None:
    """Lynis écrit `report_datetime_end=` en dernier : sans lui, l'audit n'est pas terminé (rapport tronqué)."""
    if "report_datetime_end=" not in report.read_text(encoding="utf-8", errors="replace"):
        raise RunError("rapport Lynis incomplet (audit non terminé : report_datetime_end absent)", retryable=True)


def _lynis_via_unit(exe: str, out: Path, work: Path, cfg: Config, stop) -> Result:
    started = time.time()
    r = run_process([_need("systemctl"), "start", "--wait", str(cfg.lynis_unit)], work,
                    cfg.timeouts["lynis_audit"], stop, cfg.max_report_bytes * 2)  # fmt: skip
    if r.returncode != 0:
        raise RunError(f"le service {cfg.lynis_unit} a échoué (code {r.returncode}) : {r.stderr.strip()[:200]}")
    src = cfg.lynis_report
    if not src.is_file() or src.stat().st_mtime < started - 5:
        raise RunError("le service Lynis n'a produit aucun rapport récent")
    shutil.copyfile(src, out)
    _require_complete_lynis(out)
    return Result(out, _lynis_version(exe, work))


def run_openscap(target, params, work, cfg, stop):
    _check_self(target, cfg)
    exe = _need("oscap")
    ds = (cfg.openscap_datastreams_dir / params["datastream"]).resolve()
    if ds.parent != cfg.openscap_datastreams_dir.resolve() or not ds.is_file():
        raise RunError(f"datastream introuvable dans le répertoire autorisé : {params['datastream']}")
    out = work / "results.xml"
    argv = [exe, "xccdf", "eval", "--profile", params["profile"], "--results", str(out), str(ds)]
    r = run_process(argv, work, cfg.timeouts["openscap_scan"], stop, cfg.max_report_bytes * 2)
    if r.returncode not in (0, 2) or not out.exists():  # 2 = règles en échec : résultat valide
        raise RunError(f"oscap a échoué (code {r.returncode}) : {r.stderr.strip()[:200]}")
    return Result(out, _version([exe, "--version"], work))


def _check_self(target: str, cfg: Config) -> None:
    """Lynis / OpenSCAP auditent CET hôte : la cible doit être une de ses adresses (sinon le rapport
    serait attribué à la mauvaise machine)."""
    mine = set(cfg.self_addresses) or _local_addresses()
    if target not in mine:
        raise RunError("cible d'audit local différente des adresses de cet hôte (self_addresses)")


def _local_addresses() -> set[str]:
    try:
        r = subprocess.run(["hostname", "-I"], capture_output=True, text=True, timeout=5)  # noqa: S603, S607
        return {a for a in r.stdout.split() if _is_ip(a)}
    except (OSError, subprocess.TimeoutExpired):
        return set()


def _is_ip(a: str) -> bool:
    try:
        ipaddress.ip_address(a)
        return True
    except ValueError:
        return False


# --- OpenVAS / Greenbone (GMP via gvm-cli, identifiants dans un fichier de configuration) -------

FULL_AND_FAST = "daba56c8-73ec-11df-a475-002264764cea"
OPENVAS_SCANNER = "08b69003-5fc2-4037-a479-93b440211c73"
XML_REPORT_FORMAT = "a994b278-1f62-11e1-96ac-406186ea4fc5"


def _gmp(cfg: Config, xml: str, work: Path, stop, timeout: int = 120) -> str:
    argv = ["gvm-cli", "--config", cfg.gvm_config, "socket", "--socketpath", cfg.gvm_socket, "--xml", xml]
    r = run_process(argv, work, timeout, stop, cfg.max_report_bytes * 2)
    if r.returncode != 0 or 'status="4' in r.stdout[:300] or 'status="5' in r.stdout[:300]:
        raise RunError(f"gvm-cli a échoué : {(r.stderr or r.stdout).strip()[:200]}")
    return r.stdout


def _attr(xml: str, tag: str, attr: str = "id") -> str:
    import re

    m = re.search(rf"<{tag}[^>]*\s{attr}=\"([0-9a-fA-F-]{{36}})\"", xml)
    if not m:
        raise RunError(f"réponse GMP inattendue (<{tag} {attr}> absent)")
    return m.group(1)


def run_openvas(target, params, work, cfg, stop):
    exe = _need("gvm-cli")  # noqa: F841
    name = html.escape(f"qairos-{work.name}")
    host = html.escape(target)
    tid = _attr(_gmp(cfg, f"<create_target><name>{name}</name><hosts>{host}</hosts></create_target>", work, stop), "create_target_response")  # noqa: E501
    task = None
    try:
        task = _attr(_gmp(cfg, f"<create_task><name>{name}</name><config id='{FULL_AND_FAST}'/><target id='{tid}'/><scanner id='{OPENVAS_SCANNER}'/></create_task>", work, stop), "create_task_response")  # noqa: E501
        _gmp(cfg, f"<start_task task_id='{task}'/>", work, stop)
        deadline = time.monotonic() + cfg.timeouts["openvas_scan"]
        report_id = None
        while time.monotonic() < deadline:
            time.sleep(15)
            if stop():
                _gmp(cfg, f"<stop_task task_id='{task}'/>", work, lambda: False)
                raise RunError("scan interrompu (annulé par le Core)")
            info = _gmp(cfg, f"<get_tasks task_id='{task}'/>", work, stop)
            if "<status>Done</status>" in info:
                report_id = _attr(info, "report")
                break
            if "<status>Stopped</status>" in info or "<status>Interrupted</status>" in info:
                raise RunError("scan OpenVAS arrêté côté Greenbone", retryable=True)
        if report_id is None:
            raise RunError("délai dépassé en attendant la fin du scan OpenVAS", retryable=True)
        xml = _gmp(cfg, f"<get_reports report_id='{report_id}' report_format_id='{XML_REPORT_FORMAT}' details='1' ignore_pagination='1'/>", work, stop, timeout=600)  # noqa: E501
        out = work / "report.xml"
        out.write_text(xml, encoding="utf-8")
        return Result(out, _version(["gvm-cli", "--version"], work))
    finally:
        for cmd in (f"<delete_task task_id='{task}'/>" if task else None, f"<delete_target target_id='{tid}'/>"):
            if cmd:
                try:
                    _gmp(cfg, cmd, work, lambda: False)
                except RunError:
                    pass


RUNNERS = {"nmap_scan": run_nmap, "lynis_audit": run_lynis, "openscap_scan": run_openscap,
           "openvas_scan": run_openvas}  # fmt: skip


def run_tool(tool: str, target: str, params: dict, cfg: Config, stop: Callable[[], bool]) -> Result:
    cfg.work_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
    work = Path(tempfile.mkdtemp(prefix="job-", dir=cfg.work_dir))
    os.chmod(work, 0o700)
    return RUNNERS[tool](target, params, work, cfg, stop)


def cleanup(report: Path) -> None:
    shutil.rmtree(report.parent, ignore_errors=True)
