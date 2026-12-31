"""Отдельный процесс: загружает страницы выбранных разделов в индекс.

Не внутри API, потому что загрузка долгая: она не должна мешать запросам,
а перезапускать и масштабировать их нужно по отдельности.
"""

import asyncio
import logging
import signal

from ultima_rag.resources import open_resources
from ultima_rag.services.sync import SyncService

logger = logging.getLogger(__name__)

IDLE_SECONDS = 2
FAILURE_SECONDS = 10
# Первый запрос ждёт, пока модель загрузится в память.
EMBEDDING_TIMEOUT_SECONDS = 180


async def run() -> None:
    stopping = asyncio.Event()
    loop = asyncio.get_running_loop()
    for name in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(name, stopping.set)
    async with open_resources(embedding_timeout=EMBEDDING_TIMEOUT_SECONDS) as resources:
        logger.info("Worker started")
        await work(resources.create_sync_service(), stopping)
    logger.info("Worker stopped")


async def work(service: SyncService, stopping: asyncio.Event) -> None:
    """Брать разделы из очереди, пока не попросят остановиться."""
    while not stopping.is_set():
        try:
            pause = 0 if await service.sync_next(stopping.is_set) else IDLE_SECONDS
        except Exception:
            # Например, база перезапускается: воркер должен её дождаться.
            logger.exception("Failed to take work")
            pause = FAILURE_SECONDS
        if pause:
            await _wait(stopping, pause)


async def _wait(stopping: asyncio.Event, seconds: float) -> None:
    try:
        async with asyncio.timeout(seconds):
            await stopping.wait()
    except TimeoutError:
        pass


def main() -> None:
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s [%(name)s] %(message)s"
    )
    # Иначе строка на каждый запрос к Confluence и модели.
    logging.getLogger("httpx").setLevel(logging.WARNING)
    asyncio.run(run())


if __name__ == "__main__":
    main()
