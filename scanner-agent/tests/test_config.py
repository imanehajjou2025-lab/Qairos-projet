import os

import pytest

from qairos_scanner_agent.config import ConfigError, load


def write(tmp_path, body, token="qagt_abc", mode=0o600):
    t = tmp_path / "token"
    t.write_text(token)
    os.chmod(t, mode)
    c = tmp_path / "agent.toml"
    c.write_text(f'token_file = "{t.as_posix()}"\n' + body)
    return str(c)


def test_valid_config(tmp_path):
    cfg = load(write(tmp_path, 'core_url = "https://10.0.0.1:8443"\nallowed_targets = ["10.0.0.0/24"]\n'))
    assert cfg.token == "qagt_abc" and cfg.enabled_tools


@pytest.mark.parametrize("body", [
    'core_url = "http://10.0.0.1:8100"\nallowed_targets = ["10.0.0.0/24"]\n',  # http sans autorisation explicite
    'core_url = "https://x"\nallowed_targets = []\n',
    'core_url = "https://x"\nallowed_targets = ["pas-une-ip"]\n',
    'core_url = "https://x"\nallowed_targets = ["10.0.0.0/24"]\nenabled_tools = ["bash"]\n',
    'allowed_targets = ["10.0.0.0/24"]\n',
])
def test_invalid_config_refused(tmp_path, body):
    with pytest.raises(ConfigError):
        load(write(tmp_path, body))


@pytest.mark.skipif(os.name != "posix", reason="droits POSIX")
def test_token_file_must_be_private(tmp_path):
    with pytest.raises(ConfigError):
        load(write(tmp_path, 'core_url = "https://x"\nallowed_targets = ["10.0.0.0/24"]\n', mode=0o644))


def test_token_prefix_checked(tmp_path):
    with pytest.raises(ConfigError):
        load(write(tmp_path, 'core_url = "https://x"\nallowed_targets = ["10.0.0.0/24"]\n', token="autre"))


def test_lynis_unit_must_be_a_plain_service_name(tmp_path):
    token = tmp_path / "token"
    token.write_text("qagt_x")
    token.chmod(0o600)
    base = f'core_url = "https://c"\ntoken_file = "{token}"\nallowed_targets = ["10.0.0.0/24"]\n'
    ok = tmp_path / "ok.toml"
    ok.write_text(base + 'lynis_unit = "qairos-lynis.service"\n')
    assert load(str(ok)).lynis_unit == "qairos-lynis.service"
    bad = tmp_path / "bad.toml"
    bad.write_text(base + 'lynis_unit = "x; rm -rf /"\n')
    with pytest.raises(ConfigError):
        load(str(bad))
