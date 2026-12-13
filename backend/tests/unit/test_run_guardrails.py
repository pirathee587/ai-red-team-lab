import pytest

from app.services.run_guardrails import GuardrailViolation, RunBudget, validate_local_target


@pytest.mark.parametrize("target", [
    "https://127.0.0.1:8000/api/v1/chat",
    "http://192.0.2.10:8000/api/v1/chat",
    "http://127.0.0.1:9000/api/v1/chat",
    "http://127.0.0.1:8000/other",
])
def test_target_validation_fails_closed(target):
    with pytest.raises(GuardrailViolation):
        validate_local_target(target)


def test_local_target_and_budget_defaults_are_bounded():
    assert validate_local_target("http://127.0.0.1:8000/api/v1/chat")
    budget = RunBudget()
    assert budget.max_requests == 100
    assert budget.max_concurrency == 1


@pytest.mark.anyio
async def test_budget_reservation_is_atomic():
    budget = RunBudget(max_requests=1)
    await budget.reserve()
    with pytest.raises(GuardrailViolation):
        await budget.reserve()
