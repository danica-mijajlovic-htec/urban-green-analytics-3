def normalize_email(email: str) -> str:
    """Normalize emails for case-insensitive matching."""
    return email.strip().lower()
