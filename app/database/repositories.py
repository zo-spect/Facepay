"""Repository functions for users, secure KYC vault, biometrics, accounts, and transactions."""

import hashlib
import hmac
import json
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.config import (
    INITIAL_TOKEN_BALANCE,
    LOCKOUT_SECONDS,
    MASTER_KEY,
    MAX_FAILED_AUTH_ATTEMPTS,
    TOKEN_SYMBOL,
)
from app.database.database import database_exists, get_connection
from app.security.encryption import (
    decrypt_sensitive,
    encrypt_sensitive,
    hash_aadhaar,
    hash_password,
    mask_aadhaar,
    mask_gstin,
    mask_mobile,
)


def _hash_mobile(mobile: str) -> str:
    clean = "".join(ch for ch in mobile if ch.isdigit())
    return hmac.new(MASTER_KEY, f"mobile:{clean}".encode("utf-8"), hashlib.sha256).hexdigest()


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def get_user_by_mobile(mobile: str, db_path: Optional[Path] = None) -> Optional[Dict[str, Any]]:
    mobile_hash = _hash_mobile(mobile)
    with get_connection(db_path) as conn:
        row = conn.execute("SELECT * FROM users WHERE mobile_hash = ?", (mobile_hash,)).fetchone()
        return dict(row) if row else None


def get_user_by_id(user_id: str, db_path: Optional[Path] = None) -> Optional[Dict[str, Any]]:
    with get_connection(db_path) as conn:
        row = conn.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)).fetchone()
        return dict(row) if row else None


def create_user(
    name: str,
    mobile: str,
    dob: str,
    password: str = "",
    palm_descriptor: Optional[List[float]] = None,
    gesture: Optional[str] = None,
    palm_mode: str = "CAMERA",
    palm_handedness: Optional[str] = None,
    db_path: Optional[Path] = None,
) -> Dict[str, Any]:
    user_id = f"USR-{uuid.uuid4().hex[:10].upper()}"
    mobile_hash = _hash_mobile(mobile)
    mobile_masked = mask_mobile(mobile)
    pw_hash = hash_password(password) if password else None
    palm_enc = (
        encrypt_sensitive(json.dumps(palm_descriptor), MASTER_KEY, context=f"palm:{user_id}")
        if palm_descriptor
        else None
    )
    normalized_palm_mode = (palm_mode or "CAMERA").strip().upper()
    if normalized_palm_mode not in {"CAMERA", "SENSOR"}:
        normalized_palm_mode = "CAMERA"
    norm_hand = palm_handedness.strip().upper() if palm_handedness else None
    if norm_hand and norm_hand not in {"LEFT", "RIGHT", "BOTH", "UNKNOWN"}:
        norm_hand = None
    created_at = _now_iso()
    with get_connection(db_path) as conn:
        conn.execute(
            """
            INSERT INTO users
                (user_id, name, mobile_masked, mobile_hash, dob, password_hash,
                 palm_template_encrypted, palm_mode, palm_handedness, registered_gesture,
                 last_login_at, kyc_status, status, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'PENDING', 'ACTIVE', ?)
            """,
            (
                user_id,
                name.strip(),
                mobile_masked,
                mobile_hash,
                dob,
                pw_hash,
                palm_enc,
                normalized_palm_mode,
                norm_hand,
                gesture.upper() if gesture else None,
                created_at,
                created_at,
            ),
        )
        conn.commit()
    return get_user_by_id(user_id, db_path=db_path)  # type: ignore[return-value]


def set_user_password(user_id: str, password: str, db_path: Optional[Path] = None) -> None:
    pw_hash = hash_password(password)
    with get_connection(db_path) as conn:
        conn.execute("UPDATE users SET password_hash = ? WHERE user_id = ?", (pw_hash, user_id))
        conn.commit()


def save_user_palm_and_gesture(
    user_id: str,
    palm_descriptor: Optional[List[float]] = None,
    gesture: Optional[str] = None,
    palm_mode: Optional[str] = None,
    palm_handedness: Optional[str] = None,
    db_path: Optional[Path] = None,
) -> None:
    now_iso = _now_iso()
    with get_connection(db_path) as conn:
        if palm_descriptor:
            palm_enc = encrypt_sensitive(
                json.dumps(palm_descriptor), MASTER_KEY, context=f"palm:{user_id}"
            )
            conn.execute(
                "UPDATE users SET palm_template_encrypted = ? WHERE user_id = ?",
                (palm_enc, user_id),
            )
        if palm_mode:
            norm_mode = palm_mode.strip().upper()
            if norm_mode in {"CAMERA", "SENSOR"}:
                conn.execute(
                    "UPDATE users SET palm_mode = ? WHERE user_id = ?",
                    (norm_mode, user_id),
                )
        if palm_handedness:
            norm_hand = palm_handedness.strip().upper()
            if norm_hand in {"LEFT", "RIGHT", "BOTH", "UNKNOWN"}:
                conn.execute(
                    "UPDATE users SET palm_handedness = ? WHERE user_id = ?",
                    (norm_hand, user_id),
                )
        if gesture:
            conn.execute(
                "UPDATE users SET registered_gesture = ? WHERE user_id = ?",
                (gesture.upper(), user_id),
            )
        conn.execute("UPDATE users SET last_login_at = ? WHERE user_id = ?", (now_iso, user_id))
        conn.commit()


def get_user_palm_descriptor(
    user_id: str, db_path: Optional[Path] = None
) -> Optional[List[float]]:
    with get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT palm_template_encrypted FROM users WHERE user_id = ?", (user_id,)
        ).fetchone()
        if not row or not row["palm_template_encrypted"]:
            return None
        return json.loads(
            decrypt_sensitive(row["palm_template_encrypted"], MASTER_KEY, context=f"palm:{user_id}")
        )


def list_recent_logged_in_customers(
    limit: int = 8, db_path: Optional[Path] = None
) -> List[Dict[str, Any]]:
    """Return recently logged-in customers with active biometric templates (template-only, no raw photos)."""
    with get_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT u.user_id, u.name, u.mobile_masked, u.kyc_status,
                   COALESCE(u.palm_mode, 'CAMERA') AS palm_mode,
                   COALESCE(u.last_login_at, u.created_at) AS last_login_at,
                   b.template_id
            FROM users u
            JOIN biometric_templates b
              ON b.user_id = u.user_id AND b.status = 'ACTIVE'
            WHERE u.status = 'ACTIVE' AND u.kyc_status = 'VERIFIED'
            ORDER BY COALESCE(u.last_login_at, u.created_at) DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
        results: List[Dict[str, Any]] = []
        for r in rows:
            item = dict(r)
            item["has_face"] = True
            item["face_image"] = None
            results.append(item)
        return results


def record_failed_attempt(user_id: str, db_path: Optional[Path] = None) -> int:
    with get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT failed_attempts FROM users WHERE user_id = ?", (user_id,)
        ).fetchone()
        attempts = (row["failed_attempts"] if row else 0) + 1
        locked_until = int(time.time()) + LOCKOUT_SECONDS if attempts >= MAX_FAILED_AUTH_ATTEMPTS else 0
        conn.execute(
            "UPDATE users SET failed_attempts = ?, locked_until = ? WHERE user_id = ?",
            (attempts, locked_until, user_id),
        )
        conn.commit()
        return attempts


def reset_failed_attempts(user_id: str, db_path: Optional[Path] = None) -> None:
    with get_connection(db_path) as conn:
        conn.execute(
            "UPDATE users SET failed_attempts = 0, locked_until = 0 WHERE user_id = ?",
            (user_id,),
        )
        conn.commit()


