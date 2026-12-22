from dataclasses import dataclass

from api.authorization_types import PermissionGrant

ROLE_IDS = {"admin": 1, "manager": 2, "operator": 3}
ROLE_NAMES = {role_id: name for name, role_id in ROLE_IDS.items()}


@dataclass
class FakeUser:
    id: int
    email: str
    full_name: str
    password_hash: str
    is_deleted: bool = False
    created_at: int = 0
    updated_at: int = 0


class FakeUserAdminStore:
    def __init__(self, farm_ids=(1, 2, 3)):
        self.users: dict[int, FakeUser] = {}
        self.grants: dict[int, list[tuple[int, int | None]]] = {}
        self.farm_ids = set(farm_ids)

    def add(self, email, grants, *, is_deleted=False):
        """Put a user straight into the store, for a test's setup."""
        values = {"email": email, "full_name": email, "password_hash": "-"}
        pairs = [(ROLE_IDS[role], farm_id) for role, farm_id in grants]
        user = self.add_user(values, pairs, now=0)
        user.is_deleted = is_deleted
        return user

    def list_users(self, *, deactivated, limit, offset):
        users = [u for u in self.users.values() if u.is_deleted == deactivated]
        return users[offset : offset + limit], len(users)

    def find_any_user(self, user_id):
        return self.users.get(user_id)

    def find_any_user_by_email(self, email):
        return next((u for u in self.users.values() if u.email == email), None)

    def grants_by_user(self, user_ids):
        return {
            user_id: [
                PermissionGrant(ROLE_NAMES[role_id], farm_id)
                for role_id, farm_id in self.grants.get(user_id, [])
            ]
            for user_id in user_ids
        }

    def role_ids(self):
        return dict(ROLE_IDS)

    def active_farm_ids(self, farm_ids):
        return farm_ids & self.farm_ids

    def add_user(self, values, grants, now):
        user = FakeUser(
            id=len(self.users) + 1, **values, created_at=now, updated_at=now
        )
        self.users[user.id] = user
        self.grants[user.id] = list(grants)
        return user

    def replace_grants(self, user, grants, now):
        self.grants[user.id] = list(grants)
        user.updated_at = now

    def deactivate_user(self, user, now):
        user.is_deleted = True
        user.updated_at = now
        self.grants[user.id] = []

    def reactivate_user(self, user, grants, password_hash, now):
        user.is_deleted = False
        user.password_hash = password_hash
        user.updated_at = now
        self.grants[user.id] = list(grants)

    def list_permission_grants(self, user_id):
        """What the role check loads on every request."""
        return tuple(self.grants_by_user([user_id])[user_id])

    def lock_admin_ids(self):
        admin = ROLE_IDS["admin"]
        return {
            user_id
            for user_id, user in self.users.items()
            if not user.is_deleted
            and any(role_id == admin for role_id, _ in self.grants.get(user_id, []))
        }
