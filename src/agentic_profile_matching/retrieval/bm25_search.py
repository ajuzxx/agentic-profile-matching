import json
import re

from rank_bm25 import BM25Okapi

from agentic_profile_matching.config import CHUNKS_PATH


class BM25Search:

    def __init__(self):

        with CHUNKS_PATH.open("r", encoding="utf-8") as file:
            self.chunks = json.load(file)

        tokenized_corpus = [
            self.tokenize(chunk["text"])
            for chunk in self.chunks
        ]

        self.bm25 = BM25Okapi(tokenized_corpus)

    @staticmethod
    def tokenize(text: str) -> list[str]:

        return re.findall(
            r"[a-z0-9]+(?:[./-][a-z0-9]+)*(?:\+\+|#)?",
            text.lower(),
        )

    def search(self, query: str, top_k: int = 10) -> list[dict]:

        tokens = self.tokenize(query)

        scores = self.bm25.get_scores(tokens)

        ranked_indices = sorted(
            range(len(scores)),
            key=lambda i: scores[i],
            reverse=True,
        )

        matches = []

        for index in ranked_indices[:top_k]:

            if scores[index] <= 0:
                continue

            chunk = self.chunks[index]

            matches.append({
                "id": chunk["id"],
                "text": chunk["text"],
                "metadata": chunk["metadata"],
                "score": float(scores[index]),
            })

        return matches