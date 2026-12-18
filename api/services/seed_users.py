import csv
from collections.abc import Callable
from pathlib import Path
from typing import Any, Protocol

from api.services.clock import now_epoch
from api.services.security import hash_password, normalize_email


class SeedError(Exception):
    # The users file doesn't match the database.
    pass


class SeedStore(Protocol):
    def existing_emails(self) -> set[str]: ...

    def role_ids(self) -> dict[str, int]: ...

    def farm_ids(self) -> dict[str, int]: ...

    def add_users(self, users: list[dict[str, Any]]) -> None: ...


def read_users_file(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as file:
        return list(csv.DictReader(file))


def seed_users(
    store: SeedStore,
    rows: list[dict[str, str]],
    clock: Callable[[], int] = now_epoch,
    hasher: Callable[[str], str] = hash_password,
) -> tuple[int, int]:
    # Create the users that don't exist yet. Returns(created, existing).
    existing = store.existing_emails()
    roles = store.role_ids()
    farms = store.farm_ids()
    now = clock()
    new_users = []
    for row in rows:
        email = normalize_email(row["email"])
        if email in existing:
            continue
        new_users.append(_build_user(row, email, roles, farms, now, hasher))
    if new_users:
        store.add_users(new_users)
    return len(new_users), len(rows) - len(new_users)


def _build_user(row, email, roles, farms, now, hasher) -> dict[str, Any]:
    if row["role"] not in roles:
        raise SeedError(f"Unknown role '{row['role']}' for {email}.")
    farm_names = [name.strip() for name in row["assigned_farms"].split(";")]
    farm_names = [name for name in farm_names if name]
    unknown = [name for name in farm_names if name not in farms]
    if unknown:
        raise SeedError(f"Unknown farm '{unknown[0]}' for {email}.")
    if row["role"] == "admin":
        farm_ids = [None]
    elif farm_names:
        farm_ids = [farms[name] for name in farm_names]
    else:
        # a permission without a farm means every farm (only admins)
        raise SeedError(f"{email} is a {row['role']} without any farm.")
    stamps = {"created_at": now, "updated_at": now}
    return {
        "user": {
            "email": email,
            "full_name": row["full_name"],
            "password_hash": hasher(row["initial_password"]),
            **stamps,
        },
        "permissions": [
            {"role_id": roles[row["role"]], "farm_id": farm_id, **stamps}
            for farm_id in farm_ids
        ],
    }
