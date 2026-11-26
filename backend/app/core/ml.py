import hashlib
import math
from typing import Protocol

from app.core.config import get_settings


class EmbeddingProvider(Protocol):
    model_name: str
    revision: str
    dim: int

    def embed_texts(self, texts: list[str]) -> list[list[float]]: ...


class RerankerProvider(Protocol):
    model_name: str

    def score(self, query: str, documents: list[str]) -> list[float]: ...


class DeterministicMockEmbedder:
    """Fast, deterministic normalized vector embedder for tests and offline dev."""

    def __init__(self, dim: int = 1024, model_name: str = "mock-bge-m3", revision: str = "mock") -> None:
        self.dim = dim
        self.model_name = model_name
        self.revision = revision

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        vectors: list[list[float]] = []
        for text in texts:
            vec = [0.0] * self.dim
            tokens = text.lower().split()
            if not tokens:
                vec[0] = 1.0
                vectors.append(vec)
                continue
            for tok in tokens:
                digest = hashlib.sha256(tok.encode("utf-8")).digest()
                idx = int.from_bytes(digest[:4], "big") % self.dim
                sign = 1.0 if (digest[4] % 2 == 0) else -1.0
                vec[idx] += sign
            norm = math.sqrt(sum(v * v for v in vec)) or 1.0
            vectors.append([v / norm for v in vec])
        return vectors


class SentenceTransformerEmbedder:
    def __init__(self, model_name: str, revision: str, dim: int) -> None:
        from sentence_transformers import SentenceTransformer

        self.model_name = model_name
        self.revision = revision
        self.dim = dim
        self.model = SentenceTransformer(model_name, revision=revision)

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        arr = self.model.encode(texts, normalize_embeddings=True, show_progress_bar=False)
        return [row.tolist() for row in arr]


class MockReranker:
    def __init__(self, model_name: str = "mock-bge-reranker-v2-m3") -> None:
        self.model_name = model_name

    def score(self, query: str, documents: list[str]) -> list[float]:
        q_terms = set(query.lower().split())
        scores: list[float] = []
        for doc in documents:
            d_terms = set(doc.lower().split())
            overlap = len(q_terms & d_terms)
            raw = overlap / max(len(q_terms), 1)
            scores.append(1.0 / (1.0 + math.exp(-4.0 * (raw - 0.3))))
        return scores


class CrossEncoderReranker:
    def __init__(self, model_name: str) -> None:
        from sentence_transformers import CrossEncoder

        self.model_name = model_name
        self.model = CrossEncoder(model_name)

    def score(self, query: str, documents: list[str]) -> list[float]:
        pairs = [(query, doc) for doc in documents]
        raw_scores = self.model.predict(pairs)
        return [1.0 / (1.0 + math.exp(-float(s))) for s in raw_scores]


_embedder: EmbeddingProvider | None = None
_reranker: RerankerProvider | None = None


def get_embedder() -> EmbeddingProvider:
    global _embedder
    if _embedder is None:
        settings = get_settings()
        if settings.embedding_provider == "sentence_transformers":
            _embedder = SentenceTransformerEmbedder(
                settings.embedding_model, settings.embedding_model_revision, settings.embedding_dim
            )
        else:
            _embedder = DeterministicMockEmbedder(
                dim=settings.embedding_dim, model_name=settings.embedding_model, revision=settings.embedding_model_revision
            )
    return _embedder


def get_reranker() -> RerankerProvider:
    global _reranker
    if _reranker is None:
        settings = get_settings()
        if settings.reranker_provider == "sentence_transformers":
            _reranker = CrossEncoderReranker(settings.reranker_model)
        else:
            _reranker = MockReranker(settings.reranker_model)
    return _reranker