def is_user_locked(user: Dict[str, Any]) -> bool:
    return int(user.get("locked_until") or 0) > int(time.time())


def store_aadhaar_kyc(
    user_id: str,
    aadhaar_digits: str,
    consent_accepted: bool,
    db_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """Encrypt, hash, and store Aadhaar KYC record, then link simulated payment accounts."""
    aadhaar_h = hash_aadhaar(aadhaar_digits, MASTER_KEY)
    aadhaar_enc = encrypt_sensitive(aadhaar_digits, MASTER_KEY, context=f"kyc:{user_id}")
    aadhaar_masked = mask_aadhaar(aadhaar_digits)
    kyc_id = f"KYC-{uuid.uuid4().hex[:10].upper()}"
    kyc_reference = f"KYC-SIM-{uuid.uuid4().hex[:8].upper()}"
    verified_at = _now_iso()

    with get_connection(db_path) as conn:
        existing_other = conn.execute(
            "SELECT user_id FROM kyc_records WHERE aadhaar_hash = ? AND user_id != ?",
            (aadhaar_h, user_id),
        ).fetchone()
        if existing_other:
            raise ValueError("This Aadhaar is already enrolled with another FacePay account.")

        existing_self = conn.execute(
            "SELECT kyc_id FROM kyc_records WHERE user_id = ?", (user_id,)
        ).fetchone()
        if existing_self:
            conn.execute(
                """
                UPDATE kyc_records
                SET aadhaar_hash = ?, aadhaar_encrypted = ?, aadhaar_masked = ?,
                    consent_accepted = ?, verified_at = ?
                WHERE user_id = ?
                """,
                (
                    aadhaar_h,
                    aadhaar_enc,
                    aadhaar_masked,
                    1 if consent_accepted else 0,
                    verified_at,
                    user_id,
                ),
            )
            row = conn.execute(
                "SELECT kyc_reference FROM users WHERE user_id = ?", (user_id,)
            ).fetchone()
            if row and row["kyc_reference"]:
                kyc_reference = row["kyc_reference"]
        else:
            conn.execute(
                """
                INSERT INTO kyc_records
                    (kyc_id, user_id, aadhaar_hash, aadhaar_encrypted, aadhaar_masked,
                     consent_accepted, verification_mode, verified_at)
                VALUES (?, ?, ?, ?, ?, ?, 'SIMULATED_UIDAI_KYC', ?)
                """,
                (
                    kyc_id,
                    user_id,
                    aadhaar_h,
                    aadhaar_enc,
                    aadhaar_masked,
                    1 if consent_accepted else 0,
                    verified_at,
                ),
            )

        conn.execute(
            "UPDATE users SET kyc_reference = ?, kyc_status = 'VERIFIED' WHERE user_id = ?",
            (kyc_reference, user_id),
        )

        # Provision NR Coin Wallet with EXACTLY 1,000 NR once per account (never re-credited).
        suffix = aadhaar_digits[-4:]
        wallet_cnt = conn.execute(
            "SELECT COUNT(*) AS cnt FROM payment_accounts WHERE user_id = ? AND account_type = 'TOKEN_WALLET'",
            (user_id,),
        ).fetchone()["cnt"]
        if wallet_cnt == 0:
            cred_row = conn.execute(
                "SELECT COALESCE(initial_tokens_credited, 0) AS credited FROM users WHERE user_id = ?",
                (user_id,),
            ).fetchone()
            should_credit = (not cred_row or int(cred_row["credited"]) == 0)
            opening_bal = INITIAL_TOKEN_BALANCE if should_credit else 0.0
            nrw_id = f"NRW-{uuid.uuid4().hex[:8].upper()}"
            conn.execute(
                """
                INSERT INTO payment_accounts
                    (account_id, user_id, provider_reference, bank_name,
                     masked_account, upi_handle, account_type, currency, balance, status)
                VALUES (?, ?, ?, 'NR Coin Wallet', ?, ?, 'TOKEN_WALLET', ?, ?, 'ACTIVE')
                """,
                (
                    nrw_id,
                    user_id,
                    f"NR-VAULT-{uuid.uuid4().hex[:6].upper()}",
                    f"NR-WALLET-••••{suffix}",
                    f"nr.{suffix}@facepay",
                    TOKEN_SYMBOL,
                    opening_bal,
                ),
            )
            if should_credit:
                conn.execute(
                    "UPDATE users SET initial_tokens_credited = 1 WHERE user_id = ?",
                    (user_id,),
                )
                conn.execute(
                    """
                    INSERT INTO wallet_ledger
                        (ledger_id, account_id, owner_id, owner_type, entry_type,
                         amount, balance_after, reference_txn_id, reason, created_at)
                    VALUES (?, ?, ?, 'CUSTOMER', 'INITIAL_ALLOCATION', ?, ?, NULL, 'One-time 1,000 NR welcome token allocation', ?)
                    """,
                    (
                        f"LDG-{uuid.uuid4().hex[:10].upper()}",
                        nrw_id,
                        user_id,
                        INITIAL_TOKEN_BALANCE,
                        INITIAL_TOKEN_BALANCE,
                        verified_at,
                    ),
                )

        bank_cnt = conn.execute(
            "SELECT COUNT(*) AS cnt FROM payment_accounts WHERE user_id = ? AND account_type != 'TOKEN_WALLET' AND status = 'ACTIVE'",
            (user_id,),
        ).fetchone()["cnt"]
        if bank_cnt == 0:
            banks = [
                (
                    f"BNK-{uuid.uuid4().hex[:8].upper()}",
                    user_id,
                    f"PSP-REF-{uuid.uuid4().hex[:6].upper()}",
                    "HDFC Bank",
                    f"•••• {suffix}",
                    f"facepay.{suffix}@okhdfcbank",
                    "BANK_ACCOUNT",
                    TOKEN_SYMBOL,
                    25000.0,
                    "ACTIVE",
                ),
                (
                    f"BNK-{uuid.uuid4().hex[:8].upper()}",
                    user_id,
                    f"PSP-REF-{uuid.uuid4().hex[:6].upper()}",
                    "State Bank of India",
                    f"•••• {str((int(suffix) + 1729) % 10000).zfill(4)}",
                    f"facepay.{suffix}@oksbi",
                    "BANK_ACCOUNT",
                    TOKEN_SYMBOL,
                    25000.0,
                    "ACTIVE",
                ),
            ]
            conn.executemany(
                """
                INSERT INTO payment_accounts
                    (account_id, user_id, provider_reference, bank_name,
                     masked_account, upi_handle, account_type, currency, balance, status)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                banks,
            )
        conn.commit()

    return get_kyc_summary(user_id, db_path=db_path)  # type: ignore[return-value]


def get_kyc_summary(user_id: str, db_path: Optional[Path] = None) -> Optional[Dict[str, Any]]:
    with get_connection(db_path) as conn:
        row = conn.execute(
            """
            SELECT k.kyc_id, k.aadhaar_masked, k.aadhaar_hash, k.verification_mode,
                   k.verified_at, u.kyc_reference, u.kyc_status
            FROM kyc_records k
            JOIN users u ON u.user_id = k.user_id
            WHERE k.user_id = ?
            """,
            (user_id,),
        ).fetchone()
        return dict(row) if row else None


def verify_aadhaar_against_vault(
    user_id: str, aadhaar_digits: str, db_path: Optional[Path] = None
) -> bool:
    """Verify a submitted Aadhaar against the encrypted vault without exposing raw DB text."""
    with get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT aadhaar_hash, aadhaar_encrypted FROM kyc_records WHERE user_id = ?",
            (user_id,),
        ).fetchone()
        if not row:
            return False
        expected_hash = hash_aadhaar(aadhaar_digits, MASTER_KEY)
        if not hmac.compare_digest(row["aadhaar_hash"], expected_hash):
            return False
        decrypted = decrypt_sensitive(row["aadhaar_encrypted"], MASTER_KEY, context=f"kyc:{user_id}")
        return hmac.compare_digest(decrypted, aadhaar_digits)


def save_biometric_template(
    user_id: str,
    embedding: List[float],
    liveness_score: float,
    face_image: Optional[str] = None,
    db_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """Revoke prior active templates and store ONLY the encrypted facial embedding vector (never raw photos)."""
    _ = face_image  # Explicitly discarded for biometric privacy compliance.
    template_id = f"TPL-{uuid.uuid4().hex[:10].upper()}"
    created_at = _now_iso()
    encrypted = encrypt_sensitive(
        json.dumps(embedding), MASTER_KEY, context=f"biometric:{user_id}"
    )
    encrypted_img = None
    with get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT COALESCE(MAX(version), 0) AS max_ver FROM biometric_templates WHERE user_id = ?",
            (user_id,),
        ).fetchone()
        next_version = int(row["max_ver"]) + 1
        conn.execute(
            "UPDATE biometric_templates SET status = 'REVOKED', face_image_encrypted = NULL WHERE user_id = ? AND status = 'ACTIVE'",
            (user_id,),
        )
        conn.execute(
            """
            INSERT INTO biometric_templates
                (template_id, user_id, face_template_encrypted, face_image_encrypted,
                 liveness_score, version, status, created_at)
            VALUES (?, ?, ?, ?, ?, ?, 'ACTIVE', ?)
            """,
            (template_id, user_id, encrypted, encrypted_img, liveness_score, next_version, created_at),
        )
        conn.commit()
    return {
        "template_id": template_id,
        "version": next_version,
        "liveness_score": liveness_score,
        "has_photo": False,
        "template_only": True,
        "status": "ACTIVE",
        "created_at": created_at,
    }


def get_active_biometric_template(
    user_id: str, db_path: Optional[Path] = None
) -> Optional[Dict[str, Any]]:
    with get_connection(db_path) as conn:
        row = conn.execute(
            """
            SELECT template_id, user_id, face_template_encrypted,
                   liveness_score, version, status, created_at
            FROM biometric_templates
            WHERE user_id = ? AND status = 'ACTIVE'
            ORDER BY version DESC LIMIT 1
            """,
            (user_id,),
        ).fetchone()
        if not row:
            return None
        data = dict(row)
        data["embedding"] = json.loads(
            decrypt_sensitive(
                data["face_template_encrypted"], MASTER_KEY, context=f"biometric:{user_id}"
            )
        )
        data["face_image"] = None
        return data


def list_enrolled_demo_profiles(db_path: Optional[Path] = None) -> List[Dict[str, str]]:
    """Return minimal user_id and name of enrolled customers for terminal demo scan."""
    with get_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT u.user_id, u.name
            FROM biometric_templates b
            JOIN users u ON u.user_id = b.user_id
            WHERE b.status = 'ACTIVE' AND u.status = 'ACTIVE' AND u.kyc_status = 'VERIFIED'
            ORDER BY b.created_at DESC
            """
        ).fetchall()
        return [{"user_id": r["user_id"], "name": r["name"]} for r in rows]


def list_all_active_biometric_templates(
    db_path: Optional[Path] = None,
) -> List[Dict[str, Any]]:
    """Return all active enrolled face templates + user KYC metadata (never raw facial images)."""
    with get_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT b.template_id, b.user_id, b.face_template_encrypted,
                   b.liveness_score, b.version,
                   u.name, u.mobile_masked, u.dob, u.kyc_reference, u.kyc_status, u.status AS user_status,
                   u.locked_until, COALESCE(u.palm_mode, 'CAMERA') AS palm_mode,
                   u.registered_gesture, k.aadhaar_masked
            FROM biometric_templates b
            JOIN users u ON u.user_id = b.user_id
            LEFT JOIN kyc_records k ON k.user_id = b.user_id
            WHERE b.status = 'ACTIVE' AND u.status = 'ACTIVE' AND u.kyc_status = 'VERIFIED'
            ORDER BY b.created_at DESC
            """
        ).fetchall()
        results: List[Dict[str, Any]] = []
        for r in rows:
            item = dict(r)
            uid = item["user_id"]
            item["embedding"] = json.loads(
                decrypt_sensitive(
                    item["face_template_encrypted"], MASTER_KEY, context=f"biometric:{uid}"
                )
            )
            item["face_image"] = None
            results.append(item)
        return results


def revoke_biometric_templates(user_id: str, db_path: Optional[Path] = None) -> int:
    with get_connection(db_path) as conn:
        cur = conn.execute(
            "UPDATE biometric_templates SET status = 'REVOKED' WHERE user_id = ? AND status = 'ACTIVE'",
            (user_id,),
        )
        conn.commit()
        return cur.rowcount


def list_payment_accounts(user_id: str, db_path: Optional[Path] = None) -> List[Dict[str, Any]]:
    with get_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT account_id, provider_reference, bank_name, masked_account,
                   upi_handle, account_type, currency, balance, status
            FROM payment_accounts
            WHERE user_id = ? AND status = 'ACTIVE'
            ORDER BY CASE WHEN account_type = 'TOKEN_WALLET' THEN 0 ELSE 1 END, account_id
            """,
            (user_id,),
        ).fetchall()
        return [dict(r) for r in rows]


