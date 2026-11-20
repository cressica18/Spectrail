FACILITIES = [
    {"name": "East Hub", "distance_km": 15, "stock": {"SKU-A": 40}},
    {"name": "West Hub", "distance_km": 8, "stock": {"SKU-A": 60}},
]

def find_nearest_location(sku: str) -> tuple[int, dict]:
    candidates = [f for f in FACILITIES if f["stock"].get(sku, 0) > 0]
    if not candidates:
        return 404, {"error": "No location has stock"}
    nearest = min(candidates, key=lambda f: f["distance_km"])
    return 200, nearest
