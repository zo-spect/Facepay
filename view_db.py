"""Standalone CLI script to inspect the FacePay SQLite database."""

import json
from app.database.database import init_db
from app.database.repositories import get_database_overview


def main() -> None:
    init_db()
    overview = get_database_overview()
    print(f"Database File: {overview['database_path']}")
    print("Table Counts:", json.dumps(overview["counts"]))

    print("\n=== CUSTOMER LOGIN & WALLET RECORDS ===")
    for c in overview["customers"]:
        print(
            f"  {c['user_id']} | {c['name']} | mobile={c['mobile_masked']} | dob={c['dob']} | "
            f"kyc={c['kyc_status']} ({c['aadhaar_masked'] or '-'}) | balance={c['wallet_balance']:.2f} {c['currency']}"
        )

    print("\n=== MERCHANT LOGIN & SETTLEMENT RECORDS ===")
    for m in overview["merchants"]:
        print(
            f"  {m['merchant_id']} | {m['merchant_name']} | email={m['email']} | "
            f"gstin={m['gstin_masked']} | wallet={m['wallet_balance']:.2f} NR | status={m['status']}"
        )

    print("\n=== RECENT LOGIN & PAYMENT AUDIT LOGS ===")
    for log in overview["audit_logs"][:15]:
        print(
            f"  {log['timestamp']} | {log['user_id']} | {log['authentication_type']} | "
            f"{log['result']} | {log['detail']}"
        )


if __name__ == "__main__":
    main()
