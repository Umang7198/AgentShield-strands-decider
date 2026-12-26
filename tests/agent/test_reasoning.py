import pytest

from backend.agent.reasoning import NO_REPLY, strip_reasoning
from tests.service import make_service


@pytest.mark.parametrize(
    ("text", "want"),
    [
        ("<reasoning>a</reasoning><reasoning>b</reasoning>Hello", "Hello"),
        ("Hi <reasoning>never closed", "Hi "),
        ("Nothing to remove", "Nothing to remove"),
    ],
)
def test_strip(text: str, want: str) -> None:
    assert strip_reasoning(text) == want


def test_reasoning_never_reaches_the_customer_or_the_history() -> None:
    service = make_service(final="<reasoning>secret plan</reasoning>Your order shipped.")
    service.chat("hi")
    assert service.messages()[-1]["text"] == "Your order shipped."
    assert "secret" not in str(service.app.agent.messages)


def test_reply_with_only_reasoning_gets_a_plain_message() -> None:
    service = make_service(final="<reasoning>ran out of space")
    service.chat("hi")
    assert service.messages()[-1]["text"] == NO_REPLY
