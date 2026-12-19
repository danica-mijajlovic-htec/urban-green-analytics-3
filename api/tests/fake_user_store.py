from types import SimpleNamespace

from api.authorization_types import PermissionGrant
from api.services.passwords import password_hash

PASSWORD = "urbangreen"
PASSWORD_HASH = password_hash.hash(PASSWORD)


class FakeUserStore:
    """In-memory stand-in for UserRepository, soft delete included."""

    def __init__(self):
        self.users = {
            1: SimpleNamespace(
                id=1,
                email="erika@example.com",
                password_hash=PASSWORD_HASH,
                is_deleted=False,
            ),
            2: SimpleNamespace(
                id=2,
                email="max@example.com",
                password_hash=PASSWORD_HASH,
                is_deleted=False,
            ),
        }

    def find_user_by_email(self, email):
        return next(
            (
                user
                for user in self.users.values()
                if user.email == email and not user.is_deleted
            ),
            None,
        )

    def get_user(self, user_id):
        user = self.users.get(user_id)
        return user if user and not user.is_deleted else None

    def list_permission_grants(self, user_id):
        if user_id == 1 and self.get_user(user_id) is not None:
            return (PermissionGrant("admin", None),)
        return ()
