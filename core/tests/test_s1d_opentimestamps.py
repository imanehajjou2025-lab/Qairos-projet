"""S1d — puits OpenTimestamps (Bitcoin).

Deux niveaux, jamais confondus :
- calendrier SIMULÉ en local (protocole OpenTimestamps : POST /digest, GET /timestamp/<engagement>) : teste notre
  logique (jeton .ots standard, en attente → confirmé, jeton altéré, panne, absence de blocage du scellement) ;
- calendrier PUBLIC réel (alice.btc.calendar.opentimestamps.org), seulement si QAIROS_NET_TESTS=1.
La confirmation Bitcoin réelle prend des heures : elle n'est pas testable dans une suite automatique."""

import io
import os
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from opentimestamps.core.notary import BitcoinBlockHeaderAttestation, PendingAttestation
from opentimestamps.core.op import OpAppend, OpSHA256
from opentimestamps.core.serialize import StreamSerializationContext
from opentimestamps.core.timestamp import Timestamp

from app.models import LedgerAnchor
from app.services import anchoring
from tests.test_s1_anchoring import _seal_and_anchor, _users

DIGEST = bytes(range(32)).hex()


def _ser(ts: Timestamp) -> bytes:
    out = io.BytesIO()
    ts.serialize(StreamSerializationContext(out))
    return out.getvalue()


class FakeCalendar:
    """Calendrier minimal : répond « en attente », puis « confirmé » quand `confirmed` est vrai."""

    def __init__(self) -> None:
        self.confirmed = False
        self.down = False
        self.commitments: dict[str, bytes] = {}
        outer = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):  # silence
                pass

            def do_POST(self):  # noqa: N802
                if outer.down:
                    self.send_response(503); self.end_headers(); return  # noqa: E702
                digest = self.rfile.read(int(self.headers["Content-Length"]))
                ts = Timestamp(digest)
                leaf = ts.ops.add(OpAppend(b"salt")).ops.add(OpSHA256())
                leaf.attestations.add(PendingAttestation(outer.url))
                outer.commitments[leaf.msg.hex()] = leaf.msg
                body = _ser(ts)
                self.send_response(200); self.send_header("Content-Length", str(len(body))); self.end_headers()  # noqa: E702
                self.wfile.write(body)

            def do_GET(self):  # noqa: N802
                key = self.path.rsplit("/", 1)[-1]
                if not outer.confirmed or key not in outer.commitments:
                    self.send_response(404); self.end_headers(); return  # noqa: E702
                ts = Timestamp(outer.commitments[key])
                ts.attestations.add(BitcoinBlockHeaderAttestation(800000))
                body = _ser(ts)
                self.send_response(200); self.send_header("Content-Length", str(len(body))); self.end_headers()  # noqa: E702
                self.wfile.write(body)

        self.srv = HTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.srv.server_port}"
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()


@pytest.fixture
def cal(monkeypatch):
    c = FakeCalendar()
    cfg = anchoring.get_settings().model_copy(update={"anchor_sinks": "ots", "anchor_ots_calendars": c.url})
    monkeypatch.setattr(anchoring, "get_settings", lambda: cfg)
    yield c
    c.srv.shutdown()


def test_publish_builds_standard_ots_pending(cal):
    ref, token = anchoring.ots_publish(DIGEST)
    assert ref.startswith("ots:pending:") and token.startswith(b"\x00OpenTimestamps")
    st = anchoring.ots_status(token, DIGEST)
    assert st == {"confirmed": False, "bitcoin_heights": []}
    with pytest.raises(anchoring.SinkError):
        anchoring.ots_status(token, bytes(32).hex())  # autre empreinte


def test_upgrade_pending_to_bitcoin(cal):
    _, token = anchoring.ots_publish(DIGEST)
    same, heights = anchoring.ots_upgrade(token)
    assert heights == []  # le calendrier n'a rien confirmé : pas de faux « confirmé »
    cal.confirmed = True
    upgraded, heights = anchoring.ots_upgrade(token)
    assert heights == [800000]
    assert anchoring.ots_status(upgraded, DIGEST) == {"confirmed": True, "bitcoin_heights": [800000]}


def test_corrupt_token_rejected(cal):
    _, token = anchoring.ots_publish(DIGEST)
    for bad in (token[:40], b"x" * 50, b""):
        with pytest.raises(anchoring.SinkError):
            anchoring.ots_status(bad, DIGEST)


def test_calendar_down_raises_sink_error(cal):
    cal.down = True
    with pytest.raises(anchoring.SinkError, match="aucun calendrier"):
        anchoring.ots_publish(DIGEST)


def test_end_to_end_seal_anchor_upgrade_verify(client, org_a, login, db, cal):
    analyst, rssi = _users(login, org_a)
    _seal_and_anchor(client, db, analyst, rssi, b"a")
    rows = db.query(LedgerAnchor).filter(LedgerAnchor.sink == "ots").all()
    assert rows and all(a.status == "anchored" and a.reference.startswith("ots:pending:") for a in rows)
    ext = anchoring.verify_external(db, org_a.org.id)
    assert ext["ok"] and "0 confirmé(s)" in ext["sinks"]["ots"]
    cal.confirmed = True
    assert anchoring.ots_upgrade_pending(db)["confirmed"] == len(rows)
    ext = anchoring.verify_external(db, org_a.org.id)
    assert ext["ok"] and f"{len(rows)} confirmé(s)" in ext["sinks"]["ots"]
    assert all(a.reference == "ots:bitcoin:800000" for a in db.query(LedgerAnchor).filter(LedgerAnchor.sink == "ots"))
    # jeton valide mais d'une autre empreinte : détecté
    rows = db.query(LedgerAnchor).filter(LedgerAnchor.sink == "ots").all()
    rows[0].token = anchoring.ots_publish(bytes(32).hex())[1]
    db.commit()
    ext = anchoring.verify_external(db, org_a.org.id)
    assert not ext["ok"] and any(a["type"] == "jeton_ots" for a in ext["alerts"])


def test_calendar_outage_never_blocks_sealing(client, org_a, login, db, cal):
    cal.down = True
    analyst, rssi = _users(login, org_a)
    res = _seal_and_anchor(client, db, analyst, rssi, b"b")
    assert res["pending_retry"] >= 1
    cal.down = False
    assert anchoring.publish_pending(db)["anchored"] >= 1


@pytest.mark.skipif(os.environ.get("QAIROS_NET_TESTS") != "1", reason="QAIROS_NET_TESTS=1 requis (calendrier public)")
def test_real_public_calendar_accepts_and_returns_pending(monkeypatch):
    cfg = anchoring.get_settings().model_copy(update={"anchor_sinks": "ots"})
    monkeypatch.setattr(anchoring, "get_settings", lambda: cfg)
    digest = os.urandom(32).hex()
    _, token = anchoring.ots_publish(digest)
    assert anchoring.ots_status(token, digest)["confirmed"] is False
