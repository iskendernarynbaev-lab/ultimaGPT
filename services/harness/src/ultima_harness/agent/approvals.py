"""Согласие пользователя посреди запуска.

Запуск ждёт в памяти процесса, поэтому ответ должен прийти в тот же процесс:
harness работает одним экземпляром.
"""

import asyncio
from collections.abc import Generator
from contextlib import contextmanager
from uuid import UUID, uuid4

from ultima_harness.exceptions import ApprovalNotFoundError

# Молчание – отказ: запуск не должен висеть, если человек ушёл.
APPROVAL_TIMEOUT_SECONDS: float = 300


class Approval:
    def __init__(self, user_id: UUID) -> None:
        self.id = uuid4()
        self.user_id = user_id
        self.allowed: bool | None = None
        self._answered = asyncio.Event()

    def answer(self, allowed: bool) -> None:
        self.allowed = allowed
        self._answered.set()

    async def wait(self) -> bool | None:
        """Решение пользователя или None, если он не ответил вовремя."""
        try:
            async with asyncio.timeout(APPROVAL_TIMEOUT_SECONDS):
                await self._answered.wait()
        except TimeoutError:
            return None
        return self.allowed


class Approvals:
    """Вопросы, на которые ещё не ответили."""

    def __init__(self) -> None:
        self._open: dict[UUID, Approval] = {}

    @contextmanager
    def open(self, user_id: UUID) -> Generator[Approval]:
        approval = Approval(user_id)
        self._open[approval.id] = approval
        try:
            yield approval
        finally:
            self._open.pop(approval.id, None)

    def answer(self, user_id: UUID, approval_id: UUID, *, allowed: bool) -> None:
        """Чужой, закрытый и отвеченный вопрос не различаем: ответ один – 404."""
        approval = self._open.get(approval_id)
        if approval is None or approval.user_id != user_id:
            raise ApprovalNotFoundError(approval_id)
        del self._open[approval_id]
        approval.answer(allowed)
