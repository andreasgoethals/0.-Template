"""Retrieve only the named credential at the point of use."""

import os
import re


def require_secret(name: str) -> str:
    """Read a required process variable without changing the supplied value."""
    if not re.fullmatch(r"[A-Z][A-Z0-9_]+_(API_KEY|SECRET|TOKEN|PASSWORD)", name):
        raise ValueError("Expected a credential variable name")
    value = os.environ.get(name)
    if not value or value.isspace():
        raise RuntimeError(f"Missing {name}. Inject it into this process using a secure provider.")
    return value