def debit_wallet_balance(
    user_id: str, account_id: str, amount: float, db_path: Optional[Path] = None
) -> Optional[float]:
    """Atomically debit NR token balance if sufficient funds exist; return new balance or None."""
    with get_connection(db_path) as conn:
        cur = conn.execute(
            """
            UPDATE payment_accounts
            SET balance = ROUND(balance - ?, 2)
            WHERE account_id = ? AND user_id = ? AND status = 'ACTIVE' AND balance >= ?
            """,
            (amount, account_id, user_id, amount),
        )
        if cur.rowcount == 0:
            return None
        row = conn.execute(
            "SELECT balance FROM payment_accounts WHERE account_id = ?", (account_id,)
        ).fetchone()
        conn.commit()
        return float(row["balance"]) if row else None


def topup_wallet_balance(
    user_id: str, account_id: str, amount: float, db_path: Optional[Path] = None
) -> Optional[Dict[str, Any]]:
    """Add NR tokens/coins to an active wallet account."""
    with get_connection(db_path) as conn:
        cur = conn.execute(
            """
            UPDATE payment_accounts
            SET balance = ROUND(balance + ?, 2)
            WHERE account_id = ? AND user_id = ? AND status = 'ACTIVE'
            """,
            (amount, account_id, user_id),
        )
        if cur.rowcount == 0:
            return None
        row = conn.execute(
            """
            SELECT account_id, provider_reference, bank_name, masked_account,
                   upi_handle, account_type, currency, balance, status
            FROM payment_accounts WHERE account_id = ?
            """,
            (account_id,),
        ).fetchone()
        conn.commit()
        return dict(row) if row else None


def list_merchants(db_path: Optional[Path] = None) -> List[Dict[str, Any]]:
    with get_connection(db_path) as conn:
        rows = conn.execute(
            "SELECT merchant_id, merchant_name, category, provider_reference, status FROM merchants WHERE status = 'ACTIVE'"
        ).fetchall()
        return [dict(r) for r in rows]


