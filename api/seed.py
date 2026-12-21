"""Load the users from users_export.csv into the user tables.

Run it with `python -m api.seed`. It hashes every password with
Argon2, writes everything in one transaction and skips users whose
email already exists, so running it again changes nothing.
"""

import csv
import logging
import sys
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path

from pwdlib import PasswordHash
from sqlalchemy import select
from sqlalchemy.orm import Session

from api.authorization_types import PermissionGrant
from api.db import get_engine
from api.email_utils import normalize_email
from api.models import Farm, Role, User, UserPermission
from api.services.clock import now_epoch
from api.services.passwords import password_hash
from api.services.user_permissions import validate_permissions

CSV_PATH = Path("data/users_export.csv")

logger = logging.getLogger(__name__)


class SeedError(Exception):
    """The CSV does not match the database, so nothing was written."""


@dataclass(frozen=True)
class SeedUser:
    email: str
    full_name: str
    role: str
    farms: tuple[str, ...]
    password: str = field(repr=False)


def read_users(path: Path) -> list[SeedUser]:
    with path.open(encoding="utf-8", newline="") as file:
        return [
            SeedUser(
                email=normalize_email(row["email"]),
                full_name=row["full_name"].strip(),
                role=row["role"].strip(),
                farms=tuple(
                    name.strip()
                    for name in row["assigned_farms"].split(";")
                    if name.strip()
                ),
                password=row["initial_password"],
            )
            for row in csv.DictReader(file)
        ]


def seed_users(
    session: Session,
    users: Sequence[SeedUser],
    *,
    password_hash: PasswordHash,
    now: int,
) -> tuple[int, int]:
    """Add the users that don't exist yet. Return (created, skipped)."""
    roles = dict(session.execute(select(Role.name, Role.id)).all())
    farm_names = {name for user in users for name in user.farms}
    farms = dict(
        session.execute(
            select(Farm.name, Farm.id).where(Farm.name.in_(farm_names))
        ).all()
    )
    _check(users, roles, farms)

    # Deleted users count as existing, a rerun doesn't bring them back.
    existing = set(
        session.scalars(
            select(User.email)
            .where(User.email.in_([user.email for user in users]))
            .execution_options(include_deleted=True)
        )
    )
    stamps = {"created_at": now, "updated_at": now, "is_deleted": False}
    created = 0
    for user in users:
        if user.email in existing:
            continue
        row = User(
            email=user.email,
            full_name=user.full_name,
            password_hash=password_hash.hash(user.password),
            **stamps,
        )
        session.add(row)
        session.flush()  # gives the new user its id
        farm_ids = [farms[name] for name in user.farms] or [None]
        for farm_id in farm_ids:
            session.add(
                UserPermission(
                    user_id=row.id,
                    farm_id=farm_id,
                    role_id=roles[user.role],
                    **stamps,
                )
            )
        existing.add(user.email)
        created += 1
    return created, len(users) - created


def _check(
    users: Sequence[SeedUser], roles: dict[str, int], farms: dict[str, int]
) -> None:
    problems = []

    for user in users:
        if user.role not in roles:
            problems.append(f"{user.email}: unknown role '{user.role}'")

        unknown_farms = [name for name in user.farms if name not in farms]

        problems.extend(
            f"{user.email}: unknown farm '{name}'" for name in unknown_farms
        )

        if user.role not in roles or unknown_farms:
            continue

        grants = [PermissionGrant(user.role, farms[name]) for name in user.farms] or [
            PermissionGrant(user.role, None)
        ]

        try:
            validate_permissions(grants)
        except ValueError as error:
            problems.append(f"{user.email}: {error}")

    if problems:
        raise SeedError("Nothing was written.\n" + "\n".join(problems))


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    users = read_users(CSV_PATH)
    try:
        with Session(get_engine()) as session, session.begin():
            created, skipped = seed_users(
                session,
                users,
                password_hash=password_hash,
                now=now_epoch(),
            )
    except SeedError as error:
        logger.error("%s", error)
        return 1
    logger.info("Seeded %d users, skipped %d that already exist.", created, skipped)
    return 0


if __name__ == "__main__":
    sys.exit(main())  # pragma: no cover
