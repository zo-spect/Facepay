"""Audit logging helper adhering to privacy-preserving logging requirements."""

import uuid
from datetime import datetime, timezone
from typing import Optional

from app.database.database import get_connection


def record_auth_event(
    user_id: Optional[str],
    authentication_type: str,
    result: str,
    detail: str = "",
    terminal_id: str = "WEB-TERMINAL-01",
    db_path=None,
) -> str:
    """Write an authentication/security audit record without storing sensitive credentials."""
    log_id = f"LOG-{uuid.uuid4().hex[:12].upper()}"
    timestamp = datetime.now(timezone.utc).isoformat()
    with get_connection(db_path) as conn:
        conn.execute(
            """
            INSERT INTO authentication_logs
                (log_id, user_id, authentication_type, result, detail, timestamp, terminal_id)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (log_id, user_id, authentication_type, result, detail[:240], timestamp, terminal_id),
        )
        conn.commit()
    return log_id
