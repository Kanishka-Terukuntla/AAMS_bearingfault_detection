"""
fault_detection/cloud/auth.py

Auth supports two modes:
  1. AAMS_TOKEN set in .env  → use it directly (no login needed)
  2. AAMS_EMAIL + AAMS_PASSWORD set → login via POST /auth/login
"""

import base64
import json
import os
import time
from pathlib import Path

import requests

from fault_detection.app_logging.logger import get_logger

logger = get_logger(__name__)

TOKEN_CACHE_FILE = Path(".token_cache")


class AuthError(Exception):
    pass


class AAMSAuth:

    LOGIN_PATH = "/auth/login"

    def __init__(self, base_url: str, email: str = "", password: str = "",
                 verify_ssl: bool = True):
        self.base_url   = base_url.rstrip("/")
        self.email      = email
        self.password   = password
        self.verify_ssl = verify_ssl

        self._token: str | None = None
        self._token_expiry: float = 0.0

        # Mode 1: static token from env (SUPER_ADMIN or pre-issued token)
        static = os.getenv("AAMS_TOKEN", "").strip()
        if static:
            self._token        = static
            self._token_expiry = self._parse_expiry(static)
            logger.info("Using static token from AAMS_TOKEN env var.")
            return

        # Mode 2: email/password login
        self._load_cache()

    # ------------------------------------------------------------------

    def get_token(self) -> str:
        if self._token and not self._is_expired():
            return self._token
        # Static token expired — warn but still return it
        # (caller will get a 401 and should update the token in .env)
        if self._token and os.getenv("AAMS_TOKEN", "").strip():
            logger.warning(
                "AAMS_TOKEN in .env appears expired. "
                "Update it with a fresh token and re-run."
            )
            return self._token
        return self._login()

    def auth_headers(self) -> dict:
        return {"Authorization": f"Bearer {self.get_token()}"}

    def force_refresh(self) -> str:
        if os.getenv("AAMS_TOKEN", "").strip():
            logger.warning(
                "Got 401 but using static AAMS_TOKEN — "
                "token may be expired. Update AAMS_TOKEN in .env."
            )
            return self._token
        logger.info("Forcing token refresh …")
        self._token        = None
        self._token_expiry = 0.0
        return self._login()

    # ------------------------------------------------------------------

    def _login(self) -> str:
        if not self.email or not self.password:
            raise AuthError(
                "No AAMS_TOKEN found and AAMS_EMAIL/AAMS_PASSWORD not set. "
                "Add one of these to your .env file."
            )
        url     = f"{self.base_url}{self.LOGIN_PATH}"
        payload = {"email": self.email, "password": self.password}
        logger.info("Logging in as %s …", self.email)
        try:
            resp = requests.post(url, json=payload, timeout=15,
                                 verify=self.verify_ssl)
        except requests.exceptions.RequestException as e:
            raise AuthError(f"Login request failed: {e}") from e

        if resp.status_code == 401:
            raise AuthError("Login rejected — check email / password.")
        if resp.status_code == 403:
            raise AuthError(
                "Account lacks ML access. "
                "Ask admin to assign ANALYST role with scope ['*']."
            )
        if not resp.ok:
            raise AuthError(
                f"Login returned HTTP {resp.status_code}: {resp.text[:200]}"
            )

        data  = resp.json()
        token = data.get("access_token")
        if not token:
            raise AuthError(f"No access_token in response: {data}")

        self._token        = token
        self._token_expiry = self._parse_expiry(token)
        self._save_cache()
        logger.info("Login OK. Token valid until ~%s",
                    time.strftime("%H:%M:%S", time.localtime(self._token_expiry)))
        return self._token

    def _is_expired(self) -> bool:
        if self._token_expiry == 0.0:
            return False
        return time.time() > (self._token_expiry - 60)

    @staticmethod
    def _parse_expiry(token: str) -> float:
        try:
            part    = token.split(".")[1]
            padding = 4 - len(part) % 4
            part   += "=" * (padding % 4)
            payload = json.loads(base64.urlsafe_b64decode(part))
            return float(payload["exp"])
        except Exception:
            return time.time() + 55 * 60

    def _save_cache(self):
        try:
            TOKEN_CACHE_FILE.write_text(
                json.dumps({"token": self._token, "expiry": self._token_expiry}),
                encoding="utf-8")
        except OSError:
            pass

    def _load_cache(self):
        try:
            if not TOKEN_CACHE_FILE.exists():
                return
            data           = json.loads(TOKEN_CACHE_FILE.read_text(encoding="utf-8"))
            self._token        = data.get("token")
            self._token_expiry = float(data.get("expiry", 0))
            if self._is_expired():
                self._token = None
        except Exception:
            self._token = None