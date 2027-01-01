import logging

import pytest
from sqlalchemy import event
from sqlalchemy.exc import IntegrityError

from app.db import drop_row_details, engine
from app.models.sql_models import User


def test_app_engine_hides_values_in_errors():
    assert engine.hide_parameters
    assert event.contains(engine, "handle_error", drop_row_details)


def test_failing_row_does_not_reach_the_log(db_connection, db_session, caplog, monkeypatch):
    monkeypatch.setattr(db_connection.engine, "hide_parameters", True)
    event.listen(db_connection.engine, "handle_error", drop_row_details)
    try:
        db_session.add(User(username=None, email="zeile@example.com", password_hash="hash\nmit Umbruch"))
        with pytest.raises(IntegrityError) as error:
            db_session.flush()
    finally:
        event.remove(db_connection.engine, "handle_error", drop_row_details)

    logging.getLogger("test").error("Speichern fehlgeschlagen", exc_info=error.value)

    assert 'null value in column "username"' in caplog.text
    assert "INSERT INTO" in caplog.text
    for value in ("DETAIL", "zeile@example.com", "mit Umbruch"):
        assert value not in caplog.text
