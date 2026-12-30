import hashlib, hmac, secrets
from app.core.config import settings

def new_transaction_reference() -> str:
    return f"DRE-{secrets.token_hex(10).upper()}"

def verify_webhook_signature(payload: bytes, signature: str | None) -> bool:
    """Verify a payment provider webhook using HMAC-SHA256 with PAYMENT_SECRET_KEY.
    Adapt the header/algorithm to the chosen provider (e.g. Paystack/Flutterwave) before go-live."""
    if not settings.payment_secret_key or not signature:
        return False
    expected = hmac.new(settings.payment_secret_key.encode(), payload, hashlib.sha512).hexdigest()
    return hmac.compare_digest(expected, signature)
