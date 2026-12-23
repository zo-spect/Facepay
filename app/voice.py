"""Zo VoicePay bilingual (English + Telugu) command parser and safe preparation layer."""

import re
from typing import Any, Dict, List, Optional


_AMOUNT_RE = re.compile(r"(\d+(?:\.\d{1,2})?)\s*(?:nr|tokens?|coins?|టోకెన్లు|రూపాయలు)?", re.IGNORECASE)


def detect_language(text: str) -> str:
    """Detect Telugu Unicode block vs English."""
    for ch in text:
        if "\u0C00" <= ch <= "\u0C7F":
            return "te"
    return "en"


def parse_voice_command(text: str, merchants: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
    """Parse natural English or Telugu VoicePay command into a structured safe intent.

    NOTE: VoicePay NEVER executes a financial transaction directly.
    `PREPARE_PAYMENT` always requires separate explicit biometric/user confirmation.
    """
    raw = (text or "").strip()
    lower = raw.lower()
    lang = detect_language(raw)

    if not raw:
        return {
            "intent": "UNKNOWN",
            "language": lang,
            "requires_confirmation": False,
            "message": "Please say or type a FacePay command.",
        }

    # 1. Cancel payment
    if any(k in lower for k in ("cancel", "stop payment", "abort", "రద్దు", "ఆపు", "కాన్సెల్")):
        return {
            "intent": "CANCEL_PAYMENT",
            "language": lang,
            "requires_confirmation": False,
            "message": (
                "చెల్లింపు అభ్యర్థన రద్దు చేయబడింది."
                if lang == "te"
                else "Pending payment has been cancelled."
            ),
        }

    # 2. Check NR balance
    if any(
        k in lower
        for k in (
            "balance",
            "how much nr",
            "wallet balance",
            "my nr",
            "బ్యాలెన్స్",
            "ఎంత ఉంది",
            "వాలెట్",
        )
    ):
        return {
            "intent": "CHECK_BALANCE",
            "language": lang,
            "requires_confirmation": False,
            "message": (
                "మీ NR వాలెట్ బ్యాలెన్స్ పొందుతున్నాము."
                if lang == "te"
                else "Fetching your NR wallet balance."
            ),
        }

    # 3. Recent transactions / history
    if any(
        k in lower
        for k in (
            "transaction",
            "history",
            "recent pay",
            "statement",
            "లావాదేవీ",
            "చరిత్ర",
            "హిస్టరీ",
            "ఖాతా వివరాలు",
        )
    ):
        return {
            "intent": "SHOW_TRANSACTIONS",
            "language": lang,
            "requires_confirmation": False,
            "message": (
                "మీ తాజా లావాదేవీల జాబితా చూపిస్తున్నాము."
                if lang == "te"
                else "Fetching your recent NR transactions."
            ),
        }

    # 4. Find merchant
    if any(
        k in lower
        for k in (
            "find merchant",
            "find a merchant",
            "search merchant",
            "list merchant",
            "show merchant",
            "store",
            "shop",
            "cafe",
            "వ్యాపారి",
            "మర్చంట్",
            "దుకాణం",
            "షాప్",
        )
    ) and not any(p in lower for p in ("pay ", "send ", "చెల్లించు", "పంపు")):
        query = re.sub(
            r"(find|search|list|show|a|the|merchant|merchants|store|shop|వ్యాపారిని|వ్యాపారి|మర్చంట్|కనుగొను|చూపించు)",
            "",
            lower,
        ).strip()
        return {
            "intent": "FIND_MERCHANT",
            "language": lang,
            "query": query,
            "requires_confirmation": False,
            "message": (
                "అందుబాటులో ఉన్న వ్యాపారులను వెతుకుతున్నాము."
                if lang == "te"
                else "Searching registered FacePay merchants."
            ),
        }

    # 5. Prepare payment (always requires explicit confirmation!)
    if any(
        k in lower
        for k in ("pay", "send", "transfer", "చెల్లించు", "చెల్లింపు", "పంపు", "పే")
    ):
        amt_match = _AMOUNT_RE.search(raw)
        amount = round(float(amt_match.group(1)), 2) if amt_match else None
        matched_merchant = None
        if merchants:
            for m in merchants:
                m_name = str(m.get("merchant_name", "")).lower()
                m_id = str(m.get("merchant_id", "")).lower()
                first_word = m_name.split()[0] if m_name else ""
                if (m_name and m_name in lower) or (m_id and m_id in lower) or (first_word and len(first_word) >= 4 and first_word in lower):
                    matched_merchant = m
                    break
        if amount is None or amount <= 0:
            return {
                "intent": "PREPARE_PAYMENT",
                "language": lang,
                "amount": None,
                "merchant": matched_merchant,
                "requires_confirmation": True,
                "message": (
                    "చెల్లించాల్సిన NR మొత్తాన్ని చెప్పండి (ఉదా: 100 NR చెల్లించు)."
                    if lang == "te"
                    else "Please specify an NR amount to prepare (e.g., 'Pay 100 NR')."
                ),
            }
        target_label = (
            matched_merchant["merchant_name"]
            if matched_merchant
            else ("వ్యాపారి" if lang == "te" else "selected merchant")
        )
        return {
            "intent": "PREPARE_PAYMENT",
            "language": lang,
            "amount": amount,
            "merchant": matched_merchant,
            "requires_confirmation": True,
            "message": (
                f"{amount:.2f} NR చెల్లింపు ({target_label}) సిద్ధం చేయబడింది. పూర్తి చేయడానికి బయోమెట్రిక్ నిర్ధారణ అవసరం."
                if lang == "te"
                else f"Prepared {amount:.2f} NR payment to {target_label}. Explicit biometric confirmation is required before debiting."
            ),
        }

    return {
        "intent": "UNKNOWN",
        "language": lang,
        "requires_confirmation": False,
        "message": (
            "అర్థం కాలేదు. 'నా NR బ్యాలెన్స్ చూపించు', '100 NR చెల్లించు', 'లావాదేవీలు చూపించు', లేదా 'రద్దు' అని చెప్పండి."
            if lang == "te"
            else "Try: 'Show my NR balance', 'Show my recent transactions', 'Pay 100 NR', 'Find a merchant', or 'Cancel payment'."
        ),
    }
