import asyncio
from uuid import uuid4

import pytest
from pydantic import SecretStr

from ultima_api.config import StorageSettings
from ultima_api.exceptions import StorageUnavailableError
from ultima_api.storage import FileStorage, create_s3_store


def test_unreachable_server_is_reported_as_unavailable() -> None:
    settings = StorageSettings(
        # Порт 9 (discard) на этом адресе никто не слушает.
        endpoint_url="http://127.0.0.1:9",
        access_key="key",
        secret_key=SecretStr("secret"),
    )
    storage = FileStorage(create_s3_store(settings))

    with pytest.raises(StorageUnavailableError):
        asyncio.run(storage.save(uuid4(), b"content"))
