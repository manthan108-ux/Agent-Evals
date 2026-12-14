from a17_harness.config import Settings


def test_settings_have_safe_local_defaults() -> None:
    settings = Settings()

    assert settings.environment == "development"
    assert settings.database_url == "sqlite:///./data/a17.db"
    assert settings.llm_provider == "none"


def test_settings_can_be_overridden_by_prefixed_environment(monkeypatch) -> None:
    monkeypatch.setenv("A17_ENVIRONMENT", "test")
    monkeypatch.setenv("A17_LOG_LEVEL", "DEBUG")

    settings = Settings()

    assert settings.environment == "test"
    assert settings.log_level == "DEBUG"
