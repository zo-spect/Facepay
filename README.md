# FacePay — Device-Less Biometric UPI Payment Prototype
![CI](https://github.com/zo-spect/Facepay/actions/workflows/ci.yml/badge.svg)
A full-stack Python + SQLite + Web application implementing the **FacePay** prototype workflow:

1. **Step 1 — Biometric Activation Gateway (`/activate`)**: Submit 10-digit mobile number, Date of Birth (age >= 18), Full Name (for first-time enrollment), and arm **Palm, Face & Gesture** activation modes to establish a signed `HttpOnly` session. (Legacy `/login.html`, `/login`, and `/auth/login` remain aliased.)
2. **Step 2 — Aadhaar KYC & Encrypted Vault (`/kyc.html`)**: Submit a 12-digit Aadhaar number (validated with the Verhoeff checksum + explicit consent). Stored in SQLite using keyed **HMAC-SHA256** digest + **Encrypt-then-MAC** ciphertext (`aadhaar_encrypted`) and masked display (`XXXX-XXXX-1234`), never in plaintext, and links 3 simulated masked UPI/bank accounts.
3. **Step 3 — Biometric Face Enrollment (`/enroll.html`)**: Live webcam capture (with camera-less Demo Face Scan fallback), multi-frame liveness check, and encrypted 64-d facial embedding storage with template revocation/re-enrollment.
4. **Step 4 — Contactless Payment Terminal (`/terminal.html`)**: Select merchant & amount, verify live face + liveness, choose a masked payment account, confirm intentionally via Thumbs-Up or Palm Hold gesture, pass risk/daily limit checks, and receive a Mock UPI payment receipt.
5. **Step 5 — Security Vault & Audit Ledger (`/dashboard.html`)**: Inspect masked KYC metadata, linked masked accounts, transaction history, and security `authentication_logs`.
## Overview & Demo

- **Technical Abstract:** [ABSTRACT.md](ABSTRACT.md)
- **Full Demo Walkthrough:** [FacePay_Full_Demo_Walkthrough.mp4](FacePay_Full_Demo_Walkthrough.mp4)
- **Requirements:** Python 3.10+ (zero external `pip` packages — pure Python standard library + bundled browser MediaPipe assets)
## Compliance Boundary

- Uses a **simulated identity/KYC vault** and **`MockPaymentProvider`** for academic/prototype demonstration.
- Never directly queries UIDAI Aadhaar databases, never transfers real money, and never stores UPI PINs or bank passwords.

## Running Locally

```powershell
python run.py
```

Open `http://127.0.0.1:8400/activate` in Chrome.

## Running Automated Tests

```powershell
python -m unittest discover -s tests -v
```
