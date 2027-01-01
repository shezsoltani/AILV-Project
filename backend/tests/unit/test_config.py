import pytest

from app.config import Settings


@pytest.mark.parametrize("name", ["JWT_SECRET_KEY", "SMTP_HOST", "SMTP_USER", "SMTP_PASSWORD", "MAIL_FROM"])
@pytest.mark.parametrize("value", [None, "", " "])
def test_missing_required_variable_is_named(monkeypatch, name, value):
    if value is None:
        monkeypatch.delenv(name, raising=False)
    else:
        monkeypatch.setenv(name, value)

    with pytest.raises(RuntimeError) as error:
        Settings.from_env()

    assert str(error.value) == f"Missing required environment variables: {name}"


def test_all_missing_variables_are_named_without_values(monkeypatch):
    monkeypatch.setenv("SMTP_PASSWORD", "geheimes-passwort")
    monkeypatch.delenv("SMTP_HOST", raising=False)
    monkeypatch.setenv("MAIL_FROM", "")

    with pytest.raises(RuntimeError) as error:
        Settings.from_env()

    assert str(error.value) == "Missing required environment variables: SMTP_HOST, MAIL_FROM"


@pytest.mark.parametrize(("value", "port"), [(None, 587), ("", 587), (" ", 587), ("2525", 2525)])
def test_smtp_port_defaults_to_587(monkeypatch, value, port):
    if value is None:
        monkeypatch.delenv("SMTP_PORT", raising=False)
    else:
        monkeypatch.setenv("SMTP_PORT", value)

    assert Settings.from_env().smtp_port == port


@pytest.mark.parametrize("value", ["abc", "0", "-1", "65536", "58.7"])
def test_invalid_smtp_port_fails_with_a_clear_message(monkeypatch, value):
    monkeypatch.setenv("SMTP_PORT", value)

    with pytest.raises(RuntimeError, match=f"SMTP_PORT must be an integer between 1 and 65535; got '{value}'"):
        Settings.from_env()


@pytest.mark.parametrize(("value", "level"), [(None, "INFO"), ("", "INFO"), ("WARNING", "WARNING"), ("debug", "DEBUG")])
def test_log_level_default_and_override(monkeypatch, value, level):
    if value is None:
        monkeypatch.delenv("LOG_LEVEL", raising=False)
    else:
        monkeypatch.setenv("LOG_LEVEL", value)

    assert Settings.from_env().log_level == level


def test_invalid_log_level_fails_at_startup(monkeypatch):
    monkeypatch.setenv("LOG_LEVEL", "laut")

    with pytest.raises(RuntimeError, match="LOG_LEVEL must be one of DEBUG, INFO, WARNING, ERROR, CRITICAL; got 'laut'"):
        Settings.from_env()
