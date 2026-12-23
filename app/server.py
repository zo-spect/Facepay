"""HTTP server and REST API for the FacePay prototype."""

import hashlib
import hmac
import json
import mimetypes
import os
import re
import secrets
import threading
import time
from datetime import date, datetime
from http import cookies
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlparse

from app.biometrics.face import FaceRecognizer, LivenessDetector
from app.biometrics.gesture import GestureRecognizer
from app.config import (
    DAILY_TXN_LIMIT,
    FACE_MATCH_THRESHOLD,
    HIGH_VALUE_ALERT_THRESHOLD,
    HOST,
    HOST_ADMIN_ID,
    HOST_ADMIN_PASSWORD_HASH,
    MASTER_KEY,
    MAX_TXN_AMOUNT,
    PORT,
    STATIC_DIR,
    TOKEN_SYMBOL,
)
from app.database.database import database_exists, init_db, remove_database_file
from app.database.repositories import (
    admin_adjust_wallet_tokens,
    admin_set_merchant_status,
    admin_set_user_status,
    cancel_payment_request,
    consume_face_auth_jti,
    consume_liveness_challenge,
    create_liveness_challenge,
    create_merchant,
    create_payment_request,
    create_transaction_record,
    create_user,
    credit_customer_wallet,
    credit_merchant_wallet,
    debit_wallet_balance,
    execute_atomic_payment,
    get_active_biometric_template,
    get_database_overview,
    get_kyc_summary,
    get_merchant,
    get_merchant_by_identifier,
    get_user_by_id,
    get_user_by_mobile,
    get_user_daily_spend,
    get_user_palm_descriptor,
    is_face_auth_jti_used,
    is_user_locked,
    list_all_active_biometric_templates,
    list_enrolled_demo_profiles,
    list_merchant_payment_requests,
    list_merchant_transactions,
    list_merchants,
    list_payment_accounts,
    list_recent_logged_in_customers,
    list_user_audit_logs,
    list_user_transactions,
    list_wallet_ledger,
    record_failed_attempt,
    record_merchant_failed_attempt,
    refund_transaction,
    reset_failed_attempts,
    reset_merchant_failed_attempts,
    revoke_biometric_templates,
    save_biometric_template,
    save_user_palm_and_gesture,
    set_user_password,
    store_aadhaar_kyc,
    topup_wallet_balance,
    update_user_profile,
    verify_aadhaar_against_vault,
)
from app.payment.provider import MockPaymentProvider
from app.payment.risk import evaluate_transaction_risk
from app.security.alerts import (
    acknowledge_security_alert,
    create_security_alert,
    list_security_alerts,
)
from app.security.audit import record_auth_event
from app.security.encryption import validate_aadhaar_number, verify_password
from app.security.tokens import issue_session_token, verify_session_token
from app.voice import parse_voice_command

_VOICE_LOCK = threading.Lock()
_PENDING_VOICE_PAYMENTS: Dict[str, Dict[str, Any]] = {}

MOBILE_RE = re.compile(r"^[6-9]\d{9}$")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
GSTIN_RE = re.compile(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z]{1}[1-9A-Z]{1}Z[0-9A-Z]{1}$")
SESSION_COOKIE_NAME = "facepay_session"

face_recognizer = FaceRecognizer()
liveness_detector = LivenessDetector()
gesture_recognizer = GestureRecognizer()

_RATE_LOCK = threading.Lock()
_IP_RATE_BUCKETS: Dict[str, List[float]] = {}
_HOST_FAILED_STATE: Dict[str, int] = {"attempts": 0, "locked_until": 0}


def _check_rate_limit(bucket_key: str, limit: int = 20, window_seconds: int = 60) -> bool:
    now = time.time()
    cutoff = now - window_seconds
    with _RATE_LOCK:
        stamps = [ts for ts in _IP_RATE_BUCKETS.get(bucket_key, []) if ts >= cutoff]
        if len(stamps) >= limit:
            _IP_RATE_BUCKETS[bucket_key] = stamps
            return False
        stamps.append(now)
        _IP_RATE_BUCKETS[bucket_key] = stamps
        return True


def _validate_dob(dob_str: str) -> Tuple[bool, str]:
    try:
        parsed = datetime.strptime(dob_str, "%Y-%m-%d").date()
    except ValueError:
        return False, "Date of birth must be in YYYY-MM-DD format."
    today = date.today()
    if parsed >= today:
        return False, "Date of birth must be in the past."
    age = today.year - parsed.year - ((today.month, today.day) < (parsed.month, parsed.day))
    if age < 18:
        return False, "User must be at least 18 years old to enroll in FacePay."
    if age > 120:
        return False, "Please enter a valid date of birth."
    return True, dob_str


def _issue_face_auth_token(user_id: str, template_id: str, similarity: float) -> str:
    exp = int(time.time()) + 180
    jti = secrets.token_hex(8)
    payload = f"{user_id}|{template_id}|{similarity:.4f}|{exp}|{jti}"
    sig = hmac.new(MASTER_KEY, f"faceauth:{payload}".encode("utf-8"), hashlib.sha256).hexdigest()
    return f"{payload}|{sig}"


