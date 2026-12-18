import csv
from dataclasses import dataclass, field
from pathlib import Path

from api.data_access.user_seed import UserSeedRepository
from api.identity import normalize_email
from api.security import hash_password
from api.services.clock import now_epoch

CSV_COLUMNS = [
    "email",
    "full_name",
    "role",
    "assigned_farms",
    "initial_password",
]

VALID_ROLES = {"admin", "operator", "manager"}


class SeedDataError(ValueError):
    """Raised when user seed data is invalid."""


@dataclass(frozen=True, slots=True)
class SeedUser:
    email: str
    full_name: str
    role: str
    farm_names: tuple[str, ...]
    initial_password: str = field(repr=False)


def read_seed_users(path: Path) -> list[SeedUser]:
    """Read and validate users from a CSV seed file."""
    users: list[SeedUser] = []
    seen_emails: set[str] = set()

    with path.open(encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file, strict=True)

        if reader.fieldnames != CSV_COLUMNS:
            raise SeedDataError("Invalid user CSV header.")

        for row in reader:
            line = reader.line_num

            if None in row or any(value is None for value in row.values()):
                raise SeedDataError(f"Invalid CSV structure at line {line}.")

            email = normalize_email(row["email"])
            full_name = row["full_name"].strip()
            role = row["role"].strip()
            password = row["initial_password"]

            assigned_farms = row["assigned_farms"].strip()

            farm_names = (
                tuple(name.strip() for name in assigned_farms.split(";"))
                if assigned_farms
                else ()
            )

            if not email or len(email) > 254:
                raise SeedDataError(f"Invalid email at line {line}.")

            if not full_name or len(full_name) > 150:
                raise SeedDataError(f"Invalid full name at line {line}.")

            if not password.strip():
                raise SeedDataError(f"Missing password at line {line}.")

            if role not in VALID_ROLES:
                raise SeedDataError(f"Invalid role at line {line}.")

            if email in seen_emails:
                raise SeedDataError(f"Duplicate email at line {line}.")

            if any(not name for name in farm_names):
                raise SeedDataError(f"Invalid farm name at line {line}.")

            if len(farm_names) != len(set(farm_names)):
                raise SeedDataError(f"Duplicate farm at line {line}.")

            if role == "admin" and farm_names:
                raise SeedDataError(f"Admin has assigned farms at line {line}.")

            if role == "operator" and len(farm_names) != 1:
                raise SeedDataError(f"Operator requires one farm at line {line}.")

            if role == "manager" and not farm_names:
                raise SeedDataError(f"Manager requires farms at line {line}.")

            seen_emails.add(email)

            users.append(
                SeedUser(
                    email=email,
                    full_name=full_name,
                    role=role,
                    farm_names=farm_names,
                    initial_password=password,
                )
            )

    if not users:
        raise SeedDataError("User CSV contains no users.")

    return users


@dataclass(frozen=True, slots=True)
class SeedResult:
    users_created: int
    permissions_created: int
    users_skipped: int


def seed_users(
    repository: UserSeedRepository,
    users: list[SeedUser],
) -> SeedResult:
    """Insert missing users and their permissions."""
    existing_emails = repository.get_existing_emails()

    new_users = [user for user in users if user.email not in existing_emails]

    users_skipped = len(users) - len(new_users)

    if not new_users:
        return SeedResult(
            users_created=0,
            permissions_created=0,
            users_skipped=users_skipped,
        )

    roles = repository.get_roles()

    farms_by_name: dict[str, list[int]] = {}

    for name, farm_id in repository.get_farms():
        farms_by_name.setdefault(name, []).append(farm_id)

    resolved_users: list[tuple[SeedUser, int, list[int | None]]] = []

    for user in new_users:
        role_id = roles.get(user.role)

        if role_id is None:
            raise SeedDataError("Required active role does not exist.")

        farm_ids: list[int | None] = []

        if user.role == "admin":
            farm_ids.append(None)
        else:
            for farm_name in user.farm_names:
                matches = farms_by_name.get(farm_name, [])

                if len(matches) != 1:
                    raise SeedDataError("Assigned farm is missing or ambiguous.")

                farm_ids.append(matches[0])

        resolved_users.append((user, role_id, farm_ids))

    timestamp = now_epoch()
    permissions_created = 0

    for user, role_id, farm_ids in resolved_users:
        user_id = repository.create_user(
            email=user.email,
            full_name=user.full_name,
            password_hash=hash_password(user.initial_password),
            timestamp=timestamp,
        )

        for farm_id in farm_ids:
            repository.create_permission(
                user_id=user_id,
                role_id=role_id,
                farm_id=farm_id,
                timestamp=timestamp,
            )

            permissions_created += 1

    return SeedResult(
        users_created=len(resolved_users),
        permissions_created=permissions_created,
        users_skipped=users_skipped,
    )
