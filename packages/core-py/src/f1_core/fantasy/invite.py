"""League invite codes: 8 unguessable characters from an alphabet without look-alikes."""

import secrets

ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
CODE_LENGTH = 8


def new_invite_code() -> str:
    return "".join(secrets.choice(ALPHABET) for _ in range(CODE_LENGTH))


def normalise_invite_code(raw: str) -> str | None:
    """Uppercase and drop spaces and dashes; None unless the result is a well-formed code."""
    code = raw.strip().upper().replace(" ", "").replace("-", "")
    if len(code) != CODE_LENGTH or any(c not in ALPHABET for c in code):
        return None
    return code
