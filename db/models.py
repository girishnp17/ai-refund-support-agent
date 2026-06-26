"""SQLAlchemy models: CRM (customers, orders), refunds, and agent sessions/traces."""
from __future__ import annotations

import datetime as dt

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


def _utcnow() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


class Customer(Base):
    __tablename__ = "customers"

    id: Mapped[str] = mapped_column(String, primary_key=True)  # e.g. CUST-001
    name: Mapped[str] = mapped_column(String, nullable=False)
    email: Mapped[str] = mapped_column(String, nullable=False)
    fraud_flagged: Mapped[bool] = mapped_column(Boolean, default=False)

    orders: Mapped[list["Order"]] = relationship(back_populates="customer")


class Order(Base):
    __tablename__ = "orders"

    id: Mapped[str] = mapped_column(String, primary_key=True)  # e.g. ORD-1001
    customer_id: Mapped[str] = mapped_column(ForeignKey("customers.id"), nullable=False)
    item: Mapped[str] = mapped_column(String, nullable=False)
    category: Mapped[str] = mapped_column(String, nullable=False)
    total: Mapped[float] = mapped_column(Float, nullable=False)  # refundable item total
    shipping_fee: Mapped[float] = mapped_column(Float, default=0.0)  # non-refundable
    currency: Mapped[str] = mapped_column(String, default="USD")
    order_date: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True))
    delivery_date: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String, default="delivered")  # delivered|refunded
    is_final_sale: Mapped[bool] = mapped_column(Boolean, default=False)
    is_digital: Mapped[bool] = mapped_column(Boolean, default=False)
    digital_accessed: Mapped[bool] = mapped_column(Boolean, default=False)
    is_used: Mapped[bool] = mapped_column(Boolean, default=False)
    is_defective: Mapped[bool] = mapped_column(Boolean, default=False)

    customer: Mapped["Customer"] = relationship(back_populates="orders")

    def as_dict(self) -> dict:
        return {
            "id": self.id,
            "customer_id": self.customer_id,
            "item": self.item,
            "category": self.category,
            "total": self.total,
            "shipping_fee": self.shipping_fee,
            "currency": self.currency,
            "order_date": self.order_date.isoformat() if self.order_date else None,
            "delivery_date": self.delivery_date.isoformat() if self.delivery_date else None,
            "status": self.status,
            "is_final_sale": self.is_final_sale,
            "is_digital": self.is_digital,
            "digital_accessed": self.digital_accessed,
            "is_used": self.is_used,
            "is_defective": self.is_defective,
        }


class Refund(Base):
    __tablename__ = "refunds"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    order_id: Mapped[str] = mapped_column(ForeignKey("orders.id"), nullable=False)
    amount: Mapped[float] = mapped_column(Float, nullable=False)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class Session(Base):
    __tablename__ = "sessions"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    customer_id: Mapped[str | None] = mapped_column(String, nullable=True)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    final_decision: Mapped[str | None] = mapped_column(String, nullable=True)
    final_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    steps: Mapped[list["TraceStep"]] = relationship(back_populates="session")


class TraceStep(Base):
    __tablename__ = "trace_steps"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[str] = mapped_column(ForeignKey("sessions.id"), nullable=False)
    idx: Mapped[int] = mapped_column(Integer, nullable=False)
    type: Mapped[str] = mapped_column(String, nullable=False)  # thought|tool|result|decision|error|retry
    thought: Mapped[str | None] = mapped_column(Text, nullable=True)
    tool: Mapped[str | None] = mapped_column(String, nullable=True)
    args: Mapped[str | None] = mapped_column(Text, nullable=True)
    result: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    session: Mapped["Session"] = relationship(back_populates="steps")

    def as_dict(self) -> dict:
        return {
            "id": self.id,
            "session_id": self.session_id,
            "idx": self.idx,
            "type": self.type,
            "thought": self.thought,
            "tool": self.tool,
            "args": self.args,
            "result": self.result,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }
