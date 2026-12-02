"""Short-lived browser session for the private dashboard."""

import hashlib
import hmac
import time


COOKIE_NAME = "dadtv_dashboard"
SESSION_SECONDS = 7 * 24 * 60 * 60


class DashboardSession:
    def __init__(self, admin_token):
        self.admin_token = admin_token

    def authorized(self, request):
        if not self.admin_token:
            return False
        header = request.headers.get("Authorization", "")
        submitted = header[7:] if header.startswith("Bearer ") else ""
        if submitted and hmac.compare_digest(submitted, self.admin_token):
            return True
        value = request.cookies.get(COOKIE_NAME, "")
        try:
            expiry, signature = value.split(".", 1)
            now = int(time.time())
            if not now <= int(expiry) <= now + SESSION_SECONDS:
                return False
            expected = hmac.new(
                self.admin_token.encode(), expiry.encode(), hashlib.sha256
            ).hexdigest()
            return hmac.compare_digest(signature, expected)
        except (ValueError, AttributeError):
            return False

    def login(self, response):
        expiry = str(int(time.time()) + SESSION_SECONDS)
        signature = hmac.new(
            self.admin_token.encode(), expiry.encode(), hashlib.sha256
        ).hexdigest()
        response.set_cookie(
            COOKIE_NAME, f"{expiry}.{signature}", max_age=SESSION_SECONDS,
            httponly=True, secure=True, samesite="strict", path="/admin",
        )
        return {"ok": True, "expires_in_days": 7}

    def logout(self, response):
        response.delete_cookie(
            COOKIE_NAME, path="/admin", secure=True, httponly=True,
            samesite="strict",
        )
        return {"ok": True}
