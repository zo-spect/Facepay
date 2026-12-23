"""Transaction risk, NR token balance, and daily/per-transaction limit enforcement."""

from pathlib import Path
from typing import Optional, Tuple

from app.config import DAILY_TXN_LIMIT, MAX_TXN_AMOUNT, TOKEN_SYMBOL
from app.database.repositories import get_user_daily_spend


def evaluate_transaction_risk(
    user_id: str,
    amount: float,
    wallet_balance: Optional[float] = None,
    db_path: Optional[Path] = None,
) -> Tuple[bool, str]:
    """Verify amount positivity, NR token balance, single-transaction cap, and daily aggregate limit."""
    if amount <= 0:
        return False, f"Payment amount must be greater than 0 {TOKEN_SYMBOL}."
    if wallet_balance is not None and amount > wallet_balance:
        return (
            False,
            f"Insufficient {TOKEN_SYMBOL} token balance (available: {wallet_balance:,.2f} {TOKEN_SYMBOL}).",
        )
    if amount > MAX_TXN_AMOUNT:
        return False, f"Amount exceeds single transaction limit of {MAX_TXN_AMOUNT:,.0f} {TOKEN_SYMBOL}."
    spent_today = get_user_daily_spend(user_id, db_path=db_path)
    if spent_today + amount > DAILY_TXN_LIMIT:
        remaining = max(0.0, DAILY_TXN_LIMIT - spent_today)
        return (
            False,
            f"Daily FacePay limit ({DAILY_TXN_LIMIT:,.0f} {TOKEN_SYMBOL}) exceeded. Remaining today: {remaining:,.2f} {TOKEN_SYMBOL}.",
        )
    return True, "Risk checks passed."
