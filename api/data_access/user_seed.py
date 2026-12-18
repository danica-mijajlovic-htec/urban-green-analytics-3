from sqlalchemy import select, text
from sqlalchemy.orm import Session

from api.models import Farm, Role, User, UserPermission


class UserSeedRepository:
    def __init__(self, session: Session):
        self.session = session

    def acquire_seed_lock(self) -> None:
        """Serialize concurrent user seed transactions."""
        self.session.execute(
            text("SELECT pg_advisory_xact_lock(:namespace, :operation)"),
            {"namespace": 0x55474133, "operation": 1},
        )

    def get_existing_emails(self) -> set[str]:
        """Return emails of existing users, including deleted users."""
        statement = select(User.email).execution_options(include_deleted=True)
        return set(self.session.scalars(statement).all())

    def get_roles(self) -> dict[str, int]:
        """Return active role names and their IDs."""
        statement = select(Role.name, Role.id)

        return {name: role_id for name, role_id in self.session.execute(statement)}

    def get_farms(self) -> list[tuple[str, int]]:
        """Return active farm names and their IDs."""
        statement = select(Farm.name, Farm.id)

        return [(name, farm_id) for name, farm_id in self.session.execute(statement)]

    def create_user(
        self,
        *,
        email: str,
        full_name: str,
        password_hash: str,
        timestamp: int,
    ) -> int:
        """Insert a user and return the generated ID."""
        user = User(
            email=email,
            full_name=full_name,
            password_hash=password_hash,
            created_at=timestamp,
            updated_at=timestamp,
        )

        self.session.add(user)
        self.session.flush()

        return user.id

    def create_permission(
        self,
        *,
        user_id: int,
        role_id: int,
        farm_id: int | None,
        timestamp: int,
    ) -> None:
        """Add a role and farm assignment for a user."""
        permission = UserPermission(
            user_id=user_id,
            role_id=role_id,
            farm_id=farm_id,
            created_at=timestamp,
            updated_at=timestamp,
        )

        self.session.add(permission)
