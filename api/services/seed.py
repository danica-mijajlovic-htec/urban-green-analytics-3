import csv
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

from api.security import hash_password
from api.services.clock import now_epoch

ADMIN = "admin"
OPERATOR = "operator"
REQUIRED_COLUMNS = {
    "email",
    "full_name",
    "role",
    "assigned_farms",
    "initial_password",
}
FARM_SEPARATOR = ";"
MAX_EMAIL_LENGTH = 254
MAX_NAME_LENGTH = 150


class SeedError(Exception):
    """The seed data can't be loaded. The message says why."""


@dataclass(frozen=True)
class SeedUser:
    line: int
    email: str
    full_name: str
    role: str
    farms: tuple[str, ...]
    # Kept out of repr() so it can't end up in a log or a test report.
    password: str = field(repr=False)


@dataclass(frozen=True)
class SeedResult:
    created: int
    skipped: int


class UserSeedStore(Protocol):
    def lock_seeding(self) -> None: ...

    def existing_emails(self, emails: list[str]) -> set[str]: ...

    def role_ids_by_name(self) -> dict[str, int]: ...

    def farm_ids_by_name(self, names: set[str]) -> dict[str, int]: ...

    def add_user(
        self, values: dict[str, Any], permissions: list[dict[str, Any]]
    ) -> None: ...

    def commit(self) -> None: ...


def read_users_csv(path: Path) -> list[SeedUser]:
    try:
        with path.open(encoding="utf-8-sig", newline="") as source:
            reader = csv.DictReader(source)
            missing = REQUIRED_COLUMNS - set(reader.fieldnames or [])
            if missing:
                columns = ", ".join(sorted(missing))
                raise SeedError(f"{path.name} has no column: {columns}.")
            return parse_users(reader)
    except OSError as error:
        raise SeedError(f"Can't read {path}: {error.strerror}.") from error


def parse_users(rows: Iterable[Mapping[str, str | None]]) -> list[SeedUser]:
    users: list[SeedUser] = []
    seen: set[str] = set()
    # Line 1 of the file is the header.
    for line, row in enumerate(rows, start=2):
        user = _parse_row(line, row)
        if user.email in seen:
            raise SeedError(f"Line {line}: the email appears twice.")
        seen.add(user.email)
        users.append(user)
    return users


def _parse_row(line: int, row: Mapping[str, str | None]) -> SeedUser:
    def text(column: str) -> str:
        return (row.get(column) or "").strip()

    email = text("email").lower()
    full_name = text("full_name")
    role = text("role")
    # The password is used exactly as given, spaces included.
    password = row.get("initial_password") or ""
    farms = tuple(
        dict.fromkeys(
            name.strip()
            for name in text("assigned_farms").split(FARM_SEPARATOR)
            if name.strip()
        )
    )

    if "@" not in email or len(email) > MAX_EMAIL_LENGTH:
        raise SeedError(f"Line {line}: the email is not valid.")
    if not full_name or len(full_name) > MAX_NAME_LENGTH:
        raise SeedError(f"Line {line}: the full name is not valid.")
    if not role:
        raise SeedError(f"Line {line}: the role is missing.")
    if not password:
        raise SeedError(f"Line {line}: the password is missing.")
    _check_farm_count(line, role, farms)
    return SeedUser(line, email, full_name, role, farms, password)


def _check_farm_count(line: int, role: str, farms: tuple[str, ...]) -> None:
    if role == ADMIN and farms:
        raise SeedError(f"Line {line}: an admin has no assigned farms.")
    if role == OPERATOR and len(farms) != 1:
        raise SeedError(f"Line {line}: an operator needs exactly one farm.")
    if role != ADMIN and not farms:
        raise SeedError(f"Line {line}: the user needs at least one farm.")


def seed_users(
    store: UserSeedStore,
    users: list[SeedUser],
    *,
    clock: Callable[[], int] = now_epoch,
    hasher: Callable[[str], str] = hash_password,
) -> SeedResult:
    """Create missing users. Existing ones are left alone."""
    # Held until the commit, so a second run waits instead of racing.
    store.lock_seeding()
    existing = store.existing_emails([user.email for user in users])
    new_users = [user for user in users if user.email not in existing]
    if new_users:
        _add_users(store, new_users, clock(), hasher)
    store.commit()
    return SeedResult(created=len(new_users), skipped=len(users) - len(new_users))


def _add_users(
    store: UserSeedStore,
    users: list[SeedUser],
    now: int,
    hasher: Callable[[str], str],
) -> None:
    role_ids = store.role_ids_by_name()
    farm_ids = store.farm_ids_by_name({name for user in users for name in user.farms})
    # Resolve everything first, so a bad row writes nothing.
    plans = [(user, _permissions(user, role_ids, farm_ids, now)) for user in users]
    for user, permissions in plans:
        values = {
            "email": user.email,
            "full_name": user.full_name,
            "password_hash": hasher(user.password),
            "created_at": now,
            "updated_at": now,
        }
        store.add_user(values, permissions)


def _permissions(
    user: SeedUser,
    role_ids: dict[str, int],
    farm_ids: dict[str, int],
    now: int,
) -> list[dict[str, Any]]:
    role_id = role_ids.get(user.role)
    if role_id is None:
        raise SeedError(f"Line {user.line}: the role '{user.role}' does not exist.")
    farms: list[int | None] = []
    for name in user.farms:
        farm_id = farm_ids.get(name)
        if farm_id is None:
            raise SeedError(f"Line {user.line}: the farm '{name}' does not exist.")
        farms.append(farm_id)
    # An admin has no farms: one row that is not tied to a farm.
    return [
        {"role_id": role_id, "farm_id": farm_id, "created_at": now, "updated_at": now}
        for farm_id in farms or [None]
    ]
