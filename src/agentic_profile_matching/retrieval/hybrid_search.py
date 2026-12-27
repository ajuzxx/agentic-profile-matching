from agentic_profile_matching.config import RRF_K
from .vector_search import VectorSearch
from .bm25_search import BM25Search
from agentic_profile_matching.config import (
    RRF_K,
    RETRIEVAL_TOP_K,
)
def reciprocal_rank_fusion(
    vector_results: list[dict],
    bm25_results: list[dict],
    k: int = RRF_K,
) -> list[dict]:

    fused = {}

    for results in [vector_results, bm25_results]:

        for rank, result in enumerate(results, start=1):

            chunk_id = result["id"]

            if chunk_id not in fused:
                fused[chunk_id] = {
                    "id": chunk_id,
                    "text": result["text"],
                    "metadata": result["metadata"],
                    "score": 0.0,
                }

            fused[chunk_id]["score"] += 1 / (k + rank)

    ranked_results = sorted(
        fused.values(),
        key=lambda item: item["score"],
        reverse=True,
    )

    return ranked_results

class HybridSearch:

    def __init__(self):
        self.vector_search = VectorSearch()
        self.bm25_search = BM25Search()

    def search(
        self,
        query: str,
        keywords: list[str],
        top_k: int = RETRIEVAL_TOP_K,
    ) -> list[dict]:

        vector_results = self.vector_search.search(
            query,
            top_k=top_k,
        )

        keyword_query = " ".join(keywords)

        bm25_results = self.bm25_search.search(
            keyword_query,
            top_k=top_k,
        )

        return reciprocal_rank_fusion(
            vector_results,
            bm25_results,
        )
    @staticmethod
    def group_candidates(results: list[dict]) -> list[dict]:

        candidates = {}

        for result in results:

            candidate_id = result["metadata"]["candidate_id"]

            if candidate_id not in candidates:
                candidates[candidate_id] = {
                    "candidate_id": candidate_id,
                    "source": result["metadata"]["source"],
                    "retrieval_score": 0.0,
                    "matched_chunks": [],
                }

            candidate = candidates[candidate_id]

            candidate["matched_chunks"].append(result)

            candidate["retrieval_score"] = max(
                candidate["retrieval_score"],
                result["score"],
            )

        return sorted(
            candidates.values(),
            key=lambda candidate: candidate["retrieval_score"],
            reverse=True,
        )