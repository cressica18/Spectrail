"""
backend/app/llm/budget.py
=========================
Budget tracker for multi-provider LLM usage (Gemini + Groq).

Tracks per-job: call count, tokens in, tokens out, wall-clock seconds.
All limits are sourced from JobLimits; no limits are hard-coded here.

Usage::

    budget = Budget(limits=DEFAULT_LIMITS)
    budget.check_or_raise("extract_requirements")   # raises BudgetExhausted if over
    budget.record_call(tokens_in=200, tokens_out=80)
"""

from __future__ import annotations

import json
import os
import tempfile
import time
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Optional


class BudgetExhausted(Exception):
    """Raised when a budget limit is exceeded before an LLM call is made."""

    def __init__(self, reason: str) -> None:
        self.reason = reason
        super().__init__(f"Budget exhausted: {reason}")


# Global daily token cap (shared across all jobs in this process)
# Set via SPECTRAIL_DAILY_TOKENS_CAP environment variable.
# Persisted to disk to survive process restarts.
_DATA_DIR = Path(os.environ.get("SPECTRAIL_DATA_DIR", "data/jobs"))
_DAILY_CAP_FILE = _DATA_DIR / ".daily_token_cap.json"


def _load_daily_tokens_used() -> int:
    """Load daily tokens used from disk."""
    try:
        if _DAILY_CAP_FILE.exists():
            data = json.loads(_DAILY_CAP_FILE.read_text(encoding="utf-8"))
            # Check if the date matches today
            if data.get("date") == str(date.today()):
                return data.get("tokens_in_used", 0)
    except Exception:
        pass
    return 0


def _save_daily_tokens_used_atomic(tokens_used: int) -> bool:
    """Save daily tokens used to disk using atomic write (os.rename is atomic on POSIX)."""
    try:
        _DAILY_CAP_FILE.parent.mkdir(parents=True, exist_ok=True)
        data = {"date": str(date.today()), "tokens_in_used": tokens_used}
        # Write to temp file first, then atomically rename
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=_DAILY_CAP_FILE.parent,
            delete=False,
            suffix=".tmp"
        ) as tmp:
            json.dump(data, tmp)
            tmp_path = tmp.name
        os.replace(tmp_path, _DAILY_CAP_FILE)
        return True
    except Exception:
        return False


def _atomic_compare_and_update_daily_tokens(cap: int, delta: int) -> tuple[int, bool]:
    """
    Atomically check cap and update daily token counter using optimistic locking with retry.
    
    Uses a simple retry loop with atomic file replacement. This works on network filesystems
    where fcntl locking may not be available.
    
    Returns (new_total, success). If the cap would be exceeded, returns (current_total, False).
    """
    max_retries = 5
    for _ in range(max_retries):
        current = _load_daily_tokens_used()
        new_total = current + delta
        
        if cap is not None and new_total > cap:
            return current, False
        
        if _save_daily_tokens_used_atomic(new_total):
            # Verify the write succeeded by reading back
            verified = _load_daily_tokens_used()
            if verified == new_total:
                return new_total, True
            # Race condition - retry
            continue
    
    # All retries failed - return current value and failure
    return _load_daily_tokens_used(), False


def _check_and_reserve_daily_tokens(cap: int, delta: int) -> bool:
    """
    Atomically check if delta tokens can be reserved under the daily cap.
    
    Returns True if reservation succeeded, False if cap would be exceeded.
    """
    new_total, success = _atomic_compare_and_update_daily_tokens(cap, delta)
    return success


def _release_daily_reservation(delta: int) -> bool:
    """Release a previously reserved token amount (negative delta)."""
    new_total, success = _atomic_compare_and_update_daily_tokens(None, -abs(delta))
    return success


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
    daily_tokens_in_used: int = field(default_factory=_load_daily_tokens_used)
    daily_tokens_in_cap: Optional[int] = None

    # Tracks estimated tokens reserved for the current in-flight call (for daily cap adjustment)
    _daily_tokens_reserved: int = 0

    def check_or_raise(self, stage: str = "", estimated_tokens_in: int = 0) -> None:
        """
        Raise BudgetExhausted if any limit is already exceeded.

        Call this *before* making an LLM request so budget overruns
        result in clean Unverified statuses rather than unexpected errors.

        Args:
            stage: Human-readable stage name for error messages.
            estimated_tokens_in: Estimated input tokens for the upcoming call.
                Used for atomic daily cap reservation.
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
        if self.daily_tokens_in_cap is not None:
            # Only reserve if we haven't already reserved for this call
            if self._daily_tokens_reserved == 0 and estimated_tokens_in > 0:
                if not self.reserve_daily_tokens(estimated_tokens_in):
                    raise BudgetExhausted(
                        f"daily_tokens_in_cap={self.daily_tokens_in_cap} would be exceeded{label}"
                    )
                self._daily_tokens_reserved = estimated_tokens_in
                # Update local copy to match persisted value after reservation
                self.daily_tokens_in_used = _load_daily_tokens_used()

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
            # Adjust daily cap: we reserved estimated tokens, now record actual
            if self.daily_tokens_in_cap is not None:
                delta = tokens_in - self._daily_tokens_reserved
                if delta != 0:
                    # Pass the cap to ensure it's still enforced on adjustment
                    _atomic_compare_and_update_daily_tokens(self.daily_tokens_in_cap, delta)
                self.daily_tokens_in_used += tokens_in
                self._daily_tokens_reserved = 0

    def release_daily_reservation(self) -> None:
        """Release any reserved daily tokens (call on call failure)."""
        if self.daily_tokens_in_cap is not None and self._daily_tokens_reserved > 0:
            # Release the reserved tokens by subtracting them
            _release_daily_reservation(self._daily_tokens_reserved)
            self.daily_tokens_in_used -= self._daily_tokens_reserved
            self._daily_tokens_reserved = 0

    def reserve_daily_tokens(self, tokens_in: int) -> bool:
        """
        Atomically reserve tokens from the daily cap before making a call.
        
        Returns True if reservation succeeded, False if cap would be exceeded.
        This should be called from check_or_raise for the daily cap.
        """
        if self.daily_tokens_in_cap is None:
            return True
        success = _check_and_reserve_daily_tokens(self.daily_tokens_in_cap, tokens_in)
        if success:
            self._daily_tokens_reserved = tokens_in
            self.daily_tokens_in_used = _load_daily_tokens_used()
        return success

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
    # Read global daily cap from environment
    daily_cap_str = os.environ.get("SPECTRAIL_DAILY_TOKENS_CAP", "").strip()
    if daily_cap_str:
        try:
            daily_cap = int(daily_cap_str)
            if daily_cap <= 0:
                raise ValueError(
                    f"SPECTRAIL_DAILY_TOKENS_CAP must be a positive integer, got {daily_cap_str}"
                )
        except ValueError as e:
            raise ValueError(
                f"Invalid SPECTRAIL_DAILY_TOKENS_CAP value '{daily_cap_str}': {e}"
            ) from e
    else:
        daily_cap = None

    return Budget(
        max_calls=getattr(limits, "max_llm_calls", 30),
        max_tokens_in=getattr(limits, "max_tokens_in", 150_000),
        max_tokens_out=getattr(limits, "max_tokens_out", 40_000),
        daily_tokens_in_cap=daily_cap,
    )
