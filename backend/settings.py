"""Deployment invariants shared by API and workers."""

import os
from urllib.parse import urlsplit


def settings(env):
    mode = env.get("CORTEX_MODE", "local")
    if mode not in ("local", "production"):
        raise RuntimeError("CORTEX_MODE must be local or production")
    production = mode == "production"
    url = env.get("DATABASE_URL", "sqlite:///./cortex.db")
    domain = env.get("CORTEX_HOST", "").strip().lower()
    if production:
        if not url.startswith("postgresql+psycopg://") or not urlsplit(url).password:
            raise RuntimeError("Production requires authenticated PostgreSQL")
        if not domain or "*" in domain or any(c in domain for c in "/:@ "):
            raise RuntimeError(
                "Set CORTEX_HOST to a single hostname without port or scheme"
            )
        if env.get("SECURE_COOKIES", "true").lower() != "true":
            raise RuntimeError("Production requires Secure cookies")
    return production, url, domain


PRODUCTION, DATABASE_URL, HOST = settings(os.environ)
