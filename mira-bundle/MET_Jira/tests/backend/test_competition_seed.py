import os

import pytest


def test_configure_keeps_loopback_no_proxy(monkeypatch, tmp_path):
    from scripts.demo.seed_competition_sandbox import _configure

    monkeypatch.setattr(os, "environ", dict(os.environ))
    monkeypatch.setenv("HTTP_PROXY", "http://127.0.0.1:7897")
    monkeypatch.setenv("HTTPS_PROXY", "http://127.0.0.1:7897")
    monkeypatch.setenv("NO_PROXY", "intranet.local")

    _configure(tmp_path, "http://127.0.0.1:18787", "synthetic-token", "synthetic-pass")

    assert "HTTP_PROXY" not in os.environ
    assert "HTTPS_PROXY" not in os.environ
    for key in ("NO_PROXY", "no_proxy"):
        hosts = {item.strip() for item in os.environ[key].split(",")}
        assert {"127.0.0.1", "localhost"} <= hosts


def test_seed_only_accepts_explicit_loopback_mock_origin():
    from scripts.demo.seed_competition_sandbox import mock_origin

    assert mock_origin("http://127.0.0.1:18787") == "http://127.0.0.1:18787"
    for url in (
        "http://127.0.0.1.evil.test:18787",
        "http://localhost:18787",
        "http://127.0.0.1:18787@evil.test",
        "http://127.0.0.1:18787/api",
    ):
        with pytest.raises(ValueError):
            mock_origin(url)
