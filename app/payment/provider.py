"""Payment provider interfaces and simulated NR token ledger provider."""

import uuid
from typing import Any, Dict, List

from app.config import TOKEN_SYMBOL
from app.database.repositories import list_payment_accounts


class PaymentProvider:
    """Abstract payment provider interface for token ledger or future PSP integration."""

    def get_accounts(self, user_id: str) -> List[Dict[str, Any]]:
        raise NotImplementedError

    def create_payment(
        self, user_id: str, account_id: str, merchant_id: str, amount: float
    ) -> Dict[str, Any]:
        raise NotImplementedError

    def get_status(self, transaction_id: str) -> Dict[str, Any]:
        raise NotImplementedError


class MockPaymentProvider(PaymentProvider):
    """Simulated NR Token Wallet payment provider for prototype demonstration."""

    def get_accounts(self, user_id: str) -> List[Dict[str, Any]]:
        return list_payment_accounts(user_id)

    def create_payment(
        self, user_id: str, account_id: str, merchant_id: str, amount: float
    ) -> Dict[str, Any]:
        provider_txn_id = f"NR-TXN-{uuid.uuid4().hex[:10].upper()}"
        return {
            "provider_transaction_id": provider_txn_id,
            "status": "SUCCESS",
            "amount": round(float(amount), 2),
            "currency": TOKEN_SYMBOL,
            "psp_rail": "NR_TOKEN_LEDGER",
        }

    def get_status(self, transaction_id: str) -> Dict[str, Any]:
        return {"transaction_id": transaction_id, "status": "SUCCESS"}