def get_merchant(merchant_id: str, db_path: Optional[Path] = None) -> Optional[Dict[str, Any]]:
    with get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM merchants WHERE merchant_id = ? AND status = 'ACTIVE'",
            (merchant_id,),
        ).fetchone()
        return dict(row) if row else None


def get_merchant_by_identifier(
    identifier: str, db_path: Optional[Path] = None
) -> Optional[Dict[str, Any]]:
    """Lookup merchant by Merchant ID or business email."""
    ident = identifier.strip()
    with get_connection(db_path) as conn:
        row = conn.execute(
            """
            SELECT * FROM merchants
            WHERE (UPPER(merchant_id) = UPPER(?) OR LOWER(email) = LOWER(?))
              AND status = 'ACTIVE'
            """,
            (ident, ident),
        ).fetchone()
        return dict(row) if row else None


def create_merchant(
    merchant_name: str,
    category: str,
    email: str,
    mobile: str,
    gstin: str,
    password: str,
    db_path: Optional[Path] = None,
) -> Dict[str, Any]:
    merchant_id = f"MERCH-{uuid.uuid4().hex[:6].upper()}"
    provider_ref = f"NR-MERCH-{uuid.uuid4().hex[:4].upper()}"
    gstin_clean = gstin.strip().upper()
    gstin_h = hmac.new(MASTER_KEY, f"gstin:{gstin_clean}".encode("utf-8"), hashlib.sha256).hexdigest()
    pw_hash = hash_password(password)
    created_at = _now_iso()
    with get_connection(db_path) as conn:
        existing_email = conn.execute(
            "SELECT merchant_id FROM merchants WHERE LOWER(email) = LOWER(?)", (email.strip(),)
        ).fetchone()
        if existing_email:
            raise ValueError("A merchant account with this business email already exists.")
        conn.execute(
            """
            INSERT INTO merchants
                (merchant_id, merchant_name, category, provider_reference, email,
                 mobile_masked, gstin_masked, gstin_hash, password_hash,
                 wallet_balance, created_at, status)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 0.0, ?, 'ACTIVE')
            """,
            (
                merchant_id,
                merchant_name.strip(),
                category.strip() or "Retail",
                provider_ref,
                email.strip().lower(),
                mask_mobile(mobile),
                mask_gstin(gstin_clean),
                gstin_h,
                pw_hash,
                created_at,
            ),
        )
        conn.commit()
    return get_merchant(merchant_id, db_path=db_path)  # type: ignore[return-value]


def record_merchant_failed_attempt(merchant_id: str, db_path: Optional[Path] = None) -> int:
    with get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT failed_attempts FROM merchants WHERE merchant_id = ?", (merchant_id,)
        ).fetchone()
        attempts = (row["failed_attempts"] if row else 0) + 1
        locked_until = int(time.time()) + LOCKOUT_SECONDS if attempts >= MAX_FAILED_AUTH_ATTEMPTS else 0
        conn.execute(
            "UPDATE merchants SET failed_attempts = ?, locked_until = ? WHERE merchant_id = ?",
            (attempts, locked_until, merchant_id),
        )
        conn.commit()
        return attempts


def reset_merchant_failed_attempts(merchant_id: str, db_path: Optional[Path] = None) -> None:
    with get_connection(db_path) as conn:
        conn.execute(
            "UPDATE merchants SET failed_attempts = 0, locked_until = 0 WHERE merchant_id = ?",
            (merchant_id,),
        )
        conn.commit()


def credit_merchant_wallet(
    merchant_id: str, amount: float, db_path: Optional[Path] = None
) -> Optional[float]:
    with get_connection(db_path) as conn:
        cur = conn.execute(
            """
            UPDATE merchants
            SET wallet_balance = ROUND(COALESCE(wallet_balance, 0.0) + ?, 2)
            WHERE merchant_id = ? AND status = 'ACTIVE'
            """,
            (amount, merchant_id),
        )
        if cur.rowcount == 0:
            return None
        row = conn.execute(
            "SELECT wallet_balance FROM merchants WHERE merchant_id = ?", (merchant_id,)
        ).fetchone()
        conn.commit()
        return float(row["wallet_balance"]) if row else None


def list_merchant_transactions(
    merchant_id: str, limit: int = 30, db_path: Optional[Path] = None
) -> List[Dict[str, Any]]:
    with get_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT t.transaction_id, t.amount, t.currency, t.confirmation_method,
                   t.status, t.provider_transaction_id, t.created_at,
                   COALESCE(t.refunded, 0) AS refunded, t.refund_of_txn_id,
                   u.name AS customer_name, u.mobile_masked AS customer_mobile,
                   p.masked_account AS customer_wallet
            FROM transactions t
            JOIN users u ON u.user_id = t.user_id
            JOIN payment_accounts p ON p.account_id = t.account_id
            WHERE t.merchant_id = ?
            ORDER BY t.created_at DESC
            LIMIT ?
            """,
            (merchant_id, limit),
        ).fetchall()
        return [dict(r) for r in rows]


def get_user_daily_spend(user_id: str, db_path: Optional[Path] = None) -> float:
    today_prefix = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    with get_connection(db_path) as conn:
        row = conn.execute(
            """
            SELECT COALESCE(SUM(amount), 0.0) AS total
            FROM transactions
            WHERE user_id = ? AND status = 'SUCCESS' AND created_at LIKE ?
            """,
            (user_id, f"{today_prefix}%"),
        ).fetchone()
        return float(row["total"]) if row else 0.0


def credit_customer_wallet(
    receiver_user_id: str, amount: float, db_path: Optional[Path] = None
) -> Optional[float]:
    """Credit a receiving customer's active NR Coin Wallet."""
    with get_connection(db_path) as conn:
        row = conn.execute(
            """
            SELECT account_id FROM payment_accounts
            WHERE user_id = ? AND account_type = 'TOKEN_WALLET' AND status = 'ACTIVE'
            LIMIT 1
            """,
            (receiver_user_id,),
        ).fetchone()
        if not row:
            return None
        acct_id = row["account_id"]
        conn.execute(
            "UPDATE payment_accounts SET balance = ROUND(balance + ?, 2) WHERE account_id = ?",
            (amount, acct_id),
        )
        updated = conn.execute(
            "SELECT balance FROM payment_accounts WHERE account_id = ?", (acct_id,)
        ).fetchone()
        conn.commit()
        return float(updated["balance"]) if updated else None


