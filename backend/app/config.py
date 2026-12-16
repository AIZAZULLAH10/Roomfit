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

    APP_NAME: str = "RoomFit API"
    APP_VERSION: str = "0.3.0"
    DEBUG: bool = True

    CORS_ORIGINS: list[str] = ["http://localhost:5500", "http://127.0.0.1:5500"]

    # ── Database (PostgreSQL) ───────────────────────────────────────────────
    # Set the real connection string (user and password included) in .env.
    # The default names the local database but carries no credentials, so no
    # password lives in source control.
    DATABASE_URL: str = "postgresql+psycopg2://127.0.0.1:5432/smartroommatch"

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
    # ── Empty-zone detection ─────────────────────────────────────────────
    # Most empty zones returned per photo. Every rectangle that passes the
    # size thresholds is kept up to this cap; past ~12 the extras are slivers
    # between real zones, so raise it only for very large open-plan photos.
    MAX_EMPTY_ZONES: int = 12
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
    MAIL_FROM_NAME: str = "RoomFit"

    # ── Admin dashboard ──────────────────────────────────────────────────
    # Empty means admin is OFF, not open: every /api/admin route answers 503
    # until a password is set. The dashboard lists customers' names, phones,
    # emails and home addresses, so it must never default to unprotected.
    # NayaPay account customers send money to. Unset means the NayaPay
    # option is not offered at all, rather than shown with nowhere to pay.
    NAYAPAY_NUMBER: str = ""
    NAYAPAY_ACCOUNT_NAME: str = ""

    # ── Safepay (hosted checkout) ────────────────────────────────────────
    # From the Safepay merchant dashboard (Developer section). With either
    # key empty, Safepay cannot be chosen at checkout. The secret key never
    # leaves the server: it verifies the signature Safepay returns.
    SAFEPAY_API_KEY: str = ""          # "sec_…" (sent to Safepay as `client`)
    SAFEPAY_SECRET_KEY: str = ""       # 64 hex characters (v1 secret)
    # Optional: verifies webhooks (X-SFPY-SIGNATURE). Webhooks need a public
    # HTTPS URL, so they are off unless this is set.
    SAFEPAY_WEBHOOK_SECRET: str = ""
    # "sandbox" or "production"; the URLs below must match it.
    SAFEPAY_ENVIRONMENT: str = "sandbox"
    SAFEPAY_API_BASE: str = "https://sandbox.api.getsafepay.com"
    SAFEPAY_CHECKOUT_BASE: str = "https://sandbox.api.getsafepay.com/checkout"
    # Where Safepay sends the customer back (this backend verifies it first).
    SAFEPAY_RETURN_URL: str = "http://127.0.0.1:8000/api/payment/safepay/return"
    SAFEPAY_CANCEL_URL: str = "http://127.0.0.1:8000/api/payment/safepay/cancel"
    SAFEPAY_TIMEOUT_S: float = 30.0
    # Where the callback sends the customer once the payment is settled.
    FRONTEND_URL: str = "http://127.0.0.1:5500"

    # An unpaid Safepay order holds its stock only this long, counted from the
    # moment it was placed (COD orders never expire). A sweep every
    # ORDER_EXPIRY_SWEEP_S seconds finds the orders that ran out; 0 turns the
    # in-process sweep off (run scripts/expire_unpaid_orders.py from cron
    # instead). Orders are also checked whenever they are touched.
    ORDER_EXPIRY_MINUTES: int = 30
    ORDER_EXPIRY_SWEEP_S: int = 60

    ADMIN_PASSWORD: str = ""
    # Signing key for the session token. Falls back to ADMIN_PASSWORD when
    # unset so a half-filled .env still works.
    ADMIN_TOKEN_SECRET: str = ""

    # ── Logging ──────────────────────────────────────────────────────────
    LOG_LEVEL: str = "INFO"


@lru_cache
def get_settings() -> Settings:
    return Settings()
