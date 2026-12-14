from a17_harness.config import Settings
from a17_harness.main import health_info, service_info


def test_root_response_contract() -> None:
    response = service_info(Settings(app_name="Test A17"))

    assert response.model_dump() == {
        "name": "Test A17",
        "version": "0.1.0",
        "message": "A17 Agent Evals API is running.",
    }

def test_health_response_contract() -> None:
    response = health_info(Settings(environment="test"))

    assert response.model_dump() == {"status": "ok", "environment": "test"}
