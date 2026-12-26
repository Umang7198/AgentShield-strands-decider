"""What one conversation knows so far. This feeds the policy rules."""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping
from typing import Any

from backend.guard.policy.models import PolicyContext

Scope = tuple[str, str]
"""Which record a fact is about, e.g. ``("order_id", "A1001")``."""


class SessionState:
    """Facts and tool counts for one conversation. The policy engine itself keeps nothing.

    Facts can belong to one record. A rule about order A1001 must never be checked against the
    status of A3003 just because A3003 was looked up more recently, so :meth:`context` only
    returns facts about the records named in the call being judged (plus facts with no scope).
    """

    def __init__(self, session_id: str, facts: Mapping[str, Any] | None = None) -> None:
        self.session_id = session_id
        self._facts: dict[str, Any] = dict(facts or {})
        self._scoped: dict[Scope, dict[str, Any]] = {}
        self._calls: Counter[str] = Counter()

    def set_fact(self, key: str, value: Any, *, scope: Scope | None = None) -> None:
        target = self._facts if scope is None else self._scoped.setdefault(_normal(scope), {})
        target[key] = value

    def record_call(self, tool_name: str) -> None:
        """Count a call that really ran. Blocked calls do not use up a quota."""
        self._calls[tool_name] += 1

    def context(self, arguments: Mapping[str, Any] | None = None) -> PolicyContext:
        """A snapshot for judging one call with these ``arguments``."""
        facts = dict(self._facts)
        for name, value in (arguments or {}).items():
            if isinstance(value, str):
                facts.update(self._scoped.get(_normal((name, value)), {}))
        return PolicyContext(facts=facts, prior_calls=dict(self._calls))


def _normal(scope: Scope) -> Scope:
    return scope[0], scope[1].strip().casefold()
