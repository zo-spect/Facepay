"""Cryptographic helpers, Aadhaar Verhoeff validation, and masking utilities."""

import base64
import hashlib
import hmac
import secrets
from typing import Optional, Tuple

# Verhoeff algorithm tables used for 12-digit Aadhaar checksum validation.
_VERHOEFF_D = (
    (0, 1, 2, 3, 4, 5, 6, 7, 8, 9),
    (1, 2, 3, 4, 0, 6, 7, 8, 9, 5),
    (2, 3, 4, 0, 1, 7, 8, 9, 5, 6),
    (3, 4, 0, 1, 2, 8, 9, 5, 6, 7),
    (4, 0, 1, 2, 3, 9, 5, 6, 7, 8),
    (5, 9, 8, 7, 6, 0, 4, 3, 2, 1),
    (6, 5, 9, 8, 7, 1, 0, 4, 3, 2),
    (7, 6, 5, 9, 8, 2, 1, 0, 4, 3),
    (8, 7, 6, 5, 9, 3, 2, 1, 0, 4),
    (9, 8, 7, 6, 5, 4, 3, 2, 1, 0),
)

_VERHOEFF_P = (
    (0, 1, 2, 3, 4, 5, 6, 7, 8, 9),
    (1, 5, 7, 6, 2, 8, 3, 0, 9, 4),
    (5, 8, 0, 3, 7, 9, 6, 1, 4, 2),
    (8, 9, 1, 6, 0, 4, 3, 5, 2, 7),
    (9, 4, 5, 3, 1, 2, 6, 8, 7, 0),
    (4, 2, 8, 6, 5, 7, 3, 9, 0, 1),
    (2, 7, 9, 3, 8, 0, 6, 4, 1, 5),
    (7, 0, 4, 6, 9, 1, 3, 2, 5, 8),
)

_VERHOEFF_INV = (0, 4, 3, 2, 1, 5, 6, 7, 8, 9)


def normalize_aadhaar(raw: str) -> str:
    """Strip spaces and hyphens from an Aadhaar input string."""
    return "".join(ch for ch in (raw or "") if ch.isdigit())


def validate_aadhaar_number(raw: str) -> Tuple[bool, str]:
    """Validate 12-digit Aadhaar format and Verhoeff checksum."""
    digits = normalize_aadhaar(raw)
    if len(digits) != 12:
        return False, "Aadhaar number must be exactly 12 digits."
    if digits[0] in ("0", "1"):
        return False, "Aadhaar number cannot start with 0 or 1."
    c = 0
    for i, ch in enumerate(reversed(digits)):
        c = _VERHOEFF_D[c][_VERHOEFF_P[i % 8][int(ch)]]
    if c != 0:
        return False, "Invalid Aadhaar checksum (Verhoeff check failed)."
    return True, digits


def compute_verhoeff_digit(partial_11_digits: str) -> str:
    """Compute the 12th Verhoeff check digit for an 11-digit prefix."""
    c = 0
    for i, ch in enumerate(reversed(partial_11_digits)):
        c = _VERHOEFF_D[c][_VERHOEFF_P[(i + 1) % 8][int(ch)]]
    return str(_VERHOEFF_INV[c])


def mask_aadhaar(digits: str) -> str:
    """Return masked Aadhaar in XXXX-XXXX-1234 format."""
    clean = normalize_aadhaar(digits)
    if len(clean) != 12:
        return "XXXX-XXXX-XXXX"
    return f"XXXX-XXXX-{clean[-4:]}"


def mask_mobile(mobile: str) -> str:
    """Mask mobile number leaving first 2 and last 2 digits."""
    clean = "".join(ch for ch in (mobile or "") if ch.isdigit())
    if len(clean) < 6:
        return "******"
    return f"{clean[:2]}******{clean[-2:]}"


def hash_aadhaar(digits: str, master_key: bytes) -> str:
    """Compute keyed HMAC-SHA256 digest of Aadhaar so raw number is never queried in plaintext."""
    return hmac.new(master_key, f"aadhaar:{digits}".encode("utf-8"), hashlib.sha256).hexdigest()


def _keystream(enc_key: bytes, nonce: bytes, length: int) -> bytes:
    """Generate deterministic CTR-style keystream blocks via SHA-256."""
    out = bytearray()
    counter = 0
    while len(out) < length:
        block = hashlib.sha256(enc_key + nonce + counter.to_bytes(4, "big")).digest()
        out.extend(block)
        counter += 1
    return bytes(out[:length])


def _derive_keys(master_key: bytes, context: bytes) -> Tuple[bytes, bytes]:
    enc_key = hmac.new(master_key, b"enc:" + context, hashlib.sha256).digest()
    mac_key = hmac.new(master_key, b"mac:" + context, hashlib.sha256).digest()
    return enc_key, mac_key


def encrypt_sensitive(plaintext: str, master_key: bytes, context: str = "vault") -> str:
    """Encrypt and authenticate sensitive data at rest (Encrypt-then-MAC)."""
    data = plaintext.encode("utf-8")
    nonce = secrets.token_bytes(16)
    enc_key, mac_key = _derive_keys(master_key, context.encode("utf-8"))
    stream = _keystream(enc_key, nonce, len(data))
    ciphertext = bytes(a ^ b for a, b in zip(data, stream))
    tag = hmac.new(mac_key, nonce + ciphertext, hashlib.sha256).digest()
    payload = nonce + tag + ciphertext
    return base64.urlsafe_b64encode(payload).decode("ascii")


def decrypt_sensitive(token: str, master_key: bytes, context: str = "vault") -> str:
    """Verify MAC and decrypt sensitive payload stored at rest."""
    raw = base64.urlsafe_b64decode(token.encode("ascii"))
    if len(raw) < 48:
        raise ValueError("Corrupted encrypted payload.")
    nonce = raw[:16]
    tag = raw[16:48]
    ciphertext = raw[48:]
    enc_key, mac_key = _derive_keys(master_key, context.encode("utf-8"))
    expected_tag = hmac.new(mac_key, nonce + ciphertext, hashlib.sha256).digest()
    if not hmac.compare_digest(tag, expected_tag):
        raise ValueError("Integrity verification failed for encrypted payload.")
    stream = _keystream(enc_key, nonce, len(ciphertext))
    plaintext = bytes(a ^ b for a, b in zip(ciphertext, stream))
    return plaintext.decode("utf-8")


def hash_password(password: str, iterations: int = 120_000) -> str:
    """Hash a user or merchant security password using salted PBKDF2-HMAC-SHA256."""
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return f"pbkdf2_sha256${iterations}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored_hash: Optional[str]) -> bool:
    """Verify a plaintext password against a stored PBKDF2-HMAC-SHA256 hash."""
    if not stored_hash or "$" not in stored_hash:
        return False
    try:
        scheme, iter_str, salt_hex, digest_hex = stored_hash.split("$", 3)
        if scheme != "pbkdf2_sha256":
            return False
        derived = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), bytes.fromhex(salt_hex), int(iter_str)
        )
        return hmac.compare_digest(derived.hex(), digest_hex)
    except Exception:
        return False


def mask_gstin(gstin: str) -> str:
    """Mask 15-char GSTIN leaving state code and last 3 characters."""
    clean = (gstin or "").strip().upper()
    if len(clean) < 6:
        return "***************"
    return f"{clean[:2]}**********{clean[-3:]}"
