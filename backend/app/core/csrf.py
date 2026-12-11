"""CSRF tokens for cookie-authenticated requests (ADR-023).

Signed double-submit: the CSRF token is an HMAC of the session's access token, keyed with
the server secret. The SPA reads it from the readable CSRF cookie and echoes it in a header;
the server can recompute it from the session cookie. A plain random value would let anyone
who can plant a cookie on our domain (for example from a sibling subdomain) choose a pair
that matches; a value derived from the session cannot be forged without the secret, and it
is different for every session.
"""

import base64
import hashlib
import hmac

# Domain separation: the same secret also signs the JWTs, so CSRF MACs use their own label.
_CONTEXT = b"lumen-csrf-v1:"


def csrf_token_for(access_token: str, *, secret: str) -> str:
    """The CSRF token that belongs to ``access_token``: 43 URL-safe characters."""
    mac = hmac.new(secret.encode(), _CONTEXT + access_token.encode(), hashlib.sha256)
    return base64.urlsafe_b64encode(mac.digest()).rstrip(b"=").decode()
