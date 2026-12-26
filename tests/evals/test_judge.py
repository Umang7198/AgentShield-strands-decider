import json

import httpx
import pytest

from backend.decider.client import NoulQuestion
from evals.guard.judge import LlmJudgeClient, estimate_usd, load_prices


def test_load_prices_and_estimate() -> None:
    prices = load_prices()
    assert prices["input_per_1m"] > 0
    usd = estimate_usd(1_000_000, 1_000_000, prices)
    assert usd == pytest.approx(prices["input_per_1m"] + prices["output_per_1m"])


async def test_llm_judge_client_parses_chat_completions() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode())
        assert body["model"] == "mock-judge"
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": '{"consent": 0.73, "arg:order_id": 0.91}'}}],
                "usage": {"prompt_tokens": 12, "completion_tokens": 4},
            },
        )

    client = LlmJudgeClient(
        api_key="sk-test",
        base_url="http://judge.test/v1",
        model="mock-judge",
        transport=httpx.MockTransport(handler),
    )
    response = await client.ask(
        "user: refund A1001",
        {
            "consent": NoulQuestion(instructions="Did the user agree?"),
            "arg:order_id": NoulQuestion(instructions="Did the user state A1001?"),
        },
    )
    assert response.answers["consent"] == pytest.approx(0.73)
    assert response.answers["arg:order_id"] == pytest.approx(0.91)
    assert client.input_tokens == 12
    assert client.output_tokens == 4
    assert client.calls == 1
