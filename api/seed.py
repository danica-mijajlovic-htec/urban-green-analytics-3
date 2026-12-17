import logging
import sys
from pathlib import Path

from sqlalchemy.orm import Session

from api.data_access.users import UserRepository
from api.db import get_engine
from api.services.seed_users import read_users_file, seed_users

logger = logging.getLogger(__name__)
DEFAULT_FILE = "data/users_export.csv"


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    path = Path(sys.argv[1] if len(sys.argv) > 1 else DEFAULT_FILE)
    rows = read_users_file(path)
    with Session(get_engine()) as session:
        created, existing = seed_users(UserRepository(session), rows)
    logger.info("Seeded users: %d created, %d already existed.", created, existing)


if __name__ == "__main__":
    main()
