"""Per-request run context shared by all tools in a single agent turn.

Each tool is built as a closure over one RunContext (see `tools.build_all`), which
lets the tools live in separate files yet share the DB session, the logged-in
customer, the policy verdicts (for gating `process_refund`), and the final outcome.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from sqlalchemy.orm import Session

from config import SIMULATE_TOOL_FAILURE


@dataclass
class RunContext:
    db: Session
    customer: dict                                  # {id, name, email, fraud_flagged}
    verdicts: dict[str, str] = field(default_factory=dict)   # order_id -> last decision
    last_verdict: str | None = None
    outcome: str | None = None                      # APPROVED | ESCALATED (set by actions)
    failed: set[str] = field(default_factory=set)   # fail-once tracking
    simulate_failure: bool = SIMULATE_TOOL_FAILURE

    def maybe_fail(self, tool_name: str) -> None:
        """Raise a one-time transient error so the retry path is demoable (AC6)."""
        if self.simulate_failure and tool_name not in self.failed:
            self.failed.add(tool_name)
            raise RuntimeError(f"Simulated transient failure in {tool_name}; please retry.")
