import pytest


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
