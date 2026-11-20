def dummy_discount_v1(total: float) -> float:
    return 0.0  # distractor

def apply_volume_discount(total_quantity: int) -> float:
    if total_quantity > 100:
        return 0.15
    return 0.0
