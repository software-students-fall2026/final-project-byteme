"""Readiness checks use the database without exposing failure details."""

from unittest.mock import Mock

import pytest
from pymongo.errors import ConnectionFailure, ExecutionTimeout, OperationFailure


def test_ready_when_database_responds(client, fake_recipes, monkeypatch):
    """A successful database ping makes the API ready."""
    command = Mock(return_value={"ok": 1})
    monkeypatch.setattr(fake_recipes.database, "command", command)

    response = client.get("/ready")

    assert response.status_code == 200
    assert response.json() == {"status": "ready"}
    command.assert_called_once_with("ping")


@pytest.mark.parametrize(
    "error_type", [ConnectionFailure, ExecutionTimeout, OperationFailure]
)
def test_database_failure_is_private(client, fake_recipes, monkeypatch, error_type):
    """Connection, timeout and permission failures return a generic 503."""
    command = Mock(side_effect=error_type("private database details"))
    monkeypatch.setattr(fake_recipes.database, "command", command)

    response = client.get("/ready")

    assert response.status_code == 503
    assert response.json() == {"detail": "Database unavailable"}
    assert "private" not in response.text
    assert client.get("/health").json() == {"status": "ok"}
