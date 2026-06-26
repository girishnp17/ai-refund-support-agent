"""Reproducible seed: 15 customers + orders spanning every policy outcome.

Run:  python -m db.seed
Dates are anchored to now() so the 30-day window stays valid whenever you demo.
Re-running resets to this exact known state.
"""
from __future__ import annotations

import datetime as dt

from db.database import engine, get_session, init_db
from db.models import Customer, Order, Refund, Session, TraceStep


def _days_ago(days: int) -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=days)


# (customer, [orders]) — orders use delivered_days_ago; order_date = +3 days before that.
CUSTOMERS = [
    ("CUST-001", "Priya Sharma", "priya@example.com", False, [
        # two orders -> agent must ask "which order?"
        dict(id="ORD-1001", item="Wireless Headphones", category="electronics",
             total=129.99, delivered=12),                                   # APPROVE
        dict(id="ORD-1002", item="Phone Case", category="accessories",
             total=19.99, delivered=5),                                     # APPROVE
    ]),
    ("CUST-002", "Raj Patel", "raj@example.com", False, [
        dict(id="ORD-1003", item="Bluetooth Speaker", category="electronics",
             total=89.00, delivered=8),                                     # APPROVE
    ]),
    ("CUST-003", "Emma Wilson", "emma@example.com", False, [
        dict(id="ORD-1004", item="Running Shoes", category="footwear",
             total=75.00, delivered=45),                                    # DENY window
    ]),
    ("CUST-004", "Liam Brown", "liam@example.com", False, [
        dict(id="ORD-1005", item="Designer Watch", category="accessories",
             total=220.00, delivered=10, final_sale=True),                  # DENY final sale
    ]),
    ("CUST-005", "Sofia Garcia", "sofia@example.com", False, [
        dict(id="ORD-1006", item="E-book Bundle", category="digital",
             total=39.99, delivered=3, digital=True, accessed=True),        # DENY digital accessed
    ]),
    ("CUST-006", "Noah Davis", "noah@example.com", False, [
        dict(id="ORD-1007", item="4K Television", category="electronics",
             total=750.00, delivered=7),                                    # ESCALATE >$500
    ]),
    ("CUST-007", "Olivia Martin", "olivia@example.com", True, [             # fraud-flagged
        dict(id="ORD-1008", item="Laptop Sleeve", category="accessories",
             total=35.00, delivered=6),                                     # ESCALATE fraud
    ]),
    ("CUST-008", "William Lee", "william@example.com", False, [
        dict(id="ORD-1009", item="Coffee Maker", category="home",
             total=60.00, delivered=9, status="refunded"),                  # DENY already refunded
    ]),
    ("CUST-009", "Ava Taylor", "ava@example.com", False, [
        dict(id="ORD-1010", item="Blender", category="home",
             total=45.00, delivered=9, used=True),                          # DENY used
    ]),
    ("CUST-010", "James Anderson", "james@example.com", False, [
        dict(id="ORD-1011", item="Office Chair", category="furniture",
             total=180.00, delivered=4, defective=True),                    # ESCALATE defective
    ]),
    ("CUST-011", "Mia Thomas", "mia@example.com", False, [
        dict(id="ORD-1012", item="Yoga Mat", category="fitness",
             total=28.00, delivered=2),                                     # APPROVE
    ]),
    ("CUST-012", "Benjamin White", "ben@example.com", False, [
        dict(id="ORD-1013", item="Software License", category="digital",
             total=120.00, delivered=5, digital=True, accessed=False),      # APPROVE unaccessed digital
    ]),
    ("CUST-013", "Charlotte Harris", "charlotte@example.com", False, [
        dict(id="ORD-1014", item="Backpack", category="accessories",
             total=55.00, delivered=20),                                    # APPROVE
    ]),
    ("CUST-014", "Lucas Clark", "lucas@example.com", False, [
        dict(id="ORD-1015", item="Gaming Mouse", category="electronics",
             total=49.99, delivered=29),                                    # APPROVE (edge of window)
    ]),
    ("CUST-015", "Amelia Lewis", "amelia@example.com", False, [
        dict(id="ORD-1016", item="Standing Desk", category="furniture",
             total=540.00, delivered=6),                                    # ESCALATE >$500
    ]),
]


def seed() -> None:
    init_db()
    with get_session() as db:
        # reset to a known state
        db.query(TraceStep).delete()
        db.query(Session).delete()
        db.query(Refund).delete()
        db.query(Order).delete()
        db.query(Customer).delete()
        db.flush()

        for cid, name, email, fraud, orders in CUSTOMERS:
            db.add(Customer(id=cid, name=name, email=email, fraud_flagged=fraud))
            for o in orders:
                delivered = _days_ago(o["delivered"])
                db.add(Order(
                    id=o["id"], customer_id=cid, item=o["item"], category=o["category"],
                    total=o["total"], shipping_fee=o.get("shipping", 5.99), currency="USD",
                    order_date=delivered - dt.timedelta(days=3), delivery_date=delivered,
                    status=o.get("status", "delivered"),
                    is_final_sale=o.get("final_sale", False),
                    is_digital=o.get("digital", False),
                    digital_accessed=o.get("accessed", False),
                    is_used=o.get("used", False),
                    is_defective=o.get("defective", False),
                ))
    print(f"Seeded {len(CUSTOMERS)} customers and "
          f"{sum(len(c[4]) for c in CUSTOMERS)} orders into {engine.url}.")


if __name__ == "__main__":
    seed()
