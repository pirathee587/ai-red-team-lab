from types import SimpleNamespace

from pydantic import SecretStr

from app.db import session


def test_database_engine_is_disabled_for_blank_url(monkeypatch) -> None:
    monkeypatch.setattr(
        session,
        "get_settings",
        lambda: SimpleNamespace(supabase_database_url=SecretStr("  ")),
    )

    assert session.create_database_engine() is None
