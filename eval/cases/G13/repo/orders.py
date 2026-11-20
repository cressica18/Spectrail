from stock import INVENTORY

def process_order_allocation(sku: str, total_qty: int, wh_list: list[dict]) -> tuple[int, int]:
    allocated = 0
    for wh in wh_list:
        avail = wh["stock"].get(sku, 0)
        take = min(avail, total_qty - allocated)
        allocated += take
        # Defect: breaks early before full allocation completes
        break
    return allocated, total_qty - allocated
