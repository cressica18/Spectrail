from dataclasses import dataclass

@dataclass
class CartItem:
    item_id: str
    name: str
    quantity: int
    unit_price: float
