from types import SimpleNamespace

from api.security import hash_password

EMAIL = "anna@example.com"
PASSWORD = "S3cret-test-password"
PASSWORD_HASH = hash_password(PASSWORD)


class FakeUserAuthStore:
    """In-memory stand-in for UserAuthRepository."""

    def __init__(self):
        self.users: dict[int, SimpleNamespace] = {}

    def add_user(
        self, email: str = EMAIL, *, is_deleted: bool = False
    ) -> SimpleNamespace:
        user = SimpleNamespace(
            id=len(self.users) + 1,
            email=email,
            password_hash=PASSWORD_HASH,
            is_deleted=is_deleted,
        )
        self.users[user.id] = user
        return user

    def find_user_by_email(self, email: str):
        return next(
            (
                user
                for user in self.users.values()
                if user.email.lower() == email and not user.is_deleted
            ),
            None,
        )
