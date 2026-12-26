"""Wire ShopHelp tools, the ShopHelp policy and the Strands handler into one agent."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

from strands import Agent
from strands.hooks.events import AfterModelCallEvent

from backend.agent.guard_hook import AgentShieldHandler, ExecutedListener, LiveFacts
from backend.agent.prompt import SYSTEM_PROMPT
from backend.agent.reasoning import drop_reasoning
from backend.agent.tools import bind_tools
from backend.approvals.desk import ApprovalDesk
from backend.audit.store import AuditSink
from backend.config import POLICY_PATH
from backend.decider.checker import DeciderChecker
from backend.guard.decision import ToolCall
from backend.guard.pipeline import Shield, Verdict
from backend.guard.policy.engine import PolicyEngine
from backend.guard.policy.facts import FactMap
from backend.guard.policy.loader import load_policy
from backend.guard.policy.session import SessionState
from backend.guard.thresholds import load_thresholds
from backend.rag import KnowledgeSearch, RagAnswer, VectorIndex
from backend.shop.catalogue import DEMO_TODAY
from backend.shop.memory_store import MemoryShopStore, ShopError, ShopStore

SHOP_FACTS = FactMap(
    {
        "get_order_status": {
            "total": "order_total",
            "refundable_remaining": "refundable_remaining",
            "status": "order_status",
            "within_return_window": "within_return_window",
        },
        "get_customer_profile": {"email": "customer_email"},
        "cancel_order": {"status": "order_status"},
        "update_shipping_address": {"status": "order_status"},
        "issue_refund": {"refundable_remaining": "refundable_remaining"},
    },
    scope_field="order_id",
)


def live_order_facts(store: ShopStore, session: SessionState) -> LiveFacts:
    """Read the order's real status before judging a call about it.

    Rules such as "address changes after shipping need a supervisor" must also hold when Maya
    skipped the lookup. The refundable amount is left out on purpose: a refund stays blocked
    until the order has been looked up in the conversation.
    """

    def load(call: ToolCall) -> None:
        order_id = call.arguments.get("order_id")
        if not isinstance(order_id, str):
            return
        try:
            order = store.get_order(order_id)
        except ShopError:
            return  # the tool will report the unknown id
        scope = ("order_id", order_id)
        session.set_fact("order_status", order["status"], scope=scope)
        session.set_fact("within_return_window", order["within_return_window"], scope=scope)

    return load


@dataclass
class SupportAgent:
    agent: Agent
    handler: AgentShieldHandler
    store: ShopStore
    shield: Shield
    approvals: ApprovalDesk | None = None


def build_agent(
    model: Any,
    checker: DeciderChecker,
    *,
    session: SessionState | None = None,
    store: ShopStore | None = None,
    sinks: Sequence[AuditSink] = (),
    on_verdict: Callable[[Verdict], None] | None = None,
    index: VectorIndex | None = None,
    on_executed: ExecutedListener | None = None,
    on_rag: Callable[[RagAnswer], None] | None = None,
    approvals: ApprovalDesk | None = None,
) -> SupportAgent:
    """A gated ShopHelp agent. ``model`` is any Strands model (live or scripted)."""
    store = store or MemoryShopStore.seed()
    session = session or SessionState("shophelp")
    shield = Shield(
        PolicyEngine(load_policy(POLICY_PATH)),
        checker,
        agent_id="shophelp",
        sinks=sinks,
        thresholds=load_thresholds(),
    )
    handler = AgentShieldHandler(
        shield,
        session,
        on_verdict=on_verdict,
        facts=SHOP_FACTS,
        approvals=approvals,
        live_facts=live_order_facts(store, session),
        on_executed=on_executed,
    )
    knowledge = KnowledgeSearch(index, checker, on_answer=on_rag) if index is not None else None
    agent = Agent(
        name="Maya",
        model=model,
        tools=bind_tools(store, rag=knowledge),
        interventions=[handler],
        system_prompt=SYSTEM_PROMPT.format(today=f"{DEMO_TODAY:%d %B %Y}"),
        callback_handler=None,
    )
    agent.add_hook(drop_reasoning, AfterModelCallEvent)
    if approvals is not None:
        approvals.register_agent(session.session_id, agent)
    return SupportAgent(
        agent=agent, handler=handler, store=store, shield=shield, approvals=approvals
    )
