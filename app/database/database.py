"""SQLite database initialization and connection helpers."""

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator, Optional

from app.config import DB_PATH


def _resolve_db_path(db_path: Optional[Path] = None) -> Path:
    path = Path(db_path) if db_path is not None else DB_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


@contextmanager
def get_connection(db_path: Optional[Path] = None) -> Iterator[sqlite3.Connection]:
    """Yield a SQLite connection with foreign keys and Row factory enabled."""
    conn = sqlite3.connect(str(_resolve_db_path(db_path)))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    try:
        yield conn
    finally:
        conn.close()


def init_db(db_path: Optional[Path] = None) -> None:
    """Create FacePay schema tables and seed default demo merchants."""
    with get_connection(db_path) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                user_id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                mobile_masked TEXT NOT NULL,
                mobile_hash TEXT NOT NULL UNIQUE,
                dob TEXT NOT NULL,
                password_hash TEXT,
                palm_template_encrypted TEXT,
                palm_mode TEXT NOT NULL DEFAULT 'CAMERA',
                palm_handedness TEXT,
                registered_gesture TEXT,
                initial_tokens_credited INTEGER NOT NULL DEFAULT 0,
                biometric_consent_at TEXT,
                last_login_at TEXT,
                kyc_reference TEXT,
                kyc_status TEXT NOT NULL DEFAULT 'PENDING',
                status TEXT NOT NULL DEFAULT 'ACTIVE',
                failed_attempts INTEGER NOT NULL DEFAULT 0,
                locked_until INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS kyc_records (
                kyc_id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL UNIQUE,
                aadhaar_hash TEXT NOT NULL UNIQUE,
                aadhaar_encrypted TEXT NOT NULL,
                aadhaar_masked TEXT NOT NULL,
                consent_accepted INTEGER NOT NULL DEFAULT 1,
                verification_mode TEXT NOT NULL DEFAULT 'SIMULATED_UIDAI_KYC',
                verified_at TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS biometric_templates (
                template_id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                face_template_encrypted TEXT NOT NULL,
                face_image_encrypted TEXT,
                liveness_score REAL NOT NULL,
                version INTEGER NOT NULL DEFAULT 1,
                status TEXT NOT NULL DEFAULT 'ACTIVE',
                created_at TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS payment_accounts (
                account_id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                provider_reference TEXT NOT NULL,
                bank_name TEXT NOT NULL,
                masked_account TEXT NOT NULL,
                upi_handle TEXT NOT NULL,
                account_type TEXT NOT NULL DEFAULT 'TOKEN_WALLET',
                currency TEXT NOT NULL DEFAULT 'NR',
                balance REAL NOT NULL DEFAULT 1000.0,
                status TEXT NOT NULL DEFAULT 'ACTIVE',
                FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS merchants (
                merchant_id TEXT PRIMARY KEY,
                merchant_name TEXT NOT NULL,
                category TEXT NOT NULL,
                provider_reference TEXT NOT NULL,
                email TEXT UNIQUE,
                mobile_masked TEXT,
                gstin_masked TEXT,
                gstin_hash TEXT,
                password_hash TEXT,
                wallet_balance REAL NOT NULL DEFAULT 0.0,
                failed_attempts INTEGER NOT NULL DEFAULT 0,
                locked_until INTEGER NOT NULL DEFAULT 0,
                created_at TEXT,
                status TEXT NOT NULL DEFAULT 'ACTIVE'
            );

            CREATE TABLE IF NOT EXISTS transactions (
                transaction_id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                merchant_id TEXT NOT NULL,
                receiver_user_id TEXT,
                recipient_type TEXT NOT NULL DEFAULT 'MERCHANT',
                account_id TEXT NOT NULL,
                amount REAL NOT NULL,
                currency TEXT NOT NULL DEFAULT 'NR',
                confirmation_method TEXT NOT NULL,
                status TEXT NOT NULL,
                provider_transaction_id TEXT,
                failure_reason TEXT,
                created_at TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users(user_id),
                FOREIGN KEY (merchant_id) REFERENCES merchants(merchant_id),
                FOREIGN KEY (account_id) REFERENCES payment_accounts(account_id)
            );

            CREATE TABLE IF NOT EXISTS authentication_logs (
                log_id TEXT PRIMARY KEY,
                user_id TEXT,
                authentication_type TEXT NOT NULL,
                result TEXT NOT NULL,
                detail TEXT,
                timestamp TEXT NOT NULL,
                terminal_id TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS security_alerts (
                alert_id TEXT PRIMARY KEY,
                user_id TEXT,
                severity TEXT NOT NULL,
                category TEXT NOT NULL,
                message TEXT NOT NULL,
                acknowledged INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS used_face_tokens (
                jti TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                expires_at INTEGER NOT NULL,
                used_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS liveness_challenges (
                challenge_id TEXT PRIMARY KEY,
                user_id TEXT,
                challenge_type TEXT NOT NULL,
                prompt TEXT NOT NULL,
                expires_at INTEGER NOT NULL,
                used INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS wallet_ledger (
                ledger_id TEXT PRIMARY KEY,
                account_id TEXT NOT NULL,
                owner_id TEXT NOT NULL,
                owner_type TEXT NOT NULL,
                entry_type TEXT NOT NULL,
                amount REAL NOT NULL,
                balance_after REAL NOT NULL,
                reference_txn_id TEXT,
                reason TEXT,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS payment_requests (
                request_id TEXT PRIMARY KEY,
                merchant_id TEXT NOT NULL,
                amount REAL NOT NULL,
                currency TEXT NOT NULL DEFAULT 'NR',
                note TEXT,
                status TEXT NOT NULL DEFAULT 'PENDING',
                paid_txn_id TEXT,
                expires_at INTEGER NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY (merchant_id) REFERENCES merchants(merchant_id)
            );

            CREATE TABLE IF NOT EXISTS idempotency_keys (
                idem_key TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                transaction_id TEXT,
                response_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            """
        )

        from datetime import datetime, timezone
        from app.security.encryption import hash_password, mask_gstin

        now_iso = datetime.now(timezone.utc).isoformat()
        demo_pw_hash = hash_password("Merchant@123")

        # Lightweight schema migrations for pre-existing databases.
        user_cols = {
            row["name"] for row in conn.execute("PRAGMA table_info(users)").fetchall()
        }
        for u_col in (
            ("password_hash", "TEXT"),
            ("palm_template_encrypted", "TEXT"),
            ("palm_mode", "TEXT NOT NULL DEFAULT 'CAMERA'"),
            ("palm_handedness", "TEXT"),
            ("registered_gesture", "TEXT"),
            ("initial_tokens_credited", "INTEGER NOT NULL DEFAULT 0"),
            ("biometric_consent_at", "TEXT"),
            ("last_login_at", "TEXT"),
        ):
            if u_col[0] not in user_cols:
                conn.execute(f"ALTER TABLE users ADD COLUMN {u_col[0]} {u_col[1]}")

        txn_cols = {
            row["name"] for row in conn.execute("PRAGMA table_info(transactions)").fetchall()
        }
        if "receiver_user_id" not in txn_cols:
            conn.execute("ALTER TABLE transactions ADD COLUMN receiver_user_id TEXT")
        if "recipient_type" not in txn_cols:
            conn.execute(
                "ALTER TABLE transactions ADD COLUMN recipient_type TEXT NOT NULL DEFAULT 'MERCHANT'"
            )
        if "refund_of_txn_id" not in txn_cols:
            conn.execute("ALTER TABLE transactions ADD COLUMN refund_of_txn_id TEXT")
        if "refunded" not in txn_cols:
            conn.execute("ALTER TABLE transactions ADD COLUMN refunded INTEGER NOT NULL DEFAULT 0")

        merch_cols = {
            row["name"] for row in conn.execute("PRAGMA table_info(merchants)").fetchall()
        }
        for col_def in (
            ("email", "TEXT"),
            ("mobile_masked", "TEXT"),
            ("gstin_masked", "TEXT"),
            ("gstin_hash", "TEXT"),
            ("password_hash", "TEXT"),
            ("wallet_balance", "REAL NOT NULL DEFAULT 0.0"),
            ("failed_attempts", "INTEGER NOT NULL DEFAULT 0"),
            ("locked_until", "INTEGER NOT NULL DEFAULT 0"),
            ("created_at", "TEXT"),
        ):
            if col_def[0] not in merch_cols:
                conn.execute(f"ALTER TABLE merchants ADD COLUMN {col_def[0]} {col_def[1]}")

        merchants = [
            ("MERCH-CAFE-01", "Campus Bean Cafe", "Food & Beverage", "NR-MERCH-9012", "cafe@facepay.local", "98******11", mask_gstin("29ABCDE1234F1Z5"), demo_pw_hash, 0.0, now_iso, "ACTIVE"),
            ("MERCH-BOOK-02", "TechVerse Bookshop", "Books & Stationery", "NR-MERCH-9045", "books@facepay.local", "98******22", mask_gstin("29ABCDE5678G1Z9"), demo_pw_hash, 0.0, now_iso, "ACTIVE"),
            ("MERCH-MART-03", "Metro Fresh Mart", "Groceries", "NR-MERCH-9078", "mart@facepay.local", "98******33", mask_gstin("29ABCDE9012H1Z2"), demo_pw_hash, 0.0, now_iso, "ACTIVE"),
            ("MERCH-TRANS-04", "City Metro Kiosk", "Transit", "NR-MERCH-9103", "metro@facepay.local", "98******44", mask_gstin("29ABCDE3456J1Z7"), demo_pw_hash, 0.0, now_iso, "ACTIVE"),
            ("MERCH-P2P-DIRECT", "Customer P2P Transfer", "Peer-to-Peer", "NR-P2P-0001", None, None, None, None, 0.0, now_iso, "SYSTEM"),
        ]
        conn.executemany(
            """
            INSERT OR IGNORE INTO merchants
                (merchant_id, merchant_name, category, provider_reference, email,
                 mobile_masked, gstin_masked, password_hash, wallet_balance, created_at, status)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            merchants,
        )
        # Backfill demo merchant credentials on pre-existing rows missing password_hash.
        for m in merchants:
            conn.execute(
                """
                UPDATE merchants
                SET email = COALESCE(email, ?),
                    mobile_masked = COALESCE(mobile_masked, ?),
                    gstin_masked = COALESCE(gstin_masked, ?),
                    password_hash = COALESCE(password_hash, ?),
                    created_at = COALESCE(created_at, ?)
                WHERE merchant_id = ?
                """,
                (m[4], m[5], m[6], m[7], m[9], m[0]),
            )

        bio_cols = {
            row["name"]
            for row in conn.execute("PRAGMA table_info(biometric_templates)").fetchall()
        }
        if "face_image_encrypted" not in bio_cols:
            conn.execute("ALTER TABLE biometric_templates ADD COLUMN face_image_encrypted TEXT")
        # Privacy enforcement: purge any legacy raw facial images so only encrypted templates remain.
        conn.execute(
            "UPDATE biometric_templates SET face_image_encrypted = NULL WHERE face_image_encrypted IS NOT NULL"
        )

        cols = {
            row["name"]
            for row in conn.execute("PRAGMA table_info(payment_accounts)").fetchall()
        }
        if "currency" not in cols:
            conn.execute(
                "ALTER TABLE payment_accounts ADD COLUMN currency TEXT NOT NULL DEFAULT 'NR'"
            )
        if "balance" not in cols:
            conn.execute(
                "ALTER TABLE payment_accounts ADD COLUMN balance REAL NOT NULL DEFAULT 1000.0"
            )

        # Ensure NR Coin Wallet naming and reactivate masked bank options so users can pay via Wallet OR Banks.
        conn.execute(
            """
            UPDATE payment_accounts
            SET bank_name = 'NR Coin Wallet'
            WHERE account_type = 'TOKEN_WALLET' AND bank_name = 'NR Token Wallet'
            """
        )
        conn.execute(
            """
            UPDATE payment_accounts
            SET status = 'ACTIVE', currency = 'NR'
            WHERE account_type != 'TOKEN_WALLET' AND status = 'ARCHIVED'
            """
        )
        verified_users = conn.execute(
            """
            SELECT u.user_id, k.aadhaar_masked
            FROM users u
            LEFT JOIN kyc_records k ON k.user_id = u.user_id
            WHERE u.kyc_status = 'VERIFIED'
            """
        ).fetchall()
        import uuid

        for vu in verified_users:
            suffix = (vu["aadhaar_masked"] or "0000")[-4:]
            has_wallet = conn.execute(
                "SELECT 1 FROM payment_accounts WHERE user_id = ? AND account_type = 'TOKEN_WALLET' AND status = 'ACTIVE'",
                (vu["user_id"],),
            ).fetchone()
            if not has_wallet:
                conn.execute(
                    """
                    INSERT INTO payment_accounts
                        (account_id, user_id, provider_reference, bank_name,
                         masked_account, upi_handle, account_type, currency, balance, status)
                    VALUES (?, ?, ?, 'NR Coin Wallet', ?, ?, 'TOKEN_WALLET', 'NR', 1000.0, 'ACTIVE')
                    """,
                    (
                        f"NRW-{uuid.uuid4().hex[:8].upper()}",
                        vu["user_id"],
                        f"NR-VAULT-{uuid.uuid4().hex[:6].upper()}",
                        f"NR-WALLET-••••{suffix}",
                        f"nr.{suffix}@facepay",
                    ),
                )
            has_bank = conn.execute(
                "SELECT 1 FROM payment_accounts WHERE user_id = ? AND account_type != 'TOKEN_WALLET' AND status = 'ACTIVE'",
                (vu["user_id"],),
            ).fetchone()
            if not has_bank:
                bank_rows = [
                    (
                        f"BNK-{uuid.uuid4().hex[:8].upper()}",
                        vu["user_id"],
                        f"PSP-REF-{uuid.uuid4().hex[:6].upper()}",
                        "HDFC Bank",
                        f"•••• {suffix}",
                        f"facepay.{suffix}@okhdfcbank",
                        "BANK_ACCOUNT",
                        "NR",
                        25000.0,
                        "ACTIVE",
                    ),
                    (
                        f"BNK-{uuid.uuid4().hex[:8].upper()}",
                        vu["user_id"],
                        f"PSP-REF-{uuid.uuid4().hex[:6].upper()}",
                        "State Bank of India",
                        f"•••• {str((int(suffix) + 1729) % 10000).zfill(4)}",
                        f"facepay.{suffix}@oksbi",
                        "BANK_ACCOUNT",
                        "NR",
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
                    bank_rows,
                )

        conn.commit()


def database_exists(db_path: Optional[Path] = None) -> bool:
    return _resolve_db_path(db_path).exists()


def remove_database_file(db_path: Optional[Path] = None) -> bool:
    """Remove the SQLite database file (and WAL/SHM sidecars if any) from disk."""
    path = _resolve_db_path(db_path)
    removed = False
    for candidate in (path, Path(f"{path}-wal"), Path(f"{path}-shm")):
        if candidate.exists():
            candidate.unlink()
            removed = True
    return removed
