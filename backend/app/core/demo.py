"""The demo namespace: how demo-owned records are recognised (ADR-024).

Demo users have emails at DEMO_EMAIL_DOMAIN; demo events have codes starting with
DEMO_EVENT_CODE_PREFIX. The API refuses to create either, so the only way such a record
exists is the seed command - which is what makes it safe for the reset to delete them.
"""

DEMO_EMAIL_DOMAIN = "lumen.demo"
DEMO_EVENT_CODE_PREFIX = "DEMO-"


def is_demo_email(email: str) -> bool:
    """True for addresses exactly at the demo domain (not look-alikes like x.lumen.demo.com)."""
    local, at, domain = email.strip().lower().rpartition("@")
    return bool(local and at) and domain == DEMO_EMAIL_DOMAIN


def is_demo_event_code(code: str) -> bool:
    return code.strip().upper().startswith(DEMO_EVENT_CODE_PREFIX)
