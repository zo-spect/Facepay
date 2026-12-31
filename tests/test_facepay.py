"""Automated tests for FacePay security, Aadhaar KYC vault, biometrics, and payment flow."""

import json
import sqlite3
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
import os

TEST_HOST_ID = os.environ.setdefault("FACEPAY_HOST_ID", "test-admin")
TEST_HOST_PASSWORD = os.environ.setdefault("FACEPAY_HOST_PASSWORD", "test-only-password")
from app.config import MASTER_KEY
from app.security.encryption import (
    compute_verhoeff_digit,
    decrypt_sensitive,
    encrypt_sensitive,
    validate_aadhaar_number,
)
from app.server import create_server


def make_valid_aadhaar(prefix_11: str = "45678901234") -> str:
    return prefix_11 + compute_verhoeff_digit(prefix_11)


class TestSecurityPrimitives(unittest.TestCase):
    def test_verhoeff_validation(self) -> None:
        valid = make_valid_aadhaar("23456789012")
        ok, digits = validate_aadhaar_number(f"{valid[:4]} {valid[4:8]} {valid[8:]}")
        self.assertTrue(ok)
        self.assertEqual(digits, valid)

        tampered = valid[:-1] + str((int(valid[-1]) + 1) % 10)
        ok_bad, _ = validate_aadhaar_number(tampered)
        self.assertFalse(ok_bad)

        ok_zero, _ = validate_aadhaar_number("012345678901")
        self.assertFalse(ok_zero)

    def test_encrypt_decrypt_and_tamper_detection(self) -> None:
        secret = "987654321098"
        token = encrypt_sensitive(secret, MASTER_KEY, context="kyc:USR-1")
        self.assertNotIn(secret, token)
        self.assertEqual(decrypt_sensitive(token, MASTER_KEY, context="kyc:USR-1"), secret)

        # Tampering with ciphertext or context must fail MAC check.
        with self.assertRaises(ValueError):
            decrypt_sensitive(token, MASTER_KEY, context="kyc:USR-2")


