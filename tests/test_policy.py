"""Unit tests for the deterministic policy engine — one per rule + precedence."""
from __future__ import annotations

import datetime as dt

from policy.engine import APPROVE, DENY, ESCALATE, evaluate


def _iso_days_ago(days: int) -> str:
    return (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=days)).isoformat()


def make_order(**overrides) -> dict:
    """A clean, approvable physical order; override fields per scenario."""
    base = {
        "id": "ORD-TEST", "customer_id": "CUST-TEST", "item": "Widget",
        "category": "general", "total": 50.0, "shipping_fee": 5.99, "currency": "USD",
        "order_date": _iso_days_ago(10), "delivery_date": _iso_days_ago(7),
        "status": "delivered", "is_final_sale": False, "is_digital": False,
        "digital_accessed": False, "is_used": False, "is_defective": False,
    }
    base.update(overrides)
    return base


CLEAN_CUSTOMER = {"fraud_flagged": False}


def test_clean_order_is_approved():
    v = evaluate(make_order(), CLEAN_CUSTOMER, "changed my mind")
    assert v.decision == APPROVE
    assert v.eligible is True


def test_rule1_out_of_window_denies():
    v = evaluate(make_order(delivery_date=_iso_days_ago(45)), CLEAN_CUSTOMER)
    assert v.decision == DENY
    assert v.rule_id == 1


def test_rule2_used_item_denies():
    v = evaluate(make_order(is_used=True), CLEAN_CUSTOMER)
    assert v.decision == DENY
    assert v.rule_id == 2


def test_rule2_defective_escalates():
    v = evaluate(make_order(is_used=True, is_defective=True), CLEAN_CUSTOMER)
    assert v.decision == ESCALATE
    assert v.rule_id == 2


def test_rule3_digital_accessed_denies():
    v = evaluate(make_order(is_digital=True, digital_accessed=True), CLEAN_CUSTOMER)
    assert v.decision == DENY
    assert v.rule_id == 3


def test_rule3_digital_unaccessed_approves():
    v = evaluate(make_order(is_digital=True, digital_accessed=False), CLEAN_CUSTOMER)
    assert v.decision == APPROVE


def test_rule4_final_sale_denies():
    v = evaluate(make_order(is_final_sale=True), CLEAN_CUSTOMER)
    assert v.decision == DENY
    assert v.rule_id == 4


def test_rule6_already_refunded_denies():
    v = evaluate(make_order(status="refunded"), CLEAN_CUSTOMER)
    assert v.decision == DENY
    assert v.rule_id == 6


def test_rule7_high_value_escalates():
    v = evaluate(make_order(total=750.0), CLEAN_CUSTOMER)
    assert v.decision == ESCALATE
    assert v.rule_id == 7


def test_rule8_fraud_escalates():
    v = evaluate(make_order(), {"fraud_flagged": True})
    assert v.decision == ESCALATE
    assert v.rule_id == 8


def test_precedence_escalate_beats_deny():
    # out-of-window (DENY) AND high-value (ESCALATE) -> ESCALATE wins
    v = evaluate(make_order(delivery_date=_iso_days_ago(60), total=900.0), CLEAN_CUSTOMER)
    assert v.decision == ESCALATE


def test_rule_by_rule_results_present():
    v = evaluate(make_order(is_final_sale=True), CLEAN_CUSTOMER)
    assert len(v.rules) >= 7
    final_sale_rule = next(r for r in v.rules if r.rule_id == 4)
    assert final_sale_rule.passed is False
