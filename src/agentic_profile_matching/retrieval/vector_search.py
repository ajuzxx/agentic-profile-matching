from agentic_profile_matching.ingestion.embedder import Embedder
from agentic_profile_matching.ingestion.vector_store import VectorStore


class VectorSearch:

    def __init__(self):

        self.embedder = Embedder()
        self.vector_store = VectorStore()

    def search(self, query: str, top_k: int = 10) -> list[dict]:

        query_embedding = self.embedder.embed_query(query)

        results = self.vector_store.collection.query(
            query_embeddings=[query_embedding],
            n_results=top_k,
            include=["documents", "metadatas", "distances"],
        )

        matches = []

        for i, chunk_id in enumerate(results["ids"][0]):

            matches.append({
                "id": chunk_id,
                "text": results["documents"][0][i],
                "metadata": results["metadatas"][0][i],
                "score": 1 - results["distances"][0][i],
            })

        return matches