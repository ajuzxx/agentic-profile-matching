# TalentMatch AI · 5 minute 30 second demo

Before recording, run `uv run streamlit run app.py`, warm up the embedding model, then start a new conversation. Have the workflow image, evaluation results and Streamlit tab ready. Hide credentials and unrelated windows. Use the recorded IDs only if they appear in the live shortlist. Pause to show the cited evidence. If the API takes too long, trim waiting time in the recording.

## 0:00–0:30 · Introduce the task

Show the empty chat and sidebar.

“I’m Ajas Mathew. I built TalentMatch AI to help a recruiter review 100 synthetic resumes. The recruiter can describe a job in plain English, check how candidates matched, and change the criteria during the conversation. I’ll show how the system uses resume evidence and where the recruiter still needs to make a judgment.”

## 0:30–1:05 · Show the graph

Open the workflow diagram. Trace the screening branch, then point to the follow-up branch.

“LangGraph routes each message. A new search goes through extraction, retrieval, screening and reporting. A comparison reuses the shortlist. When I change a requirement, the graph updates the active criteria and screens again. SQLite saves the thread, including conversation history and prior rankings.”

## 1:05–1:55 · Run a search

Type **Find Python developers with Django and 3+ years of experience.**

“Cohere extracts the role, mandatory skills and minimum experience. Pydantic checks the structure. The vector search looks for meaning and BM25 looks for technical terms. Reciprocal rank fusion combines their rankings. The app groups results by candidate ID, then checks all 100 profiles. This means the initial search cannot silently exclude someone from the eligibility check.”

Point to the sidebar counts and the first report. Explain that the shortlist contains up to ten eligible candidates. The recorded example had seven.

## 1:55–2:35 · Compare candidates

Type **Compare the top 3 candidates.**

“Here are the same three candidates from the report. The table puts skills, experience and supporting evidence side by side. A high score means the profile earned the available points. I still need to check whether the work described is relevant to this role.”

Point to one source filename and one difference in work experience.

## 2:35–3:15 · Explain the ranking

Type **Why did C086 rank higher than C067?**

“Both candidates met the minimum experience and earned 25 points for it. The difference came from practical evidence. C086 had both Python and Django documented in project or employment sections. C067 had one of the two there. That gives 20 versus 10 practical points. With no preferred skills requested, the total available was 85.”

Show the supporting chunk IDs. Use actual scores if the live example differs.

## 3:15–3:50 · Prepare an interview

Type **Generate interview questions for C086.**

“Before changing the shortlist, I’ll generate questions for one candidate. I can use these to check what the person actually implemented. A technology appearing on a resume is only a starting point.”

Read one practical question and show what a strong answer should cover.

## 3:50–4:35 · Apply human feedback

Type **Make AWS mandatory and reduce experience to 2 years.**

“Notice that Python and Django remain active. The minimum is now two years and AWS is mandatory. The agent reruns the checks and compares the updated shortlist with the previous one.”

Show the ranking changes. In the recorded run seven became three. Point to one removed profile and read the reason. Explain that an undocumented skill may require verification.

## 4:35–5:00 · Check a source and export

Type **Search for AWS in C063.docx.** Then type **Export the current report.**

“I can check the source before accepting the recommendation. Here AWS appears in the skills list. I would ask for an example of using it in a project. I can save the current Markdown report for review.”

## 5:00–5:30 · Close with measured results

Show the evaluation table in README.md.

“The ingestion pipeline produced 670 chunks. Across 12 synthetic queries using manually selected keywords, hybrid retrieval averaged 98.6 percent recall across the retrieved pool. BM25 performed slightly better in the first ten results. That distinction matters because retrieval and screening are separate tasks. The final recommendation is advisory, and the recruiter makes the decision.”
