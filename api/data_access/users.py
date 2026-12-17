from typing import Annotated, Any

from fastapi import Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from api.db import get_session
from api.models import Farm, Role, User, UserPermission


class UserRepository:
    def __init__(self, session: Session):
        self.session = session

    def find_user_by_email(self, email: str) -> User | None:
        return self.session.scalar(select(User).where(User.email == email))

    def existing_emails(self) -> set[str]:
        # deleted users keep their email, they count here
        statement = select(User.email).execution_options(include_deleted=True)
        return set(self.session.scalars(statement))

    def role_ids(self) -> dict[str, int]:
        return dict(self.session.execute(select(Role.name, Role.id)).all())

    def farm_ids(self) -> dict[str, int]:
        return dict(self.session.execute(select(Farm.name, Farm.id)).all())

    def add_users(self, users: list[dict[str, Any]]) -> None:
        # Add every user with their permissions in one transaction.
        for item in users:
            user = User(**item["user"])
            self.session.add(user)
            self.session.flush()
            self.session.add_all(
                UserPermission(user_id=user.id, **permission)
                for permission in item["permissions"]
            )
        self.session.commit()


def get_user_repository(
    session: Annotated[Session, Depends(get_session)],
) -> UserRepository:
    return UserRepository(session)
