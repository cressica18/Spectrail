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

import fcntl
import os
import time
from dataclasses import dataclass, field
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
_DAILY_CAP_FILE = Path(os.environ.get("SPECTRAIL_DATA_DIR", "data/jobs")) / ".daily_token_cap.json"
_DAILY_CAP_LOCK_FILE = Path(os.environ.get("SPECTRAIL_DATA_DIR", "data/jobs")) / ".daily_token_cap.lock"


def _load_daily_tokens_used() -> int:
    """Load daily tokens used from disk (caller must hold lock)."""
    try:
        if _DAILY_CAP_FILE.exists():
            import json
            data = json.loads(_DAILY_CAP_FILE.read_text(encoding="utf-8"))
            # Check if the date matches today
            from datetime import date
            if data.get("date") == str(date.today()):
                return data.get("tokens_in_used", 0)
    except Exception:
        pass
    return 0


def _save_daily_tokens_used(tokens_used: int) -> None:
    """Save daily tokens used to disk (caller must hold lock)."""
    try:
        import json
        from datetime import date
        _DAILY_CAP_FILE.parent.mkdir(parents=True, exist_ok=True)
        data = {"date": str(date.today()), "tokens_in_used": tokens_used}
        _DAILY_CAP_FILE.write_text(json.dumps(data), encoding="utf-8")
    except Exception:
        pass


def _atomic_update_daily_tokens(delta: int) -> tuple[int, bool]:
    """
    Atomically update the daily token counter by delta.
    
    Returns (new_total, success). If the cap would be exceeded, returns
    (current_total, False) without updating.
    """
    # Ensure lock file exists
    _DAILY_CAP_LOCK_FILE.parent.mkdir(parents=True, exist_ok=True)
    _DAILY_CAP_LOCK_FILE.touch(exist_ok=True)
    
    with open(_DAILY_CAP_LOCK_FILE, "w") as lock_f:
        try:
            fcntl.flock(lock_f.fileno(), fcntl.LOCK_EX)
        except Exception:
            # If locking fails (e.g., on some filesystems), fall back to best-effort
            pass
        
        try:
            current = _load_daily_tokens_used()
            new_total = current + delta
            
            # Check cap - but we don't know the cap here, caller must check
            # We just update and return the new total
            _save_daily_tokens_used(new_total)
            return new_total, True
        finally:
            try:
                fcntl.flock(lock_f.fileno(), fcntl.LOCK_UN)
            except Exception:
                pass


def _check_and_reserve_daily_tokens(cap: int, delta: int) -> bool:
    """
    Atomically check if delta tokens can be reserved under the daily cap.
    
    Returns True if reservation succeeded, False if cap would be exceeded.
    """
    _DAILY_CAP_LOCK_FILE.parent.mkdir(parents=True, exist_ok=True)
    _DAILY_CAP_LOCK_FILE.touch(exist_ok=True)
    
    with open(_DAILY_CAP_LOCK_FILE, "w") as lock_f:
        try:
            fcntl.flock(lock_f.fileno(), fcntl.LOCK_EX)
        except Exception:
            pass
        
        try:
            current = _load_daily_tokens_used()
            if current + delta > cap:
                return False
            _save_daily_tokens_used(current + delta)
            return True
        finally:
            try:
                fcntl.flock(lock_f.fileno(), fcntl.LOCK_UN)
            except Exception:
                pass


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
                _DAILY_CAP_LOCK_FILE.parent.mkdir(parents=True, exist_ok=True)
                _DAILY_CAP_LOCK_FILE.touch(exist_ok=True)
                with open(_DAILY_CAP_LOCK_FILE, "w") as lock_f:
                    try:
                        fcntl.flock(lock_f.fileno(), fcntl.LOCK_EX)
                    except Exception:
                        pass
                    try:
                        self.daily_tokens_in_used = _load_daily_tokens_used()
                    finally:
                        try:
                            fcntl.flock(lock_f.fileno(), fcntl.LOCK_UN)
                        except Exception:
                            pass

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
                    _atomic_update_daily_tokens(delta)
                self.daily_tokens_in_used += tokens_in
                self._daily_tokens_reserved = 0

    def release_daily_reservation(self) -> None:
        """Release any reserved daily tokens (call on call failure)."""
        if self.daily_tokens_in_cap is not None and self._daily_tokens_reserved > 0:
            # Release the reserved tokens by subtracting them
            _atomic_update_daily_tokens(-self._daily_tokens_reserved)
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
        return _check_and_reserve_daily_tokens(self.daily_tokens_in_cap, tokens_in)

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
