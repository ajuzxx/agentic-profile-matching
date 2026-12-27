import json
from statistics import mean

from agentic_profile_matching.config import TEST_QUERIES_PATH
from agentic_profile_matching.retrieval.hybrid_search import (
    HybridSearch,
    reciprocal_rank_fusion,
)


KEYWORDS = {
    "Q01": ["Python", "Django"],
    "Q02": ["React", "TypeScript"],
    "Q03": ["Python", "Machine Learning"],
    "Q04": ["Docker", "Kubernetes"],
    "Q05": ["Java", "Spring Boot"],
    "Q06": ["Redis", "PostgreSQL"],
    "Q07": ["SQL", "Pandas"],
    "Q08": ["React", "Django"],
    "Q09": ["Selenium"],
    "Q10": ["PyTorch", "deployment"],
    "Q11": ["AWS", "Docker"],
    "Q12": ["JavaScript", "Tailwind CSS"],
}

def calculate_metrics(
    candidates: list[dict],
    expected_ids: list[str],
    k: int = 10,
) -> dict:

    expected = set(expected_ids)

    retrieved = [
        candidate["candidate_id"]
        for candidate in candidates
    ]

    top_k = set(retrieved[:k])

    all_retrieved = set(retrieved)

    correct_top_k = top_k & expected

    correct_all = all_retrieved & expected

    precision = len(correct_top_k) / k

    recall = len(correct_top_k) / len(expected) if expected else 0

    retrieval_recall = (
        len(correct_all) / len(expected)
        if expected else 0
    )

    return {
        "precision": precision,
        "recall": recall,
        "retrieval_recall": retrieval_recall,
        "missed": sorted(expected - all_retrieved),
    }

def evaluate():

    with TEST_QUERIES_PATH.open("r", encoding="utf-8") as file:
        data = json.load(file)

    searcher = HybridSearch()

    scores = {
        "Vector": [],
        "BM25": [],
        "Hybrid": [],
    }

    for item in data["queries"]:

        query_id = item["query_id"]
        query = item["query"]
        expected = item["expected_candidate_ids"]

        keywords = KEYWORDS[query_id]

        vector_results = searcher.vector_search.search(
            query,
            top_k=50,
        )

        bm25_results = searcher.bm25_search.search(
            " ".join(keywords),
            top_k=50,
        )

        hybrid_results = reciprocal_rank_fusion(
            vector_results,
            bm25_results,
        )

        methods = {
            "Vector": vector_results,
            "BM25": bm25_results,
            "Hybrid": hybrid_results,
        }

        print(f"\n{query_id} - {query}")

        for method, results in methods.items():

            candidates = searcher.group_candidates(results)

            metrics = calculate_metrics(candidates, expected)

            scores[method].append(metrics)

            print(
                f"{method:8} | "
                f"P@10: {metrics['precision']:.2f} | "
                f"R@10: {metrics['recall']:.2f} | "
                f"Recall@All: {metrics['retrieval_recall']:.2f}"
            )

            if method == "Hybrid":
                print("Missed candidates:", metrics["missed"])

    print("\nFINAL EVALUATION REPORT")
    print("-" * 60)

    for method, metrics in scores.items():

        precision = mean(m["precision"] for m in metrics)

        recall = mean(m["recall"] for m in metrics)

        retrieval_recall = mean(
            m["retrieval_recall"] for m in metrics
        )

        print(
            f"{method:8} | "
            f"P@10: {precision:.3f} | "
            f"R@10: {recall:.3f} | "
            f"Recall@All: {retrieval_recall:.3f}"
        )


if __name__ == "__main__":
    evaluate()