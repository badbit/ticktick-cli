import pytest

import ticktick_tui.__main__ as cli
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


def test_keyring_token_is_stripped(monkeypatch):
    monkeypatch.delenv("TICKTICK_API_TOKEN", raising=False)
    monkeypatch.setattr("keyring.get_password", lambda service, account: "  abc123\n")
    assert get_token() == "abc123"
