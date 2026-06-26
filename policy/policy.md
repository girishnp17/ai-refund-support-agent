# Refund Policy (v1)

This is the single source of truth the agent enforces. The agent **may not** approve a
refund unless every applicable APPROVE condition below is satisfied. Eligibility is decided
by deterministic rule code (`policy/engine.py`), not by the language model.

## Rules

1. **Refund window.** Refunds are accepted within **30 days of the delivery date**.
   After 30 days → **DENY**.
2. **Item condition.** Physical items must be **unused / unopened**. Used or opened → **DENY**.
   Exception: an item reported **defective** → **ESCALATE** (human review).
3. **Digital goods.** Digital items are **non-refundable once accessed**. Accessed → **DENY**.
   Unaccessed digital goods follow the standard window.
4. **Final sale.** Items marked **final-sale / clearance** are non-refundable → **DENY**.
5. **Amount.** A refund must be **≤ the item total**; **shipping fees are non-refundable**
   and excluded from the refundable amount.
6. **One refund per order.** An order already refunded → **DENY**.
7. **High value.** Refunds for an item total **over $500** require human approval → **ESCALATE**.
8. **Fraud.** Customers flagged for fraud are never auto-approved → **ESCALATE**.

## Decision precedence

When multiple rules apply:

- **ESCALATE** conditions (fraud, > $500, defective) take priority over DENY.
- If no ESCALATE applies, any failing DENY rule results in **DENY**.
- An order is **APPROVED** only if it passes **all** applicable APPROVE conditions.
