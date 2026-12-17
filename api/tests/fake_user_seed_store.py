from typing import Any


class FakeUserSeedStore:
    """In-memory stand-in for UserSeedRepository."""

    def __init__(
        self,
        roles: dict[str, int] | None = None,
        farms: dict[str, int] | None = None,
    ):
        self.roles = roles or {"admin": 1, "manager": 2, "operator": 3}
        self.farms = farms or {f"Farm {n}": n for n in range(1, 6)}
        self.users: dict[int, dict[str, Any]] = {}
        self.permissions: list[dict[str, Any]] = []
        self.calls: list[str] = []
        self.commits = 0

    def lock_seeding(self) -> None:
        self.calls.append("lock")

    def existing_emails(self, emails: list[str]) -> set[str]:
        self.calls.append("existing")
        known = {user["email"].lower() for user in self.users.values()}
        return {email for email in emails if email in known}

    def role_ids_by_name(self) -> dict[str, int]:
        self.calls.append("roles")
        return dict(self.roles)

    def farm_ids_by_name(self, names: set[str]) -> dict[str, int]:
        self.calls.append("farms")
        return {name: self.farms[name] for name in names if name in self.farms}

    def add_user(
        self, values: dict[str, Any], permissions: list[dict[str, Any]]
    ) -> None:
        user_id = len(self.users) + 1
        self.users[user_id] = {"id": user_id, "is_deleted": False, **values}
        for permission in permissions:
            self.permissions.append(
                {"user_id": user_id, "is_deleted": False, **permission}
            )

    def commit(self) -> None:
        self.commits += 1
