"""Boucle de l'agent : récupérer → valider → exécuter → transmettre. Journalisation sans secret."""

import logging
import random
import socket
import threading
import time

from qairos_scanner_agent import runners, validate
from qairos_scanner_agent.client import Core, CoreError
from qairos_scanner_agent.config import Config

log = logging.getLogger("qairos-agent")


class Agent:
    def __init__(self, cfg: Config, core: Core | None = None):
        self.cfg = cfg
        self.core = core or Core(cfg)
        self.stopping = threading.Event()
        self._nets = cfg.networks()

    def handle(self, job: dict) -> str:
        """Traite un job reçu ; retourne « reported », « refused » ou « failed »."""
        jid = job.get("job_id", "?")
        try:
            tool, target, params = validate.validate_job(job, self.cfg.enabled_tools, self._nets)
        except validate.Refused as exc:
            log.warning("job %s refusé localement : %s", jid, exc)
            self._safe_fail(jid, f"refusé par l'agent : {exc}", retryable=False)
            return "refused"
        cancelled = threading.Event()
        done = threading.Event()
        lease = max(int(job.get("lease_seconds", 900)) // 3, 5)

        def beat() -> None:
            while not done.wait(lease):
                try:
                    if not self.core.heartbeat(jid):
                        cancelled.set()
                        return
                except CoreError as exc:
                    log.warning("battement de cœur impossible : %s", exc)

        if not self._first_beat(jid, cancelled):
            return "failed"
        t = threading.Thread(target=beat, daemon=True)
        t.start()
        log.info("job %s : %s sur %s", jid, tool, target)
        stop = lambda: cancelled.is_set() or self.stopping.is_set()  # noqa: E731
        try:
            result = runners.run_tool(tool, target, params, self.cfg, stop)
            try:
                size = result.report.stat().st_size
                limit = min(self.cfg.max_report_bytes, int(job.get("report_max_bytes", 2**62)))
                if size == 0:
                    raise runners.RunError("rapport vide")
                if size > limit:
                    raise runners.RunError(f"rapport trop volumineux ({size} octets > {limit})")
                if cancelled.is_set():
                    return "failed"
                self.core.report(jid, result.report, result.tool_version)
                log.info("job %s : rapport transmis (%d octets)", jid, size)
                return "reported"
            finally:
                runners.cleanup(result.report)
        except runners.RunError as exc:
            log.error("job %s : %s", jid, exc)
            if not cancelled.is_set():
                self._safe_fail(jid, str(exc), retryable=exc.retryable or self.stopping.is_set())
            return "failed"
        except CoreError as exc:
            log.error("job %s : transmission impossible : %s", jid, exc)
            self._safe_fail(jid, f"transmission du rapport impossible : {exc}", retryable=True)
            return "failed"
        finally:
            done.set()

    def _first_beat(self, jid: str, cancelled: threading.Event) -> bool:
        try:
            if not self.core.heartbeat(jid):
                cancelled.set()
                return False
            return True
        except CoreError as exc:
            log.error("job %s : démarrage impossible : %s", jid, exc)
            return False

    def _safe_fail(self, jid: str, msg: str, retryable: bool) -> None:
        try:
            self.core.fail(jid, msg, retryable)
        except CoreError as exc:
            log.error("job %s : échec non signalé au Core : %s", jid, exc)

    def run_once(self) -> bool:
        job = self.core.claim()
        if job is None:
            return False
        self.handle(job)
        return True

    def run_forever(self) -> None:
        backoff = 1.0
        try:
            self.core.hello(socket.gethostname())
        except CoreError as exc:
            log.error("hello : %s", exc)
        while not self.stopping.is_set():
            try:
                busy = self.run_once()
                backoff = 1.0
                if not busy:
                    self.stopping.wait(self.cfg.poll_seconds * random.uniform(0.8, 1.2))  # noqa: S311
            except CoreError as exc:
                if exc.status in (401, 403):
                    log.error("%s — arrêt de l'agent", exc)
                    return
                log.warning("%s — nouvel essai dans %.0f s", exc, backoff)
                self.stopping.wait(backoff)
                backoff = min(backoff * 2, 120.0)
        log.info("arrêt demandé")


def sleep_unused() -> None:  # pragma: no cover
    time.sleep(0)
