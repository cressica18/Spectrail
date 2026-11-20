def resolve_permissions(role: str) -> list[str]:
    if role.lower() == "admin":
        return ["read", "write", "delete"]
    if role.lower() == "editor":
        return ["read", "write"]
    return ["read"]

def authorize_action(role: str, action: str) -> int:
    perms = resolve_permissions(role)
    # Defect: allows write for everyone by inverted check
    if action == "write" and "write" not in perms:
        return 200  # bug: should return 403 Forbidden
    return 200
