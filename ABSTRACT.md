# FacePay: Multimodal Biometric Identity & Private Payment Ledger

## Abstract (Full Report Version)

**FacePay** is a full-stack, device-less biometric payment prototype designed to demonstrate secure, contactless digital transactions without relying on physical cards, smartphones at the point of sale, or plaintext credential storage. Built with a lightweight **Python standard-library HTTP backend**, **SQLite** storage, and a responsive **Progressive Web App (PWA)** frontend, FacePay unifies three distinct biometric modalities—**Face**, **Palm**, and **Hand Gesture**—inside a privacy-preserving verification workflow.

Users onboard through the **Activation Gateway** (`/activate`) using credential verification paired with palm geometry capture, facial profile activation, and live camera hand-gesture confirmation (powered by offline MediaPipe landmark assets). Identity verification uses a simulated **Aadhaar KYC Vault** that validates 12-digit Aadhaar numbers with the **Verhoeff checksum**, stores sensitive identifiers strictly as **keyed HMAC-SHA256 digests** and **Encrypt-then-MAC ciphertexts** (never in plaintext), and exposes only masked representations (`XXXX-XXXX-1234`). During facial enrollment, multi-frame active liveness checks generate an encrypted **64-dimensional mathematical facial embedding** while immediately discarding raw camera photographs, with full user support for template revocation and re-enrollment.

For checkout, FacePay provides a **Private Payment Terminal** supporting both peer-to-peer (customer) and merchant settlements using an internal demonstration token (**NR Coins**). No payment executes on facial recognition alone: transactions require live payer identification, palm verification, and intentional gesture confirmation (e.g., *Thumbs Up* to confirm, *Closed Fist* to cancel), backed by per-transaction caps, daily spend limits, risk checks, and atomic execution. The platform further integrates **HMAC-SHA256 signed QR codes** with expiry and anti-tamper alerts, a bilingual **Zo VoicePay Assistant** (English & Telugu) that prepares actions while keeping biometric confirmation mandatory, a **Merchant Settlement Portal**, and a **Host-restricted Administration Console** with full authentication audit logs and security alerts.

*Note: FacePay is strictly a research and academic prototype. All KYC lookups and NR token transfers are simulated locally—no real currency, banking rails, or live UIDAI databases are accessed.*

**Keywords:** Biometric Payments, Facial Recognition, Palm Verification, Hand Gesture Confirmation, Active Liveness Detection, Encrypted KYC Vault, Signed QR Codes, Progressive Web App (PWA), Privacy-Preserving Authentication, Voice Assistant.

---

## Short Abstract (1-Paragraph PPT / Slide Version)

**FacePay** is a device-less, privacy-preserving biometric payment prototype built with Python, SQLite, and a Progressive Web App frontend that combines **Face, Palm, and Hand Gesture** verification for contactless checkout. Users complete Verhoeff-validated simulated **Aadhaar KYC** (stored only as HMAC-SHA256 digests and Encrypt-then-MAC ciphertexts) and enroll an encrypted 64-d facial embedding with active liveness—discarding raw photos immediately. Payments require live payer face identification, palm verification, and intentional gesture confirmation (e.g., *Thumbs Up* to confirm, *Closed Fist* to cancel), alongside **HMAC-SHA256 signed QR codes**, a bilingual **Zo VoicePay Assistant** (English & Telugu), and full audit logging. *(Academic prototype using internal NR demo tokens; no real money or UIDAI access.)*
