SEEN_EVENTS: set[str] = set()

def check_and_store_event(event_id: str) -> bool:
    if event_id in SEEN_EVENTS:
        return False  # Already processed
    SEEN_EVENTS.add(event_id)
    return True