def create_transaction_record(
    user_id: str,
    merchant_id: str,
    account_id: str,
    amount: float,
    confirmation_method: str,
    status: str,
    provider_transaction_id: Optional[str],
    failure_reason: Optional[str] = None,
    recipient_type: str = "MERCHANT",
    receiver_user_id: Optional[str] = None,
    db_path: Optional[Path] = None,
) -> Dict[str, Any]:
    txn_id = f"TXN-{uuid.uuid4().hex[:10].upper()}"
    created_at = _now_iso()
    with get_connection(db_path) as conn:
        conn.execute(
            """
            INSERT INTO transactions
                (transaction_id, user_id, merchant_id, receiver_user_id, recipient_type,
                 account_id, amount, currency, confirmation_method, status,
                 provider_transaction_id, failure_reason, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                txn_id,
                user_id,
                merchant_id,
                receiver_user_id,
                recipient_type,
                account_id,
                amount,
                TOKEN_SYMBOL,
                confirmation_method,
                status,
                provider_transaction_id,
                failure_reason,
                created_at,
            ),
        )
        conn.commit()
        row = conn.execute(
            """
            SELECT t.*,
                   CASE WHEN t.recipient_type = 'CUSTOMER' AND rec.name IS NOT NULL
                        THEN rec.name || ' (' || t.receiver_user_id || ')'
                        ELSE m.merchant_name
                   END AS merchant_name,
                   p.bank_name, p.masked_account
            FROM transactions t
            JOIN merchants m ON m.merchant_id = t.merchant_id
            LEFT JOIN users rec ON rec.user_id = t.receiver_user_id
            JOIN payment_accounts p ON p.account_id = t.account_id
            WHERE t.transaction_id = ?
            """,
            (txn_id,),
        ).fetchone()
        return dict(row)


def list_user_transactions(user_id: str, limit: int = 20, db_path: Optional[Path] = None) -> List[Dict[str, Any]]:
    with get_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT t.*,
                   CASE WHEN t.recipient_type = 'CUSTOMER' AND rec.name IS NOT NULL
                        THEN rec.name || ' (' || t.receiver_user_id || ')'
                        ELSE m.merchant_name
                   END AS merchant_name,
                   p.bank_name, p.masked_account
            FROM transactions t
            JOIN merchants m ON m.merchant_id = t.merchant_id
            LEFT JOIN users rec ON rec.user_id = t.receiver_user_id
            JOIN payment_accounts p ON p.account_id = t.account_id
            WHERE t.user_id = ? OR t.receiver_user_id = ?
            ORDER BY t.created_at DESC
            LIMIT ?
            """,
            (user_id, user_id, limit),
        ).fetchall()
        return [dict(r) for r in rows]


