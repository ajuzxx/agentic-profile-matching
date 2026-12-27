import json

from agentic_profile_matching.config import CHUNKS_PATH
from agentic_profile_matching.ingestion.embedder import Embedder
from agentic_profile_matching.ingestion.vector_store import VectorStore


with CHUNKS_PATH.open("r", encoding="utf-8") as file:
    chunks = json.load(file)


texts = [chunk["text"] for chunk in chunks]

embedder = Embedder()

embeddings = embedder.embed_documents(texts)

vector_store = VectorStore()

vector_store.store_chunks(chunks, embeddings)