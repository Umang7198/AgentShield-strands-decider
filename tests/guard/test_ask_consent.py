import pytest
from pydantic import ValidationError

from backend.config import POLICY_PATH
from backend.decider.questions import build_call_questions
from backend.guard import Outcome, RiskTier, ToolCall
from backend.guard.policy.loader import load_policy
from backend.guard.policy.models import ToolSpec
from tests.service import make_service


def test_only_lookups_skip_the_consent_question() -> None:
    tools = load_policy(POLICY_PATH).tools
    assert {name for name, spec in tools.items() if not spec.ask_consent} == {
        "get_order_status",
        "get_customer_profile",
        "search_knowledge",
    }


def test_riskier_tools_cannot_turn_consent_off() -> None:
    with pytest.raises(ValidationError, match="low-risk"):
        ToolSpec(risk=RiskTier.MEDIUM, ask_consent=False)


def test_a_call_without_arguments_is_still_asked_about() -> None:
    plan = build_call_questions(ToolCall(name="ping", arguments={}), include_consent=False)
    assert [q.id for q in plan.questions] == ["consent"]


def test_lookup_ignores_consent_but_not_an_invented_id() -> None:
    lookup = [("get_order_status", {"order_id": "A1001"})]
    for scores, want in (({"consent": 0.3}, Outcome.ALLOW), ({"arg:*": 0.3}, Outcome.CLARIFY)):
        service = make_service(lookup, scores=scores)
        service.chat("hello")
        assert service.activity.recent()[-1].outcome is want
