import chromadb

from agentic_profile_matching.config import (
    CHROMA_DIR,
    COLLECTION_NAME,
    CHROMA_BATCH_SIZE,
)


class VectorStore:

    def __init__(self):

        self.client = chromadb.PersistentClient(
            path=str(CHROMA_DIR)
        )

        self.collection = self.client.get_or_create_collection(
            name=COLLECTION_NAME,
            embedding_function=None,
            configuration={
                "hnsw": {
                    "space": "cosine"
                }
            },
        )

    def store_chunks(
        self,
        chunks: list[dict],
        embeddings: list[list[float]],
    ) -> None:

        if len(chunks) != len(embeddings):
            raise ValueError("Chunks and embeddings count mismatch")

        for i in range(0, len(chunks), CHROMA_BATCH_SIZE):

            batch_chunks = chunks[i:i + CHROMA_BATCH_SIZE]

            batch_embeddings = embeddings[i:i + CHROMA_BATCH_SIZE]

            self.collection.upsert(
                ids=[chunk["id"] for chunk in batch_chunks],

                documents=[chunk["text"] for chunk in batch_chunks],

                metadatas=[chunk["metadata"] for chunk in batch_chunks],

                embeddings=batch_embeddings,
            )

        print("Total stored chunks:", self.collection.count())