class TestEndToEndFlow(unittest.TestCase):
    def setUp(self) -> None:
        self.tmpdir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmpdir.name) / "test_facepay.db"
        self.server = create_server(host="127.0.0.1", port=0, db_path=self.db_path)
        self.port = self.server.server_address[1]
        self.base_url = f"http://127.0.0.1:{self.port}"
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.cookie = None

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.tmpdir.cleanup()

    def _request(self, method: str, path: str, body=None):
        headers = {"Content-Type": "application/json"}
        if self.cookie:
            headers["Cookie"] = self.cookie
        data = json.dumps(body).encode("utf-8") if body is not None else None
        req = urllib.request.Request(f"{self.base_url}{path}", data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req) as resp:
                set_cookie = resp.headers.get("Set-Cookie")
                if set_cookie and "facepay_session=" in set_cookie:
                    val = set_cookie.split(";", 1)[0]
                    self.cookie = "" if val.endswith("=") else val
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            try:
                return exc.code, json.loads(exc.read().decode("utf-8"))
            finally:
                exc.close()

    def test_full_login_kyc_enroll_and_payment_flow(self) -> None:
        palm_vec = [0.35 if i % 3 == 0 else -0.2 for i in range(64)]
        wrong_palm = [-x for x in palm_vec]

        # 1. Previous Customer login fails for unknown mobile (404), then New Customer registers with palm + gesture (200)
        missing_status, _ = self._request(
            "POST",
            "/api/auth/login",
            {
                "mode": "login",
                "mobile": "9876543210",
                "dob": "2000-08-15",
                "password": "Customer@123",
                "palm_descriptor": palm_vec,
                "gesture": "THUMBS_UP",
            },
        )
        self.assertEqual(missing_status, 404)

        status, login_res = self._request(
            "POST",
            "/api/auth/login",
            {
                "mode": "register",
                "mobile": "9876543210",
                "dob": "2000-08-15",
                "name": "Priya Nair",
                "password": "Customer@123",
                "palm_descriptor": palm_vec,
                "gesture": "THUMBS_UP",
            },
        )
        self.assertEqual(status, 200)
        self.assertTrue(login_res["is_new_user"])
        self.assertEqual(login_res["role"], "CUSTOMER")
        self.assertEqual(login_res["next_step"], "/kyc.html")

        # Duplicate registration rejected (409), wrong palm/gesture rejected (401), valid Previous Customer login succeeds (200)
        saved_cookie = self.cookie
        self.cookie = None
        dup_status, _ = self._request(
            "POST",
            "/api/auth/login",
            {
                "mode": "register",
                "mobile": "9876543210",
                "dob": "2000-08-15",
                "name": "Priya Nair",
                "password": "Customer@123",
                "palm_descriptor": palm_vec,
                "gesture": "THUMBS_UP",
            },
        )
        self.assertEqual(dup_status, 409)

        bad_palm_login, _ = self._request(
            "POST",
            "/api/auth/login",
            {
                "mode": "login",
                "mobile": "9876543210",
                "dob": "2000-08-15",
                "password": "Customer@123",
                "palm_descriptor": wrong_palm,
                "gesture": "THUMBS_UP",
            },
        )
        self.assertEqual(bad_palm_login, 401)

        bad_gest_login, _ = self._request(
            "POST",
            "/api/auth/login",
            {
                "mode": "login",
                "mobile": "9876543210",
                "dob": "2000-08-15",
                "password": "Customer@123",
                "palm_descriptor": palm_vec,
                "gesture": "VICTORY_SIGN",
            },
        )
        self.assertEqual(bad_gest_login, 401)

        ret_status, ret_res = self._request(
            "POST",
            "/api/auth/login",
            {
                "mode": "login",
                "mobile": "9876543210",
                "dob": "2000-08-15",
                "password": "Customer@123",
                "palm_descriptor": palm_vec,
                "gesture": "THUMBS_UP",
            },
        )
        self.assertEqual(ret_status, 200)
        self.assertFalse(ret_res["is_new_user"])

        bad_status, _ = self._request(
            "POST",
            "/api/auth/login",
            {
                "mode": "login",
                "mobile": "9876543210",
                "dob": "1999-01-01",
                "password": "Customer@123",
                "palm_descriptor": palm_vec,
                "gesture": "THUMBS_UP",
            },
        )
        self.assertEqual(bad_status, 401)
        bad_pw_status, _ = self._request(
            "POST",
            "/api/auth/login",
            {
                "mode": "login",
                "mobile": "9876543210",
                "dob": "2000-08-15",
                "password": "WrongPass!",
                "palm_descriptor": palm_vec,
                "gesture": "THUMBS_UP",
            },
        )
        self.assertEqual(bad_pw_status, 401)
        self.cookie = saved_cookie

        # Customer cannot access Merchant Portal API
        role_block, _ = self._request("GET", "/api/merchant/me")
        self.assertEqual(role_block, 401)

        # 2. Aadhaar KYC submission & encrypted vault verification -> 1000 NR Coin Wallet
        aadhaar = make_valid_aadhaar("34567890123")
        status, kyc_res = self._request(
            "POST",
            "/api/kyc/submit",
            {"aadhaar": aadhaar, "consent": True},
        )
        self.assertEqual(status, 200)
        self.assertEqual(kyc_res["kyc"]["aadhaar_masked"], f"XXXX-XXXX-{aadhaar[-4:]}")
        self.assertEqual(len(kyc_res["accounts"]), 3)
        self.assertEqual(kyc_res["accounts"][0]["bank_name"], "NR Coin Wallet")
        self.assertEqual(kyc_res["accounts"][0]["account_type"], "TOKEN_WALLET")
        self.assertEqual(kyc_res["accounts"][0]["balance"], 1000.0)
        self.assertEqual(kyc_res["accounts"][1]["account_type"], "BANK_ACCOUNT")
        self.assertEqual(kyc_res["next_step"], "/enroll.html")

        # Verify raw Aadhaar is NEVER stored in plaintext in SQLite
        conn = sqlite3.connect(str(self.db_path))
        row = conn.execute("SELECT aadhaar_hash, aadhaar_encrypted, aadhaar_masked FROM kyc_records").fetchone()
        conn.close()
        self.assertNotIn(aadhaar, row[0])
        self.assertNotIn(aadhaar, row[1])
        self.assertEqual(row[2], f"XXXX-XXXX-{aadhaar[-4:]}")

        # Vault verification endpoint confirms match
        v_status, v_res = self._request("POST", "/api/kyc/verify", {"aadhaar": aadhaar})
        self.assertEqual(v_status, 200)
        self.assertTrue(v_res["verified"])

        # 3. Biometric enrollment (reject spoof first, then accept live)
        descriptor = [0.25 if i % 2 == 0 else -0.15 for i in range(64)]
        spoof_status, _ = self._request(
            "POST",
            "/api/biometrics/enroll",
            {"descriptor": descriptor, "frame_count": 1, "spoof_simulated": True},
        )
        self.assertEqual(spoof_status, 400)

        sample_photo = "data:image/jpeg;base64,/9j/4AAQSkZJRgABAQEASABIAAD/2wBDAP//"
        enr_status, enr_res = self._request(
            "POST",
            "/api/biometrics/enroll",
            {
                "descriptor": descriptor,
                "face_image": sample_photo,
                "frame_count": 4,
                "motion_delta": 0.16,
                "liveness_score": 0.93,
            },
        )
        self.assertEqual(enr_status, 200)
        self.assertFalse(enr_res["biometric"]["has_photo"])
        self.assertTrue(enr_res["biometric"]["template_only"])
        self.assertEqual(enr_res["next_step"], "/terminal.html")

        # Verify raw facial image is NEVER saved to SQLite
        raw_conn = sqlite3.connect(str(self.db_path))
        try:
            row = raw_conn.execute(
                "SELECT face_image_encrypted FROM biometric_templates LIMIT 1"
            ).fetchone()
            self.assertIsNone(row[0])
        finally:
            raw_conn.close()

        # Walk-up face identification without any login cookie returns user details + wallet & banks (no raw photo)
        cust_cookie = self.cookie
        self.cookie = None
        id_status, id_res = self._request(
            "POST",
            "/api/terminal/identify-face",
            {"descriptor": descriptor, "frame_count": 4, "motion_delta": 0.15, "liveness_score": 0.93},
        )
        self.assertEqual(id_status, 200)
        self.assertIsNone(id_res["face_image"])
        self.assertEqual(id_res["user"]["name"], "Priya Nair")
        self.assertEqual(id_res["user"]["aadhaar_masked"], f"XXXX-XXXX-{aadhaar[-4:]}")
        self.assertEqual(len(id_res["accounts"]), 3)

        # Walk-up payment via Bank account (requires matching palm + registered gesture THUMBS_UP)
        bank_acct = next(a for a in id_res["accounts"] if a["account_type"] == "BANK_ACCOUNT")

        wrong_gest_pay, _ = self._request(
            "POST",
            "/api/payments/execute",
            {
                "face_auth_token": id_res["face_auth_token"],
                "merchant_id": "MERCH-CAFE-01",
                "account_id": bank_acct["account_id"],
                "amount": 100,
                "gesture": "PALM_HOLD",
                "palm_descriptor": palm_vec,
            },
        )
        self.assertEqual(wrong_gest_pay, 401)

        wrong_palm_pay, _ = self._request(
            "POST",
            "/api/payments/execute",
            {
                "face_auth_token": id_res["face_auth_token"],
                "merchant_id": "MERCH-CAFE-01",
                "account_id": bank_acct["account_id"],
                "amount": 100,
                "gesture": "THUMBS_UP",
                "palm_descriptor": wrong_palm,
            },
        )
        self.assertEqual(wrong_palm_pay, 401)

        bank_pay_status, bank_pay_res = self._request(
            "POST",
            "/api/payments/execute",
            {
                "face_auth_token": id_res["face_auth_token"],
                "merchant_id": "MERCH-CAFE-01",
                "account_id": bank_acct["account_id"],
                "amount": 100,
                "gesture": "THUMBS_UP",
                "palm_descriptor": palm_vec,
            },
        )
        self.assertEqual(bank_pay_status, 200)
        self.assertEqual(bank_pay_res["transaction"]["status"], "SUCCESS")
        self.cookie = cust_cookie

        # 4. Terminal face authentication (reject mismatched face, then accept matching face)
        wrong_desc = [-x for x in descriptor]
        bad_face_status, _ = self._request(
            "POST",
            "/api/terminal/authenticate-face",
            {"descriptor": wrong_desc, "frame_count": 4, "motion_delta": 0.15, "liveness_score": 0.9},
        )
        self.assertEqual(bad_face_status, 401)

        auth_status, auth_res = self._request(
            "POST",
            "/api/terminal/authenticate-face",
            {"descriptor": descriptor, "frame_count": 4, "motion_delta": 0.15, "liveness_score": 0.92},
        )
        self.assertEqual(auth_status, 200)
        face_token = auth_res["face_auth_token"]
        account_id = auth_res["accounts"][0]["account_id"]

        # 5. Execute payment (reject cancel gesture & excess limit, then succeed on THUMBS_UP)
        cancel_status, _ = self._request(
            "POST",
            "/api/payments/execute",
            {
                "face_auth_token": face_token,
                "merchant_id": "MERCH-CAFE-01",
                "account_id": account_id,
                "amount": 500,
                "gesture": "PALM_STOP",
            },
        )
        self.assertEqual(cancel_status, 400)

        limit_status, _ = self._request(
            "POST",
            "/api/payments/execute",
            {
                "face_auth_token": face_token,
                "merchant_id": "MERCH-CAFE-01",
                "account_id": account_id,
                "amount": 30000,
                "gesture": "THUMBS_UP",
                "palm_descriptor": palm_vec,
            },
        )
        self.assertEqual(limit_status, 400)

        pay_status, pay_res = self._request(
            "POST",
            "/api/payments/execute",
            {
                "face_auth_token": face_token,
                "merchant_id": "MERCH-CAFE-01",
                "account_id": account_id,
                "amount": 500,
                "gesture": "THUMBS_UP",
                "palm_descriptor": palm_vec,
            },
        )
        self.assertEqual(pay_status, 200)
        self.assertEqual(pay_res["transaction"]["status"], "SUCCESS")
        self.assertEqual(pay_res["transaction"]["amount"], 500.0)
        self.assertEqual(pay_res["transaction"]["currency"], "NR")
        self.assertEqual(pay_res["remaining_balance"], 500.0)

        # Single-use anti-replay check: reusing spent face_token must fail (401)
        replay_status, _ = self._request(
            "POST",
            "/api/payments/execute",
            {
                "face_auth_token": face_token,
                "merchant_id": "MERCH-CAFE-01",
                "account_id": account_id,
                "amount": 50,
                "gesture": "THUMBS_UP",
                "palm_descriptor": palm_vec,
            },
        )
        self.assertEqual(replay_status, 401)

        # Re-authenticate face to get a fresh single-use token
        auth_status2, auth_res2 = self._request(
            "POST",
            "/api/terminal/authenticate-face",
            {"descriptor": descriptor, "frame_count": 4, "motion_delta": 0.15, "liveness_score": 0.92},
        )
        self.assertEqual(auth_status2, 200)
        face_token2 = auth_res2["face_auth_token"]

        # Insufficient balance check (remaining 500 NR < 750 NR)
        insuff_status, insuff_res = self._request(
            "POST",
            "/api/payments/execute",
            {
                "face_auth_token": face_token2,
                "merchant_id": "MERCH-CAFE-01",
                "account_id": account_id,
                "amount": 750,
                "gesture": "THUMBS_UP",
                "palm_descriptor": palm_vec,
            },
        )
        self.assertEqual(insuff_status, 400)
        self.assertIn("Insufficient NR token balance", insuff_res["error"])

        # Top-up +1000 NR tokens -> 1500.0 NR
        top_status, top_res = self._request(
            "POST",
            "/api/wallet/topup",
            {"account_id": account_id, "amount": 1000},
        )
        self.assertEqual(top_status, 200)
        self.assertEqual(top_res["wallet"]["balance"], 1500.0)

        # 5b. Register & enroll a 2nd customer (Receiver), scan receiver face live to locate Customer ID, and pay P2P!
        self.cookie = None
        recv_palm = [0.4 if i % 2 == 0 else 0.1 for i in range(64)]
        r_login_st, r_login = self._request(
            "POST",
            "/api/auth/login",
            {
                "mode": "register",
                "mobile": "9876543299",
                "dob": "2001-03-10",
                "name": "Karan Mehta",
                "password": "Karan@2026",
                "palm_descriptor": recv_palm,
                "gesture": "PALM_HOLD",
            },
        )
        self.assertEqual(r_login_st, 200)
        recv_aadhaar = make_valid_aadhaar("45678901235")
        self._request("POST", "/api/kyc/submit", {"aadhaar": recv_aadhaar, "consent": True})
        recv_desc = [-0.25 if i % 2 == 0 else 0.35 for i in range(64)]
        self._request(
            "POST",
            "/api/biometrics/enroll",
            {
                "descriptor": recv_desc,
                "face_image": sample_photo,
                "frame_count": 4,
                "motion_delta": 0.15,
                "liveness_score": 0.94,
            },
        )
        recv_uid = r_login["user"]["user_id"]

        # Recent customers endpoint requires authentication (401 anonymous, 200 authenticated) and never exposes photos
        rec_st, rec_res = self._request("GET", "/api/terminal/recent-customers")
        self.assertEqual(rec_st, 200)
        self.assertEqual(len(rec_res["customers"]), 2)
        self.assertIsNone(rec_res["customers"][0]["face_image"])

        # Live receiver face scan returns Receiver's Customer ID
        self.cookie = None
        unauth_recent, _ = self._request("GET", "/api/terminal/recent-customers")
        self.assertEqual(unauth_recent, 401)
        loc_st, loc_res = self._request(
            "POST",
            "/api/terminal/identify-face",
            {
                "descriptor": recv_desc,
                "frame_count": 4,
                "motion_delta": 0.15,
                "liveness_score": 0.94,
                "purpose": "RECEIVER",
            },
        )
        self.assertEqual(loc_st, 200)
        self.assertEqual(loc_res["purpose"], "RECEIVER")
        self.assertEqual(loc_res["receiver"]["user_id"], recv_uid)

        # Sender pays 200 NR to located Receiver Customer ID
        self.cookie = cust_cookie
        p2p_st, p2p_res = self._request(
            "POST",
            "/api/payments/execute",
            {
                "face_auth_token": face_token2,
                "recipient_type": "CUSTOMER",
                "receiver_user_id": loc_res["receiver"]["user_id"],
                "account_id": account_id,
                "amount": 200,
                "gesture": "THUMBS_UP",
                "palm_descriptor": palm_vec,
            },
        )
        self.assertEqual(p2p_st, 200)
        self.assertEqual(p2p_res["remaining_balance"], 1300.0)

        # 6. Check transactions, audit logs, and biometric revocation
        t_status, t_res = self._request("GET", "/api/transactions")
        self.assertEqual(t_status, 200)
        self.assertGreaterEqual(len(t_res["transactions"]), 2)

        l_status, l_res = self._request("GET", "/api/audit-logs")
        self.assertEqual(l_status, 200)
        self.assertGreaterEqual(len(l_res["logs"]), 5)

        r_status, r_res = self._request("POST", "/api/biometrics/revoke", {})
        self.assertEqual(r_status, 200)
        self.assertEqual(r_res["revoked_count"], 1)

        # Re-enroll v2 so active photo is present in Host DB console
        re_status, re_res = self._request(
            "POST",
            "/api/biometrics/enroll",
            {
                "descriptor": descriptor,
                "face_image": sample_photo,
                "frame_count": 4,
                "motion_delta": 0.16,
                "liveness_score": 0.95,
            },
        )
        self.assertEqual(re_status, 200)
        self.assertEqual(re_res["biometric"]["version"], 2)

        # 7. Merchant login & NR settlement verification
        self.cookie = None
        bad_m_status, _ = self._request(
            "POST",
            "/api/merchant/login",
            {"mode": "login", "identifier": "MERCH-CAFE-01", "password": "WrongPass!"},
        )
        self.assertEqual(bad_m_status, 401)

        m_status, m_res = self._request(
            "POST",
            "/api/merchant/login",
            {"mode": "login", "identifier": "MERCH-CAFE-01", "password": "Merchant@123"},
        )
        self.assertEqual(m_status, 200)
        self.assertEqual(m_res["role"], "MERCHANT")
        self.assertEqual(m_res["next_step"], "/merchant.html")

        # Merchant cannot access Customer /api/me
        cust_block, _ = self._request("GET", "/api/me")
        self.assertEqual(cust_block, 401)

        me_m_status, me_m_res = self._request("GET", "/api/merchant/me")
        self.assertEqual(me_m_status, 200)
        self.assertEqual(me_m_res["merchant"]["wallet_balance"], 600.0)
        self.assertGreaterEqual(len(me_m_res["transactions"]), 2)

        # 8. New merchant registration with GSTIN & email
        self.cookie = None
        reg_status, reg_res = self._request(
            "POST",
            "/api/merchant/login",
            {
                "mode": "register",
                "merchant_name": "Campus Snack Hub",
                "category": "Food & Beverage",
                "email": "snackhub@facepay.local",
                "mobile": "9876501234",
                "gstin": "29ABCDE1234F1Z5",
                "password": "SnackHub@2026",
            },
        )
        self.assertEqual(reg_status, 200)
        self.assertTrue(reg_res["is_new_merchant"])
        self.assertEqual(reg_res["merchant"]["gstin_masked"], "29**********1Z5")
        self.assertEqual(reg_res["merchant"]["wallet_balance"], 0.0)

        # Demo profiles endpoint lists enrolled customer names/IDs for walk-up demo scan
        prof_status, prof_res = self._request("GET", "/api/terminal/demo-profiles")
        self.assertEqual(prof_status, 200)
        self.assertEqual(len(prof_res["profiles"]), 2)
        self.assertEqual(prof_res["profiles"][0]["name"], "Priya Nair")

        # 9. Database overview is locked to Host only (Merchant/Anonymous get 401)
        unauth_db, _ = self._request("GET", "/api/database/overview")
        self.assertEqual(unauth_db, 401)
        unauth_rm, _ = self._request(
            "POST",
            "/api/database/remove",
                       {"confirm_text": "REMOVE", "confirm_password": TEST_HOST_PASSWORD},
        )
        self.assertEqual(unauth_rm, 401)

        # Invalid Host credentials rejected (401)
        self.cookie = None
        bad_host, _ = self._request(
            "POST",
            "/api/host/login",
                        {"host_id": TEST_HOST_ID, "password": "WrongHostPassword"},
        )
        self.assertEqual(bad_host, 401)

        # Valid Host login unlocks database overview (with photo) and database removal
        host_status, host_res = self._request(
            "POST",
            "/api/host/login",
                       {"host_id": TEST_HOST_ID, "password": TEST_HOST_PASSWORD},
        )
        self.assertEqual(host_status, 200)
        self.assertEqual(host_res["role"], "HOST")

        db_status, db_res = self._request("GET", "/api/database/overview")
        self.assertEqual(db_status, 200)
        self.assertTrue(db_res["exists"])
        self.assertEqual(len(db_res["customers"]), 2)
        self.assertIsNone(db_res["customers"][0]["face_image"])
        self.assertTrue(db_res["customers"][0]["has_biometric"])
        self.assertGreaterEqual(len(db_res["merchants"]), 5)
        raw_dump = json.dumps(db_res)
        self.assertNotIn(aadhaar, raw_dump)
        self.assertNotIn("Customer@123", raw_dump)
        self.assertNotIn("SnackHub@2026", raw_dump)

        # Host removes database file from disk, then re-initializes fresh DB
        rm_bad_pw, _ = self._request(
            "POST",
            "/api/database/remove",
            {"confirm_text": "REMOVE", "confirm_password": "Wrong"},
        )
        self.assertEqual(rm_bad_pw, 401)

        rm_status, rm_res = self._request(
            "POST",
            "/api/database/remove",
                        {"confirm_text": "REMOVE", "confirm_password": TEST_HOST_PASSWORD},
        )
        self.assertEqual(rm_status, 200)
        self.assertTrue(rm_res["removed"])
        self.assertFalse(rm_res["exists"])
        self.assertFalse(self.db_path.exists())

        after_rm_status, after_rm_res = self._request("GET", "/api/database/overview")
        self.assertEqual(after_rm_status, 200)
        self.assertFalse(after_rm_res["exists"])

        reinit_status, reinit_res = self._request("POST", "/api/database/init", {})
        self.assertEqual(reinit_status, 200)
        self.assertTrue(reinit_res["exists"])


