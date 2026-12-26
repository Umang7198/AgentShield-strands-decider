"""Some models write their private reasoning into the reply as ``<reasoning>`` tags. Remove it."""

from __future__ import annotations

import re

from strands.hooks.events import AfterModelCallEvent

_REASONING = re.compile(r"<reasoning>.*?(?:</reasoning>|\Z)\s*", re.DOTALL)
NO_REPLY = "Sorry, I could not finish that answer. Could you ask again?"


def strip_reasoning(text: str) -> str:
    return _REASONING.sub("", text)


def drop_reasoning(event: AfterModelCallEvent) -> None:
    """Runs before the reply is stored, so the customer, guard and next turn never see it."""
    if event.stop_response is None:
        return
    content = event.stop_response.message["content"]
    if not any("<reasoning>" in block.get("text", "") for block in content):
        return
    for block in content:
        if "text" in block:
            block["text"] = strip_reasoning(block["text"])
    content[:] = [b for b in content if "text" not in b or b["text"].strip()]
    if not content:
        content.append({"text": NO_REPLY})
