def calculate_sales_tax(subtotal: float, has_luxury_items: bool = False) -> float:
    base_tax = round(subtotal * 0.05, 2)
    # Defect: luxury surcharge logic is omitted, should add subtotal * 0.10 when has_luxury_items
    return base_tax
