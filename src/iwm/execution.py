"""Live execution: technically disabled.

There is no configuration flag, environment variable, or authorisation
object that enables live orders in this codebase. Enabling live trading
requires a future reviewed change plus Ashish's separate written
authorisation with capital and limits (Design V2 §13/§15).
"""

from __future__ import annotations

from dataclasses import dataclass

from iwm.domain import OrderProposal


class LiveTradingDisabled(RuntimeError):
    pass


@dataclass(frozen=True)
class SupervisedAuthorisation:
    """Record of a human confirmation. Still does not enable live orders."""

    authorised_by: str
    proposal_id: str


class LiveAdapter:
    enabled = False

    def submit(
        self, proposal: OrderProposal, authorisation: SupervisedAuthorisation | None = None
    ) -> None:
        raise LiveTradingDisabled(
            "live execution is disabled; paper only until separately authorised"
        )
