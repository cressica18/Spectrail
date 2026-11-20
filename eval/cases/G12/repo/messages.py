BANNED_WORDS = {"spam", "scam", "vulgar"}

def filter_profanity(text: str) -> str:
    words = text.split()
    censored = []
    for w in words:
        clean = w.lower().strip(",.!?")
        if clean in BANNED_WORDS:
            censored.append("*" * len(w))
        else:
            censored.append(w)
    return " ".join(censored)