class TestUpgradedSecurityAndFeatures(unittest.TestCase):
    def setUp(self) -> None:
        self.tmpdir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmpdir.name) / "test_upgraded.db"
        self.server = create_server(host="127.0.0.1", port=0, db_path=self.db_path)
        self.port = self.server.server_address[1]
        self.base_url = f"http://127.0.0.1:{self.port}"
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.cookie = None

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.tmpdir.cleanup()

    def _request(self, method: str, path: str, body=None):
        headers = {"Content-Type": "application/json"}
        if self.cookie:
            headers["Cookie"] = self.cookie
        data = json.dumps(body).encode("utf-8") if body is not None else None
        req = urllib.request.Request(f"{self.base_url}{path}", data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req) as resp:
                set_cookie = resp.headers.get("Set-Cookie")
                if set_cookie and "facepay_session=" in set_cookie:
                    val = set_cookie.split(";", 1)[0]
                    self.cookie = "" if val.endswith("=") else val
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            try:
                return exc.code, json.loads(exc.read().decode("utf-8"))
            finally:
                exc.close()

    def test_liveness_challenge_qr_profile_and_admin_alerts(self) -> None:
        # 1. Verify security headers, PWA manifest/service worker/icons, & session gating
        with urllib.request.urlopen(f"{self.base_url}/qr.html") as page_resp:
            self.assertEqual(page_resp.status, 200)
            self.assertIn("camera=(self)", page_resp.headers.get("Permissions-Policy", ""))
            self.assertIn("default-src 'self'", page_resp.headers.get("Content-Security-Policy", ""))

        with urllib.request.urlopen(f"{self.base_url}/manifest.webmanifest") as mf_resp:
            self.assertEqual(mf_resp.status, 200)
            self.assertIn("application/manifest+json", mf_resp.headers.get("Content-Type", ""))
            mf_json = json.loads(mf_resp.read().decode("utf-8"))
            self.assertEqual(mf_json["display"], "standalone")

        with urllib.request.urlopen(f"{self.base_url}/sw.js") as sw_resp:
            self.assertEqual(sw_resp.status, 200)
            self.assertEqual(sw_resp.headers.get("Service-Worker-Allowed"), "/")

        with urllib.request.urlopen(f"{self.base_url}/assets/icon-192.png") as icon_resp:
            self.assertEqual(icon_resp.status, 200)
            self.assertEqual(icon_resp.headers.get("Content-Type"), "image/png")

        anon_prof, _ = self._request("GET", "/api/terminal/demo-profiles")
        self.assertEqual(anon_prof, 401)
        anon_recent, _ = self._request("GET", "/api/terminal/recent-customers")
        self.assertEqual(anon_recent, 401)

        # 2. Register user, verify KYC, request liveness challenge
        palm = [0.22 if i % 2 == 0 else -0.18 for i in range(64)]
        reg_st, reg_res = self._request(
            "POST",
            "/api/auth/login",
            {
                "mode": "register",
                "mobile": "9876509988",
                "dob": "1999-11-12",
                "name": "Ananya Roy",
                "password": "Ananya@2026",
                "palm_descriptor": palm,
                "palm_mode": "CAMERA",
                "gesture": "OK_SIGN",
            },
        )
        self.assertEqual(reg_st, 200)
        uid = reg_res["user"]["user_id"]
        aadhaar = make_valid_aadhaar("56789012345")
        self._request("POST", "/api/kyc/submit", {"aadhaar": aadhaar, "consent": True})

        # Static frozen multi-frame descriptors (identical frames) must fail liveness & emit SPOOF_ATTEMPT alert
        base_vec = [0.45 if i % 4 == 0 else -0.15 for i in range(64)]
        ch1_st, ch1_res = self._request("POST", "/api/terminal/liveness-challenge", {})
        self.assertEqual(ch1_st, 200)
        frozen_st, _ = self._request(
            "POST",
            "/api/biometrics/enroll",
            {
                "challenge_id": ch1_res["challenge"]["challenge_id"],
                "descriptor": base_vec,
                "frames_descriptors": [base_vec, base_vec, base_vec],
            },
        )
        self.assertEqual(frozen_st, 400)

        # Blank/flat vector must also fail entropy check
        flat_vec = [0.5 for _ in range(64)]
        ch2_st, ch2_res = self._request("POST", "/api/terminal/liveness-challenge", {})
        self.assertEqual(ch2_st, 200)
        flat_st, _ = self._request(
            "POST",
            "/api/biometrics/enroll",
            {
                "challenge_id": ch2_res["challenge"]["challenge_id"],
                "descriptor": flat_vec,
                "frames_descriptors": [flat_vec, [0.51 for _ in range(64)], flat_vec],
            },
        )
        self.assertEqual(flat_st, 400)

        # Valid varying live frames pass server-side liveness check
        ch3_st, ch3_res = self._request("POST", "/api/terminal/liveness-challenge", {})
        self.assertEqual(ch3_st, 200)
        f1 = [v + (0.02 if i % 5 == 0 else 0.0) for i, v in enumerate(base_vec)]
        f2 = [v - (0.02 if i % 7 == 0 else 0.0) for i, v in enumerate(base_vec)]
        ok_enr_st, ok_enr = self._request(
            "POST",
            "/api/biometrics/enroll",
            {
                "challenge_id": ch3_res["challenge"]["challenge_id"],
                "descriptor": base_vec,
                "frames_descriptors": [f1, base_vec, f2, f1],
            },
        )
        self.assertEqual(ok_enr_st, 200)
        self.assertTrue(ok_enr["biometric"]["template_only"])

        # Reusing the same challenge_id must fail
        reuse_ch_st, _ = self._request(
            "POST",
            "/api/biometrics/enroll",
            {
                "challenge_id": ch3_res["challenge"]["challenge_id"],
                "descriptor": base_vec,
                "frames_descriptors": [f1, base_vec, f2],
            },
        )
        self.assertEqual(reuse_ch_st, 400)

        # 3. Signed QR create -> verify -> tamper alert
        qr_st, qr_res = self._request("POST", "/api/qr/create", {"amount": 250})
        self.assertEqual(qr_st, 200)
        res_st, res_out = self._request("POST", "/api/qr/resolve", {"qr_string": qr_res["qr_string"]})
        self.assertEqual(res_st, 200)
        self.assertEqual(res_out["resolved"]["target_id"], uid)
        self.assertEqual(res_out["amount"], 250.0)

        tampered = dict(qr_res["payload"])
        tampered["amount"] = 9999
        tamper_st, _ = self._request("POST", "/api/qr/resolve", {"payload": tampered})
        self.assertEqual(tamper_st, 401)

        # 4. Profile update & security alerts
        upd_st, upd_res = self._request(
            "POST",
            "/api/profile/update",
            {"name": "Ananya R.", "gesture": "VICTORY_SIGN", "palm_mode": "SENSOR"},
        )
        self.assertEqual(upd_st, 200)
        self.assertEqual(upd_res["user"]["name"], "Ananya R.")
        self.assertEqual(upd_res["user"]["registered_gesture"], "VICTORY_SIGN")

        my_alerts_st, my_alerts = self._request("GET", "/api/security-alerts")
        self.assertEqual(my_alerts_st, 200)
        self.assertGreaterEqual(len(my_alerts["alerts"]), 2)

        # 5. Host Admin acknowledges alerts and toggles user status (SUSPENDED -> blocked -> ACTIVE)
        self.cookie = None
        h_st, _ = self._request(
                        "POST", "/api/host/login", {"host_id": TEST_HOST_ID, "password": TEST_HOST_PASSWORD}
        )
        self.assertEqual(h_st, 200)
        adm_al_st, adm_al = self._request("GET", "/api/admin/alerts")
        self.assertEqual(adm_al_st, 200)
        first_alert_id = adm_al["alerts"][0]["alert_id"]
        ack_st, ack_res = self._request(
            "POST", "/api/admin/alerts/acknowledge", {"alert_id": first_alert_id}
        )
        self.assertEqual(ack_st, 200)
        self.assertEqual(ack_res["alert_id"], first_alert_id)

        susp_st, susp_res = self._request(
            "POST", "/api/admin/user-status", {"user_id": uid, "status": "SUSPENDED"}
        )
        self.assertEqual(susp_st, 200)
        self.assertEqual(susp_res["status"], "SUSPENDED")

        act_st, act_res = self._request(
            "POST", "/api/admin/user-status", {"user_id": uid, "status": "ACTIVE"}
        )
        self.assertEqual(act_st, 200)
        self.assertEqual(act_res["status"], "ACTIVE")