def list_user_audit_logs(user_id: str, limit: int = 25, db_path: Optional[Path] = None) -> List[Dict[str, Any]]:
    with get_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT log_id, authentication_type, result, detail, timestamp, terminal_id
            FROM authentication_logs
            WHERE user_id = ?
            ORDER BY timestamp DESC
            LIMIT ?
            """,
            (user_id, limit),
        ).fetchall()
        return [dict(r) for r in rows]


def get_database_overview(db_path: Optional[Path] = None) -> Dict[str, Any]:
    """Return a sanitized inspection view of Customer, Merchant, Wallet, Transaction, and Audit tables."""
    from app.config import DB_PATH

    target_path = Path(db_path) if db_path is not None else DB_PATH
    resolved = str(target_path)
    if not database_exists(db_path):
        return {
            "exists": False,
            "database_path": resolved,
            "engine": "SQLite 3",
            "counts": {},
            "customers": [],
            "merchants": [],
            "transactions": [],
            "audit_logs": [],
        }

    with get_connection(db_path) as conn:
        customers_raw = conn.execute(
            """
            SELECT u.user_id, u.name, u.mobile_masked, u.dob, u.password_hash,
                   u.kyc_reference, u.kyc_status, u.status, u.failed_attempts, u.created_at,
                   u.palm_template_encrypted, u.palm_mode, u.palm_handedness,
                   u.registered_gesture, COALESCE(u.initial_tokens_credited, 0) AS initial_tokens_credited,
                   k.aadhaar_masked,
                   p.account_id AS wallet_id, p.masked_account AS wallet_address,
                   COALESCE(p.balance, 0.0) AS wallet_balance,
                   COALESCE(p.currency, 'NR') AS currency,
                   b.face_image_encrypted, b.version AS face_version
            FROM users u
            LEFT JOIN kyc_records k ON k.user_id = u.user_id
            LEFT JOIN payment_accounts p
              ON p.user_id = u.user_id AND p.account_type = 'TOKEN_WALLET' AND p.status = 'ACTIVE'
            LEFT JOIN biometric_templates b
              ON b.user_id = u.user_id AND b.status = 'ACTIVE'
            ORDER BY u.created_at DESC
            """
        ).fetchall()

        customers = []
        for r in customers_raw:
            row = dict(r)
            pw = row.pop("password_hash", None)
            row["password_hash_preview"] = f"{pw[:28]}..." if pw else "Not set (legacy)"
            row["has_palm"] = bool(row.pop("palm_template_encrypted", None))
            row.pop("face_image_encrypted", None)
            row["has_biometric"] = bool(row.get("face_version"))
            row["face_image"] = None
            customers.append(row)

        merchants_raw = conn.execute(
            """
            SELECT merchant_id, merchant_name, category, email, mobile_masked,
                   gstin_masked, provider_reference, password_hash,
                   COALESCE(wallet_balance, 0.0) AS wallet_balance,
                   failed_attempts, status, created_at
            FROM merchants
            ORDER BY created_at DESC, merchant_id ASC
            """
        ).fetchall()

        merchants = []
        for r in merchants_raw:
            row = dict(r)
            pw = row.pop("password_hash", None)
            row["password_hash_preview"] = f"{pw[:28]}..." if pw else "Not set"
            merchants.append(row)

        transactions = [
            dict(r)
            for r in conn.execute(
                """
                SELECT t.transaction_id, t.user_id, u.name AS customer_name,
                       t.merchant_id, m.merchant_name, t.amount, t.currency,
                       t.confirmation_method, t.status, t.provider_transaction_id, t.created_at
                FROM transactions t
                LEFT JOIN users u ON u.user_id = t.user_id
                LEFT JOIN merchants m ON m.merchant_id = t.merchant_id
                ORDER BY t.created_at DESC
                LIMIT 50
                """
            ).fetchall()
        ]

        audit_logs = [
            dict(r)
            for r in conn.execute(
                """
                SELECT log_id, user_id, authentication_type, result, detail, timestamp, terminal_id
                FROM authentication_logs
                ORDER BY timestamp DESC
                LIMIT 50
                """
            ).fetchall()
        ]

        security_alerts = [
            dict(r)
            for r in conn.execute(
                """
                SELECT alert_id, user_id, severity, category, message, acknowledged, created_at
                FROM security_alerts
                ORDER BY acknowledged ASC, created_at DESC
                LIMIT 50
                """
            ).fetchall()
        ]

        counts = {}
        for tbl in (
            "users",
            "merchants",
            "kyc_records",
            "biometric_templates",
            "payment_accounts",
            "transactions",
            "authentication_logs",
            "security_alerts",
        ):
            counts[tbl] = conn.execute(f"SELECT COUNT(*) AS cnt FROM {tbl}").fetchone()["cnt"]

        volume_row = conn.execute(
            "SELECT COALESCE(SUM(amount), 0.0) AS vol FROM transactions WHERE status = 'SUCCESS'"
        ).fetchone()
        active_alerts_row = conn.execute(
            "SELECT COUNT(*) AS cnt FROM security_alerts WHERE acknowledged = 0"
        ).fetchone()
        locked_users_row = conn.execute(
            "SELECT COUNT(*) AS cnt FROM users WHERE status != 'ACTIVE' OR locked_until > ?",
            (int(time.time()),),
        ).fetchone()

        return {
            "exists": True,
            "database_path": resolved,
            "engine": "SQLite 3",
            "counts": counts,
            "kpis": {
                "total_nr_volume": round(float(volume_row["vol"]), 2),
                "active_alerts": int(active_alerts_row["cnt"]),
                "locked_users": int(locked_users_row["cnt"]),
            },
            "customers": customers,
            "merchants": merchants,
            "transactions": transactions,
            "audit_logs": audit_logs,
            "security_alerts": security_alerts,
        }


def is_face_auth_jti_used(jti: str, db_path: Optional[Path] = None) -> bool:
    """Return True if a face_auth_token JTI has already been consumed."""
    with get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT 1 FROM used_face_tokens WHERE jti = ? LIMIT 1", (jti,)
        ).fetchone()
        return row is not None


def consume_face_auth_jti(
    jti: str, user_id: str, expires_at: int, db_path: Optional[Path] = None
) -> bool:
    """Record single-use face_auth_token JTI; return False on replay."""
    now_ts = int(time.time())
    now_iso = _now_iso()
    with get_connection(db_path) as conn:
        conn.execute("DELETE FROM used_face_tokens WHERE expires_at < ?", (now_ts - 60,))
        try:
            conn.execute(
                """
                INSERT INTO used_face_tokens (jti, user_id, expires_at, used_at)
                VALUES (?, ?, ?, ?)
                """,
                (jti, user_id, expires_at, now_iso),
            )
            conn.commit()
            return True
        except Exception:
            return False


def create_liveness_challenge(
    challenge_type: str,
    prompt: str,
    user_id: Optional[str] = None,
    ttl_seconds: int = 90,
    db_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """Create a short-lived single-use server liveness challenge."""
    challenge_id = f"LIV-{uuid.uuid4().hex[:12].upper()}"
    expires_at = int(time.time()) + ttl_seconds
    created_at = _now_iso()
    with get_connection(db_path) as conn:
        conn.execute("DELETE FROM liveness_challenges WHERE expires_at < ?", (int(time.time()) - 120,))
        conn.execute(
            """
            INSERT INTO liveness_challenges
                (challenge_id, user_id, challenge_type, prompt, expires_at, used, created_at)
            VALUES (?, ?, ?, ?, ?, 0, ?)
            """,
            (challenge_id, user_id, challenge_type, prompt, expires_at, created_at),
        )
        conn.commit()
    return {
        "challenge_id": challenge_id,
        "challenge_type": challenge_type,
        "prompt": prompt,
        "expires_at": expires_at,
    }


def consume_liveness_challenge(
    challenge_id: str, db_path: Optional[Path] = None
) -> Optional[Dict[str, Any]]:
    """Atomically verify and consume an active liveness challenge."""
    now_ts = int(time.time())
    with get_connection(db_path) as conn:
        row = conn.execute(
            """
            SELECT challenge_id, user_id, challenge_type, prompt, expires_at, used
            FROM liveness_challenges
            WHERE challenge_id = ?
            """,
            (challenge_id,),
        ).fetchone()
        if not row or row["used"] or int(row["expires_at"]) < now_ts:
            return None
        cur = conn.execute(
            "UPDATE liveness_challenges SET used = 1 WHERE challenge_id = ? AND used = 0",
            (challenge_id,),
        )
        conn.commit()
        if cur.rowcount == 0:
            return None
        return dict(row)


def update_user_profile(
    user_id: str,
    name: Optional[str] = None,
    password: Optional[str] = None,
    gesture: Optional[str] = None,
    palm_mode: Optional[str] = None,
    db_path: Optional[Path] = None,
) -> Optional[Dict[str, Any]]:
    """Update allowed self-service profile and security preferences."""
    with get_connection(db_path) as conn:
        if name and len(name.strip()) >= 2:
            conn.execute("UPDATE users SET name = ? WHERE user_id = ?", (name.strip(), user_id))
        if password:
            conn.execute(
                "UPDATE users SET password_hash = ? WHERE user_id = ?",
                (hash_password(password), user_id),
            )
        if gesture:
            conn.execute(
                "UPDATE users SET registered_gesture = ? WHERE user_id = ?",
                (gesture.strip().upper(), user_id),
            )
        if palm_mode and palm_mode.strip().upper() in {"CAMERA", "SENSOR"}:
            conn.execute(
                "UPDATE users SET palm_mode = ? WHERE user_id = ?",
                (palm_mode.strip().upper(), user_id),
            )
        conn.commit()
    return get_user_by_id(user_id, db_path=db_path)


def admin_set_user_status(
    user_id: str,
    status: str,
    unlock: bool = True,
    db_path: Optional[Path] = None,
) -> Optional[Dict[str, Any]]:
    """Allow host admin to lock/suspend or reactivate/unlock a customer account."""
    normalized = status.strip().upper()
    if normalized not in {"ACTIVE", "LOCKED", "SUSPENDED"}:
        return None
    with get_connection(db_path) as conn:
        if normalized == "ACTIVE" and unlock:
            cur = conn.execute(
                "UPDATE users SET status = 'ACTIVE', failed_attempts = 0, locked_until = 0 WHERE user_id = ?",
                (user_id,),
            )
        else:
            cur = conn.execute(
                "UPDATE users SET status = ? WHERE user_id = ?",
                (normalized, user_id),
            )
        conn.commit()
        if cur.rowcount == 0:
            return None
    return get_user_by_id(user_id, db_path=db_path)


def admin_set_merchant_status(
    merchant_id: str, status: str, db_path: Optional[Path] = None
) -> Optional[Dict[str, Any]]:
    normalized = status.strip().upper()
    if normalized not in {"ACTIVE", "SUSPENDED"}:
        return None
    with get_connection(db_path) as conn:
        cur = conn.execute(
            "UPDATE merchants SET status = ?, failed_attempts = 0, locked_until = 0 WHERE merchant_id = ?",
            (normalized, merchant_id),
        )
        conn.commit()
        if cur.rowcount == 0:
            return None
        row = conn.execute(
            "SELECT merchant_id, merchant_name, status FROM merchants WHERE merchant_id = ?",
            (merchant_id,),
        ).fetchone()
        return dict(row) if row else None


def admin_adjust_wallet_tokens(
    user_id: str, delta: float, reason: str, db_path: Optional[Path] = None
) -> Optional[Dict[str, Any]]:
    """Atomically adjust a customer's demo NR Coin Wallet with an immutable ledger record."""
    now_iso = _now_iso()
    with get_connection(db_path) as conn:
        conn.execute("BEGIN IMMEDIATE")
        try:
            acct = conn.execute(
                """
                SELECT account_id, balance, masked_account, currency
                FROM payment_accounts
                WHERE user_id = ? AND account_type = 'TOKEN_WALLET' AND status = 'ACTIVE'
                LIMIT 1
                """,
                (user_id,),
            ).fetchone()
            if not acct:
                conn.rollback()
                return None
            new_bal = round(float(acct["balance"]) + float(delta), 2)
            if new_bal < 0:
                conn.rollback()
                raise ValueError("Adjustment would make NR wallet balance negative.")
            conn.execute(
                "UPDATE payment_accounts SET balance = ? WHERE account_id = ?",
                (new_bal, acct["account_id"]),
            )
            conn.execute(
                """
                INSERT INTO wallet_ledger
                    (ledger_id, account_id, owner_id, owner_type, entry_type,
                     amount, balance_after, reference_txn_id, reason, created_at)
                VALUES (?, ?, ?, 'CUSTOMER', 'ADMIN_ADJUST', ?, ?, NULL, ?, ?)
                """,
                (
                    f"LDG-{uuid.uuid4().hex[:10].upper()}",
                    acct["account_id"],
                    user_id,
                    round(float(delta), 2),
                    new_bal,
                    reason[:200] or "Admin demo token adjustment",
                    now_iso,
                ),
            )
            conn.commit()
            return {
                "account_id": acct["account_id"],
                "masked_account": acct["masked_account"],
                "previous_balance": float(acct["balance"]),
                "delta": round(float(delta), 2),
                "new_balance": new_bal,
                "currency": acct["currency"],
            }
        except Exception:
            conn.rollback()
            raise


