"""Модель эмбеддингов в памяти: общие начала слов дают близкие векторы."""

import json
import math
import re
import zlib

import httpx

from ultima_rag.embeddings import EmbeddingClient
from ultima_rag.models.document import EMBEDDING_SIZE

STEM = 4


class FakeEmbeddings:
    def __init__(self) -> None:
        self.is_down = False
        self.size = EMBEDDING_SIZE
        self.batches: list[list[str]] = []

    def client(self, model: str = "fake") -> EmbeddingClient:
        http = httpx.AsyncClient(transport=httpx.MockTransport(self._handle))
        return EmbeddingClient(http, base_url="http://models/v1", model=model)

    @property
    def texts(self) -> list[str]:
        return [text for batch in self.batches for text in batch]

    def _handle(self, request: httpx.Request) -> httpx.Response:
        assert str(request.url) == "http://models/v1/embeddings"
        if self.is_down:
            raise httpx.ConnectError("down")
        texts = json.loads(request.content)["input"]
        self.batches.append(texts)
        data = [
            {"index": index, "embedding": self._vector(text)}
            for index, text in enumerate(texts)
        ]
        # Порядок в ответе не гарантирован, важен index.
        return httpx.Response(200, json={"data": data[::-1]})

    def _vector(self, text: str) -> list[float]:
        vector = [0.0] * self.size
        vector[0] = 0.01
        for word in re.findall(r"\w+", text.lower()):
            vector[zlib.crc32(word[:STEM].encode()) % self.size] += 1
        length = math.hypot(*vector)
        return [value / length for value in vector]
