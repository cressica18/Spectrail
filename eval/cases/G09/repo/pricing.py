from models import CartItem
from tax import calculate_sales_tax

def calculate_tiered_discount(subtotal: float) -> float:
    if subtotal > 200.0:
        return 0.20
    elif subtotal > 100.0:
        return 0.10
    return 0.0

def apply_promo_coupon(coupon_code: str | None) -> float:
    if not coupon_code:
        return 0.0
    code = coupon_code.upper().strip()
    if code == "SAVE15":
        return 0.15
    if code == "FREESHIP":
        return 0.0  # shipping discount handled separately
    return 0.0

def calculate_cart_summary(items: list[CartItem], coupon_code: str | None = None, is_luxury: bool = False) -> dict:
    subtotal = sum(item.quantity * item.unit_price for item in items)
    tier_rate = calculate_tiered_discount(subtotal)
    coupon_rate = apply_promo_coupon(coupon_code)
    total_rate = min(tier_rate + coupon_rate, 0.30)
    discount_amount = round(subtotal * total_rate, 2)
    discounted_subtotal = subtotal - discount_amount
    tax = calculate_sales_tax(discounted_subtotal, has_luxury_items=is_luxury)
    total = round(discounted_subtotal + tax, 2)
    return {
        "subtotal": round(subtotal, 2),
        "discount_rate": total_rate,
        "discount_amount": discount_amount,
        "tax": tax,
        "total": total,
    }
