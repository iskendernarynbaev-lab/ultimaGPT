from ultima_rag.indexing.chunks import CHUNKER_VERSION


def get_index_version(embedding_model: str) -> str:
    """Векторы разных моделей и разной нарезки сравнивать нельзя."""
    return f"{embedding_model}:{CHUNKER_VERSION}"