def _make_pose_landmarks(gesture_name: str):
    """Build anatomically realistic 21-point normalized MediaPipe hand landmarks."""
    def pt(x, y, z=0.0):
        return {"x": x, "y": y, "z": z}

    wrist = pt(0.50, 0.78)
    # Base knuckles (MCPs)
    index_mcp = pt(0.43, 0.56)
    middle_mcp = pt(0.50, 0.54)
    ring_mcp = pt(0.57, 0.56)
    pinky_mcp = pt(0.63, 0.60)
    thumb_cmc = pt(0.43, 0.70)
    thumb_mcp = pt(0.39, 0.61)

    if gesture_name == "PALM_HOLD":
        return [
            wrist,
            thumb_cmc, thumb_mcp, pt(0.31, 0.51), pt(0.24, 0.43),
            index_mcp, pt(0.41, 0.44), pt(0.40, 0.34), pt(0.39, 0.25),
            middle_mcp, pt(0.50, 0.40), pt(0.50, 0.29), pt(0.50, 0.19),
            ring_mcp, pt(0.58, 0.43), pt(0.59, 0.33), pt(0.60, 0.24),
            pinky_mcp, pt(0.66, 0.49), pt(0.68, 0.41), pt(0.70, 0.33),
        ]

    if gesture_name == "THUMBS_UP":
        return [
            wrist,
            pt(0.44, 0.68), pt(0.41, 0.57), pt(0.40, 0.44), pt(0.40, 0.30),
            index_mcp, pt(0.47, 0.55), pt(0.48, 0.61), pt(0.45, 0.63),
            middle_mcp, pt(0.54, 0.55), pt(0.54, 0.62), pt(0.51, 0.64),
            ring_mcp, pt(0.60, 0.58), pt(0.60, 0.64), pt(0.57, 0.66),
            pinky_mcp, pt(0.65, 0.62), pt(0.65, 0.67), pt(0.62, 0.69),
        ]

    if gesture_name == "VICTORY_SIGN":
        return [
            wrist,
            thumb_cmc, pt(0.44, 0.64), pt(0.50, 0.60), pt(0.55, 0.59),
            index_mcp, pt(0.39, 0.42), pt(0.36, 0.31), pt(0.33, 0.20),
            middle_mcp, pt(0.53, 0.40), pt(0.56, 0.28), pt(0.59, 0.17),
            ring_mcp, pt(0.59, 0.55), pt(0.58, 0.63), pt(0.55, 0.65),
            pinky_mcp, pt(0.65, 0.59), pt(0.64, 0.66), pt(0.61, 0.68),
        ]

    if gesture_name == "OK_SIGN":
        return [
            wrist,
            thumb_cmc, pt(0.36, 0.61), pt(0.34, 0.52), pt(0.37, 0.46),
            index_mcp, pt(0.39, 0.47), pt(0.39, 0.43), pt(0.38, 0.46),
            middle_mcp, pt(0.52, 0.39), pt(0.53, 0.28), pt(0.54, 0.18),
            ring_mcp, pt(0.60, 0.42), pt(0.62, 0.31), pt(0.64, 0.22),
            pinky_mcp, pt(0.67, 0.49), pt(0.70, 0.40), pt(0.73, 0.32),
        ]

    if gesture_name == "THUMBS_DOWN":
        return [
            wrist,
            pt(0.44, 0.68), pt(0.41, 0.78), pt(0.40, 0.88), pt(0.40, 0.96),
            index_mcp, pt(0.47, 0.55), pt(0.48, 0.61), pt(0.45, 0.63),
            middle_mcp, pt(0.54, 0.55), pt(0.54, 0.62), pt(0.51, 0.64),
            ring_mcp, pt(0.60, 0.58), pt(0.60, 0.64), pt(0.57, 0.66),
            pinky_mcp, pt(0.65, 0.62), pt(0.65, 0.67), pt(0.62, 0.69),
        ]

    # Closed fist (UNKNOWN)
    return [
        wrist,
        thumb_cmc, pt(0.45, 0.64), pt(0.49, 0.62), pt(0.51, 0.61),
        index_mcp, pt(0.45, 0.56), pt(0.46, 0.63), pt(0.44, 0.65),
        middle_mcp, pt(0.51, 0.55), pt(0.51, 0.63), pt(0.49, 0.65),
        ring_mcp, pt(0.57, 0.57), pt(0.57, 0.64), pt(0.55, 0.66),
        pinky_mcp, pt(0.63, 0.60), pt(0.62, 0.66), pt(0.60, 0.68),
    ]


