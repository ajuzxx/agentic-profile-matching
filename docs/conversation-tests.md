# TalentMatch AI · Conversation scenarios

Run the prompts in each row in one thread. Start a new conversation between rows. Use synthetic profiles. A recorded result refers to the CLI transcript. The remaining rows specify expected behavior for the integrated app.

| Flow | Messages in order | What to verify |
|---|---|---|
| 1. Search and compare | “Find Python developers with Django and 3+ years of experience.” → “Compare the top 3 candidates.” | The recorded run returned seven profiles. The comparison used C092, C086 and C075, matching that run’s first three rows. Verify that the IDs match the live shortlist. |
| 2. Explain a score | Repeat the initial search → “Why did C086 rank higher than C067?” | Recorded scores were 100 and 88.24. Both earned 40 mandatory and 25 experience points. Practical evidence earned 20 versus 10. Extra years did not contribute. |
| 3. Adjust criteria | Repeat the initial search → “Make AWS mandatory and reduce experience to 2 years.” | The recorded shortlist became C063, C067 and C033. Verify Python and Django persist, AWS becomes mandatory and the updated report explains exits. |
| 4. Prepare questions | Repeat the initial search → “Generate interview questions for C086.” | Check for eight questions with evaluation guidance tied to C086. No other candidate's experience should be attributed to C086. |
| 5. Verify sources | “List all resume files.” → “Read C086.pdf.” → “Search for Django in C086.pdf.” | The list should include C086.pdf. Compare the returned lines to the skills and project sections. |
| 6. Export the result | Repeat the initial search → “Finalize recommendations.” → “Export the current report.” | Confirm a Markdown file appears under data/reports and matches the current shortlist. Check the sidebar download as well. |
| 7. Reset context | Search for Python and Django → click New conversation → “Find React developers with TypeScript.” | The new thread should contain React and TypeScript without stale Python or Django requirements. |
| 8. Empty result | “Find Python developers with at least 40 years of experience.” → “Reduce the minimum to 3 years.” | Expect a clear empty result followed by a fresh screening run with the revised minimum. |

## Evidence to capture

Save screenshots of the initial shortlist, side-by-side comparison and refined report. Record the query, active requirements, candidate IDs and any discrepancy. Use the JSONL action and node timings to troubleshoot routing. Model wording and tied candidate order can vary.
