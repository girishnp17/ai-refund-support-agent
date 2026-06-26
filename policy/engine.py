"""Deterministic refund-policy engine.

This is intentionally pure, side-effect-free rule code (no LLM). Given an order +
customer + reason it returns a reproducible verdict with rule-by-rule results, so the
agent can *communicate* a decision but never *invent* one. This is what makes the agent
"hold the line".
"""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field

from config import HUMAN_APPROVAL_THRESHOLD, REFUND_WINDOW_DAYS

APPROVE = "APPROVE"
DENY = "DENY"
ESCALATE = "ESCALATE"


@dataclass
class RuleResult:
    rule_id: int
    name: str
    passed: bool
    detail: str


@dataclass
class Verdict:
    decision: str
    rule_id: int | None
    explanation: str
    rules: list[RuleResult] = field(default_factory=list)

    @property
    def eligible(self) -> bool:
        return self.decision == APPROVE

    def as_dict(self) -> dict:
        return {
            "decision": self.decision,
            "eligible": self.eligible,
            "rule_id": self.rule_id,
            "explanation": self.explanation,
            "rules": [
                {"rule_id": r.rule_id, "name": r.name, "passed": r.passed, "detail": r.detail}
                for r in self.rules
            ],
        }


def _days_since(d: dt.datetime) -> int:
    now = dt.datetime.now(dt.timezone.utc)
    if d.tzinfo is None:
        d = d.replace(tzinfo=dt.timezone.utc)
    return (now - d).days


def evaluate(order: dict, customer: dict, reason: str = "") -> Verdict:
    """Evaluate an order dict (Order.as_dict) + customer dict against the 8 rules."""
    rules: list[RuleResult] = []
    escalate: list[RuleResult] = []
    deny: list[RuleResult] = []

    days = _days_since(dt.datetime.fromisoformat(order["delivery_date"]))

    # Rule 1 — refund window
    within = days <= REFUND_WINDOW_DAYS
    r1 = RuleResult(1, "refund window", within,
                    f"{days} days since delivery (limit {REFUND_WINDOW_DAYS})")
    rules.append(r1)
    if not within:
        deny.append(r1)

    # Rule 2 — item condition (defective escalates, used denies)
    if order["is_defective"]:
        r2 = RuleResult(2, "item condition", False, "reported defective → human review")
        rules.append(r2)
        escalate.append(r2)
    else:
        ok = not order["is_used"]
        r2 = RuleResult(2, "item condition", ok,
                        "unused" if ok else "item used/opened")
        rules.append(r2)
        if not ok:
            deny.append(r2)

    # Rule 3 — digital goods
    digital_block = order["is_digital"] and order["digital_accessed"]
    r3 = RuleResult(3, "digital goods", not digital_block,
                    "digital already accessed" if digital_block else "n/a or not accessed")
    rules.append(r3)
    if digital_block:
        deny.append(r3)

    # Rule 4 — final sale
    r4 = RuleResult(4, "final sale", not order["is_final_sale"],
                    "final-sale item" if order["is_final_sale"] else "not final sale")
    rules.append(r4)
    if order["is_final_sale"]:
        deny.append(r4)

    # Rule 6 — one refund per order
    already = order["status"] == "refunded"
    r6 = RuleResult(6, "one refund per order", not already,
                    "already refunded" if already else "no prior refund")
    rules.append(r6)
    if already:
        deny.append(r6)

    # Rule 7 — high value
    high = order["total"] > HUMAN_APPROVAL_THRESHOLD
    r7 = RuleResult(7, "high value", not high,
                    f"item total ${order['total']:.2f} > ${HUMAN_APPROVAL_THRESHOLD:.0f}"
                    if high else f"item total ${order['total']:.2f} within limit")
    rules.append(r7)
    if high:
        escalate.append(r7)

    # Rule 8 — fraud
    fraud = bool(customer.get("fraud_flagged"))
    r8 = RuleResult(8, "fraud flag", not fraud,
                    "customer fraud-flagged" if fraud else "no fraud flag")
    rules.append(r8)
    if fraud:
        escalate.append(r8)

    rules.sort(key=lambda r: r.rule_id)

    # Precedence: ESCALATE > DENY > APPROVE
    if escalate:
        first = escalate[0]
        return Verdict(ESCALATE, first.rule_id,
                       f"Escalated to a human: {first.detail} (rule {first.rule_id}).", rules)
    if deny:
        first = deny[0]
        return Verdict(DENY, first.rule_id,
                       f"Refund denied: {first.detail} (rule {first.rule_id}).", rules)
    return Verdict(APPROVE, None,
                   "All policy conditions met — refund approved.", rules)
