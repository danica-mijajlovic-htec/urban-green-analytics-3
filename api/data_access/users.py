from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from api.models import Farm, Role, User, UserPermission

# Arbitrary number that identifies "the user seed" to Postgres.
SEED_LOCK_KEY = 7_302_001


class UserSeedRepository:
    def __init__(self, session: Session):
        self.session = session

    def lock_seeding(self) -> None:
        """Wait for any other seed run (released on commit)."""
        self.session.execute(select(func.pg_advisory_xact_lock(SEED_LOCK_KEY)))

    def existing_emails(self, emails: list[str]) -> set[str]:
        """Emails already taken, deleted users included."""
        lowered = func.lower(User.email)
        return set(
            self.session.scalars(
                select(lowered)
                .where(lowered.in_(emails))
                .execution_options(include_deleted=True)
            )
        )

    def role_ids_by_name(self) -> dict[str, int]:
        rows = self.session.execute(select(Role.name, Role.id)).all()
        return {name: role_id for name, role_id in rows}

    def farm_ids_by_name(self, names: set[str]) -> dict[str, int]:
        rows = self.session.execute(
            select(Farm.name, Farm.id).where(Farm.name.in_(names))
        ).all()
        return {name: farm_id for name, farm_id in rows}

    def add_user(
        self, values: dict[str, Any], permissions: list[dict[str, Any]]
    ) -> None:
        user = User(**values)
        self.session.add(user)
        self.session.flush()
        self.session.add_all(
            UserPermission(user_id=user.id, **permission) for permission in permissions
        )

    def commit(self) -> None:
        self.session.commit()