class TestGestureRecognition(unittest.TestCase):
    def setUp(self) -> None:
        self.tmpdir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmpdir.name) / "test_gesture.db"
        self.server = create_server(host="127.0.0.1", port=0, db_path=self.db_path)
        self.port = self.server.server_address[1]
        self.base_url = f"http://127.0.0.1:{self.port}"
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.tmpdir.cleanup()

    def _post(self, path: str, body):
        req = urllib.request.Request(
            f"{self.base_url}{path}",
            data=json.dumps(body).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            try:
                return exc.code, json.loads(exc.read().decode("utf-8"))
            finally:
                exc.close()

    def test_all_four_gestures_and_cross_rejection(self) -> None:
        from app.biometrics.gesture import GestureRecognizer

        rec = GestureRecognizer()
        gestures = ("OPEN_PALM", "THUMBS_UP", "CLOSED_FIST", "VICTORY_SIGN")
        for expected in gestures:
            pose_key = "PALM_HOLD" if expected == "OPEN_PALM" else ("FIST" if expected == "CLOSED_FIST" else expected)
            pts = _make_pose_landmarks(pose_key)
            res = rec.classify_landmarks(pts)
            self.assertEqual(res["gesture"], expected, f"Failed for {expected}: {res}")
            self.assertGreaterEqual(res["confidence"], 0.65)
            self.assertTrue(rec.verify_gesture_landmarks(expected, pts)["verified"])
            # Reject all other 3 gestures
            for other in gestures:
                if other == expected:
                    continue
                self.assertFalse(
                    rec.verify_gesture_landmarks(other, pts)["verified"],
                    f"{expected} must not verify as {other}",
                )

        # Reject thumbs-down and verify legacy OK_SIGN still classifies
        bad_pts = _make_pose_landmarks("THUMBS_DOWN")
        self.assertEqual(rec.classify_landmarks(bad_pts)["gesture"], "UNKNOWN")
        self.assertFalse(rec.verify_gesture_landmarks("THUMBS_UP", bad_pts)["verified"])
        self.assertEqual(rec.classify_landmarks(_make_pose_landmarks("OK_SIGN"))["gesture"], "OK_SIGN")
        self.assertEqual(rec.recognize({"gesture": "CLOSED_FIST"}), "CANCEL")
        self.assertEqual(rec.recognize({"gesture": "OPEN_PALM"}), "CONFIRM")

        # Reject malformed landmark arrays
        self.assertEqual(rec.classify_landmarks([{"x": 0.5, "y": 0.5}])["gesture"], "UNKNOWN")

    def test_verify_gesture_api_login_and_mediapipe_assets(self) -> None:
        # 1. API accepts matching pose and rejects mismatched pose
        for expected, pose_key in (
            ("OPEN_PALM", "PALM_HOLD"),
            ("THUMBS_UP", "THUMBS_UP"),
            ("CLOSED_FIST", "FIST"),
            ("VICTORY_SIGN", "VICTORY_SIGN"),
        ):
            st, res = self._post(
                "/api/biometrics/verify-gesture",
                {"expected_gesture": expected, "landmarks": _make_pose_landmarks(pose_key)},
            )
            self.assertEqual(st, 200)
            self.assertTrue(res["verified"])
            self.assertEqual(res["detected"], expected)

        bad_st, bad_res = self._post(
            "/api/biometrics/verify-gesture",
            {"expected_gesture": "THUMBS_UP", "landmarks": _make_pose_landmarks("VICTORY_SIGN")},
        )
        self.assertEqual(bad_st, 200)
        self.assertFalse(bad_res["verified"])
        self.assertEqual(bad_res["detected"], "VICTORY_SIGN")

        invalid_st, _ = self._post(
            "/api/biometrics/verify-gesture",
            {"expected_gesture": "INVALID", "landmarks": _make_pose_landmarks("THUMBS_UP")},
        )
        self.assertEqual(invalid_st, 400)

        # 2. Login rejects mismatched gesture_landmarks (400) and accepts matching (200)
        palm_vec = [0.3 if i % 2 == 0 else -0.25 for i in range(64)]
        mismatch_st, _ = self._post(
            "/api/auth/login",
            {
                "mode": "register",
                "mobile": "9876541122",
                "dob": "2000-06-15",
                "name": "Gesture Tester",
                "password": "Gesture@123",
                "palm_descriptor": palm_vec,
                "palm_handedness": "RIGHT",
                "gesture": "OPEN_PALM",
                "gesture_landmarks": _make_pose_landmarks("VICTORY_SIGN"),
            },
        )
        self.assertEqual(mismatch_st, 400)

        ok_st, ok_res = self._post(
            "/api/auth/login",
            {
                "mode": "register",
                "mobile": "9876541122",
                "dob": "2000-06-15",
                "name": "Gesture Tester",
                "password": "Gesture@123",
                "palm_descriptor": palm_vec,
                "palm_handedness": "RIGHT",
                "gesture": "OPEN_PALM",
                "gesture_landmarks": _make_pose_landmarks("PALM_HOLD"),
            },
        )
        self.assertEqual(ok_st, 200)
        self.assertTrue(ok_res["activation_modes"]["gesture_landmark_verified"])

        # 3. Verify self-hosted MediaPipe Face + Hand assets & CSP headers
        checks = [
            ("/vendor/mediapipe/vision_bundle.mjs", "text/javascript"),
            ("/vendor/mediapipe/wasm/vision_wasm_internal.js", "text/javascript"),
            ("/vendor/mediapipe/wasm/vision_wasm_internal.wasm", "application/wasm"),
            ("/vendor/mediapipe/hand_landmarker.task", "application/octet-stream"),
            ("/vendor/mediapipe/face_landmarker.task", "application/octet-stream"),
            ("/js/gesture.js", "text/javascript"),
            ("/js/face.js", "text/javascript"),
            ("/js/palm.js", "text/javascript"),
        ]
        for path, expected_mime in checks:
            with urllib.request.urlopen(f"{self.base_url}{path}") as resp:
                self.assertEqual(resp.status, 200)
                self.assertIn(expected_mime, resp.headers.get("Content-Type", ""))
                self.assertIn("wasm-unsafe-eval", resp.headers.get("Content-Security-Policy", ""))
                self.assertGreater(len(resp.read(1024)), 0)


class TestMultimodalUpgrades(unittest.TestCase):
    def setUp(self) -> None:
        self.tmpdir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmpdir.name) / "test_upgrades.db"
        self.server = create_server(host="127.0.0.1", port=0, db_path=self.db_path)
        self.port = self.server.server_address[1]
        self.base_url = f"http://127.0.0.1:{self.port}"
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.cookie = None

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.tmpdir.cleanup()

    def _req(self, method: str, path: str, body=None, extra_headers=None):
        headers = {"Content-Type": "application/json"}
        if self.cookie:
            headers["Cookie"] = self.cookie
        if extra_headers:
            headers.update(extra_headers)
        data = json.dumps(body).encode("utf-8") if body is not None else None
        req = urllib.request.Request(f"{self.base_url}{path}", data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req) as resp:
                sc = resp.headers.get("Set-Cookie")
                if sc and "facepay_session=" in sc:
                    val = sc.split(";", 1)[0]
                    self.cookie = "" if val.endswith("=") else val
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            try:
                return exc.code, json.loads(exc.read().decode("utf-8"))
            finally:
                exc.close()

    def test_once_only_allocation_atomic_idempotency_refund_requests_and_voice(self) -> None:
        import os

        palm = [0.32 if i % 2 == 0 else -0.18 for i in range(64)]
        face = [0.22 if i % 3 == 0 else -0.14 for i in range(64)]

        # 1. Register user A, submit KYC twice & re-login -> STILL strictly 1,000 NR once!
        st, reg_a = self._req(
            "POST", "/api/auth/login",
            {
                "mode": "register", "mobile": "9876543311", "dob": "2000-01-10",
                "name": "Asha Rao", "password": "Asha@1234", "palm_descriptor": palm,
                "palm_handedness": "LEFT", "gesture": "THUMBS_UP",
            },
        )
        self.assertEqual(st, 200)
        uid_a = reg_a["user"]["user_id"]
        aad_a = make_valid_aadhaar("65432109876")
        self._req("POST", "/api/kyc/submit", {"aadhaar": aad_a, "consent": True})
        self._req("POST", "/api/kyc/submit", {"aadhaar": aad_a, "consent": True})
        # Re-login again
        self._req(
            "POST", "/api/auth/login",
            {
                "mode": "login", "mobile": "9876543311", "dob": "2000-01-10",
                "password": "Asha@1234", "palm_descriptor": palm, "gesture": "THUMBS_UP",
            },
        )
        me_st, me_a = self._req("GET", "/api/me")
        self.assertEqual(me_st, 200)
        nr_a = next(a for a in me_a["accounts"] if a["account_type"] == "TOKEN_WALLET")
        self.assertEqual(nr_a["balance"], 1000.0)
        self.assertEqual(me_a["user"]["palm_handedness"], "LEFT")

        # Enroll face
        self._req("POST", "/api/biometrics/enroll", {"descriptor": face, "frame_count": 4, "motion_delta": 0.14, "liveness_score": 0.92})

        # 2. Zo VoicePay bilingual (English + Telugu) commands
        v_en_st, v_en = self._req("POST", "/api/voice/intent", {"text": "Show my NR balance"})
        self.assertEqual(v_en_st, 200)
        self.assertEqual(v_en["intent"], "CHECK_BALANCE")
        self.assertEqual(v_en["balance"], 1000.0)

        v_te_st, v_te = self._req("POST", "/api/voice/intent", {"text": "నా NR బ్యాలెన్స్ చూపించు"})
        self.assertEqual(v_te_st, 200)
        self.assertEqual(v_te["language"], "te")
        self.assertEqual(v_te["intent"], "CHECK_BALANCE")

        v_pay_st, v_pay = self._req("POST", "/api/voice/intent", {"text": "Pay 150 NR to Campus Bean Cafe"})
        self.assertEqual(v_pay_st, 200)
        self.assertEqual(v_pay["intent"], "PREPARE_PAYMENT")
        self.assertTrue(v_pay["requires_confirmation"])
        self.assertEqual(v_pay["draft"]["status"], "PENDING_CONFIRMATION")

        # Ensure VoicePay NEVER debited balance automatically!
        _, me_after_voice = self._req("GET", "/api/me")
        nr_after_voice = next(a for a in me_after_voice["accounts"] if a["account_type"] == "TOKEN_WALLET")
        self.assertEqual(nr_after_voice["balance"], 1000.0)

        # Env-var API key authentication for external Zo agent
        os.environ["FACEPAY_VOICE_API_KEY"] = "test-zo-secret-key"
        try:
            saved_cookie = self.cookie
            self.cookie = None
            ext_bad, _ = self._req("GET", "/api/voice/balance", extra_headers={"X-Voice-Key": "wrong", "X-User-Id": uid_a})
            self.assertEqual(ext_bad, 401)
            ext_ok, ext_bal = self._req("GET", "/api/voice/balance", extra_headers={"X-Voice-Key": "test-zo-secret-key", "X-User-Id": uid_a})
            self.assertEqual(ext_ok, 200)
            self.assertEqual(ext_bal["balance"], 1000.0)
            self.cookie = saved_cookie
        finally:
            os.environ.pop("FACEPAY_VOICE_API_KEY", None)

        # 3. Merchant creates payment request & integer-amount QR (tests canonicalization fix)
        user_a_cookie = self.cookie
        self.cookie = None
        m_st, _ = self._req("POST", "/api/merchant/login", {"mode": "login", "identifier": "MERCH-CAFE-01", "password": "Merchant@123"})
        self.assertEqual(m_st, 200)
        pr_st, pr_res = self._req("POST", "/api/merchant/payment-requests", {"amount": 200, "note": "Cold Brew"})
        self.assertEqual(pr_st, 200)
        req_id = pr_res["payment_request"]["request_id"]
        qr_st, qr_res = self._req("POST", "/api/qr/create", {"amount": 200})
        self.assertEqual(qr_st, 200)
        qres_st, qres = self._req("POST", "/api/qr/resolve", {"qr_string": qr_res["qr_string"]})
        self.assertEqual(qres_st, 200)
        self.assertEqual(qres["resolved"]["target_id"], "MERCH-CAFE-01")

        # 4. Atomic payment with idempotency_key prevents duplicates
        self.cookie = user_a_cookie
        _, auth_res = self._req("POST", "/api/terminal/authenticate-face", {"descriptor": face, "frame_count": 4, "motion_delta": 0.14, "liveness_score": 0.92})
        ftok = auth_res["face_auth_token"]
        pay_st, pay_res = self._req(
            "POST", "/api/payments/execute",
            {
                "face_auth_token": ftok, "merchant_id": "MERCH-CAFE-01",
                "account_id": nr_a["account_id"], "amount": 200,
                "gesture": "THUMBS_UP", "palm_descriptor": palm,
                "idempotency_key": "IDEM-TEST-001",
                "payment_request_id": req_id,
            },
        )
        self.assertEqual(pay_st, 200)
        self.assertEqual(pay_res["remaining_balance"], 800.0)
        txn_id = pay_res["transaction"]["transaction_id"]

        # Verify wallet ledger recorded entry
        ldg_st, ldg_res = self._req("GET", "/api/wallet/ledger")
        self.assertEqual(ldg_st, 200)
        self.assertGreaterEqual(len(ldg_res["ledger"]), 2)

        # Verify Closed Fist cancels payment cleanly
        _, auth2 = self._req("POST", "/api/terminal/authenticate-face", {"descriptor": face, "frame_count": 4, "motion_delta": 0.14, "liveness_score": 0.92})
        fist_st, _ = self._req(
            "POST", "/api/payments/execute",
            {
                "face_auth_token": auth2["face_auth_token"], "merchant_id": "MERCH-CAFE-01",
                "account_id": nr_a["account_id"], "amount": 50,
                "gesture": "CLOSED_FIST", "palm_descriptor": palm,
            },
        )
        self.assertEqual(fist_st, 400)

        # 5. Cross-user isolation: User B cannot debit User A's wallet
        self.cookie = None
        palm_b = [-0.25 if i % 2 == 0 else 0.35 for i in range(64)]
        face_b = [-0.30 if i % 2 == 0 else 0.25 for i in range(64)]
        self._req(
            "POST", "/api/auth/login",
            {
                "mode": "register", "mobile": "9876543322", "dob": "2001-02-12",
                "name": "Vikram Sen", "password": "Vikram@123", "palm_descriptor": palm_b,
                "gesture": "THUMBS_UP",
            },
        )
        self._req("POST", "/api/kyc/submit", {"aadhaar": make_valid_aadhaar("76543210987"), "consent": True})
        self._req("POST", "/api/biometrics/enroll", {"descriptor": face_b, "frame_count": 4, "motion_delta": 0.14, "liveness_score": 0.92})
        _, auth_b = self._req("POST", "/api/terminal/authenticate-face", {"descriptor": face_b, "frame_count": 4, "motion_delta": 0.14, "liveness_score": 0.92})
        cross_st, _ = self._req(
            "POST", "/api/payments/execute",
            {
                "face_auth_token": auth_b["face_auth_token"], "merchant_id": "MERCH-CAFE-01",
                "account_id": nr_a["account_id"], "amount": 100,
                "gesture": "THUMBS_UP", "palm_descriptor": palm_b,
            },
        )
        self.assertEqual(cross_st, 400)

        # 6. Merchant refunds demo transaction -> User A restored to 1,000 NR, request marked PAID
        self.cookie = None
        self._req("POST", "/api/merchant/login", {"mode": "login", "identifier": "MERCH-CAFE-01", "password": "Merchant@123"})
        _, m_reqs = self._req("GET", "/api/merchant/payment-requests")
        self.assertEqual(m_reqs["payment_requests"][0]["status"], "PAID")
        rfd_st, rfd_res = self._req("POST", "/api/merchant/refund", {"transaction_id": txn_id, "reason": "Test refund"})
        self.assertEqual(rfd_st, 200)
        self.assertEqual(rfd_res["refund"]["customer_balance"], 1000.0)
        self.assertEqual(rfd_res["refund"]["merchant_balance"], 0.0)

        # Double-refund rejected
        rfd2_st, _ = self._req("POST", "/api/merchant/refund", {"transaction_id": txn_id})
        self.assertEqual(rfd2_st, 400)

        # 7. Admin merchant status + demo token adjustment
        self.cookie = None
                self._req("POST", "/api/host/login", {"host_id": TEST_HOST_ID, "password": TEST_HOST_PASSWORD})
        ms_st, ms_res = self._req("POST", "/api/admin/merchant-status", {"merchant_id": "MERCH-BOOK-02", "status": "SUSPENDED"})
        self.assertEqual(ms_st, 200)
        self.assertEqual(ms_res["merchant"]["status"], "SUSPENDED")
        adj_st, adj_res = self._req("POST", "/api/admin/wallet-adjust", {"user_id": uid_a, "delta": 250, "reason": "Demo bonus"})
        self.assertEqual(adj_st, 200)
        self.assertEqual(adj_res["adjustment"]["new_balance"], 1250.0)


if __name__ == "__main__":
    unittest.main()
