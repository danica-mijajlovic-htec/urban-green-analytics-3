import argparse
import sys
from pathlib import Path

from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from api.data_access.user_seed import UserSeedRepository
from api.db import get_engine
from api.services.user_seed import (
    SeedDataError,
    SeedResult,
    read_seed_users,
    seed_users,
)


def run_seed(path: Path, engine: Engine) -> SeedResult:
    """Seed users in a single database transaction."""
    users = read_seed_users(path)

    with Session(engine) as session, session.begin():
        repository = UserSeedRepository(session)
        repository.acquire_seed_lock()

        return seed_users(repository, users)


def main(argv: list[str] | None = None) -> int:
    """Run the user seed command."""
    parser = argparse.ArgumentParser(description="Seed operational API users.")

    parser.add_argument(
        "--csv",
        type=Path,
        default=Path("data/users_export.csv"),
        help="Path to the user seed CSV file.",
    )

    args = parser.parse_args(argv)

    try:
        result = run_seed(args.csv, get_engine())
    except SeedDataError as exc:
        print(f"User seeding failed: {exc}", file=sys.stderr)
        return 1
    except SQLAlchemyError as exc:
        print(
            f"User seeding failed: database operation failed ({type(exc).__name__}).",
            file=sys.stderr,
        )
        return 1
    except Exception as exc:
        print(
            f"User seeding failed ({type(exc).__name__}).",
            file=sys.stderr,
        )
        return 1

    print(
        f"User seeding completed: "
        f"{result.users_created} users created, "
        f"{result.permissions_created} permissions created, "
        f"{result.users_skipped} users skipped."
    )

    return 0


if __name__ == "__main__":
    sys.exit(main())
