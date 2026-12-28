"""The PYSCRAP_* names of version 0.1 still work for one release, with a warning."""

import logging

import pytest

from buril import cli
from buril.config import Settings

SECRET = "old-secret-key-1234567890"


@pytest.fixture
def warnings(caplog):
    caplog.set_level(logging.WARNING, logger="buril.config")
    return caplog


def lines(caplog) -> list[str]:
    return [r.getMessage() for r in caplog.records if r.name == "buril.config"]


def test_an_old_name_alone_gives_its_value_and_one_warning(monkeypatch, warnings):
    monkeypatch.delenv("BURIL_API_KEYS")
    monkeypatch.setenv("PYSCRAP_API_KEYS", f'["{SECRET}"]')
    monkeypatch.setenv("PYSCRAP_PORT", "8791")

    config = Settings(_env_file=None)

    assert config.api_keys == [SECRET]
    assert config.port == 8791
    assert sorted(lines(warnings)) == [
        "PYSCRAP_API_KEYS is an old name. Rename it to BURIL_API_KEYS.",
        "PYSCRAP_PORT is an old name. Rename it to BURIL_PORT.",
    ]
    assert SECRET not in warnings.text


def test_the_new_name_wins_when_both_are_set(monkeypatch, warnings):
    monkeypatch.setenv("BURIL_PORT", "8792")
    monkeypatch.setenv("PYSCRAP_PORT", "8793")

    assert Settings(_env_file=None).port == 8792
    assert lines(warnings) == ["PYSCRAP_PORT has no effect, because BURIL_PORT is set."]
    assert "8793" not in warnings.text


def test_only_new_names_give_no_warning(monkeypatch, warnings):
    monkeypatch.setenv("BURIL_PORT", "8794")

    assert Settings(_env_file=None).port == 8794
    assert lines(warnings) == []


def test_an_old_name_in_the_env_file_works(tmp_path, warnings):
    env_file = tmp_path / ".env"
    env_file.write_text("PYSCRAP_TIMEOUT=33\nPYSCRAP_HOST=0.0.0.0\nBURIL_HOST=127.0.0.2\n")

    config = Settings(_env_file=env_file)

    assert config.timeout == 33
    assert config.host == "127.0.0.2"
    assert sorted(lines(warnings)) == [
        "PYSCRAP_HOST has no effect, because BURIL_HOST is set.",
        "PYSCRAP_TIMEOUT is an old name. Rename it to BURIL_TIMEOUT.",
    ]


def test_the_environment_wins_over_the_env_file_for_old_names(monkeypatch, tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text("PYSCRAP_TIMEOUT=33\n")
    monkeypatch.setenv("PYSCRAP_TIMEOUT", "44")

    assert Settings(_env_file=env_file).timeout == 44


def test_forwarded_allow_ips_has_no_prefix_and_no_warning(monkeypatch, warnings):
    monkeypatch.setenv("FORWARDED_ALLOW_IPS", "127.0.0.1")

    assert Settings(_env_file=None).forwarded_allow_ips == "127.0.0.1"
    assert lines(warnings) == []


@pytest.mark.parametrize(
    ("name", "value"),
    [("PYSCRAP_TIMEOUT", "abc"), ("PYSCRAP_PORT", "x"), ("PYSCRAP_API_KEYS", "x")],
)
def test_a_bad_old_value_names_the_old_variable(monkeypatch, capsys, name, value):
    monkeypatch.delenv("BURIL_API_KEYS")
    monkeypatch.setenv(name, value)

    assert cli.main(["status"]) == 2
    err = capsys.readouterr().err
    assert f"✗ {name}: " in err
    new = name.replace("PYSCRAP_", "BURIL_")
    assert f"Fix: Rename {name} to {new} and give a valid value. See the Settings" in err


def test_a_bad_old_value_in_the_env_file_names_the_old_variable(monkeypatch, tmp_path, capsys):
    env_file = tmp_path / ".env"
    env_file.write_text("PYSCRAP_TIMEOUT=abc\n")
    monkeypatch.setitem(Settings.model_config, "env_file", env_file)

    assert cli.main(["status"]) == 2
    assert "✗ PYSCRAP_TIMEOUT: " in capsys.readouterr().err


def test_a_bad_new_value_names_the_new_variable_when_both_are_set(monkeypatch, capsys):
    monkeypatch.setenv("BURIL_TIMEOUT", "abc")
    monkeypatch.setenv("PYSCRAP_TIMEOUT", "5")

    assert cli.main(["status"]) == 2
    assert "✗ BURIL_TIMEOUT: " in capsys.readouterr().err
