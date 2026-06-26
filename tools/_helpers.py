"""Small shared DB helpers used by more than one tool (not tools themselves)."""
from __future__ import annotations

from sqlalchemy.orm import Session

from db.models import Order


def get_order(db: Session, customer_id: str, order_id: str) -> Order | None:
    """Return the order iff it exists and belongs to this customer."""
    order = db.get(Order, order_id)
    if order is None or order.customer_id != customer_id:
        return None
    return order


def order_brief(orders: list[Order]) -> list[dict]:
    """Compact list of a customer's orders for the agent's system prompt."""
    return [
        {"id": o.id, "item": o.item, "total": o.total, "status": o.status}
        for o in orders
    ]
