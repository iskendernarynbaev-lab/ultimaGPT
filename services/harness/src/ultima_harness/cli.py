"""Служебная команда: создать мастер-ключ, которым шифруются ключи пользователей."""

import logging
import sys

from ultima_harness.config import EncryptionSettings
from ultima_harness.security.encryption import generate_master_key

logger = logging.getLogger(__name__)


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    path = EncryptionSettings().master_key_file
    if path.exists():
        # Новый ключ сделал бы нечитаемым всё, что уже зашифровано.
        logger.info("Master key %s already exists", path)
    else:
        generate_master_key(path)
        logger.info("Master key %s created", path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
