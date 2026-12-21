from types import SimpleNamespace

from api.authorization_types import PermissionGrant
from api.services.passwords import password_hash

PASSWORD = "urbangreen"
PASSWORD_HASH = password_hash.hash(PASSWORD)


def make_user(user_id, email, full_name):
    return SimpleNamespace(
        id=user_id,
        email=email,
        full_name=full_name,
        password_hash=PASSWORD_HASH,
        is_deleted=False,
        created_at=1000,
        updated_at=1000,
    )


class FakeUserStore:
    """In-memory stand-in for UserRepository, soft delete included."""

    def __init__(self):
        self.users = {
            1: make_user(1, "erika@example.com", "Erika Beckmann"),
            2: make_user(2, "max@example.com", "Max Muster"),
        }
        self.grants = {1: (PermissionGrant("admin", None),)}
        self.farm_ids = {1, 2, 3}

    def find_user_by_email(self, email):
        return next(
            (
                user
                for user in self.users.values()
                if user.email == email and not user.is_deleted
            ),
            None,
        )

    def find_user_including_deleted(self, email):
        return next((user for user in self.users.values() if user.email == email), None)

    def get_user(self, user_id):
        user = self.users.get(user_id)
        return user if user and not user.is_deleted else None

    def list_users(self, *, limit, offset):
        active = [user for user in self.users.values() if not user.is_deleted]
        return active[offset : offset + limit], len(active)

    def list_permission_grants(self, user_id):
        if self.get_user(user_id) is None:
            return ()
        return self.grants.get(user_id, ())

    def grants_by_user(self, user_ids):
        grants = {user_id: self.list_permission_grants(user_id) for user_id in user_ids}
        return {user_id: found for user_id, found in grants.items() if found}

    def existing_farm_ids(self, farm_ids):
        return set(farm_ids) & self.farm_ids

    def lock_active_admins(self):
        return {
            user_id
            for user_id, grants in self.grants.items()
            if self.get_user(user_id) is not None
            and any(grant.role == "admin" for grant in grants)
        }

    def add_user(self, values, assignments, now):
        if self.find_user_including_deleted(values["email"]) is not None:
            return None
        user_id = max(self.users) + 1
        user = make_user(user_id, values["email"], values["full_name"])
        user.password_hash = values["password_hash"]
        user.created_at = user.updated_at = now
        self.users[user_id] = user
        self.replace_assignments(user_id, assignments, now)
        return user

    def restore_user(self, user_id, values, assignments, now):
        user = self.users[user_id]
        user.full_name = values["full_name"]
        user.password_hash = values["password_hash"]
        user.is_deleted = False
        user.updated_at = now
        self.replace_assignments(user_id, assignments, now)
        return user

    def replace_assignments(self, user_id, assignments, now):
        self.users[user_id].updated_at = now
        self.grants[user_id] = tuple(
            PermissionGrant(role, farm_id)
            for role, farm_ids in assignments.items()
            for farm_id in farm_ids or [None]
        )

    def deactivate_user(self, user_id, now):
        user = self.users[user_id]
        user.is_deleted = True
        user.updated_at = now
        self.grants.pop(user_id, None)
