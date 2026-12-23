"""Configuration settings for the FacePay prototype."""

import hashlib
import os
import secrets
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
STATIC_DIR = BASE_DIR / "static"
DB_PATH = Path(os.environ.get("FACEPAY_DB_PATH", str(DATA_DIR / "facepay.db")))
KEY_PATH = DATA_DIR / ".master.key"


def _load_or_create_master_key() -> bytes:
    env_key = os.environ.get("FACEPAY_MASTER_KEY")
    if env_key:
        return env_key.encode("utf-8")
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    if KEY_PATH.exists():
        return KEY_PATH.read_bytes()
    generated = secrets.token_bytes(32)
    KEY_PATH.write_bytes(generated)
    return generated


def _hash_host_secret(secret_text: str, master_key: bytes) -> str:
    salt = hashlib.sha256(b"facepay-host-salt:" + master_key).digest()[:16]
    digest = hashlib.pbkdf2_hmac("sha256", secret_text.encode("utf-8"), salt, 120_000)
    return f"pbkdf2_sha256$120000${salt.hex()}${digest.hex()}"


MASTER_KEY: bytes = _load_or_create_master_key()
HOST: str = os.environ.get("FACEPAY_HOST", "127.0.0.1")
PORT: int = int(os.environ.get("FACEPAY_PORT", "8400"))

SESSION_TTL_SECONDS: int = 3600
TOKEN_SYMBOL: str = "NR"
INITIAL_TOKEN_BALANCE: float = 1000.0
MAX_TXN_AMOUNT: float = 25000.0
DAILY_TXN_LIMIT: float = 50000.0
HIGH_VALUE_ALERT_THRESHOLD: float = 10000.0
MAX_FAILED_AUTH_ATTEMPTS: int = 5
LOCKOUT_SECONDS: int = 300
FACE_MATCH_THRESHOLD: float = 0.82
MIN_LIVENESS_SCORE: float = 0.70

HOST_ADMIN_ID: str = os.environ.get("FACEPAY_HOST_ID", "rickey")
HOST_ADMIN_PASSWORD_HASH: str = _hash_host_secret(
    os.environ.get("FACEPAY_HOST_PASSWORD", "Rickey@0105"), MASTER_KEY
)
