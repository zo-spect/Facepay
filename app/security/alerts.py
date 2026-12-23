"""Security alert generation and persistence helpers."""

import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.database.database import database_exists, get_connection


def create_security_alert(
    user_id: Optional[str],
    severity: str,
    category: str,
    message: str,
    db_path: Optional[Path] = None,
) -> Optional[str]:
    """Persist a security alert event when database is initialized."""
    if not database_exists(db_path):
        return None
    alert_id = f"ALT-{uuid.uuid4().hex[:10].upper()}"
    created_at = datetime.now(timezone.utc).isoformat()
    sev = severity.upper() if severity.upper() in ("HIGH", "MEDIUM", "INFO") else "INFO"
    with get_connection(db_path) as conn:
        conn.execute(
            """
            INSERT INTO security_alerts
                (alert_id, user_id, severity, category, message, acknowledged, created_at)
            VALUES (?, ?, ?, ?, ?, 0, ?)
            """,
            (alert_id, user_id, sev, category[:60], message[:280], created_at),
        )
        conn.commit()
    return alert_id


def list_security_alerts(
    user_id: Optional[str] = None,
    limit: int = 40,
    db_path: Optional[Path] = None,
) -> List[Dict[str, Any]]:
    """Return user-scoped alerts or all system alerts for Host Admin."""
    if not database_exists(db_path):
        return []
    with get_connection(db_path) as conn:
        if user_id:
            rows = conn.execute(
                """
                SELECT alert_id, user_id, severity, category, message, acknowledged, created_at
                FROM security_alerts
                WHERE user_id = ?
                ORDER BY created_at DESC
                LIMIT ?
                """,
                (user_id, limit),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT a.alert_id, a.user_id, u.name AS user_name,
                       a.severity, a.category, a.message, a.acknowledged, a.created_at
                FROM security_alerts a
                LEFT JOIN users u ON u.user_id = a.user_id
                ORDER BY a.acknowledged ASC, a.created_at DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [dict(r) for r in rows]


def acknowledge_security_alert(alert_id: str, db_path: Optional[Path] = None) -> bool:
    if not database_exists(db_path):
        return False
    with get_connection(db_path) as conn:
        cur = conn.execute(
            "UPDATE security_alerts SET acknowledged = 1 WHERE alert_id = ?",
            (alert_id,),
        )
        conn.commit()
        return cur.rowcount > 0
