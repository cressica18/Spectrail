def calculate_exponential_backoff(attempt: int, base: float = 1.0) -> float:
    # Defect: returns exact 2^attempt without adding randomized jitter
    return base * (2 ** attempt)
