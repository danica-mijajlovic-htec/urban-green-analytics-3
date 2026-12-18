import csv
import logging
from collections.abc import Callable, Iterable, Mapping
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from api.config import SeedSettings
from api.db import get_engine
from api.models import Farm, Role, User, UserPermission
from api.services.clock import now_epoch
from api.services.passwords import hash_password

logger = logging.getLogger(__name__)

FARM_SEPARATOR = ";"
# The only role whose permission has no farm, which means every farm.
ADMIN_ROLE = "admin"


class SeedError(Exception):
    """A CSV row can't be loaded: an unknown role or farm, or farms
    that don't fit the role."""


def seed_users(
    session: Session,
    rows: Iterable[Mapping[str, str]],
    clock: Callable[[], int] = now_epoch,
) -> tuple[int, int]:
    """Add the missing users and permissions.

    Returns how many users and permissions were added. Everything is
    committed together, so a bad row leaves the tables unchanged.
    """
    roles = _ids_by_name(session, Role)
    farms = _ids_by_name(session, Farm)
    now = clock()
    users_added = permissions_added = 0

    for row in rows:
        email = row["email"].strip().lower()
        role = row["role"].strip()
        role_id = _lookup(roles, role, "role", email)
        farm_names = [
            name.strip()
            for name in row["assigned_farms"].split(FARM_SEPARATOR)
            if name.strip()
        ]
        if role == ADMIN_ROLE:
            if farm_names:
                raise SeedError(f"Admin {email} can't have assigned farms.")
            farm_ids = [None]  # no farm: every farm
        else:
            if not farm_names:
                raise SeedError(
                    f"User {email} with role {role!r} has no assigned farms."
                )
            farm_ids = [_lookup(farms, name, "farm", email) for name in farm_names]
        user = session.scalar(
            select(User)
            .where(User.email == email)
            .execution_options(include_deleted=True)
        )
        if user is None:
            user = User(
                email=email,
                full_name=row["full_name"].strip(),
                password_hash=hash_password(row["initial_password"]),
                created_at=now,
                updated_at=now,
                is_deleted=False,
            )
            session.add(user)
            session.flush()
            users_added += 1

        existing = {
            tuple(permission)
            for permission in session.execute(
                select(UserPermission.farm_id, UserPermission.role_id)
                .where(UserPermission.user_id == user.id)
                .execution_options(include_deleted=True)
            )
        }
        for farm_id in farm_ids:
            if (farm_id, role_id) not in existing:
                session.add(
                    UserPermission(
                        user_id=user.id,
                        farm_id=farm_id,
                        role_id=role_id,
                        created_at=now,
                        updated_at=now,
                        is_deleted=False,
                    )
                )
                permissions_added += 1
    session.commit()
    return users_added, permissions_added


def _ids_by_name(session: Session, model) -> dict[str, int]:
    rows = session.execute(select(model.name, model.id))
    return {name: row_id for name, row_id in rows}


def _lookup(ids: dict[str, int], name: str, kind: str, email: str) -> int:
    if name not in ids:
        raise SeedError(f"Unknown {kind} {name!r} for user {email}.")
    return ids[name]


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    path = Path(SeedSettings().users_csv)
    with (
        path.open(newline="", encoding="utf-8") as file,
        Session(get_engine()) as session,
    ):
        users, permissions = seed_users(session, csv.DictReader(file))
        logger.info("Seed done: %d users and %d permissions added.", users, permissions)


if __name__ == "__main__":
    main()
