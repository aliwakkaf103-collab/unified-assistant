"""I06 Password policy + small breach/common-password check.

Rules: 10+ characters (max 128), at least 3 of 4 character classes OR a 16+ character
passphrase, not on the common/breached list, and no part of the user's email local-part or name.
Returns a list of Arabic-friendly reason codes (empty = acceptable).  Not wired into
registration yet (that is a shared route file); callers import ``check_password``.
"""

from __future__ import annotations

import re

MIN_LEN = 10
MAX_LEN = 128
PASSPHRASE_LEN = 16

# Small offline list of the most reused passwords (lowercase). A real breach corpus (HIBP k-anonymity) can replace it.
COMMON = frozenset("""
password password1 password12 password123 passw0rd p@ssw0rd p@ssword 123456 1234567 12345678 123456789 1234567890
12345678910 qwerty qwerty123 qwertyuiop 1q2w3e4r 1q2w3e4r5t qazwsx abc123 abcd1234 iloveyou letmein welcome welcome1
admin admin123 admin1234 administrator root toor changeme changeme123 default guest login master monkey dragon
football baseball superman batman trustno1 sunshine princess shadow michael jordan123 111111 000000 123123 654321
666666 121212 112233 123321 1qaz2wsx 1qaz@wsx zaq12wsx asdfghjkl asdf1234 zxcvbnm zxcvbnm123 qweasdzxc
a30platform a30admin ai-platform aiplatform ai_platform admin123! admin@123 welcome123 pass1234 test1234 testtest
""".split())

# reason codes
TOO_SHORT, TOO_LONG, TOO_SIMPLE, COMMON_PASSWORD, CONTAINS_IDENTITY, REPEATED_CHARS = (
    "too_short", "too_long", "too_simple", "common_password", "contains_identity", "repeated_chars")


def _classes(pw: str) -> int:
    return sum(bool(re.search(p, pw)) for p in (r"[a-z]", r"[A-Z]", r"\d", r"[^A-Za-z0-9]"))


def _normalize(pw: str) -> str:
    leet = str.maketrans("0134@$5!", "oieaasii")
    return pw.lower().translate(leet)


def check_password(password: str, *, email: str = "", display_name: str = "") -> list[str]:
    reasons: list[str] = []
    pw = password or ""
    if len(pw) < MIN_LEN:
        reasons.append(TOO_SHORT)
    if len(pw) > MAX_LEN:
        reasons.append(TOO_LONG)
    if pw and len(set(pw)) <= 2:
        reasons.append(REPEATED_CHARS)
    if len(pw) >= MIN_LEN and _classes(pw) < 3 and len(pw) < PASSPHRASE_LEN:
        reasons.append(TOO_SIMPLE)
    low = pw.lower()
    if low in COMMON or _normalize(pw) in COMMON or re.sub(r"[^a-z0-9]", "", low) in COMMON:
        reasons.append(COMMON_PASSWORD)
    identity_bits = [email.split("@")[0].lower()] if email else []
    identity_bits += [w.lower() for w in re.split(r"\s+", display_name) if w]
    if any(len(bit) >= 4 and bit in low for bit in identity_bits):
        reasons.append(CONTAINS_IDENTITY)
    return reasons


def check_signup_password(password: str, *, email: str = "") -> list[str]:
    """S03: the two rules enforced at registration / reset (common list, password contains the email).

    Length and character-class rules stay with the request contract; this only adds
    ``common_password`` and ``contains_identity`` (full email or its local part, 4+ chars).
    """
    reasons = [r for r in check_password(password, email=email) if r in (COMMON_PASSWORD, CONTAINS_IDENTITY)]
    low = (password or "").lower()
    addr = (email or "").strip().lower()
    if addr and addr in low and CONTAINS_IDENTITY not in reasons:
        reasons.append(CONTAINS_IDENTITY)
    return reasons
