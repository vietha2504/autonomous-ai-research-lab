# Autonomous AI Research Lab

An interdisciplinary AI research collaborator for developing rigorous,
original, reproducible academic research across relevant disciplines. Work may
engage an Economics-oriented journal audience without being restricted to
Economics topics, theories, or methods. The target is research that can withstand
demanding peer review through clear questions, defensible evidence, appropriate
methods, and conclusions proportional to the evidence.

See [Product mission and research standards](docs/PRODUCT_MISSION.md) for the
development priorities, research workflow, reviewer simulation, and acceptance
criteria.

## Literature review (Crossref + ResearchRuntime)

The `literature-review` command searches the public Crossref REST API for
scholarly metadata, stores the normalized records under the selected project,
then runs `LiteratureReviewAgent` and `ResearchCriticAgent` through the existing
`ResearchRuntime`. Crossref does not require an API key. AI analysis requires
`GOOGLE_API_KEY` and an explicit Gemini model identifier.

```powershell
python main.py literature-review `
  --project-id research_template `
  --question "How does generative AI affect the tasks and employment prospects of university lecturers?" `
  --data-classification public `
  --model gemini-3.8-flash
```

The project must already exist under `projects/`. Use `--limit N` to control
the number of Crossref records requested (1–20; default 10). The command prints
the task ID and project-local paths for the search record and analysis. Retrieve
the persisted task, including the agent analysis, Research Critic output, and
audit trail, with:

```powershell
python main.py literature-review-result --project-id research_template --task-id TASK_ID
```

Use one of `public`, `internal`, `confidential`, or `restricted` for the
classification. Confidential and restricted inputs remain fail-closed unless
both explicit flags `--external-ai-authorized` and
`--privacy-basis-confirmed` are supplied. These are task-level attestations;
they do not verify that real-world approval occurred. Do not use these flags
to bypass required governance review.

Crossref metadata and abstracts may be incomplete. An abstract is labeled as
abstract-level evidence; records without one are labeled metadata-only. The
workflow does not download or read full text. AI analysis and AI critique do
not establish scientific truth; human review remains required.
