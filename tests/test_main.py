import sys
import types

import pytest

import ticktick_tui.__main__ as cli
from ticktick_tui import auth
from ticktick_tui.api import APIError
from ticktick_tui.auth import get_token


def test_empty_view_suffixes_and_empty_timezone_rejected():
    for argv in (["--view", "project:", "--demo"], ["--view", "tag:", "--demo"],
                 ["--view", "project:  ", "--demo"], ["--timezone", "", "--demo"]):
        with pytest.raises(SystemExit) as err:
            cli.main(argv)
        assert err.value.code == 2


def test_interval_not_validated_for_check(monkeypatch, capsys):
    async def fake_probe(token):
        return 3

    monkeypatch.setattr(cli, "probe", fake_probe)
    monkeypatch.setattr(cli, "get_token", lambda: "token")
    # Would exit 2 before the fix although --interval is unused by check.
    assert cli.main(["--interval", "1", "check"]) == 0
    assert "3 listas" in capsys.readouterr().out


def test_check_with_invalid_token_is_clean_error(monkeypatch, capsys):
    monkeypatch.setattr(cli, "get_token", lambda: "tokén")
    assert cli.main(["check"]) == 1
    out = capsys.readouterr()
    assert "Token no válido" in out.err
    assert "Traceback" not in (out.out + out.err)


def _interactive_stdin(monkeypatch):
    monkeypatch.setattr(sys, "stdin", types.SimpleNamespace(isatty=lambda: True))


def test_login_success_probes_then_saves(monkeypatch, capsys):
    saved = {}

    async def fake_probe(token):
        return 2

    _interactive_stdin(monkeypatch)
    monkeypatch.setattr(cli, "getpass", lambda prompt="": "tok123")
    monkeypatch.setattr(cli, "probe", fake_probe)
    monkeypatch.setattr(cli, "save_token", lambda token: saved.update(token=token))
    assert cli.main(["login"]) == 0
    assert saved == {"token": "tok123"}
    assert "Token guardado" in capsys.readouterr().out


def test_login_probe_failure_does_not_save(monkeypatch, capsys):
    saved = []

    async def failing_probe(token):
        raise APIError("TickTick rechazó el acceso.")

    _interactive_stdin(monkeypatch)
    monkeypatch.setattr(cli, "getpass", lambda prompt="": "bad")
    monkeypatch.setattr(cli, "probe", failing_probe)
    monkeypatch.setattr(cli, "save_token", lambda token: saved.append(token))
    assert cli.main(["login"]) == 1
    assert saved == []
    assert "rechazó" in capsys.readouterr().err


def test_login_save_failure_is_reported_as_save_failure(monkeypatch, capsys):
    async def fake_probe(token):
        return 0

    def failing_save(token):
        raise RuntimeError("no vault")

    _interactive_stdin(monkeypatch)
    monkeypatch.setattr(cli, "getpass", lambda prompt="": "tok")
    monkeypatch.setattr(cli, "probe", fake_probe)
    monkeypatch.setattr(cli, "save_token", failing_save)
    assert cli.main(["login"]) == 1
    out = capsys.readouterr()
    assert "No se pudo guardar el token" in out.err
    assert "Token guardado" not in out.out


def test_save_token_requires_exact_native_backend_module(monkeypatch):
    calls = []

    def fake_backend(module):
        cls = type("FakeBackend", (), {
            "__module__": module,
            "set_password": lambda self, service, account, token: calls.append(token),
        })
        return cls()

    monkeypatch.setattr(auth.keyring, "get_keyring",
                        lambda: fake_backend("keyring.backends.SecretServiceEvil"))
    with pytest.raises(RuntimeError):
        auth.save_token("tok")
    assert calls == []

    monkeypatch.setattr(auth.keyring, "get_keyring",
                        lambda: fake_backend("keyring.backends.SecretService"))
    auth.save_token("tok")
    assert calls == ["tok"]


def test_keyring_token_is_stripped(monkeypatch):
    monkeypatch.delenv("TICKTICK_API_TOKEN", raising=False)
    monkeypatch.setattr("keyring.get_password", lambda service, account: "  abc123\n")
    assert get_token() == "abc123"
