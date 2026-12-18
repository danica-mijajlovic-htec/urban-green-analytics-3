import logging
import sys
from pathlib import Path

from sqlalchemy.orm import Session

from api.config import get_seed_settings
from api.data_access.users import UserSeedRepository
from api.db import get_engine
from api.services.seed import (
    SeedError,
    UserSeedStore,
    read_users_csv,
    seed_users,
)

logger = logging.getLogger("api.seed")


def run(store: UserSeedStore, csv_path: Path) -> int:
    """Seed the users and return the exit code."""
    try:
        result = seed_users(store, read_users_csv(csv_path))
    except SeedError as error:
        logger.error("User seeding failed: %s", error)
        return 1
    logger.info(
        "User seeding done: created %d, skipped %d (already there).",
        result.created,
        result.skipped,
    )
    return 0


def main() -> int:
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s"
    )
    settings = get_seed_settings()
    if not settings.seed_users:
        logger.info("User seeding is disabled (API_SEED_USERS is not true).")
        return 0
    with Session(get_engine()) as session:
        return run(UserSeedRepository(session), settings.users_csv_path)


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
