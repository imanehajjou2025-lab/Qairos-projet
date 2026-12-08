"""S1b — validation cryptographique RÉELLE des jetons RFC 3161 (openssl ts -verify).

Une autorité d'horodatage locale (CA + certificat TSA avec extendedKeyUsage timeStamping) signe de
vrais jetons CMS avec `openssl ts -reply`. Ce n'est pas une TSA publique : le test prouve que le
code rejette jetons altérés, mauvaise empreinte, CA non fiable et certificat expiré.
Test d'intégration avec le binaire openssl réel (ignoré si absent).
"""

import shutil
import subprocess  # noqa: S404
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

from app.models import LedgerAnchor
from app.services import anchoring

pytestmark = pytest.mark.skipif(shutil.which("openssl") is None, reason="openssl absent")
API = "/api/v1"


def sh(*a, cwd):
    subprocess.run(list(a), cwd=cwd, check=True, capture_output=True)  # noqa: S603


def make_pki(d: Path, name: str = "tsa", ca_name: str = "ca") -> Path:
    d.mkdir(parents=True, exist_ok=True)
    (d / "ext.cnf").write_text("basicConstraints=CA:FALSE\nextendedKeyUsage=critical,timeStamping\n")
    (d / "serial").write_text("01\n")
    (d / "tsa.cnf").write_text(
        f"""[tsa]
default_tsa = tsa_def
[tsa_def]
serial = {d.as_posix()}/serial
crypto_device = builtin
signer_cert = {d.as_posix()}/{name}.pem
certs = {d.as_posix()}/{ca_name}.pem
signer_key = {d.as_posix()}/{name}.key
signer_digest = sha256
default_policy = 1.2.3.4
other_policies = 1.2.3.5
digests = sha256
accuracy = secs:1
ordering = no
tsa_name = no
ess_cert_id_chain = no
ess_cert_id_alg = sha256
""")
    sh("openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", f"{ca_name}.key",
       "-out", f"{ca_name}.pem", "-subj", f"/CN=QAIROS test {ca_name}", "-days", "30", cwd=d)
    sh("openssl", "req", "-newkey", "rsa:2048", "-nodes", "-keyout", f"{name}.key", "-out", f"{name}.csr",
       "-subj", f"/CN=QAIROS test {name}", cwd=d)
    sh("openssl", "x509", "-req", "-in", f"{name}.csr", "-CA", f"{ca_name}.pem", "-CAkey", f"{ca_name}.key",
       "-CAcreateserial", "-out", f"{name}.pem", "-days", "10", "-extfile", "ext.cnf", cwd=d)
    return d


def tsa_reply(d: Path, digest: bytes) -> bytes:
    sh("openssl", "ts", "-query", "-digest", digest.hex(), "-sha256", "-cert", "-out", "q.tsq", cwd=d)
    sh("openssl", "ts", "-reply", "-queryfile", "q.tsq", "-config", "tsa.cnf", "-out", "r.tsr", cwd=d)
    return (d / "r.tsr").read_bytes()


@pytest.fixture(scope="module")
def pki(tmp_path_factory):
    return make_pki(tmp_path_factory.mktemp("pki"))


DIGEST = bytes(range(32))


def test_valid_token_passes(pki):
    tok = tsa_reply(pki, DIGEST)
    anchoring.tsa_verify(tok, DIGEST, ca_file=str(pki / "ca.pem"))


def test_wrong_digest_rejected(pki):
    tok = tsa_reply(pki, DIGEST)
    with pytest.raises(anchoring.SinkError):
        anchoring.tsa_verify(tok, bytes(32), ca_file=str(pki / "ca.pem"))


def test_tampered_token_rejected(pki):
    tok = bytearray(tsa_reply(pki, DIGEST))
    i = bytes(tok).index(b"\x18\x0f") + 6  # GeneralizedTime du TSTInfo signé : on change la date
    tok[i] = ord("0") if tok[i] != ord("0") else ord("1")
    with pytest.raises(anchoring.SinkError):
        anchoring.tsa_verify(bytes(tok), DIGEST, ca_file=str(pki / "ca.pem"))


