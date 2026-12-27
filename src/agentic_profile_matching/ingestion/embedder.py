from sentence_transformers import SentenceTransformer

from agentic_profile_matching.config import (
    EMBEDDING_MODEL_NAME,
    EMBEDDING_BATCH_SIZE,
)


class Embedder:

    def __init__(self):
        self.model = SentenceTransformer(EMBEDDING_MODEL_NAME)

    def embed_documents(self, texts: list[str]) -> list[list[float]]:

        embeddings = self.model.encode(
            texts,
            batch_size=EMBEDDING_BATCH_SIZE,
            show_progress_bar=True,
            normalize_embeddings=True,
        )

        return embeddings.tolist()

    def embed_query(self, query: str) -> list[float]:

        embedding = self.model.encode(
            query,
            show_progress_bar=False,
            normalize_embeddings=True,
        )

        return embedding.tolist()