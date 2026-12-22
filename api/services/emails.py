def normalize_email(email: str) -> str:
    # The one form an email is stored and looked up in.
    return email.strip().lower()
