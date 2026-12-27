import os
from pathlib import Path

from dotenv import load_dotenv


# Project root
BASE_DIR = Path(__file__).resolve().parents[2]

# Load environment variables
load_dotenv(BASE_DIR / ".env")

# API configuration
COHERE_API_KEY = os.getenv("COHERE_API_KEY")

if not COHERE_API_KEY:
    raise ValueError("COHERE_API_KEY is missing from .env")

# Directory configuration

DATA_DIR = BASE_DIR / "data"
RESUME_DIR = DATA_DIR / "resumes"
CHROMA_DIR = DATA_DIR / "chroma_db"
CHUNKS_PATH = DATA_DIR / "chunks.json"
CANDIDATE_PROFILES_PATH = DATA_DIR / "candidate_profiles.json"
LOG_DIR = BASE_DIR / "logs"

# Agent memory
MEMORY_DB = DATA_DIR / "agent_memory.db"

# Chunking configuration
MAX_CHUNK_CHARS = 900

# Retrieval configuration
RRF_K = 60
TOP_K_CANDIDATES = 10

# Embedding configuration
EMBEDDING_MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"
EMBEDDING_BATCH_SIZE = 32

# ChromaDB configuration
COLLECTION_NAME = "resume_chunks"
CHROMA_BATCH_SIZE = 100


# Evaluation configuration
TEST_QUERIES_PATH = DATA_DIR / "ground_truth" / "test_queries.json"


# Retrieval configuration
RETRIEVAL_TOP_K = 50
TOP_K_CANDIDATES = 10
RRF_K = 60

# LLM configuration
LLM_MODEL_NAME = "command-a-03-2025"
LLM_TEMPERATURE = 0.0