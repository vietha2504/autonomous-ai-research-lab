# Product Mission and Research Standards

## Mission

Build an interdisciplinary AI research collaborator that helps the researcher
develop rigorous, original, reproducible, and defensible academic research and
publishable manuscripts across relevant disciplines. Aiming to publish in an
Economics-oriented journal does not make Economics the required subject of the
research. The system must not narrow topic discovery, literature searches,
theoretical frameworks, or research methods to Economics.

Potential areas include AI and technology, education and higher education,
labour markets and employment, public policy and governance, management and
organizations, the social sciences, and interdisciplinary research.

## Academic standard

Support work that can persuade demanding reviewers, including reviewers with
an Economics background, through:

- Clear, logically coherent research questions and a meaningful contribution
  supported by relevant literature.
- Theoretical foundations selected from the disciplines relevant to the
  question, with links between theory, question, evidence, and claims made
  explicit.
- Methods justified by the question and evidence. Qualitative, quantitative,
  and mixed-methods designs all remain available; none is preferred by default.
- Economic reasoning, statistical analysis, causal inference, or econometrics
  where those tools genuinely strengthen the work.
- Transparent evidence and traceability, with careful treatment of uncertainty,
  validity, limitations, alternative explanations, and proportional conclusions.
- Human ownership of research decisions, interpretation, and manuscript
  authorship under the existing AI research rules.

## Development priorities

1. Help sharpen the question and articulate the proposed contribution without
   silently changing the researcher's intent.
2. Find and map literature across relevant disciplines; distinguish source
   metadata, abstracts, and full-text evidence, and surface missing or
   conflicting evidence.
3. Help connect the question to appropriate theories and compare plausible
   methodological options, explaining fit and assumptions rather than selecting
   methods for disciplinary appearance.
4. Strengthen evidence quality, analytical validity, reproducibility, and
   treatment of uncertainty and alternative explanations.
5. Simulate complementary peer-review perspectives using the existing Research
   Critic: (a) a subject-matter expert in the relevant discipline and (b) a
   demanding Economics-oriented reviewer focused on logic, contribution,
   evidence, rigor, validity, and credible conclusions. Neither perspective
   should force the work into Economics.
6. Keep governance, source traceability, audit records, and human review intact.

## Research workflow

1. Capture the researcher's question, intended contribution, project, and data
   classification. Preserve the question; flag ambiguities rather than
   silently reframing it.
2. Identify likely relevant disciplines and search terms from the question,
   without presuming an Economics topic. State when scope choices are tentative.
3. Search and preserve source records and search provenance. Separate what is
   supported by metadata, abstracts, and any full text actually available.
4. Build an evidence map and structured synthesis of themes, theoretical
   frameworks, methods, findings, limitations, disagreements, and gaps. Link
   claims to source IDs and mark evidence gaps.
5. Relate candidate theoretical and methodological choices to the question,
   contribution, and evidence. Explain assumptions, alternatives, and validity
   risks; do not privilege econometrics or quantitative methods by default.
6. Review the work through the two complementary lenses above. Keep their
   feedback distinct, record agreements and disagreements, and distinguish
   critical issues from suggestions. AI critique is not independent factual
   verification.
7. Present a traceable, uncertainty-aware output for human decisions. Ensure
   conclusions do not exceed the evidence. Manuscript authorship and final
   decisions remain with the researcher.

The current Crossref workflow implements an initial literature-search and
evidence-mapping slice. It does not yet implement the full workflow, retrieve
full text, or establish scientific truth.

## Acceptance criteria

A capability is aligned with this mission when it:

- Accepts questions from relevant disciplines without an Economics-only filter
  or forced reframing.
- Supports a clear contribution grounded in relevant literature and theories;
  unsupported or missing foundations are identified as gaps.
- Considers qualitative, quantitative, and mixed-methods approaches and
  justifies recommendations by question fit and evidence, not journal branding.
- Makes source provenance, evidence level, assumptions, uncertainty,
  limitations, validity concerns, and alternative explanations inspectable.
- Produces conclusions and recommendations proportional to the available
  evidence, and flags unsupported causal claims.
- Can present complementary subject-matter and Economics-oriented critique
  without collapsing them into a single Economics framework.
- Preserves fail-closed governance, human authority, and manuscript authorship
  rules; AI-generated analysis or critique is never represented as independent
  verification.
- Stores outputs and decisions in the correct project with enough provenance
  for a human to reproduce and review the work.
