# TalentMatch AI

A recruiter can describe a position, inspect resume evidence, compare candidates and revise requirements in one Streamlit conversation. This assignment uses 100 synthetic resumes and keeps the hiring decision with the recruiter.

[Conversation tests](docs/conversation-tests.md) · [Demo guide](docs/demo-script.md) · [Scalable diagram](docs/workflow.svg)

## Run locally

Use Python 3.13, uv and a Cohere API key. In the repository root, run these PowerShell commands.

```powershell
uv sync
```

Create a local `.env` file in the project root. Replace the placeholder with your own key and keep the file out of Git.

```dotenv
COHERE_API_KEY=replace_with_your_key
```

If the synthetic data is absent, generate it once with `uv run python scripts/generate_resumes.py`. Use a clean project directory for regeneration. The generator uses seed 42 and December 2026 as its date reference.

```powershell
uv run python scripts/validate_dataset.py
uv run python -m agentic_profile_matching.ingestion.ingest
uv run python scripts/store_vectors.py
uv run streamlit run app.py
```

Open the local URL printed by Streamlit. Subsequent launches only require the last command while data and indexes remain unchanged. The first embedding run downloads the model. Cohere needs network access for routing, requirement extraction and report analysis. The CLI alternative is `uv run python scripts/chat.py`.

## Try a conversation

1. Find Python developers with Django and 3+ years of experience.
2. Compare the top 3 candidates.
3. Why did C086 rank higher than C067?
4. Generate interview questions for C086.
5. Make AWS mandatory and reduce experience to 2 years.
6. Export the current report.

Use IDs from the current shortlist if the results differ. The sidebar offers a Markdown download. Chat export writes to `data/reports/`.

## State machine

![LangGraph workflow showing screening, follow-ups, file operations and feedback across turns](docs/workflow.png)

The entry point is `src/agentic_profile_matching/matching_agent.py`. Every invocation processes one message. The next message resumes the same SQLite thread. A refinement updates active requirements and reruns screening. A comparison uses the saved shortlist. A new Streamlit conversation gets a fresh thread ID. The current interface does not offer a previous-session browser.

| Stage | Implementation |
|---|---|
| Ingestion | Parse 50 PDFs, 30 DOCX files and 20 TXT files. Normalize headings and split sections at a 900-character limit. Keep contact headers separate from the embedded text. |
| Search | Embed the reconstructed role and criteria using all-MiniLM-L6-v2. Retrieve up to 50 chunks each from ChromaDB and BM25. Fuse chunk ranks using reciprocal rank fusion with k = 60. Group by candidate using the best chunk score. |
| Round 1 | Check all 100 parsed profiles, including candidates absent from search results. Match technical aliases and evaluate experience in months. Flag missing or ambiguous evidence for review. |
| Round 2 | Score eligible profiles and send up to 10 shortlisted profiles to Cohere for strengths, gaps, role relevance and improvement suggestions. |
| Round 3 | Present advisory Hire, Borderline or No Hire recommendations with the source filename and mandatory skill chunk references. Finalization returns the current report. |
| Feedback | Route follow-up requests to comparison, interview questions, explanations, revised criteria or file tools. Record previous rankings for comparison. |

### How to interpret scores

Mandatory skill evidence contributes 40 points, experience eligibility 25, preferred matches 15 and practical evidence 20. Only applicable categories enter the denominator. Practical evidence measures the fraction of required skills mentioned in employment or projects. Ties use retrieval scores. A score of 100 means all applicable scoring points were awarded. It does not guarantee role fit or indicate a probability of success.

For the recorded Python and Django search, C086 earned 85/85 and C067 earned 75/85. Both received 25 experience points. The 10-point difference came from practical evidence. No preferred skills were requested.

## Recorded evaluation

Run `uv run python scripts/test_chunker.py`, `uv run python scripts/test_experience.py` and `uv run python scripts/evaluate_retrieval.py` after indexing. The benchmark uses 12 synthetic queries with manually specified keywords. Check that both retrieval calls use 50 chunks when reproducing these results.

| Method | Mean Precision@10 | Mean Recall@10 | Mean recall across retrieved pool |
|---|---:|---:|---:|
| Vector | 33.3% | 70.1% | 97.2% |
| BM25 | 42.5% | 85.3% | 94.4% |
| Hybrid | 40.8% | 83.9% | 98.6% |

Hybrid retrieval had the highest pool recall and missed C025 on Q11. BM25 had the highest Recall@10. The hybrid pool can be larger because it combines two result lists. These figures measure retrieval before eligibility checks and automatic keyword extraction. They do not measure hiring accuracy.

The chunking run produced 670 unique chunks. The longest was 899 characters and the maximum token count was 211 against a 256-token limit. Experience extraction matched 94 profiles exactly and flagged the other six as undetermined. All 13 experience unit tests passed in the recorded run.

## Data handling and limitations

- Ground truth under `data/ground_truth/` is reserved for evaluation. Screening uses parsed resumes and chunk evidence.
- SQLite stores conversation state locally. JSONL events in `logs/agent.jsonl` record execution details. Keep generated databases, reports, credentials and logs out of Git.
- Cohere receives recruiter requests and shortlisted resume sections. Removing the header alone does not guarantee anonymization. Use the synthetic dataset for demonstrations.
- Keyword mentions can overstate proficiency. Verify cited passages and ambiguous experience manually. The model's role assessment is qualitative and does not reorder the numeric scores.
- This local demo assumes a trusted HR operator. It has no multi-user access controls.
