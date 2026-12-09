"""Point d'entrée : `qairos-scanner-agent --config /etc/qairos-agent/agent.toml [--once]`."""

import argparse
import logging
import signal
import sys

from qairos_scanner_agent.agent import Agent
from qairos_scanner_agent.config import ConfigError, load


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="qairos-scanner-agent")
    ap.add_argument("--config", default="/etc/qairos-agent/agent.toml")
    ap.add_argument("--once", action="store_true", help="traite au plus un job puis s'arrête")
    ap.add_argument("--check", action="store_true", help="vérifie la configuration et la connexion au Core")
    a = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    try:
        cfg = load(a.config)
    except ConfigError as exc:
        print(f"Configuration invalide : {exc}", file=sys.stderr)
        return 2
    agent = Agent(cfg)
    signal.signal(signal.SIGTERM, lambda *_: agent.stopping.set())
    signal.signal(signal.SIGINT, lambda *_: agent.stopping.set())
    if a.check:
        import socket

        info = agent.core.hello(socket.gethostname())
        print(f"Connexion au Core OK : agent « {info['name']} », outils autorisés côté Core : {info['allowed_tools']}")
        return 0
    if a.once:
        agent.run_once()
        return 0
    agent.run_forever()
    return 0


if __name__ == "__main__":
    sys.exit(main())