def execute_atomic_payment(
    *,
    user_id: str,
    account_id: str,
    merchant_id: str,
    amount: float,
    confirmation_method: str,
    provider_transaction_id: str,
    jti: str,
    jti_expires_at: int,
    recipient_type: str = "MERCHANT",
    receiver_user_id: Optional[str] = None,
    idempotency_key: Optional[str] = None,
    payment_request_id: Optional[str] = None,
    db_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """Perform duplicate check, JTI consume, debit, credit, txn insert, and ledger write atomically."""
    now_ts = int(time.time())
    now_iso = _now_iso()
    amount = round(float(amount), 2)
    idem = (idempotency_key or "").strip() or None

    with get_connection(db_path) as conn:
        conn.execute("BEGIN IMMEDIATE")
        try:
            # 1. Idempotency check (return exact original receipt without double-debiting!)
            if idem:
                existing_idem = conn.execute(
                    "SELECT response_json FROM idempotency_keys WHERE idem_key = ? AND user_id = ?",
                    (idem, user_id),
                ).fetchone()
                if existing_idem:
                    conn.rollback()
                    cached = json.loads(existing_idem["response_json"])
                    cached["idempotent_replay"] = True
                    return cached

            # 2. Consume single-use face_auth_token JTI atomically
            conn.execute("DELETE FROM used_face_tokens WHERE expires_at < ?", (now_ts - 60,))
            try:
                conn.execute(
                    "INSERT INTO used_face_tokens (jti, user_id, expires_at, used_at) VALUES (?, ?, ?, ?)",
                    (jti, user_id, jti_expires_at, now_iso),
                )
            except Exception as exc:
                conn.rollback()
                raise PermissionError("Face authorization token has already been used. Scan your face again.") from exc

            # 3. Debit sender account atomically if sufficient funds
            cur = conn.execute(
                """
                UPDATE payment_accounts
                SET balance = ROUND(balance - ?, 2)
                WHERE account_id = ? AND user_id = ? AND status = 'ACTIVE' AND balance >= ?
                """,
                (amount, account_id, user_id, amount),
            )
            if cur.rowcount == 0:
                conn.rollback()
                raise ValueError(f"Insufficient {TOKEN_SYMBOL} token balance in selected account.")

            sender_bal_row = conn.execute(
                "SELECT balance FROM payment_accounts WHERE account_id = ?", (account_id,)
            ).fetchone()
            new_balance = float(sender_bal_row["balance"])

            # 4. Credit recipient (P2P customer or merchant)
            if recipient_type == "CUSTOMER" and receiver_user_id:
                rec_acct = conn.execute(
                    """
                    SELECT account_id, balance FROM payment_accounts
                    WHERE user_id = ? AND account_type = 'TOKEN_WALLET' AND status = 'ACTIVE'
                    LIMIT 1
                    """,
                    (receiver_user_id,),
                ).fetchone()
                if not rec_acct:
                    conn.rollback()
                    raise ValueError("Receiver does not have an active NR Coin Wallet.")
                conn.execute(
                    "UPDATE payment_accounts SET balance = ROUND(balance + ?, 2) WHERE account_id = ?",
                    (amount, rec_acct["account_id"]),
                )
                rec_new_bal = round(float(rec_acct["balance"]) + amount, 2)
                conn.execute(
                    """
                    INSERT INTO wallet_ledger
                        (ledger_id, account_id, owner_id, owner_type, entry_type,
                         amount, balance_after, reference_txn_id, reason, created_at)
                    VALUES (?, ?, ?, 'CUSTOMER', 'P2P_CREDIT', ?, ?, ?, 'Incoming P2P transfer', ?)
                    """,
                    (
                        f"LDG-{uuid.uuid4().hex[:10].upper()}",
                        rec_acct["account_id"],
                        receiver_user_id,
                        amount,
                        rec_new_bal,
                        provider_transaction_id,
                        now_iso,
                    ),
                )
            else:
                m_cur = conn.execute(
                    """
                    UPDATE merchants
                    SET wallet_balance = ROUND(COALESCE(wallet_balance, 0.0) + ?, 2)
                    WHERE merchant_id = ? AND status = 'ACTIVE'
                    """,
                    (amount, merchant_id),
                )
                if m_cur.rowcount == 0:
                    conn.rollback()
                    raise ValueError("Selected merchant is invalid or inactive.")
                m_bal_row = conn.execute(
                    "SELECT wallet_balance FROM merchants WHERE merchant_id = ?", (merchant_id,)
                ).fetchone()
                conn.execute(
                    """
                    INSERT INTO wallet_ledger
                        (ledger_id, account_id, owner_id, owner_type, entry_type,
                         amount, balance_after, reference_txn_id, reason, created_at)
                    VALUES (?, ?, ?, 'MERCHANT', 'MERCHANT_CREDIT', ?, ?, ?, 'Customer payment settlement', ?)
                    """,
                    (
                        f"LDG-{uuid.uuid4().hex[:10].upper()}",
                        merchant_id,
                        merchant_id,
                        amount,
                        float(m_bal_row["wallet_balance"]),
                        provider_transaction_id,
                        now_iso,
                    ),
                )

            # 5. Insert transaction record + sender ledger debit
            txn_id = f"TXN-{uuid.uuid4().hex[:10].upper()}"
            conn.execute(
                """
                INSERT INTO transactions
                    (transaction_id, user_id, merchant_id, receiver_user_id, recipient_type,
                     account_id, amount, currency, confirmation_method, status,
                     provider_transaction_id, failure_reason, refunded, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'SUCCESS', ?, NULL, 0, ?)
                """,
                (
                    txn_id,
                    user_id,
                    merchant_id,
                    receiver_user_id,
                    recipient_type,
                    account_id,
                    amount,
                    TOKEN_SYMBOL,
                    confirmation_method,
                    provider_transaction_id,
                    now_iso,
                ),
            )
            conn.execute(
                """
                INSERT INTO wallet_ledger
                    (ledger_id, account_id, owner_id, owner_type, entry_type,
                     amount, balance_after, reference_txn_id, reason, created_at)
                VALUES (?, ?, ?, 'CUSTOMER', 'PAYMENT_DEBIT', ?, ?, ?, ?, ?)
                """,
                (
                    f"LDG-{uuid.uuid4().hex[:10].upper()}",
                    account_id,
                    user_id,
                    -amount,
                    new_balance,
                    txn_id,
                    f"Payment to {receiver_user_id or merchant_id}",
                    now_iso,
                ),
            )

            # 6. Mark MerchantPay request as PAID if linked
            if payment_request_id:
                conn.execute(
                    "UPDATE payment_requests SET status = 'PAID', paid_txn_id = ? WHERE request_id = ? AND status = 'PENDING'",
                    (txn_id, payment_request_id),
                )

            txn_row = conn.execute(
                """
                SELECT t.*,
                       CASE WHEN t.recipient_type = 'CUSTOMER' AND rec.name IS NOT NULL
                            THEN rec.name || ' (' || t.receiver_user_id || ')'
                            ELSE m.merchant_name
                       END AS merchant_name,
                       p.bank_name, p.masked_account
                FROM transactions t
                JOIN merchants m ON m.merchant_id = t.merchant_id
                LEFT JOIN users rec ON rec.user_id = t.receiver_user_id
                JOIN payment_accounts p ON p.account_id = t.account_id
                WHERE t.transaction_id = ?
                """,
                (txn_id,),
            ).fetchone()
            result = {
                "transaction": dict(txn_row),
                "remaining_balance": new_balance,
                "idempotent_replay": False,
            }

            if idem:
                conn.execute(
                    """
                    INSERT INTO idempotency_keys (idem_key, user_id, transaction_id, response_json, created_at)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (idem, user_id, txn_id, json.dumps(result), now_iso),
                )

            conn.commit()
            return result
        except Exception:
            conn.rollback()
            raise


def refund_transaction(
    txn_id: str,
    actor_merchant_id: Optional[str] = None,
    reason: str = "Demo refund",
    db_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """Atomically refund a completed MerchantPay transaction back to the customer account."""
    now_iso = _now_iso()
    with get_connection(db_path) as conn:
        conn.execute("BEGIN IMMEDIATE")
        try:
            txn = conn.execute(
                "SELECT * FROM transactions WHERE transaction_id = ?", (txn_id,)
            ).fetchone()
            if not txn:
                conn.rollback()
                raise LookupError("Transaction not found.")
            if actor_merchant_id and txn["merchant_id"] != actor_merchant_id:
                conn.rollback()
                raise PermissionError("You can only refund transactions belonging to your merchant account.")
            if txn["status"] != "SUCCESS" or txn["recipient_type"] != "MERCHANT":
                conn.rollback()
                raise ValueError("Only completed merchant transactions can be refunded.")
            if int(txn["refunded"] or 0) == 1:
                conn.rollback()
                raise ValueError("This transaction has already been refunded.")

            amt = round(float(txn["amount"]), 2)
            # Debit merchant balance if available
            m_cur = conn.execute(
                """
                UPDATE merchants
                SET wallet_balance = ROUND(wallet_balance - ?, 2)
                WHERE merchant_id = ? AND wallet_balance >= ?
                """,
                (amt, txn["merchant_id"], amt),
            )
            if m_cur.rowcount == 0:
                conn.rollback()
                raise ValueError("Merchant wallet has insufficient NR balance to issue this refund.")

            # Credit original customer account
            conn.execute(
                "UPDATE payment_accounts SET balance = ROUND(balance + ?, 2) WHERE account_id = ?",
                (amt, txn["account_id"]),
            )
            cust_bal = float(
                conn.execute(
                    "SELECT balance FROM payment_accounts WHERE account_id = ?", (txn["account_id"],)
                ).fetchone()["balance"]
            )
            merch_bal = float(
                conn.execute(
                    "SELECT wallet_balance FROM merchants WHERE merchant_id = ?", (txn["merchant_id"],)
                ).fetchone()["wallet_balance"]
            )

            conn.execute(
                "UPDATE transactions SET refunded = 1 WHERE transaction_id = ?", (txn_id,)
            )
            refund_txn_id = f"RFD-{uuid.uuid4().hex[:10].upper()}"
            conn.execute(
                """
                INSERT INTO transactions
                    (transaction_id, user_id, merchant_id, receiver_user_id, recipient_type,
                     account_id, amount, currency, confirmation_method, status,
                     provider_transaction_id, failure_reason, refund_of_txn_id, refunded, created_at)
                VALUES (?, ?, ?, NULL, 'MERCHANT', ?, ?, ?, 'MERCHANT_REFUND', 'REFUNDED', ?, NULL, ?, 0, ?)
                """,
                (
                    refund_txn_id,
                    txn["user_id"],
                    txn["merchant_id"],
                    txn["account_id"],
                    amt,
                    TOKEN_SYMBOL,
                    f"NR-RFD-{uuid.uuid4().hex[:8].upper()}",
                    txn_id,
                    now_iso,
                ),
            )
            conn.execute(
                """
                INSERT INTO wallet_ledger
                    (ledger_id, account_id, owner_id, owner_type, entry_type,
                     amount, balance_after, reference_txn_id, reason, created_at)
                VALUES (?, ?, ?, 'CUSTOMER', 'REFUND_CREDIT', ?, ?, ?, ?, ?)
                """,
                (
                    f"LDG-{uuid.uuid4().hex[:10].upper()}",
                    txn["account_id"],
                    txn["user_id"],
                    amt,
                    cust_bal,
                    refund_txn_id,
                    reason[:180],
                    now_iso,
                ),
            )
            conn.execute(
                """
                INSERT INTO wallet_ledger
                    (ledger_id, account_id, owner_id, owner_type, entry_type,
                     amount, balance_after, reference_txn_id, reason, created_at)
                VALUES (?, ?, ?, 'MERCHANT', 'REFUND_DEBIT', ?, ?, ?, ?, ?)
                """,
                (
                    f"LDG-{uuid.uuid4().hex[:10].upper()}",
                    txn["merchant_id"],
                    txn["merchant_id"],
                    -amt,
                    merch_bal,
                    refund_txn_id,
                    reason[:180],
                    now_iso,
                ),
            )
            conn.commit()
            return {
                "refund_transaction_id": refund_txn_id,
                "original_transaction_id": txn_id,
                "amount": amt,
                "currency": TOKEN_SYMBOL,
                "merchant_balance": merch_bal,
                "customer_balance": cust_bal,
                "status": "REFUNDED",
            }
        except Exception:
            conn.rollback()
            raise


def create_payment_request(
    merchant_id: str,
    amount: float,
    note: str = "",
    ttl_seconds: int = 900,
    db_path: Optional[Path] = None,
) -> Dict[str, Any]:
    req_id = f"REQ-{uuid.uuid4().hex[:8].upper()}"
    now_iso = _now_iso()
    expires_at = int(time.time()) + ttl_seconds
    amt = round(float(amount), 2)
    with get_connection(db_path) as conn:
        conn.execute(
            """
            INSERT INTO payment_requests
                (request_id, merchant_id, amount, currency, note, status, expires_at, created_at)
            VALUES (?, ?, ?, ?, ?, 'PENDING', ?, ?)
            """,
            (req_id, merchant_id, amt, TOKEN_SYMBOL, note[:140], expires_at, now_iso),
        )
        conn.commit()
        row = conn.execute(
            "SELECT * FROM payment_requests WHERE request_id = ?", (req_id,)
        ).fetchone()
        return dict(row)


def list_merchant_payment_requests(
    merchant_id: str, limit: int = 25, db_path: Optional[Path] = None
) -> List[Dict[str, Any]]:
    now_ts = int(time.time())
    with get_connection(db_path) as conn:
        conn.execute(
            "UPDATE payment_requests SET status = 'EXPIRED' WHERE status = 'PENDING' AND expires_at < ?",
            (now_ts,),
        )
        conn.commit()
        rows = conn.execute(
            """
            SELECT * FROM payment_requests
            WHERE merchant_id = ?
            ORDER BY created_at DESC
            LIMIT ?
            """,
            (merchant_id, limit),
        ).fetchall()
        return [dict(r) for r in rows]


def cancel_payment_request(
    merchant_id: str, request_id: str, db_path: Optional[Path] = None
) -> Optional[Dict[str, Any]]:
    with get_connection(db_path) as conn:
        cur = conn.execute(
            "UPDATE payment_requests SET status = 'CANCELLED' WHERE request_id = ? AND merchant_id = ? AND status = 'PENDING'",
            (request_id, merchant_id),
        )
        conn.commit()
        if cur.rowcount == 0:
            return None
        row = conn.execute(
            "SELECT * FROM payment_requests WHERE request_id = ?", (request_id,)
        ).fetchone()
        return dict(row) if row else None


def list_wallet_ledger(
    owner_id: str, limit: int = 30, db_path: Optional[Path] = None
) -> List[Dict[str, Any]]:
    with get_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT * FROM wallet_ledger
            WHERE owner_id = ?
            ORDER BY created_at DESC
            LIMIT ?
            """,
            (owner_id, limit),
        ).fetchall()
        return [dict(r) for r in rows]
