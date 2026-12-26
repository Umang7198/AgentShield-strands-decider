"""Copy fields from a successful tool result into the conversation's facts.

Without this a refund is always blocked: the rule compares the amount with
``$ctx.refundable_remaining``, which is unknown until the order has been looked up.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from backend.guard.policy.session import SessionState


class FactMap:
    """Tool name -> {result field: fact name}.

    ``scope_field`` names the result field that says which record the facts are about.
    """

    def __init__(
        self, mapping: Mapping[str, Mapping[str, str]], *, scope_field: str | None = None
    ) -> None:
        self._mapping = {tool: dict(fields) for tool, fields in mapping.items()}
        self._scope_field = scope_field

    def apply(self, tool_name: str, payload: Mapping[str, Any], session: SessionState) -> None:
        record_id = payload.get(self._scope_field) if self._scope_field else None
        scope = (self._scope_field, record_id) if self._scope_field and record_id else None
        for source, fact in self._mapping.get(tool_name, {}).items():
            if payload.get(source) is not None:
                session.set_fact(fact, payload[source], scope=scope)
