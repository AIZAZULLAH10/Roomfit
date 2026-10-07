"""
Configuration for the 30% milestone backend.

Deliberately minimal — no MongoDB, no auth, no recommendation engine
settings. Scope per committee feedback: Store (static catalog), Picture
Upload, and Image Processing (ArUco marker detection) only.
"""

from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    APP_NAME: str = "RoomMatch AI — 30% Milestone"
    APP_VERSION: str = "0.3.0"
    DEBUG: bool = True

    CORS_ORIGINS: list[str] = ["http://localhost:5500", "http://127.0.0.1:5500"]

    # ── Database (PostgreSQL) ───────────────────────────────────────────────
    DATABASE_URL: str = "postgresql+psycopg2://smartroommatch_app:smartroommatch123@127.0.0.1:5432/smartroommatch"

    # ── File Storage ─────────────────────────────────────────────────────
    UPLOAD_DIR: str = "storage/uploads"
    PROCESSED_DIR: str = "storage/processed"
    MAX_UPLOAD_SIZE_MB: int = 10
    ALLOWED_IMAGE_TYPES: list[str] = ["image/jpeg", "image/png", "image/webp"]
    ALLOWED_EXTENSIONS: list[str] = [".jpg", ".jpeg", ".png", ".webp"]

    # ── Gemini ────────────────────────────────────────────────────────────
    GEMINI_API_KEY: str = ""
    # gemini-2.0-flash often hits free-tier quota 0; flash-latest stays current
    GEMINI_MODEL: str = "gemini-flash-latest"
    GEMINI_ENABLED: bool = True  # if False or key missing, skip silently

    # ── Groq (Llama 4 Scout Vision — free tier) ──────────────────────────
    # llama-3.2-90b-vision-preview was decommissioned Apr 2025
    GROQ_API_KEY: str = ""
    GROQ_MODEL: str = "meta-llama/llama-4-scout-17b-16e-instruct"
    GROQ_ENABLED: bool = True

    # ── Hugging Face (Inference Providers) ────────────────────────────────
    # Token must allow "Make calls to the Inference Providers"
    HF_API_KEY: str = ""
    HF_MODEL: str = "meta-llama/Llama-4-Scout-17B-16E-Instruct"
    HF_ENABLED: bool = True
    # Vision-language model used for Step 1 of the sequential scene pipeline
    # (structured JSON entity detection). Kept separate from HF_MODEL so the
    # BLIP captioning fallback path is untouched.
    # NOTE: tested against this project's free-tier HF token (July 2026):
    #   meta-llama/Llama-3.2-11B-Vision-Instruct -> model_not_supported (no enabled provider)
    #   Qwen/Qwen2-VL-7B-Instruct                -> model_not_supported (no enabled provider)
    #   meta-llama/Llama-4-Scout-17B-16E-Instruct -> WORKS (same model already used elsewhere)
    HF_VISION_MODEL: str = "meta-llama/Llama-4-Scout-17B-16E-Instruct"

    # ── AI Ensemble ──────────────────────────────────────────────────────
    AI_ENSEMBLE_ENABLED: bool = True  # combine all AI models for accuracy

    # ── Floor metrology ──────────────────────────────────────────────────
    # Printed ArUco marker's black-square side length (cm). Must match the
    # physical print used in photos; wrong size scales every measurement.
    MARKER_SIZE_CM: float = 20.0
    # Typical floor-to-ceiling height (m), used as a ruler when a photo has no
    # marker: where the walls meet the ceiling and the floor fixes the camera's
    # height relative to it. Pakistani homes mostly run 10-12 ft (3.0-3.7 m);
    # set this to the local norm, since sizes scale with it one-for-one.
    CEILING_HEIGHT_M: float = 3.0

    # ── Email (order confirmations) ──────────────────────────────────────
    # Unset is a supported state: with no SMTP_HOST the order still saves and
    # the API simply reports email_sent=false, so checkout works without a
    # mail account. For Gmail use an App Password, not the account password.
    MAIL_ENABLED: bool = True
    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_USE_TLS: bool = True      # STARTTLS on port 587
    SMTP_USE_SSL: bool = False     # implicit TLS on port 465
    MAIL_FROM: str = ""
    MAIL_FROM_NAME: str = "SmartRoomMatch"

    # ── Admin dashboard ──────────────────────────────────────────────────
    # Empty means admin is OFF, not open: every /api/admin route answers 503
    # until a password is set. The dashboard lists customers' names, phones,
    # emails and home addresses, so it must never default to unprotected.
    # NayaPay account customers send money to. Unset means the NayaPay
    # option is not offered at all, rather than shown with nowhere to pay.
    NAYAPAY_NUMBER: str = ""
    NAYAPAY_ACCOUNT_NAME: str = ""

    # ── JazzCash (HTTP POST page redirect) ───────────────────────────────
    # All three credentials are required; with any of them empty the option
    # is not offered at checkout. Password and salt never leave the server:
    # the browser only ever receives a form that is already signed.
    JAZZCASH_MERCHANT_ID: str = ""
    JAZZCASH_PASSWORD: str = ""
    JAZZCASH_INTEGRITY_SALT: str = ""
    # Where JazzCash sends the customer back. Must equal the Return URL set
    # in the merchant portal, or JazzCash rejects the request.
    JAZZCASH_RETURN_URL: str = "http://127.0.0.1:8000/api/payment/callback"
    # Sandbox form endpoint. Switch to the production URL only with live
    # credentials.
    JAZZCASH_POST_URL: str = (
        "https://sandbox.jazzcash.com.pk/CustomerPortal/transactionmanagement/merchantform/")
    # Empty lets the customer choose wallet, card or voucher on JazzCash's
    # page; "MWALLET" forces the mobile wallet.
    JAZZCASH_TXN_TYPE: str = ""
    # Sandbox only: charge this many rupees instead of the order total.
    # Sandbox test wallets refuse large amounts (a Rs 50,000 order came back
    # 199 even on the "successful" test number). 0 = charge the real total;
    # must be 0 with live credentials.
    JAZZCASH_TEST_AMOUNT: float = 0.0
    # Where the callback sends the customer once the payment is settled.
    FRONTEND_URL: str = "http://127.0.0.1:5500"

    ADMIN_PASSWORD: str = ""
    # Signing key for the session token. Falls back to ADMIN_PASSWORD when
    # unset so a half-filled .env still works.
    ADMIN_TOKEN_SECRET: str = ""

    # ── Logging ──────────────────────────────────────────────────────────
    LOG_LEVEL: str = "INFO"


@lru_cache
def get_settings() -> Settings:
    return Settings()