def _verify_face_auth_token(
    token: str,
    expected_user_id: Optional[str] = None,
    consume: bool = False,
    db_path: Optional[Path] = None,
) -> Tuple[bool, str]:
    parts = (token or "").split("|")
    if len(parts) != 6:
        return False, "Missing or invalid live face verification token."
    t_uid, t_tpl, t_sim, t_exp, t_jti, sig = parts
    if expected_user_id and t_uid != expected_user_id:
        return False, "Face authorization token does not belong to the active user."
    try:
        exp_ts = int(t_exp)
    except ValueError:
        return False, "Malformed face authorization expiry."
    if exp_ts < int(time.time()):
        return False, "Face authorization expired. Please re-verify your face at the terminal."
    payload = f"{t_uid}|{t_tpl}|{t_sim}|{t_exp}|{t_jti}"
    expected = hmac.new(MASTER_KEY, f"faceauth:{payload}".encode("utf-8"), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(sig, expected):
        return False, "Face authorization signature invalid."
    if db_path is not None and is_face_auth_jti_used(t_jti, db_path=db_path):
        return False, "Face authorization token has already been used. Scan your face again."
    if consume:
        if not consume_face_auth_jti(t_jti, t_uid, exp_ts, db_path=db_path):
            return False, "Face authorization token has already been used. Scan your face again."
    return True, t_uid


def _determine_next_step(user: Dict[str, Any], db_path: Optional[Path] = None) -> str:
    if user.get("kyc_status") != "VERIFIED":
        return "/kyc.html"
    tpl = get_active_biometric_template(user["user_id"], db_path=db_path)
    if not tpl:
        return "/enroll.html"
    return "/terminal.html"


class FacePayRequestHandler(BaseHTTPRequestHandler):
    """Handles REST API requests and static web assets."""

    db_path: Optional[Path] = None
    static_dir: Path = STATIC_DIR

    def log_message(self, format: str, *args: Any) -> None:
        return  # Keep console output clean; structured audit logs are written to SQLite.

    def _send_security_headers(self, cache_control: str = "no-store") -> None:
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "strict-origin-when-cross-origin")
        self.send_header("Cache-Control", cache_control)
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; script-src 'self' 'wasm-unsafe-eval' blob:; worker-src 'self' blob:; connect-src 'self' data: blob:; object-src 'none'; frame-ancestors 'none'; base-uri 'self'",
        )
        self.send_header("Permissions-Policy", "camera=(self), microphone=(), geolocation=()")

    def _check_same_origin(self) -> bool:
        origin = self.headers.get("Origin")
        host = self.headers.get("Host")
        if origin and host:
            parsed_origin = urlparse(origin)
            if parsed_origin.netloc and parsed_origin.netloc != host:
                self._send_json(403, {"error": "Cross-origin POST request rejected."})
                return False
        return True

    def _require_any_session(self) -> Optional[Dict[str, Any]]:
        token = self._extract_token()
        claims = verify_session_token(token)
        if not claims or claims.get("role") not in {"CUSTOMER", "MERCHANT", "HOST"}:
            self._send_json(401, {"error": "Active FacePay session required."})
            return None
        return claims

    def _send_json(
        self, status: int, payload: Dict[str, Any], extra_headers: Optional[Dict[str, str]] = None
    ) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self._send_security_headers()
        if extra_headers:
            for k, v in extra_headers.items():
                self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def _read_json_body(self) -> Dict[str, Any]:
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0 or length > 2_000_000:
            raise ValueError("Invalid or empty request body.")
        raw = self.rfile.read(length)
        data = json.loads(raw.decode("utf-8"))
        if not isinstance(data, dict):
            raise ValueError("JSON body must be an object.")
        return data

    def _extract_token(self) -> Optional[str]:
        auth_header = self.headers.get("Authorization", "")
        if auth_header.startswith("Bearer "):
            return auth_header[7:].strip()
        cookie_header = self.headers.get("Cookie", "")
        if cookie_header:
            jar = cookies.SimpleCookie()
            jar.load(cookie_header)
            if SESSION_COOKIE_NAME in jar:
                return jar[SESSION_COOKIE_NAME].value
        return None

    def _require_user(self) -> Optional[Dict[str, Any]]:
        token = self._extract_token()
        claims = verify_session_token(token)
        if not claims or claims.get("role", "CUSTOMER") != "CUSTOMER":
            self._send_json(401, {"error": "Customer authentication required. Please log in first."})
            return None
        user = get_user_by_id(claims["sub"], db_path=self.db_path)
        if not user or user.get("status") != "ACTIVE":
            self._send_json(401, {"error": "User session is no longer valid."})
            return None
        return user

    def _require_merchant(self) -> Optional[Dict[str, Any]]:
        token = self._extract_token()
        claims = verify_session_token(token)
        if not claims or claims.get("role") != "MERCHANT":
            self._send_json(401, {"error": "Merchant authentication required. Please sign in as a merchant."})
            return None
        merchant = get_merchant(claims["sub"], db_path=self.db_path)
        if not merchant or merchant.get("status") != "ACTIVE":
            self._send_json(401, {"error": "Merchant session is no longer valid."})
            return None
        return merchant

    def _require_host(self) -> Optional[Dict[str, Any]]:
        token = self._extract_token()
        claims = verify_session_token(token)
        if not claims or claims.get("role") != "HOST" or claims.get("sub") != HOST_ADMIN_ID:
            self._send_json(401, {"error": "Host administrator ID and password required to access the database."})
            return None
        return claims

    def _require_voice_or_user(self) -> Optional[Dict[str, Any]]:
        """Authenticate Zo VoicePay via env-var FACEPAY_VOICE_API_KEY + X-User-Id, OR active Customer cookie."""
        client_ip = self.client_address[0] if self.client_address else "unknown"
        if not _check_rate_limit(f"voice:{client_ip}", limit=40, window_seconds=60):
            self._send_json(429, {"error": "Too many VoicePay requests. Please wait a moment."})
            return None
        configured_key = os.environ.get("FACEPAY_VOICE_API_KEY", "").strip()
        provided_key = self.headers.get("X-Voice-Key", "").strip()
        if configured_key and provided_key:
            if not hmac.compare_digest(provided_key.encode("utf-8"), configured_key.encode("utf-8")):
                self._send_json(401, {"error": "Invalid VoicePay API key."})
                return None
            uid = self.headers.get("X-User-Id", "").strip()
            if uid:
                u = get_user_by_id(uid, db_path=self.db_path)
                if not u or u.get("status") != "ACTIVE":
                    self._send_json(404, {"error": "Target FacePay user not found or inactive."})
                    return None
                return u
        return self._require_user()

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path

        if path.startswith("/api/"):
            self._handle_api_get(path)
            return

        if path == "/":
            self.send_response(302)
            self.send_header("Location", "/activate")
            self._send_security_headers()
            self.end_headers()
            return

        if path in {"/activate", "/auth/login", "/login"}:
            path = "/login.html"

        target = (self.static_dir / path.lstrip("/")).resolve()
        if not str(target).startswith(str(self.static_dir.resolve())) or not target.is_file():
            self._send_json(404, {"error": "Not found"})
            return

        mime, _ = mimetypes.guess_type(str(target))
        suffix = target.suffix.lower()
        if suffix == ".webmanifest":
            mime = "application/manifest+json"
        elif suffix == ".mjs":
            mime = "text/javascript"
        elif suffix == ".wasm":
            mime = "application/wasm"
        elif suffix == ".task":
            mime = "application/octet-stream"
        elif suffix == ".woff2":
            mime = "font/woff2"
        mime = mime or "application/octet-stream"
        content_type = (
            f"{mime}; charset=utf-8"
            if mime.startswith("text/") or mime in {"application/javascript", "application/json", "application/manifest+json", "image/svg+xml"}
            else mime
        )
        content = target.read_bytes()
        cache_hdr = (
            "public, max-age=86400, immutable"
            if ("/vendor/mediapipe/" in path or "/vendor/fonts/" in path)
            else "no-store"
        )
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(content)))
        self._send_security_headers(cache_control=cache_hdr)
        if target.name == "sw.js":
            self.send_header("Service-Worker-Allowed", "/")
        self.end_headers()
        self.wfile.write(content)

    def do_POST(self) -> None:
        if not self._check_same_origin():
            return
        parsed = urlparse(self.path)
        path = parsed.path
        if not path.startswith("/api/"):
            self._send_json(404, {"error": "API endpoint not found"})
            return
        self._handle_api_post(path)

    def _handle_api_get(self, path: str) -> None:
        if path == "/api/health":
            self._send_json(200, {"status": "ok", "service": "facepay-prototype"})
            return

        if path == "/api/merchants":
            if not database_exists(self.db_path):
                self._send_json(200, {"merchants": []})
                return
            self._send_json(200, {"merchants": list_merchants(db_path=self.db_path)})
            return

        if path == "/api/terminal/demo-profiles":
            if not self._require_any_session():
                return
            if not database_exists(self.db_path):
                self._send_json(200, {"profiles": []})
                return
            self._send_json(200, {"profiles": list_enrolled_demo_profiles(db_path=self.db_path)})
            return

        if path == "/api/terminal/recent-customers":
            if not self._require_any_session():
                return
            if not database_exists(self.db_path):
                self._send_json(200, {"customers": []})
                return
            self._send_json(
                200, {"customers": list_recent_logged_in_customers(db_path=self.db_path)}
            )
            return

        if path == "/api/host/me":
            host_claims = self._require_host()
            if not host_claims:
                return
            self._send_json(
                200,
                {
                    "host_id": HOST_ADMIN_ID,
                    "role": "HOST",
                    "database_exists": database_exists(self.db_path),
                },
            )
            return

        if path == "/api/database/overview":
            if not self._require_host():
                return
            self._send_json(200, get_database_overview(db_path=self.db_path))
            return

        if path == "/api/admin/alerts":
            if not self._require_host():
                return
            if not database_exists(self.db_path):
                self._send_json(200, {"alerts": []})
                return
            self._send_json(200, {"alerts": list_security_alerts(limit=60, db_path=self.db_path)})
            return

        if path == "/api/merchant/me":
            merchant = self._require_merchant()
            if not merchant:
                return
            txns = list_merchant_transactions(merchant["merchant_id"], db_path=self.db_path)
            logs = list_user_audit_logs(merchant["merchant_id"], db_path=self.db_path)
            reqs = list_merchant_payment_requests(merchant["merchant_id"], db_path=self.db_path)
            self._send_json(
                200,
                {
                    "merchant": {
                        "merchant_id": merchant["merchant_id"],
                        "merchant_name": merchant["merchant_name"],
                        "category": merchant["category"],
                        "email": merchant.get("email"),
                        "mobile_masked": merchant.get("mobile_masked"),
                        "gstin_masked": merchant.get("gstin_masked"),
                        "provider_reference": merchant["provider_reference"],
                        "wallet_balance": float(merchant.get("wallet_balance") or 0.0),
                        "currency": TOKEN_SYMBOL,
                        "created_at": merchant.get("created_at"),
                    },
                    "transactions": txns,
                    "payment_requests": reqs,
                    "logs": logs,
                },
            )
            return

        if path == "/api/merchant/payment-requests":
            merchant = self._require_merchant()
            if not merchant:
                return
            self._send_json(
                200,
                {"payment_requests": list_merchant_payment_requests(merchant["merchant_id"], db_path=self.db_path)},
            )
            return

        if path == "/api/voice/merchants":
            if not self._require_voice_or_user():
                return
            self._send_json(200, {"merchants": list_merchants(db_path=self.db_path)})
            return

        if path == "/api/voice/balance":
            v_user = self._require_voice_or_user()
            if not v_user:
                return
            accts = list_payment_accounts(v_user["user_id"], db_path=self.db_path)
            wallet = next((a for a in accts if a["account_type"] == "TOKEN_WALLET"), None)
            self._send_json(
                200,
                {
                    "ok": True,
                    "user_id": v_user["user_id"],
                    "name": v_user["name"],
                    "currency": TOKEN_SYMBOL,
                    "balance": float(wallet["balance"]) if wallet else 0.0,
                    "demo_token_notice": "NR is an internal project demonstration token, not real currency.",
                },
            )
            return

        if path == "/api/voice/transactions":
            v_user = self._require_voice_or_user()
            if not v_user:
                return
            self._send_json(
                200,
                {"ok": True, "transactions": list_user_transactions(v_user["user_id"], limit=10, db_path=self.db_path)},
            )
            return

        user = self._require_user()
        if not user:
            return

        if path == "/api/me":
            kyc = get_kyc_summary(user["user_id"], db_path=self.db_path)
            tpl = get_active_biometric_template(user["user_id"], db_path=self.db_path)
            accounts = list_payment_accounts(user["user_id"], db_path=self.db_path)
            spent_today = get_user_daily_spend(user["user_id"], db_path=self.db_path)
            self._send_json(
                200,
                {
                    "user": {
                        "user_id": user["user_id"],
                        "name": user["name"],
                        "mobile_masked": user["mobile_masked"],
                        "dob": user["dob"],
                        "registered_gesture": user.get("registered_gesture"),
                        "palm_mode": user.get("palm_mode") or "CAMERA",
                        "palm_handedness": user.get("palm_handedness"),
                        "has_palm": bool(user.get("palm_template_encrypted")),
                        "kyc_status": user["kyc_status"],
                        "kyc_reference": user["kyc_reference"],
                        "created_at": user["created_at"],
                    },
                    "kyc": kyc,
                    "biometric": (
                        {
                            "template_id": tpl["template_id"],
                            "version": tpl["version"],
                            "liveness_score": tpl["liveness_score"],
                            "has_photo": False,
                            "template_only": True,
                            "status": tpl["status"],
                            "created_at": tpl["created_at"],
                        }
                        if tpl
                        else None
                    ),
                    "accounts": accounts,
                    "limits": {
                        "token_symbol": TOKEN_SYMBOL,
                        "max_txn_amount": MAX_TXN_AMOUNT,
                        "daily_limit": DAILY_TXN_LIMIT,
                        "spent_today": spent_today,
                        "remaining_today": max(0.0, DAILY_TXN_LIMIT - spent_today),
                    },
                    "next_step": _determine_next_step(user, db_path=self.db_path),
                },
            )
            return

        if path == "/api/transactions":
            txns = list_user_transactions(user["user_id"], db_path=self.db_path)
            self._send_json(200, {"transactions": txns})
            return

        if path == "/api/audit-logs":
            logs = list_user_audit_logs(user["user_id"], db_path=self.db_path)
            self._send_json(200, {"logs": logs})
            return

        if path == "/api/security-alerts":
            alerts = list_security_alerts(user_id=user["user_id"], limit=30, db_path=self.db_path)
            self._send_json(200, {"alerts": alerts})
            return

        if path == "/api/wallet/ledger":
            ledger = list_wallet_ledger(user["user_id"], limit=40, db_path=self.db_path)
            self._send_json(200, {"ledger": ledger})
            return

        self._send_json(404, {"error": "API endpoint not found"})

    def _handle_api_post(self, path: str) -> None:
        try:
            data = self._read_json_body() if path != "/api/auth/logout" else {}
        except ValueError as exc:
            self._send_json(400, {"error": str(exc)})
            return

        if path == "/api/auth/login":
            client_ip = self.client_address[0] if self.client_address else "unknown"
            if not _check_rate_limit(f"login:{client_ip}", limit=25, window_seconds=60):
                self._send_json(429, {"error": "Too many login attempts. Please wait a minute."})
                return
            self._api_login(data)
            return

        if path == "/api/merchant/login":
            client_ip = self.client_address[0] if self.client_address else "unknown"
            if not _check_rate_limit(f"mlogin:{client_ip}", limit=20, window_seconds=60):
                self._send_json(429, {"error": "Too many merchant login attempts. Please wait a minute."})
                return
            self._api_merchant_login(data)
            return

        if path == "/api/host/login":
            client_ip = self.client_address[0] if self.client_address else "unknown"
            if not _check_rate_limit(f"hlogin:{client_ip}", limit=15, window_seconds=60):
                self._send_json(429, {"error": "Too many host login attempts. Please wait a minute."})
                return
            self._api_host_login(data)
            return

        if path == "/api/terminal/identify-face":
            self._api_terminal_identify_face(data)
            return

        if path == "/api/terminal/liveness-challenge":
            self._api_terminal_liveness_challenge(data)
            return

        if path == "/api/biometrics/verify-gesture":
            raw_expected = str(data.get("expected_gesture", "")).strip().upper()
            expected = gesture_recognizer.normalize(raw_expected) if raw_expected else ""
            landmarks = data.get("landmarks")
            allowed = set(gesture_recognizer.SELECTABLE_GESTURES) | {"OK_SIGN"}
            if expected and expected not in allowed:
                self._send_json(400, {"error": "Unknown gesture target."})
                return
            if not isinstance(landmarks, list) or len(landmarks) != 21:
                self._send_json(400, {"error": "Expected 21 MediaPipe hand landmarks."})
                return
            if expected:
                res = gesture_recognizer.verify_gesture_landmarks(expected, landmarks)
                self._send_json(200, res)
            else:
                res = gesture_recognizer.classify_landmarks(landmarks)
                self._send_json(200, {"verified": res["gesture"] != "UNKNOWN", "detected": res["gesture"], **res})
            return

        if path == "/api/merchant/payment-requests":
            merchant = self._require_merchant()
            if not merchant:
                return
            try:
                amount = round(float(data.get("amount", 0)), 2)
            except (TypeError, ValueError):
                self._send_json(400, {"error": "Enter a valid NR amount."})
                return
            if amount <= 0 or amount > MAX_TXN_AMOUNT:
                self._send_json(400, {"error": f"Amount must be between 1 and {int(MAX_TXN_AMOUNT)} {TOKEN_SYMBOL}."})
                return
            note = str(data.get("note", "")).strip()
            req_row = create_payment_request(merchant["merchant_id"], amount, note=note, db_path=self.db_path)
            self._send_json(200, {"ok": True, "payment_request": req_row})
            return

        if path == "/api/merchant/payment-requests/cancel":
            merchant = self._require_merchant()
            if not merchant:
                return
            rid = str(data.get("request_id", "")).strip()
            cancelled = cancel_payment_request(merchant["merchant_id"], rid, db_path=self.db_path)
            if not cancelled:
                self._send_json(404, {"error": "Pending payment request not found."})
                return
            self._send_json(200, {"ok": True, "payment_request": cancelled})
            return

        if path == "/api/merchant/refund":
            merchant = self._require_merchant()
            if not merchant:
                return
            self._api_merchant_refund(merchant, data)
            return

        if path == "/api/voice/intent":
            v_user = self._require_voice_or_user()
            if not v_user:
                return
            self._api_voice_intent(v_user, data)
            return

        if path == "/api/voice/prepare-payment":
            v_user = self._require_voice_or_user()
            if not v_user:
                return
            self._api_voice_prepare_payment(v_user, data)
            return

        if path == "/api/voice/cancel":
            v_user = self._require_voice_or_user()
            if not v_user:
                return
            with _VOICE_LOCK:
                _PENDING_VOICE_PAYMENTS.pop(v_user["user_id"], None)
            self._send_json(200, {"ok": True, "message": "Pending VoicePay draft cancelled."})
            return

        if path == "/api/qr/create":
            claims = self._require_any_session()
            if not claims:
                return
            self._api_qr_create(claims, data)
            return

        if path == "/api/qr/resolve":
            claims = self._require_any_session()
            if not claims:
                return
            self._api_qr_resolve(claims, data)
            return

        if path == "/api/payments/execute":
            client_ip = self.client_address[0] if self.client_address else "unknown"
            if not _check_rate_limit(f"pay:{client_ip}", limit=30, window_seconds=60):
                self._send_json(429, {"error": "Too many payment requests. Please wait a moment."})
                return
            self._api_execute_payment_flexible(data)
            return

        if path == "/api/database/remove":
            if not self._require_host():
                return
            self._api_database_remove(data)
            return

        if path == "/api/database/init":
            if not self._require_host():
                return
            init_db(db_path=self.db_path)
            self._send_json(200, {"ok": True, "exists": database_exists(self.db_path)})
            return

        if path == "/api/admin/alerts/acknowledge":
            if not self._require_host():
                return
            self._api_admin_acknowledge_alert(data)
            return

        if path == "/api/admin/user-status":
            if not self._require_host():
                return
            self._api_admin_user_status(data)
            return

        if path == "/api/admin/merchant-status":
            if not self._require_host():
                return
            mid = str(data.get("merchant_id", "")).strip()
            status = str(data.get("status", "")).strip().upper()
            updated = admin_set_merchant_status(mid, status, db_path=self.db_path)
            if not updated:
                self._send_json(404, {"error": "Merchant not found or invalid status (ACTIVE/SUSPENDED)."})
                return
            record_auth_event(mid, "ADMIN_MERCHANT_STATUS", "SUCCESS", f"Host set merchant status to {status}.", db_path=self.db_path)
            self._send_json(200, {"ok": True, "merchant": updated})
            return

        if path == "/api/admin/wallet-adjust":
            if not self._require_host():
                return
            uid = str(data.get("user_id", "")).strip()
            reason = str(data.get("reason", "Admin demo token adjustment")).strip()
            try:
                delta = round(float(data.get("delta", 0)), 2)
            except (TypeError, ValueError):
                self._send_json(400, {"error": "Enter a valid numeric token delta."})
                return
            if delta == 0 or abs(delta) > 50000:
                self._send_json(400, {"error": "Token adjustment must be between -50,000 and +50,000 NR (non-zero)."})
                return
            try:
                adj = admin_adjust_wallet_tokens(uid, delta, reason, db_path=self.db_path)
            except ValueError as exc:
                self._send_json(400, {"error": str(exc)})
                return
            if not adj:
                self._send_json(404, {"error": "Active NR Coin Wallet not found for user."})
                return
            record_auth_event(uid, "ADMIN_WALLET_ADJUST", "SUCCESS", f"Adjusted {delta:+.2f} NR: {reason}", db_path=self.db_path)
            self._send_json(200, {"ok": True, "adjustment": adj})
            return

        if path == "/api/auth/logout":
            claims = verify_session_token(self._extract_token())
            if claims:
                record_auth_event(
                    claims["sub"],
                    "SESSION_LOGOUT",
                    "SUCCESS",
                    f"{claims.get('role', 'CUSTOMER')} signed out.",
                    db_path=self.db_path,
                )
            self._send_json(
                200,
                {"ok": True},
                extra_headers={
                    "Set-Cookie": f"{SESSION_COOKIE_NAME}=; HttpOnly; SameSite=Lax; Path=/; Max-Age=0"
                },
            )
            return

        user = self._require_user()
        if not user:
            return

        if path == "/api/kyc/submit":
            self._api_kyc_submit(user, data)
            return

        if path == "/api/kyc/verify":
            self._api_kyc_verify(user, data)
            return

        if path == "/api/biometrics/enroll":
            client_ip = self.client_address[0] if self.client_address else "unknown"
            if not _check_rate_limit(f"enroll:{client_ip}", limit=20, window_seconds=60):
                self._send_json(429, {"error": "Too many enrollment requests. Please wait a moment."})
                return
            self._api_biometrics_enroll(user, data)
            return

        if path == "/api/biometrics/revoke":
            count = revoke_biometric_templates(user["user_id"], db_path=self.db_path)
            record_auth_event(
                user["user_id"],
                "BIOMETRIC_REVOCATION",
                "SUCCESS",
                f"Revoked {count} active biometric template(s).",
                db_path=self.db_path,
            )
            if count > 0:
                create_security_alert(
                    user["user_id"],
                    "LOW",
                    "BIOMETRIC_REVOKED",
                    f"Customer {user['name']} revoked {count} active facial template(s).",
                    db_path=self.db_path,
                )
            self._send_json(200, {"ok": True, "revoked_count": count})
            return

        if path == "/api/terminal/authenticate-face":
            self._api_terminal_face_auth(user, data)
            return

        if path == "/api/profile/update":
            self._api_profile_update(user, data)
            return

        if path == "/api/wallet/topup":
            self._api_wallet_topup(user, data)
            return

        self._send_json(404, {"error": "API endpoint not found"})

    def _api_login(self, data: Dict[str, Any]) -> None:
        mode = str(data.get("mode", "auto")).strip().lower()
        mobile = "".join(ch for ch in str(data.get("mobile", "")) if ch.isdigit())
        dob = str(data.get("dob", "")).strip()
        name = str(data.get("name", "")).strip()
        password = str(data.get("password", ""))
        palm_raw = data.get("palm_descriptor")
        palm_mode = str(data.get("palm_mode", "CAMERA")).strip().upper()
        if palm_mode not in {"CAMERA", "SENSOR"}:
            palm_mode = "CAMERA"
        palm_handedness = str(data.get("palm_handedness", "")).strip().upper() or None
        if palm_handedness and palm_handedness not in {"LEFT", "RIGHT", "BOTH", "UNKNOWN"}:
            palm_handedness = None
        face_raw = data.get("face_descriptor")
        face_mode = str(data.get("face_mode", "SENSOR")).strip().upper()
        if face_mode not in {"CAMERA", "SENSOR"}:
            face_mode = "SENSOR"
        try:
            face_liveness = float(data.get("face_liveness") or 0.0)
        except (TypeError, ValueError):
            face_liveness = 0.0
        gesture_raw = str(data.get("gesture", "")).strip().upper()

        palm_descriptor: Optional[List[float]] = None
        if isinstance(palm_raw, list) and len(palm_raw) >= 8:
            palm_descriptor = face_recognizer.generate_embedding({"descriptor": palm_raw})

        face_activated = False
        if isinstance(face_raw, list) and len(face_raw) >= 8:
            face_recognizer.generate_embedding({"descriptor": face_raw})
            face_activated = True

        if gesture_raw and gesture_recognizer.recognize({"gesture": gesture_raw}) != "CONFIRM":
            self._send_json(400, {"error": "Select a valid confirmation gesture (Thumbs Up, Palm Hold, Victory, or OK)."})
            return

        gesture_landmarks = data.get("gesture_landmarks")
        gesture_landmark_verified = False
        if gesture_landmarks is not None:
            if not isinstance(gesture_landmarks, list) or len(gesture_landmarks) != 21:
                self._send_json(400, {"error": "Invalid hand landmarks payload for gesture verification."})
                return
            gl_check = gesture_recognizer.verify_gesture_landmarks(gesture_raw, gesture_landmarks)
            if not gl_check["verified"]:
                self._send_json(
                    400,
                    {"error": f"Hand gesture verification failed: expected {gesture_raw}, detected {gl_check['detected']}."},
                )
                return
            gesture_landmark_verified = True

        if mode in ("login", "register"):
            if not palm_descriptor:
                self._send_json(400, {"error": "Palm impression scan is required to log in."})
                return
            if not gesture_raw:
                self._send_json(400, {"error": "Select your payment confirmation gesture."})
                return

        if not MOBILE_RE.match(mobile):
            self._send_json(
                400, {"error": "Enter a valid 10-digit Indian mobile number starting with 6-9."}
            )
            return

        dob_ok, dob_msg = _validate_dob(dob)
        if not dob_ok:
            self._send_json(400, {"error": dob_msg})
            return

        if len(password) < 6:
            self._send_json(
                400, {"error": "Security Password must be at least 6 characters long."}
            )
            return

        existing = get_user_by_mobile(mobile, db_path=self.db_path)
        if existing:
            if mode == "register":
                self._send_json(
                    409,
                    {"error": "This mobile number is already registered. Please use Previous Customer Login."},
                )
                return
            if is_user_locked(existing):
                record_auth_event(
                    existing["user_id"],
                    "LOGIN_MOBILE_DOB",
                    "BLOCKED",
                    "Account temporarily locked due to repeated failed attempts.",
                    db_path=self.db_path,
                )
                self._send_json(
                    429,
                    {"error": "Account temporarily locked due to repeated failed attempts. Try again later."},
                )
                return

            if existing["dob"] != dob:
                attempts = record_failed_attempt(existing["user_id"], db_path=self.db_path)
                record_auth_event(
                    existing["user_id"],
                    "LOGIN_MOBILE_DOB",
                    "FAILED",
                    f"DOB verification mismatch (attempt {attempts}).",
                    db_path=self.db_path,
                )
                if attempts >= 5:
                    create_security_alert(
                        existing["user_id"],
                        "HIGH",
                        "ACCOUNT_LOCKOUT",
                        f"Customer {existing['name']} locked out after {attempts} failed login attempts.",
                        db_path=self.db_path,
                    )
                self._send_json(401, {"error": "Mobile number, Date of Birth, or Password did not match."})
                return

            if existing.get("password_hash"):
                if not verify_password(password, existing["password_hash"]):
                    attempts = record_failed_attempt(existing["user_id"], db_path=self.db_path)
                    record_auth_event(
                        existing["user_id"],
                        "LOGIN_MOBILE_DOB",
                        "FAILED",
                        f"Customer password mismatch (attempt {attempts}).",
                        db_path=self.db_path,
                    )
                    if attempts >= 5:
                        create_security_alert(
                            existing["user_id"],
                            "HIGH",
                            "ACCOUNT_LOCKOUT",
                            f"Customer {existing['name']} locked out due to repeated password mismatches.",
                            db_path=self.db_path,
                        )
                    self._send_json(401, {"error": "Mobile number, Date of Birth, or Password did not match."})
                    return
            else:
                set_user_password(existing["user_id"], password, db_path=self.db_path)

            stored_palm = get_user_palm_descriptor(existing["user_id"], db_path=self.db_path)
            if stored_palm and palm_descriptor:
                palm_sim = face_recognizer.compare(palm_descriptor, stored_palm)
                if palm_sim < 0.78:
                    attempts = record_failed_attempt(existing["user_id"], db_path=self.db_path)
                    record_auth_event(
                        existing["user_id"],
                        "LOGIN_PALM_VERIFY",
                        "FAILED",
                        f"Palm impression mismatch (similarity={palm_sim:.2f}).",
                        db_path=self.db_path,
                    )
                    if attempts >= 5:
                        create_security_alert(
                            existing["user_id"],
                            "HIGH",
                            "ACCOUNT_LOCKOUT",
                            f"Customer {existing['name']} locked out after repeated palm mismatches.",
                            db_path=self.db_path,
                        )
                    self._send_json(401, {"error": "Palm impression did not match your enrolled palm."})
                    return

            if existing.get("registered_gesture") and gesture_raw:
                if not gesture_recognizer.matches_registered(gesture_raw, existing["registered_gesture"]):
                    attempts = record_failed_attempt(existing["user_id"], db_path=self.db_path)
                    record_auth_event(
                        existing["user_id"],
                        "LOGIN_GESTURE_VERIFY",
                        "FAILED",
                        "Submitted gesture did not match registered gesture.",
                        db_path=self.db_path,
                    )
                    self._send_json(401, {"error": "Confirmation gesture did not match your registered gesture."})
                    return

            # Enroll palm/gesture if this legacy account didn't have one yet, and update last_login_at.
            save_user_palm_and_gesture(
                existing["user_id"],
                palm_descriptor=None if stored_palm else palm_descriptor,
                gesture=None if existing.get("registered_gesture") else (gesture_raw or None),
                palm_mode=palm_mode if not existing.get("palm_mode") else None,
                palm_handedness=palm_handedness,
                db_path=self.db_path,
            )

            reset_failed_attempts(existing["user_id"], db_path=self.db_path)
            user = get_user_by_id(existing["user_id"], db_path=self.db_path) or existing
            is_new_user = False
        else:
            if mode == "login":
                self._send_json(
                    404,
                    {"error": "No previous customer found for this mobile number. Switch to New Customer Login to create one."},
                )
                return
            if len(name) < 2:
                self._send_json(
                    400,
                    {
                        "error": "Full Name (at least 2 characters) is required for first-time customer registration.",
                        "needs_name": True,
                    },
                )
                return
            user = create_user(
                name=name,
                mobile=mobile,
                dob=dob,
                password=password,
                palm_descriptor=palm_descriptor,
                gesture=gesture_raw or "THUMBS_UP",
                palm_mode=palm_mode,
                palm_handedness=palm_handedness,
                db_path=self.db_path,
            )
            is_new_user = True

        token = issue_session_token(user["user_id"], user["mobile_masked"], role="CUSTOMER")
        next_step = _determine_next_step(user, db_path=self.db_path)
        record_auth_event(
            user["user_id"],
            "LOGIN_MOBILE_DOB",
            "SUCCESS",
            "New customer enrollment started." if is_new_user else "Customer signed in.",
            db_path=self.db_path,
        )
        if face_activated:
            record_auth_event(
                user["user_id"],
                "LOGIN_FACE_ACTIVATION",
                "SUCCESS",
                f"Face activation armed ({face_mode}, liveness={face_liveness:.2f}).",
                db_path=self.db_path,
            )

        self._send_json(
            200,
            {
                "ok": True,
                "role": "CUSTOMER",
                "is_new_user": is_new_user,
                "token": token,
                "next_step": next_step,
                "activation_modes": {
                    "palm": bool(palm_descriptor),
                    "palm_mode": palm_mode if palm_descriptor else None,
                    "face": face_activated,
                    "face_mode": face_mode if face_activated else None,
                    "gesture": bool(gesture_raw),
                    "gesture_type": gesture_raw or None,
                    "gesture_landmark_verified": gesture_landmark_verified,
                },
                "user": {
                    "user_id": user["user_id"],
                    "name": user["name"],
                    "mobile_masked": user["mobile_masked"],
                    "dob": user["dob"],
                    "kyc_status": user["kyc_status"],
                },
            },
            extra_headers={
                "Set-Cookie": f"{SESSION_COOKIE_NAME}={token}; HttpOnly; SameSite=Lax; Path=/; Max-Age=3600"
            },
        )

    def _api_merchant_login(self, data: Dict[str, Any]) -> None:
        mode = str(data.get("mode", "login")).strip().lower()
        identifier = str(data.get("identifier", "")).strip()
        password = str(data.get("password", ""))

        if len(password) < 6:
            self._send_json(
                400, {"error": "Merchant Security Passkey must be at least 6 characters long."}
            )
            return

        if mode == "register":
            merchant_name = str(data.get("merchant_name", "")).strip()
            category = str(data.get("category", "Retail")).strip()
            email = str(data.get("email", identifier)).strip().lower()
            mobile = "".join(ch for ch in str(data.get("mobile", "")) if ch.isdigit())
            gstin = str(data.get("gstin", "")).strip().upper()

            if len(merchant_name) < 2:
                self._send_json(400, {"error": "Business Name (at least 2 characters) is required."})
                return
            if not EMAIL_RE.match(email):
                self._send_json(400, {"error": "Enter a valid Merchant Business Email."})
                return
            if not MOBILE_RE.match(mobile):
                self._send_json(400, {"error": "Enter a valid 10-digit Merchant Contact Mobile."})
                return
            if not GSTIN_RE.match(gstin):
                self._send_json(
                    400, {"error": "Enter a valid 15-character GSTIN (e.g. 29ABCDE1234F1Z5)."}
                )
                return

            try:
                merchant = create_merchant(
                    merchant_name=merchant_name,
                    category=category,
                    email=email,
                    mobile=mobile,
                    gstin=gstin,
                    password=password,
                    db_path=self.db_path,
                )
            except ValueError as exc:
                self._send_json(409, {"error": str(exc)})
                return
            is_new = True
        else:
            if not identifier:
                self._send_json(400, {"error": "Enter your Merchant ID or Business Email."})
                return
            merchant = get_merchant_by_identifier(identifier, db_path=self.db_path)
            if not merchant:
                self._send_json(401, {"error": "Merchant account not found or passkey invalid."})
                return
            if is_user_locked(merchant):
                record_auth_event(
                    merchant["merchant_id"],
                    "MERCHANT_LOGIN",
                    "BLOCKED",
                    "Merchant account locked due to repeated failed attempts.",
                    db_path=self.db_path,
                )
                self._send_json(429, {"error": "Merchant account temporarily locked. Try again later."})
                return
            if not verify_password(password, merchant.get("password_hash")):
                attempts = record_merchant_failed_attempt(
                    merchant["merchant_id"], db_path=self.db_path
                )
                record_auth_event(
                    merchant["merchant_id"],
                    "MERCHANT_LOGIN",
                    "FAILED",
                    f"Merchant passkey mismatch (attempt {attempts}).",
                    db_path=self.db_path,
                )
                self._send_json(401, {"error": "Merchant account not found or passkey invalid."})
                return
            reset_merchant_failed_attempts(merchant["merchant_id"], db_path=self.db_path)
            is_new = False

        token = issue_session_token(
            merchant["merchant_id"],
            merchant.get("mobile_masked") or merchant["merchant_id"],
            role="MERCHANT",
        )
        record_auth_event(
            merchant["merchant_id"],
            "MERCHANT_LOGIN",
            "SUCCESS",
            "New merchant onboarded." if is_new else "Merchant signed in.",
            db_path=self.db_path,
        )
        self._send_json(
            200,
            {
                "ok": True,
                "role": "MERCHANT",
                "is_new_merchant": is_new,
                "token": token,
                "next_step": "/merchant.html",
                "merchant": {
                    "merchant_id": merchant["merchant_id"],
                    "merchant_name": merchant["merchant_name"],
                    "category": merchant["category"],
                    "email": merchant.get("email"),
                    "gstin_masked": merchant.get("gstin_masked"),
                    "wallet_balance": float(merchant.get("wallet_balance") or 0.0),
                    "currency": TOKEN_SYMBOL,
                },
            },
            extra_headers={
                "Set-Cookie": f"{SESSION_COOKIE_NAME}={token}; HttpOnly; SameSite=Lax; Path=/; Max-Age=3600"
            },
        )

    def _api_kyc_submit(self, user: Dict[str, Any], data: Dict[str, Any]) -> None:
        raw_aadhaar = str(data.get("aadhaar", ""))
        consent = bool(data.get("consent", False))

        if not consent:
            self._send_json(
                400,
                {"error": "Explicit user consent is required before storing encrypted Aadhaar KYC."},
            )
            return

        valid, result = validate_aadhaar_number(raw_aadhaar)
        if not valid:
            record_auth_event(
                user["user_id"], "KYC_AADHAAR_SUBMIT", "FAILED", result, db_path=self.db_path
            )
            self._send_json(400, {"error": result})
            return

        try:
            kyc = store_aadhaar_kyc(
                user_id=user["user_id"],
                aadhaar_digits=result,
                consent_accepted=True,
                db_path=self.db_path,
            )
        except ValueError as exc:
            record_auth_event(
                user["user_id"], "KYC_AADHAAR_SUBMIT", "FAILED", str(exc), db_path=self.db_path
            )
            self._send_json(409, {"error": str(exc)})
            return

        accounts = list_payment_accounts(user["user_id"], db_path=self.db_path)
        record_auth_event(
            user["user_id"],
            "KYC_AADHAAR_SUBMIT",
            "SUCCESS",
            f"Encrypted Aadhaar stored ({kyc['aadhaar_masked']}) and NR Token Wallet (1000 {TOKEN_SYMBOL}) activated.",
            db_path=self.db_path,
        )
        updated_user = get_user_by_id(user["user_id"], db_path=self.db_path)
        self._send_json(
            200,
            {
                "ok": True,
                "kyc": kyc,
                "accounts": accounts,
                "next_step": _determine_next_step(updated_user or user, db_path=self.db_path),
            },
        )

    def _api_kyc_verify(self, user: Dict[str, Any], data: Dict[str, Any]) -> None:
        valid, result = validate_aadhaar_number(str(data.get("aadhaar", "")))
        if not valid:
            self._send_json(400, {"error": result})
            return
        matched = verify_aadhaar_against_vault(user["user_id"], result, db_path=self.db_path)
        record_auth_event(
            user["user_id"],
            "KYC_VAULT_VERIFY",
            "SUCCESS" if matched else "FAILED",
            "Aadhaar verified against encrypted vault." if matched else "Aadhaar did not match vault.",
            db_path=self.db_path,
        )
        if not matched:
            self._send_json(401, {"verified": False, "error": "Submitted Aadhaar does not match stored KYC."})
            return
        self._send_json(200, {"verified": True})

    def _api_biometrics_enroll(self, user: Dict[str, Any], data: Dict[str, Any]) -> None:
        if user.get("kyc_status") != "VERIFIED":
            self._send_json(403, {"error": "Complete Aadhaar KYC verification before enrolling your face."})
            return

        challenge_id = str(data.get("challenge_id", "")).strip()
        if challenge_id:
            ch = consume_liveness_challenge(challenge_id, db_path=self.db_path)
            if not ch:
                self._send_json(400, {"error": "Liveness challenge expired or already used. Refresh and retry."})
                return

        liveness_res = liveness_detector.check(data)
        if not liveness_res["passed"]:
            record_auth_event(
                user["user_id"],
                "BIOMETRIC_ENROLLMENT",
                "FAILED",
                liveness_res["reason"],
                db_path=self.db_path,
            )
            create_security_alert(
                user["user_id"],
                "HIGH",
                "SPOOF_ATTEMPT",
                f"Biometric enrollment failed liveness check: {liveness_res['reason']}",
                db_path=self.db_path,
            )
            self._send_json(400, {"error": liveness_res["reason"], "liveness": liveness_res})
            return

        embedding = face_recognizer.generate_embedding(data)
        saved = save_biometric_template(
            user["user_id"],
            embedding=embedding,
            liveness_score=liveness_res["liveness_score"],
            face_image=None,
            db_path=self.db_path,
        )
        record_auth_event(
            user["user_id"],
            "BIOMETRIC_ENROLLMENT",
            "SUCCESS",
            f"Encrypted face template v{saved['version']} stored (template-only, liveness={saved['liveness_score']}).",
            db_path=self.db_path,
        )
        self._send_json(200, {"ok": True, "biometric": saved, "next_step": "/terminal.html"})

    def _api_terminal_face_auth(self, user: Dict[str, Any], data: Dict[str, Any]) -> None:
        if is_user_locked(user):
            self._send_json(429, {"error": "Terminal authentication temporarily locked due to failed attempts."})
            return

        if user.get("kyc_status") != "VERIFIED":
            self._send_json(403, {"error": "Aadhaar KYC is not verified for this account."})
            return

        stored = get_active_biometric_template(user["user_id"], db_path=self.db_path)
        if not stored:
            self._send_json(403, {"error": "No active face template enrolled. Please enroll first."})
            return

        challenge_id = str(data.get("challenge_id", "")).strip()
        if challenge_id:
            ch = consume_liveness_challenge(challenge_id, db_path=self.db_path)
            if not ch:
                self._send_json(401, {"error": "Liveness challenge expired or invalid. Restart verification."})
                return

        liveness_res = liveness_detector.check(data)
        if not liveness_res["passed"]:
            record_failed_attempt(user["user_id"], db_path=self.db_path)
            record_auth_event(
                user["user_id"],
                "FACE_TERMINAL_AUTH",
                "FAILED",
                liveness_res["reason"],
                db_path=self.db_path,
            )
            create_security_alert(
                user["user_id"],
                "HIGH",
                "SPOOF_ATTEMPT",
                f"Terminal face auth blocked: {liveness_res['reason']}",
                db_path=self.db_path,
            )
            self._send_json(401, {"error": liveness_res["reason"], "liveness": liveness_res})
            return

        live_embedding = face_recognizer.generate_embedding(data)
        similarity = face_recognizer.compare(live_embedding, stored["embedding"])
        if not face_recognizer.is_match(similarity):
            attempts = record_failed_attempt(user["user_id"], db_path=self.db_path)
            record_auth_event(
                user["user_id"],
                "FACE_TERMINAL_AUTH",
                "FAILED",
                f"Face similarity {similarity:.2f} below threshold {FACE_MATCH_THRESHOLD} (attempt {attempts}).",
                db_path=self.db_path,
            )
            self._send_json(
                401,
                {
                    "error": f"Face did not match enrolled template (similarity {similarity:.2f} < {FACE_MATCH_THRESHOLD}).",
                    "similarity": similarity,
                    "threshold": FACE_MATCH_THRESHOLD,
                },
            )
            return

        reset_failed_attempts(user["user_id"], db_path=self.db_path)
        face_auth_token = _issue_face_auth_token(user["user_id"], stored["template_id"], similarity)
        accounts = list_payment_accounts(user["user_id"], db_path=self.db_path)
        kyc = get_kyc_summary(user["user_id"], db_path=self.db_path)
        record_auth_event(
            user["user_id"],
            "FACE_TERMINAL_AUTH",
            "SUCCESS",
            f"Face matched (similarity={similarity:.2f}, liveness={liveness_res['liveness_score']}).",
            db_path=self.db_path,
        )
        self._send_json(
            200,
            {
                "ok": True,
                "similarity": similarity,
                "liveness_score": liveness_res["liveness_score"],
                "face_auth_token": face_auth_token,
                "face_image": None,
                "user": {
                    "user_id": user["user_id"],
                    "name": user["name"],
                    "mobile_masked": user["mobile_masked"],
                    "dob": user["dob"],
                    "registered_gesture": user.get("registered_gesture"),
                    "palm_mode": user.get("palm_mode") or "CAMERA",
                    "has_palm": bool(user.get("palm_template_encrypted")),
                    "kyc_reference": user.get("kyc_reference"),
                    "kyc_status": user.get("kyc_status"),
                    "aadhaar_masked": kyc["aadhaar_masked"] if kyc else None,
                },
                "accounts": accounts,
            },
        )

    def _api_terminal_identify_face(self, data: Dict[str, Any]) -> None:
        """Scan a live/demo face against all enrolled active templates without pre-login."""
        client_ip = self.client_address[0] if self.client_address else "unknown"
        if not _check_rate_limit(f"identify:{client_ip}", limit=25, window_seconds=60):
            self._send_json(429, {"error": "Too many terminal scan requests. Please wait a moment."})
            return

        if not database_exists(self.db_path):
            self._send_json(404, {"error": "Database has not been initialized yet."})
            return

        challenge_id = str(data.get("challenge_id", "")).strip()
        if challenge_id:
            ch = consume_liveness_challenge(challenge_id, db_path=self.db_path)
            if not ch:
                self._send_json(401, {"error": "Liveness challenge expired or already used. Refresh scan."})
                return

        liveness_res = liveness_detector.check(data)
        if not liveness_res["passed"]:
            create_security_alert(
                None,
                "HIGH",
                "SPOOF_ATTEMPT",
                f"Kiosk terminal liveness rejected ({client_ip}): {liveness_res['reason']}",
                db_path=self.db_path,
            )
            self._send_json(401, {"error": liveness_res["reason"], "liveness": liveness_res})
            return

        candidates = list_all_active_biometric_templates(db_path=self.db_path)
        if not candidates:
            self._send_json(404, {"error": "No enrolled biometric face profiles exist in the database yet."})
            return

        live_embedding = face_recognizer.generate_embedding(data)
        best = None
        best_sim = -1.0
        for cand in candidates:
            sim = face_recognizer.compare(live_embedding, cand["embedding"])
            if sim > best_sim:
                best_sim = sim
                best = cand

        if not best or not face_recognizer.is_match(best_sim):
            self._send_json(
                401,
                {
                    "error": f"No matching customer face found (best similarity {best_sim:.2f} < {FACE_MATCH_THRESHOLD}).",
                    "similarity": best_sim,
                    "threshold": FACE_MATCH_THRESHOLD,
                },
            )
            return

        if int(best.get("locked_until") or 0) > int(time.time()):
            self._send_json(429, {"error": "Matched customer account is temporarily locked."})
            return

        purpose = str(data.get("purpose", "PAYER")).strip().upper()
        if purpose == "RECEIVER":
            record_auth_event(
                best["user_id"],
                "RECEIVER_FACE_SCAN",
                "SUCCESS",
                f"Live face scan located receiver {best['user_id']} (similarity={best_sim:.2f}).",
                db_path=self.db_path,
            )
            self._send_json(
                200,
                {
                    "ok": True,
                    "purpose": "RECEIVER",
                    "similarity": best_sim,
                    "liveness_score": liveness_res["liveness_score"],
                    "face_image": None,
                    "receiver": {
                        "user_id": best["user_id"],
                        "name": best["name"],
                        "mobile_masked": best["mobile_masked"],
                    },
                },
            )
            return

        reset_failed_attempts(best["user_id"], db_path=self.db_path)
        face_auth_token = _issue_face_auth_token(best["user_id"], best["template_id"], best_sim)
        accounts = list_payment_accounts(best["user_id"], db_path=self.db_path)
        matched_user = get_user_by_id(best["user_id"], db_path=self.db_path) or {}
        record_auth_event(
            best["user_id"],
            "FACE_TERMINAL_IDENTIFY",
            "SUCCESS",
            f"Walk-up face scan identified {best['name']} (similarity={best_sim:.2f}).",
            db_path=self.db_path,
        )
        self._send_json(
            200,
            {
                "ok": True,
                "purpose": "PAYER",
                "similarity": best_sim,
                "liveness_score": liveness_res["liveness_score"],
                "face_auth_token": face_auth_token,
                "face_image": None,
                "user": {
                    "user_id": best["user_id"],
                    "name": best["name"],
                    "mobile_masked": best["mobile_masked"],
                    "dob": best["dob"],
                    "registered_gesture": matched_user.get("registered_gesture"),
                    "palm_mode": matched_user.get("palm_mode") or "CAMERA",
                    "has_palm": bool(matched_user.get("palm_template_encrypted")),
                    "kyc_reference": best.get("kyc_reference"),
                    "kyc_status": best.get("kyc_status"),
                    "aadhaar_masked": best.get("aadhaar_masked"),
                },
                "accounts": accounts,
            },
        )

    def _api_host_login(self, data: Dict[str, Any]) -> None:
        now_ts = int(time.time())
        with _RATE_LOCK:
            if _HOST_FAILED_STATE["locked_until"] > now_ts:
                self._send_json(
                    429,
                    {"error": "Host console temporarily locked due to repeated failed login attempts."},
                )
                return

        host_id = str(data.get("host_id", "")).strip()
        password = str(data.get("password", ""))
        id_ok = hmac.compare_digest(host_id.encode("utf-8"), HOST_ADMIN_ID.encode("utf-8"))
        pw_ok = verify_password(password, HOST_ADMIN_PASSWORD_HASH)
        if not (id_ok and pw_ok):
            with _RATE_LOCK:
                _HOST_FAILED_STATE["attempts"] += 1
                attempts = _HOST_FAILED_STATE["attempts"]
                if attempts >= 5:
                    _HOST_FAILED_STATE["locked_until"] = now_ts + 300
            if database_exists(self.db_path):
                record_auth_event(
                    host_id or "UNKNOWN_HOST",
                    "HOST_DB_LOGIN",
                    "FAILED",
                    f"Invalid host ID or password (attempt {attempts}).",
                    db_path=self.db_path,
                )
                if attempts >= 5:
                    create_security_alert(
                        None,
                        "HIGH",
                        "HOST_LOCKOUT",
                        f"Host admin login locked out after {attempts} invalid credential attempts.",
                        db_path=self.db_path,
                    )
            self._send_json(401, {"error": "Invalid Host ID or Host Password."})
            return

        with _RATE_LOCK:
            _HOST_FAILED_STATE["attempts"] = 0
            _HOST_FAILED_STATE["locked_until"] = 0

        token = issue_session_token(HOST_ADMIN_ID, HOST_ADMIN_ID, role="HOST")
        if database_exists(self.db_path):
            record_auth_event(
                HOST_ADMIN_ID,
                "HOST_DB_LOGIN",
                "SUCCESS",
                "Host administrator authenticated to database console.",
                db_path=self.db_path,
            )
        self._send_json(
            200,
            {"ok": True, "role": "HOST", "host_id": HOST_ADMIN_ID, "token": token},
            extra_headers={
                "Set-Cookie": f"{SESSION_COOKIE_NAME}={token}; HttpOnly; SameSite=Lax; Path=/; Max-Age=3600"
            },
        )

    def _api_database_remove(self, data: Dict[str, Any]) -> None:
        confirm_password = str(data.get("confirm_password", ""))
        confirm_text = str(data.get("confirm_text", "")).strip().upper()
        if confirm_text != "REMOVE":
            self._send_json(400, {"error": "Type REMOVE in confirmation box to delete the database."})
            return
        if not verify_password(confirm_password, HOST_ADMIN_PASSWORD_HASH):
            self._send_json(401, {"error": "Host password verification failed."})
            return
        removed = remove_database_file(self.db_path)
        self._send_json(
            200,
            {
                "ok": True,
                "removed": removed,
                "exists": database_exists(self.db_path),
                "message": "Database file removed from disk.",
            },
        )

    def _api_execute_payment_flexible(self, data: Dict[str, Any]) -> None:
        """Allow payment either for a logged-in customer or walk-up face-identified customer."""
        expected_uid = None
        claims = verify_session_token(self._extract_token())
        if claims and claims.get("role", "CUSTOMER") == "CUSTOMER":
            expected_uid = claims["sub"]

        face_token_ok, token_result = _verify_face_auth_token(
            str(data.get("face_auth_token", "")),
            expected_user_id=expected_uid,
            consume=False,
            db_path=self.db_path,
        )
        if not face_token_ok:
            if expected_uid and database_exists(self.db_path):
                record_auth_event(
                    expected_uid, "PAYMENT_AUTH", "FAILED", token_result, db_path=self.db_path
                )
            self._send_json(401, {"error": token_result})
            return

        user = get_user_by_id(token_result, db_path=self.db_path)
        if not user or user.get("status") != "ACTIVE":
            self._send_json(401, {"error": "Matched customer profile is no longer active."})
            return
        self._api_execute_payment(user, data)

    def _api_execute_payment(self, user: Dict[str, Any], data: Dict[str, Any]) -> None:
        if user.get("kyc_status") != "VERIFIED":
            self._send_json(403, {"error": "Aadhaar KYC verification required before payments."})
            return

        face_token_raw = str(data.get("face_auth_token", ""))
        face_token_ok, face_token_info = _verify_face_auth_token(
            face_token_raw, user["user_id"], consume=False, db_path=self.db_path
        )
        if not face_token_ok:
            record_auth_event(
                user["user_id"], "PAYMENT_AUTH", "FAILED", face_token_info, db_path=self.db_path
            )
            self._send_json(401, {"error": face_token_info})
            return

        recipient_type = str(data.get("recipient_type", "MERCHANT")).strip().upper()
        merchant_id = str(data.get("merchant_id", "")).strip()
        receiver_user_id = str(data.get("receiver_user_id", "")).strip() or None
        account_id = str(data.get("account_id", "")).strip()
        try:
            amount = round(float(data.get("amount", 0)), 2)
        except (TypeError, ValueError):
            self._send_json(400, {"error": "Enter a valid numeric payment amount."})
            return

        receiver_user = None
        if recipient_type == "CUSTOMER":
            if not receiver_user_id:
                self._send_json(400, {"error": "Scan the receiver face live to get their Customer ID first."})
                return
            if receiver_user_id == user["user_id"]:
                self._send_json(400, {"error": "Sender and receiver cannot be the same customer."})
                return
            receiver_user = get_user_by_id(receiver_user_id, db_path=self.db_path)
            if not receiver_user or receiver_user.get("kyc_status") != "VERIFIED":
                self._send_json(400, {"error": "Receiver customer account not found or not KYC verified."})
                return
            merchant_id = "MERCH-P2P-DIRECT"
            recipient_label = f"{receiver_user['name']} ({receiver_user_id})"
        else:
            recipient_type = "MERCHANT"
            merchant = get_merchant(merchant_id, db_path=self.db_path)
            if not merchant:
                self._send_json(400, {"error": "Selected merchant is invalid or inactive."})
                return
            recipient_label = merchant["merchant_name"]

        accounts = list_payment_accounts(user["user_id"], db_path=self.db_path)
        selected_account = next((a for a in accounts if a["account_id"] == account_id), None)
        if not selected_account:
            self._send_json(400, {"error": "Selected payment account is not permitted for this user."})
            return

        submitted_gesture = str(data.get("gesture", "")).strip().upper()
        gesture_status = gesture_recognizer.recognize({"gesture": submitted_gesture})
        if gesture_status == "CANCEL":
            record_auth_event(
                user["user_id"],
                "GESTURE_CONFIRMATION",
                "CANCELLED",
                "User cancelled transaction via gesture.",
                db_path=self.db_path,
            )
            self._send_json(400, {"error": "Transaction cancelled by confirmation gesture."})
            return
        if gesture_status != "CONFIRM":
            self._send_json(
                400,
                {"error": "Explicit confirmation gesture is required before payment."},
            )
            return

        if user.get("registered_gesture") and not gesture_recognizer.matches_registered(
            submitted_gesture, user["registered_gesture"]
        ):
            record_auth_event(
                user["user_id"],
                "GESTURE_CONFIRMATION",
                "FAILED",
                f"Submitted gesture {submitted_gesture} did not match registered {user['registered_gesture']}.",
                db_path=self.db_path,
            )
            self._send_json(
                401,
                {
                    "error": f"Gesture mismatch. Confirm using your registered login gesture ({user['registered_gesture']})."
                },
            )
            return

        stored_palm = get_user_palm_descriptor(user["user_id"], db_path=self.db_path)
        if stored_palm:
            palm_raw = data.get("palm_descriptor")
            if not isinstance(palm_raw, list) or len(palm_raw) < 8:
                self._send_json(400, {"error": "Palm impression verification is required to confirm payment."})
                return
            live_palm = face_recognizer.generate_embedding({"descriptor": palm_raw})
            palm_sim = face_recognizer.compare(live_palm, stored_palm)
            if palm_sim < 0.78:
                record_auth_event(
                    user["user_id"],
                    "PAYMENT_PALM_VERIFY",
                    "FAILED",
                    f"Palm mismatch (similarity={palm_sim:.2f}).",
                    db_path=self.db_path,
                )
                self._send_json(401, {"error": "Palm impression did not match your enrolled palm."})
                return

        risk_ok, risk_msg = evaluate_transaction_risk(
            user["user_id"],
            amount,
            wallet_balance=float(selected_account.get("balance", 0.0)),
            db_path=self.db_path,
        )
        if not risk_ok:
            failed_txn = create_transaction_record(
                user_id=user["user_id"],
                merchant_id=merchant_id,
                account_id=account_id,
                amount=amount,
                confirmation_method=submitted_gesture or "THUMBS_UP",
                status="FAILED",
                provider_transaction_id=None,
                failure_reason=risk_msg,
                recipient_type=recipient_type,
                receiver_user_id=receiver_user_id,
                db_path=self.db_path,
            )
            record_auth_event(
                user["user_id"], "PAYMENT_RISK_CHECK", "FAILED", risk_msg, db_path=self.db_path
            )
            self._send_json(400, {"error": risk_msg, "transaction": failed_txn})
            return

        # Execute idempotency check, JTI consume, debit, credit, txn record, and ledger write atomically.
        parts = face_token_raw.split("|")
        t_exp = int(parts[3])
        t_jti = parts[4]
        idem_key = str(data.get("idempotency_key", "")).strip() or None
        payment_req_id = str(data.get("payment_request_id", "")).strip() or None

        provider = MockPaymentProvider()
        provider_res = provider.create_payment(
            user_id=user["user_id"], account_id=account_id, merchant_id=merchant_id, amount=amount
        )
        try:
            atomic_res = execute_atomic_payment(
                user_id=user["user_id"],
                account_id=account_id,
                merchant_id=merchant_id,
                amount=amount,
                confirmation_method=submitted_gesture or "THUMBS_UP",
                provider_transaction_id=provider_res["provider_transaction_id"],
                jti=t_jti,
                jti_expires_at=t_exp,
                recipient_type=recipient_type,
                receiver_user_id=receiver_user_id,
                idempotency_key=idem_key,
                payment_request_id=payment_req_id,
                db_path=self.db_path,
            )
        except PermissionError as exc:
            self._send_json(401, {"error": str(exc)})
            return
        except ValueError as exc:
            self._send_json(400, {"error": str(exc)})
            return

        txn = atomic_res["transaction"]
        new_balance = atomic_res["remaining_balance"]
        if not atomic_res.get("idempotent_replay"):
            record_auth_event(
                user["user_id"],
                "PAYMENT_CONFIRMED",
                "SUCCESS",
                f"Paid {amount:.2f} {TOKEN_SYMBOL} to {recipient_label} ({txn['transaction_id']}).",
                db_path=self.db_path,
            )
            credit_target = receiver_user_id if recipient_type == "CUSTOMER" and receiver_user_id else merchant_id
            record_auth_event(
                credit_target,
                "CUSTOMER_P2P_CREDIT" if recipient_type == "CUSTOMER" else "MERCHANT_NR_CREDIT",
                "SUCCESS",
                f"Received {amount:.2f} {TOKEN_SYMBOL} from {user['name']} ({txn['transaction_id']}).",
                db_path=self.db_path,
            )
            if amount >= HIGH_VALUE_ALERT_THRESHOLD:
                create_security_alert(
                    user["user_id"],
                    "MEDIUM",
                    "HIGH_VALUE_TXN",
                    f"High-value transfer of {amount:.2f} {TOKEN_SYMBOL} to {recipient_label} ({txn['transaction_id']}).",
                    db_path=self.db_path,
                )
        self._send_json(
            200,
            {
                "ok": True,
                "transaction": txn,
                "provider": provider_res,
                "remaining_balance": new_balance,
                "idempotent_replay": bool(atomic_res.get("idempotent_replay")),
            },
        )

    def _api_wallet_topup(self, user: Dict[str, Any], data: Dict[str, Any]) -> None:
        if user.get("kyc_status") != "VERIFIED":
            self._send_json(403, {"error": "Complete Aadhaar KYC before adding NR tokens."})
            return
        try:
            amount = round(float(data.get("amount", 0)), 2)
        except (TypeError, ValueError):
            self._send_json(400, {"error": "Enter a valid NR token amount."})
            return
        if amount <= 0 or amount > 10000:
            self._send_json(
                400, {"error": f"Top-up amount must be between 1 and 10,000 {TOKEN_SYMBOL}."}
            )
            return
        accounts = list_payment_accounts(user["user_id"], db_path=self.db_path)
        if not accounts:
            self._send_json(404, {"error": "No active NR Token Wallet found."})
            return
        wallet = next((a for a in accounts if a["account_type"] == "TOKEN_WALLET"), accounts[0])
        target_id = str(data.get("account_id") or wallet["account_id"])
        updated = topup_wallet_balance(
            user["user_id"], target_id, amount, db_path=self.db_path
        )
        if not updated:
            self._send_json(404, {"error": "NR Token Wallet not found."})
            return
        record_auth_event(
            user["user_id"],
            "WALLET_TOPUP",
            "SUCCESS",
            f"Added {amount:.2f} {TOKEN_SYMBOL} to {updated['masked_account']}.",
            db_path=self.db_path,
        )
        self._send_json(200, {"ok": True, "wallet": updated})

    def _api_terminal_liveness_challenge(self, data: Dict[str, Any]) -> None:
        if not database_exists(self.db_path):
            self._send_json(404, {"error": "Database has not been initialized yet."})
            return
        claims = verify_session_token(self._extract_token())
        uid = claims["sub"] if claims and claims.get("role") == "CUSTOMER" else None
        challenges = [
            ("BLINK_TWICE", "Blink slowly twice while facing the camera"),
            ("HEAD_MICRO_SHIFT", "Slightly tilt or turn your head left then center"),
            ("SMILE_OR_NOD", "Give a slight nod or smile naturally during capture"),
        ]
        ctype, prompt = challenges[secrets.randbelow(len(challenges))]
        challenge = create_liveness_challenge(
            challenge_type=ctype, prompt=prompt, user_id=uid, db_path=self.db_path
        )
        self._send_json(200, {"ok": True, "challenge": challenge})

    def _api_qr_create(self, claims: Dict[str, Any], data: Dict[str, Any]) -> None:
        role = claims.get("role")
        sub = claims["sub"]
        amount_raw = data.get("amount")
        amount = None
        if amount_raw not in (None, "", 0, "0"):
            try:
                amount = round(float(amount_raw), 2)
                if amount <= 0 or amount > MAX_TXN_AMOUNT:
                    self._send_json(
                        400, {"error": f"QR amount must be between 1 and {int(MAX_TXN_AMOUNT)} {TOKEN_SYMBOL}."}
                    )
                    return
            except (TypeError, ValueError):
                self._send_json(400, {"error": "Invalid QR amount."})
                return

        if role == "MERCHANT":
            merch = get_merchant(sub, db_path=self.db_path)
            if not merch:
                self._send_json(404, {"error": "Merchant profile not found."})
                return
            recipient_type = "MERCHANT"
            target_id = merch["merchant_id"]
            label = merch["merchant_name"]
        elif role == "CUSTOMER":
            usr = get_user_by_id(sub, db_path=self.db_path)
            if not usr or usr.get("kyc_status") != "VERIFIED":
                self._send_json(403, {"error": "Complete Aadhaar KYC before generating a Receive QR."})
                return
            recipient_type = "CUSTOMER"
            target_id = usr["user_id"]
            label = usr["name"]
        else:
            self._send_json(403, {"error": "Only customers or merchants can generate payment QR codes."})
            return

        exp = int(time.time()) + 900
        qr_id = f"QR-{secrets.token_hex(6).upper()}"
        canonical_amt = f"{round(float(amount), 2)}" if amount is not None else ""
        canonical = f"{qr_id}|{recipient_type}|{target_id}|{canonical_amt}|{exp}"
        sig = hmac.new(MASTER_KEY, f"qrpay:{canonical}".encode("utf-8"), hashlib.sha256).hexdigest()
        payload = {
            "v": 1,
            "qr_id": qr_id,
            "recipient_type": recipient_type,
            "target_id": target_id,
            "label": label,
            "amount": amount,
            "exp": exp,
            "sig": sig,
        }
        self._send_json(200, {"ok": True, "payload": payload, "qr_string": json.dumps(payload)})

    def _api_qr_resolve(self, claims: Dict[str, Any], data: Dict[str, Any]) -> None:
        raw_qr = data.get("qr_string") or data.get("payload")
        if isinstance(raw_qr, str):
            try:
                qr_obj = json.loads(raw_qr.strip())
            except json.JSONDecodeError:
                self._send_json(400, {"error": "Unreadable QR payload. Scan a signed FacePay QR."})
                return
        elif isinstance(raw_qr, dict):
            qr_obj = raw_qr
        else:
            self._send_json(400, {"error": "Missing QR payload."})
            return

        qr_id = str(qr_obj.get("qr_id", ""))
        rtype = str(qr_obj.get("recipient_type", "")).upper()
        target_id = str(qr_obj.get("target_id", ""))
        amount = qr_obj.get("amount")
        sig = str(qr_obj.get("sig", ""))
        try:
            exp_ts = int(qr_obj.get("exp", 0))
        except (TypeError, ValueError):
            self._send_json(400, {"error": "Invalid QR expiration timestamp."})
            return

        if exp_ts < int(time.time()):
            self._send_json(400, {"error": "This FacePay QR code has expired. Request a fresh QR."})
            return

        canonical = f"{qr_id}|{rtype}|{target_id}|{round(float(amount), 2) if amount is not None else ''}|{exp_ts}"
        expected = hmac.new(MASTER_KEY, f"qrpay:{canonical}".encode("utf-8"), hashlib.sha256).hexdigest()
        if not sig or not hmac.compare_digest(sig, expected):
            create_security_alert(
                claims.get("sub"),
                "HIGH",
                "QR_TAMPERING",
                f"Rejected QR code with invalid cryptographic signature ({target_id or 'unknown'}).",
                db_path=self.db_path,
            )
            self._send_json(401, {"error": "QR signature verification failed! Possible QR tampering detected."})
            return

        if rtype == "CUSTOMER":
            rec = get_user_by_id(target_id, db_path=self.db_path)
            if not rec or rec.get("status") != "ACTIVE" or rec.get("kyc_status") != "VERIFIED":
                self._send_json(404, {"error": "QR receiver account is inactive or unverified."})
                return
            resolved = {
                "recipient_type": "CUSTOMER",
                "target_id": rec["user_id"],
                "label": rec["name"],
                "detail": rec["mobile_masked"],
            }
        elif rtype == "MERCHANT":
            merch = get_merchant(target_id, db_path=self.db_path)
            if not merch:
                self._send_json(404, {"error": "QR merchant is inactive or not found."})
                return
            resolved = {
                "recipient_type": "MERCHANT",
                "target_id": merch["merchant_id"],
                "label": merch["merchant_name"],
                "detail": merch["category"],
            }
        else:
            self._send_json(400, {"error": "Unsupported QR recipient type."})
            return

        self._send_json(
            200,
            {
                "ok": True,
                "qr_id": qr_id,
                "amount": amount,
                "expires_at": exp_ts,
                "resolved": resolved,
            },
        )

    def _api_profile_update(self, user: Dict[str, Any], data: Dict[str, Any]) -> None:
        name = str(data.get("name", "")).strip() or None
        gesture = str(data.get("gesture", "")).strip().upper() or None
        palm_mode = str(data.get("palm_mode", "")).strip().upper() or None
        new_password = str(data.get("new_password", "")) or None
        current_password = str(data.get("current_password", ""))

        if name is not None and len(name) < 2:
            self._send_json(400, {"error": "Display Name must be at least 2 characters."})
            return
        if gesture and gesture_recognizer.recognize({"gesture": gesture}) != "CONFIRM":
            self._send_json(400, {"error": "Select a valid confirmation gesture."})
            return
        if new_password is not None:
            if len(new_password) < 6:
                self._send_json(400, {"error": "New Password must be at least 6 characters."})
                return
            if user.get("password_hash") and not verify_password(current_password, user["password_hash"]):
                self._send_json(401, {"error": "Current password verification failed."})
                return

        updated = update_user_profile(
            user["user_id"],
            name=name,
            password=new_password,
            gesture=gesture,
            palm_mode=palm_mode,
            db_path=self.db_path,
        )
        record_auth_event(
            user["user_id"],
            "PROFILE_UPDATE",
            "SUCCESS",
            "Customer updated security profile / preferences.",
            db_path=self.db_path,
        )
        self._send_json(
            200,
            {
                "ok": True,
                "user": {
                    "user_id": updated["user_id"],
                    "name": updated["name"],
                    "registered_gesture": updated.get("registered_gesture"),
                    "palm_mode": updated.get("palm_mode") or "CAMERA",
                },
            },
        )

    def _api_admin_acknowledge_alert(self, data: Dict[str, Any]) -> None:
        alert_id = str(data.get("alert_id", "")).strip()
        if not alert_id:
            self._send_json(400, {"error": "Missing alert_id."})
            return
        ok = acknowledge_security_alert(alert_id, db_path=self.db_path)
        if not ok:
            self._send_json(404, {"error": "Security alert not found."})
            return
        self._send_json(200, {"ok": True, "alert_id": alert_id})

    def _api_admin_user_status(self, data: Dict[str, Any]) -> None:
        user_id = str(data.get("user_id", "")).strip()
        status = str(data.get("status", "")).strip().upper()
        if not user_id or status not in {"ACTIVE", "LOCKED", "SUSPENDED"}:
            self._send_json(400, {"error": "Valid user_id and status (ACTIVE, LOCKED, SUSPENDED) required."})
            return
        updated = admin_set_user_status(user_id, status, unlock=(status == "ACTIVE"), db_path=self.db_path)
        if not updated:
            self._send_json(404, {"error": "Customer user_id not found."})
            return
        record_auth_event(
            user_id,
            "ADMIN_STATUS_CHANGE",
            "SUCCESS",
            f"Host set account status to {status}.",
            db_path=self.db_path,
        )
        create_security_alert(
            user_id,
            "MEDIUM",
            "ADMIN_ACTION",
            f"Host set {updated['name']} ({user_id}) status to {status}.",
            db_path=self.db_path,
        )
        self._send_json(200, {"ok": True, "user_id": user_id, "status": updated["status"]})

    def _api_merchant_refund(self, merchant: Dict[str, Any], data: Dict[str, Any]) -> None:
        txn_id = str(data.get("transaction_id", "")).strip()
        reason = str(data.get("reason", "Merchant demo refund")).strip()
        if not txn_id:
            self._send_json(400, {"error": "Missing transaction_id."})
            return
        try:
            rfd = refund_transaction(
                txn_id,
                actor_merchant_id=merchant["merchant_id"],
                reason=reason,
                db_path=self.db_path,
            )
        except LookupError as exc:
            self._send_json(404, {"error": str(exc)})
            return
        except PermissionError as exc:
            self._send_json(403, {"error": str(exc)})
            return
        except ValueError as exc:
            self._send_json(400, {"error": str(exc)})
            return
        record_auth_event(
            merchant["merchant_id"],
            "MERCHANT_REFUND",
            "SUCCESS",
            f"Refunded {rfd['amount']:.2f} {TOKEN_SYMBOL} for {txn_id} ({rfd['refund_transaction_id']}).",
            db_path=self.db_path,
        )
        self._send_json(200, {"ok": True, "refund": rfd})

    def _api_voice_prepare_payment(self, user: Dict[str, Any], data: Dict[str, Any]) -> None:
        """Prepare a draft VoicePay payment. NEVER debits funds until explicit biometric confirmation."""
        try:
            amount = round(float(data.get("amount", 0)), 2)
        except (TypeError, ValueError):
            self._send_json(400, {"error": "Enter a valid NR amount."})
            return
        if amount <= 0 or amount > MAX_TXN_AMOUNT:
            self._send_json(400, {"error": f"Amount must be between 1 and {int(MAX_TXN_AMOUNT)} {TOKEN_SYMBOL}."})
            return
        merchant_id = str(data.get("merchant_id", "")).strip()
        merchants = list_merchants(db_path=self.db_path)
        target_merchant = next((m for m in merchants if m["merchant_id"] == merchant_id), None) or (merchants[0] if merchants else None)
        draft_id = f"VPAY-{secrets.token_hex(4).upper()}"
        draft = {
            "draft_id": draft_id,
            "user_id": user["user_id"],
            "amount": amount,
            "currency": TOKEN_SYMBOL,
            "merchant_id": target_merchant["merchant_id"] if target_merchant else None,
            "merchant_name": target_merchant["merchant_name"] if target_merchant else "Merchant",
            "status": "PENDING_CONFIRMATION",
            "requires_confirmation": True,
            "created_at": datetime.now().isoformat(),
            "terminal_url": (
                f"/terminal.html?qr_type=MERCHANT&qr_target={target_merchant['merchant_id']}&qr_label={target_merchant['merchant_name'].replace(' ', '%20')}&qr_amount={amount}"
                if target_merchant
                else f"/terminal.html?qr_amount={amount}"
            ),
        }
        with _VOICE_LOCK:
            _PENDING_VOICE_PAYMENTS[user["user_id"]] = draft
        record_auth_event(
            user["user_id"],
            "VOICEPAY_DRAFT",
            "PENDING",
            f"Prepared {amount:.2f} {TOKEN_SYMBOL} payment draft {draft_id} (awaiting explicit confirmation).",
            db_path=self.db_path,
        )
        self._send_json(200, {"ok": True, "draft": draft})

    def _api_voice_intent(self, user: Dict[str, Any], data: Dict[str, Any]) -> None:
        text = str(data.get("text", "")).strip()
        merchants = list_merchants(db_path=self.db_path)
        parsed = parse_voice_command(text, merchants=merchants)
        intent = parsed["intent"]
        response: Dict[str, Any] = {"ok": True, **parsed}

        if intent == "CHECK_BALANCE":
            accts = list_payment_accounts(user["user_id"], db_path=self.db_path)
            wallet = next((a for a in accts if a["account_type"] == "TOKEN_WALLET"), None)
            bal = float(wallet["balance"]) if wallet else 0.0
            response["balance"] = bal
            response["currency"] = TOKEN_SYMBOL
            response["message"] = (
                f"మీ NR వాలెట్ బ్యాలెన్స్ {bal:,.2f} NR."
                if parsed["language"] == "te"
                else f"Your NR Wallet balance is {bal:,.2f} NR (demo token)."
            )
        elif intent == "SHOW_TRANSACTIONS":
            txns = list_user_transactions(user["user_id"], limit=5, db_path=self.db_path)
            response["transactions"] = txns
            response["message"] = (
                f"మీ తాజా {len(txns)} లావాదేవీలు కనుగొనబడ్డాయి."
                if parsed["language"] == "te"
                else f"Found {len(txns)} recent NR transaction(s)."
            )
        elif intent == "FIND_MERCHANT":
            q = (parsed.get("query") or "").lower()
            matched = [
                m for m in merchants
                if not q or q in m["merchant_name"].lower() or q in m["category"].lower()
            ]
            response["merchants"] = matched
            response["message"] = (
                f"{len(matched)} వ్యాపారులు కనుగొనబడ్డారు."
                if parsed["language"] == "te"
                else f"Found {len(matched)} registered FacePay merchant(s)."
            )
        elif intent == "CANCEL_PAYMENT":
            with _VOICE_LOCK:
                _PENDING_VOICE_PAYMENTS.pop(user["user_id"], None)
        elif intent == "PREPARE_PAYMENT" and parsed.get("amount"):
            merch = parsed.get("merchant") or (merchants[0] if merchants else None)
            draft_id = f"VPAY-{secrets.token_hex(4).upper()}"
            draft = {
                "draft_id": draft_id,
                "user_id": user["user_id"],
                "amount": parsed["amount"],
                "currency": TOKEN_SYMBOL,
                "merchant_id": merch["merchant_id"] if merch else None,
                "merchant_name": merch["merchant_name"] if merch else "Merchant",
                "status": "PENDING_CONFIRMATION",
                "requires_confirmation": True,
                "terminal_url": (
                    f"/terminal.html?qr_type=MERCHANT&qr_target={merch['merchant_id']}&qr_label={merch['merchant_name'].replace(' ', '%20')}&qr_amount={parsed['amount']}"
                    if merch
                    else f"/terminal.html?qr_amount={parsed['amount']}"
                ),
            }
            with _VOICE_LOCK:
                _PENDING_VOICE_PAYMENTS[user["user_id"]] = draft
            response["draft"] = draft

        self._send_json(200, response)


def create_server(
    host: str = HOST, port: int = PORT, db_path: Optional[Path] = None
) -> ThreadingHTTPServer:
    init_db(db_path=db_path)

    class ConfiguredHandler(FacePayRequestHandler):
        pass

    ConfiguredHandler.db_path = db_path
    ConfiguredHandler.static_dir = STATIC_DIR
    return ThreadingHTTPServer((host, port), ConfiguredHandler)
