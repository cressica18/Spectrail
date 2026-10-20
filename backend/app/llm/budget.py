"""
backend/app/llm/budget.py
=========================
Budget tracker for Nebius LLM usage.

Tracks per-job: call count, tokens in, tokens out, wall-clock seconds.
All limits are sourced from JobLimits; no limits are hard-coded here.

Usage::

    budget = Budget(limits=DEFAULT_LIMITS)
    budget.check_or_raise("extract_requirements")   # raises BudgetExhausted if over
    budget.record_call(tokens_in=200, tokens_out=80)
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Optional


class BudgetExhausted(Exception):
    """Raised when a budget limit is exceeded before an LLM call is made."""

    def __init__(self, reason: str) -> None:
        self.reason = reason
        super().__init__(f"Budget exhausted: {reason}")


@dataclass
class Budget:
    """Mutable budget object, one instance per verification job."""

    # Hard limits (copied from JobLimits at construction time)
    max_calls: int = 30
    max_tokens_in: int = 150_000
    max_tokens_out: int = 40_000

    # Accumulators
    calls: int = 0
    cache_hits: int = 0
    tokens_in: int = 0
    tokens_out: int = 0
    wall_start: float = field(default_factory=time.monotonic)

    # Optional daily global cap (tokens in) - persisted externally
    daily_tokens_in_used: int = 0
    daily_tokens_in_cap: Optional[int] = None

    def check_or_raise(self, stage: str = "") -> None:
        """
        Raise BudgetExhausted if any limit is already exceeded.

        Call this *before* making an LLM request so budget overruns
        result in clean Unverified statuses rather than unexpected errors.
        """
        label = f" (stage={stage})" if stage else ""
        if self.calls >= self.max_calls:
            raise BudgetExhausted(
                f"max_calls={self.max_calls} reached{label}"
            )
        if self.tokens_in >= self.max_tokens_in:
            raise BudgetExhausted(
                f"max_tokens_in={self.max_tokens_in} reached{label}"
            )
        if self.tokens_out >= self.max_tokens_out:
            raise BudgetExhausted(
                f"max_tokens_out={self.max_tokens_out} reached{label}"
            )
        if (
            self.daily_tokens_in_cap is not None
            and self.daily_tokens_in_used >= self.daily_tokens_in_cap
        ):
            raise BudgetExhausted(
                f"daily_tokens_in_cap={self.daily_tokens_in_cap} reached{label}"
            )

    def record_call(
        self,
        tokens_in: int = 0,
        tokens_out: int = 0,
        cache_hit: bool = False,
    ) -> None:
        """Record a completed (or cached) LLM call."""
        if cache_hit:
            self.cache_hits += 1
        else:
            self.calls += 1
            self.tokens_in += tokens_in
            self.tokens_out += tokens_out
            self.daily_tokens_in_used += tokens_in

    def remaining(self) -> dict[str, int]:
        """Return remaining capacity for each resource."""
        return {
            "calls": max(0, self.max_calls - self.calls),
            "tokens_in": max(0, self.max_tokens_in - self.tokens_in),
            "tokens_out": max(0, self.max_tokens_out - self.tokens_out),
        }

    def elapsed_seconds(self) -> float:
        return time.monotonic() - self.wall_start

    def to_dict(self) -> dict:
        return {
            "calls": self.calls,
            "cache_hits": self.cache_hits,
            "tokens_in": self.tokens_in,
            "tokens_out": self.tokens_out,
            "elapsed_s": round(self.elapsed_seconds(), 2),
        }


def make_budget_from_limits(limits) -> Budget:
    """
    Construct a Budget from a JobLimits instance.

    ``limits`` is a duck-typed object expected to have the attributes
    ``max_llm_calls``, ``max_tokens_in``, ``max_tokens_out``; falls back
    to the plan defaults (30 / 150k / 40k) if attributes are absent.
    """
    return Budget(
        max_calls=getattr(limits, "max_llm_calls", 30),
        max_tokens_in=getattr(limits, "max_tokens_in", 150_000),
        max_tokens_out=getattr(limits, "max_tokens_out", 40_000),
    )
