def normalize_email(email: str) -> str:
    """Normalize email addresses consistently."""
    return email.strip().lower()
