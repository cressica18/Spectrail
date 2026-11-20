from tokens import verify_token
from roles import authorize_action

def authenticate_request(headers: dict) -> tuple[int, dict | None]:
    auth_header = headers.get("Authorization")
    if not auth_header or not auth_header.startswith("Bearer "):
        return 401, None
    raw_token = auth_header.removeprefix("Bearer ").strip()
    payload = verify_token(raw_token)
    if not payload:
        return 401, None
    return 200, payload
