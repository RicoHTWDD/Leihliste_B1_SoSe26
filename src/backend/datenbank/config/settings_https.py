"""HTTPS für die HTW-Demo hinter dem eigenen nginx-Proxy (#227)."""

from .settings_server import *  # noqa: F403

# nginx überschreibt diesen Header. Gunicorn hat keinen veröffentlichten Port.
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_SSL_REDIRECT = True
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