def test_untrusted_ca_rejected(pki, tmp_path):
    other = make_pki(tmp_path / "other", name="tsa2", ca_name="ca2")
    tok = tsa_reply(pki, DIGEST)
    with pytest.raises(anchoring.SinkError):
        anchoring.tsa_verify(tok, DIGEST, ca_file=str(other / "ca2.pem"))


def test_expired_certificate_rejected(pki):
    tok = tsa_reply(pki, DIGEST)
    import time

    future = int(time.time()) + 3600 * 24 * 60  # 60 jours : cert TSA (10 j) expiré
    with pytest.raises(anchoring.SinkError):
        anchoring.tsa_verify(tok, DIGEST, ca_file=str(pki / "ca.pem"), attime=future)


def test_missing_ca_file_is_error_not_success(pki):
    tok = tsa_reply(pki, DIGEST)
    with pytest.raises(anchoring.SinkError):
        anchoring.tsa_verify(tok, DIGEST, ca_file="")


def test_fake_token_with_embedded_digest_is_rejected(pki):
    """Le contrôle de forme seul accepterait ceci ; la validation CMS le refuse."""
    fake = anchoring._der(0x30, anchoring._der(0x30, b"\x02\x01\x00") + b"\x04\x20" + DIGEST)
    anchoring.tsa_check_response(fake, DIGEST)  # passe le contrôle de forme
    with pytest.raises(anchoring.SinkError):
        anchoring.tsa_verify(fake, DIGEST, ca_file=str(pki / "ca.pem"))


# --- bout en bout : publication + vérification externe avec vraie TSA locale ---------------------


class _RealTsa(BaseHTTPRequestHandler):
    pki: Path

    def do_POST(self):  # noqa: N802
        body = self.rfile.read(int(self.headers["Content-Length"]))
        (self.pki / "in.tsq").write_bytes(body)
        sh("openssl", "ts", "-reply", "-queryfile", "in.tsq", "-config", "tsa.cnf", "-out", "out.tsr", cwd=self.pki)
        resp = (self.pki / "out.tsr").read_bytes()
        self.send_response(200)
        self.send_header("Content-Length", str(len(resp)))
        self.end_headers()
        self.wfile.write(resp)

    def log_message(self, *a):
        pass


@pytest.fixture
def real_tsa(pki, monkeypatch):
    _RealTsa.pki = pki
    srv = HTTPServer(("127.0.0.1", 0), _RealTsa)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    cfg = anchoring.get_settings().model_copy(update={
        "anchor_sinks": "tsa", "anchor_tsa_url": f"http://127.0.0.1:{srv.server_port}",
        "anchor_tsa_ca_file": str(pki / "ca.pem")})  # fmt: skip
    monkeypatch.setattr(anchoring, "get_settings", lambda: cfg)
    yield cfg
    srv.shutdown()


def test_end_to_end_real_signed_tokens(client, org_a, login, db, real_tsa):
    from tests.test_s1_anchoring import _seal_and_anchor, _users

    analyst, rssi = _users(login, org_a)
    _seal_and_anchor(client, db, analyst, rssi, b"a")
    rows = db.query(LedgerAnchor).filter(LedgerAnchor.sink == "tsa").all()
    assert rows and all(a.status == "anchored" for a in rows)
    ext = anchoring.verify_external(db, org_a.org.id)
    assert ext["ok"] and "signature et chaîne vérifiées" in ext["sinks"]["tsa"]
    # remplacement du jeton par un jeton valide mais d'une autre empreinte : détecté
    rows[0].token = tsa_reply(real_tsa and Path(_RealTsa.pki), bytes(32))
    db.commit()
    ext = anchoring.verify_external(db, org_a.org.id)
    assert not ext["ok"] and any(a["type"] == "jeton_tsa" for a in ext["alerts"])


def test_tampered_signature_rejected(pki):
    """Octet de la signature RSA (dernier gros OCTET STRING avant les certificats) altéré."""
    tok = bytearray(tsa_reply(pki, DIGEST))
    i = bytes(tok).index(b"\x04\x82\x01\x00") + 10  # signature RSA-2048 (256 octets)
    tok[i] ^= 0x01
    with pytest.raises(anchoring.SinkError):
        anchoring.tsa_verify(bytes(tok), DIGEST, ca_file=str(pki / "ca.pem"))
